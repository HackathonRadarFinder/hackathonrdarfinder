from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
import re
import sys
import time
from typing import Any, Callable
from urllib.parse import urljoin
from urllib.request import Request, urlopen

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.services.job_ingestion import run_job_ingestion

INTERVAL_SECONDS = int(os.getenv("JOB_INGEST_INTERVAL_SECONDS", "3600"))
REQUEST_TIMEOUT_SECONDS = float(os.getenv("JOB_COLLECTOR_TIMEOUT_SECONDS", "8.0"))
ENABLE_LIVE_COLLECTORS = os.getenv("ENABLE_LIVE_JOB_COLLECTORS", "true").lower() in {
    "1",
    "true",
    "yes",
}

DEFAULT_COMPANY_FEEDS: list[dict[str, str]] = [
    {"company": "Razorpay", "url": "https://boards-api.greenhouse.io/v1/boards/razorpay/jobs"},
    {"company": "Postman", "url": "https://boards-api.greenhouse.io/v1/boards/postman/jobs"},
    {"company": "Groww", "url": "https://boards-api.greenhouse.io/v1/boards/groww/jobs"},
]

# Fallback only used if live collectors fail or return 0 items.
BASELINE_JOBS: list[dict[str, Any]] = [
    {
        "title": "Software Engineering Intern",
        "company": "Razorpay",
        "apply_url": "https://razorpay.com/jobs/",
        "source": "baseline_feed",
        "external_id": "baseline-razorpay-swe-intern",
        "job_type": "internship",
        "seniority": "entry",
        "remote_mode": "hybrid",
        "country": "India",
        "city": "Bengaluru",
        "location_text": "Bengaluru, Karnataka, India (Hybrid)",
        "skills": ["Python", "SQL", "REST APIs", "Git"],
        "posted_at": datetime(2026, 12, 1, tzinfo=timezone.utc),
    },
    {
        "title": "Backend Developer Intern (Python)",
        "company": "Postman",
        "apply_url": "https://www.postman.com/company/careers/",
        "source": "baseline_feed",
        "external_id": "baseline-postman-backend-intern",
        "job_type": "internship",
        "seniority": "entry",
        "remote_mode": "hybrid",
        "country": "India",
        "city": "Bengaluru",
        "location_text": "Bengaluru, India (Hybrid)",
        "skills": ["Python", "FastAPI", "PostgreSQL", "Docker"],
        "posted_at": datetime(2026, 12, 1, tzinfo=timezone.utc),
    },
    {
        "title": "Frontend Developer (Fresher)",
        "company": "Zoho",
        "apply_url": "https://www.zoho.com/careers/",
        "source": "baseline_feed",
        "external_id": "baseline-zoho-fe-fresher",
        "job_type": "job",
        "seniority": "entry",
        "remote_mode": "onsite",
        "country": "India",
        "city": "Chennai",
        "location_text": "Chennai, Tamil Nadu, India",
        "skills": ["HTML", "CSS", "JavaScript", "React"],
        "experience_min_years": 0,
        "experience_max_years": 1,
        "posted_at": datetime(2026, 12, 1, tzinfo=timezone.utc),
    },
]

STUDENT_FRESHER_KEYWORDS = (
    "intern", "internship", "fresher", "graduate", "new grad",
    "entry level", "entry-level", "associate", "trainee", "apprentice", "campus", "0-1",
)

SKILL_TOKENS = (
    "Python", "Java", "JavaScript", "TypeScript", "React", "Node.js",
    "FastAPI", "Django", "SQL", "PostgreSQL", "Docker", "Git", "C++", "Go",
)


def _http_get_text(url: str, *, accept: str = "*/*") -> str:
    req = Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
            "Accept": accept,
            "Accept-Language": "en-IN,en;q=0.9",
        },
    )
    with urlopen(req, timeout=REQUEST_TIMEOUT_SECONDS) as resp:
        raw = resp.read()
        charset = resp.headers.get_content_charset() or "utf-8"
        return raw.decode(charset, errors="replace")


def _clean_text(value: str | None) -> str:
    if not value:
        return ""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", value)).strip()


def _extract_skills(text: str) -> list[str]:
    lower = text.lower()
    found = [s for s in SKILL_TOKENS if re.search(rf"(?<!\w){re.escape(s.lower())}(?!\w)", lower)]
    return found


def _extract_city(location_text: str) -> str | None:
    for city in ("Bengaluru", "Bangalore", "Mumbai", "Pune", "Hyderabad", "Chennai", "Delhi", "Gurugram", "Noida"):
        if re.search(rf"\b{re.escape(city)}\b", location_text, flags=re.IGNORECASE):
            return "Bengaluru" if city.lower() == "bangalore" else city
    return None


def _parse_dt(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if value:
        try:
            dt = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    return datetime.now(timezone.utc)


def _extract_json_ld_jobs(html: str, base_url: str, source_name: str) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    scripts = re.findall(
        r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html,
        flags=re.IGNORECASE | re.DOTALL,
    )

    def walk(node: Any) -> None:
        if isinstance(node, list):
            for x in node:
                walk(x)
            return
        if not isinstance(node, dict):
            return
        if "@graph" in node:
            walk(node["@graph"])
        if node.get("@type") == "JobPosting":
            title = _clean_text(node.get("title"))
            org = node.get("hiringOrganization")
            company = _clean_text(org.get("name")) if isinstance(org, dict) else _clean_text(str(org or ""))
            apply_url = urljoin(base_url, str(node.get("url") or "").strip())
            loc_text = "India"
            locs = node.get("jobLocation")
            if isinstance(locs, list) and locs and isinstance(locs[0], dict):
                addr = locs[0].get("address") if isinstance(locs[0].get("address"), dict) else {}
                parts = [_clean_text(addr.get("addressLocality")), _clean_text(addr.get("addressRegion")), "India"]
                loc_text = ", ".join(p for p in parts if p)
            if title and apply_url.startswith("http"):
                records.append({
                    "title": title,
                    "company": company or f"{source_name.title()} Employer",
                    "apply_url": apply_url,
                    "source_url": apply_url,
                    "source": source_name,
                    "external_id": f"{source_name}:{apply_url}",
                    "job_type": "internship" if "intern" in title.lower() else "job",
                    "seniority": "entry",
                    "country": "India",
                    "city": _extract_city(loc_text),
                    "location_text": loc_text,
                    "skills": _extract_skills(f"{title} {loc_text}"),
                    "posted_at": _parse_dt(node.get("datePosted")),
                })

    for raw in scripts:
        try:
            walk(json.loads(raw.strip()))
        except json.JSONDecodeError:
            continue
    return records


def collect_unstop_jobs() -> list[dict[str, Any]]:
    import json
    import urllib.request

    headers = {
        "User-Agent": "Mozilla/5.0",
        "Accept": "application/json",
    }
    out: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for opportunity_type in ("internships", "jobs"):
        for page in (1, 2):
            api_url = f"https://unstop.com/api/public/opportunity/search-result?opportunity={opportunity_type}&per_page=25&page={page}"
            req = urllib.request.Request(api_url, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=15) as resp:
                    payload = json.loads(resp.read().decode("utf-8", errors="replace"))
                rows = payload.get("data", {}).get("data", [])
                if not rows:
                    break
                for row in rows:
                    opp_id = str(row.get("id") or "")
                    if opp_id and opp_id in seen_ids:
                        continue
                    title = _clean_text(str(row.get("title") or ""))
                    if not title:
                        continue
                    if opp_id:
                        seen_ids.add(opp_id)
                    org = row.get("organisation") or {}
                    company = _clean_text(str(org.get("name") or "Unstop Listing"))
                    public_url = row.get("public_url") or ""
                    full_url = f"https://unstop.com/{public_url.lstrip('/')}" if public_url else f"https://unstop.com/o/{opp_id}"
                    job_detail = row.get("jobDetail") or row.get("job_detail") or {}
                    regn = row.get("regnRequirements") or {}

                    # Locations & remote mode
                    locs = job_detail.get("locations") or row.get("locations") or []
                    if isinstance(locs, list) and locs:
                        loc_names = [str(l.get("city") or l.get("name") or l) if isinstance(l, dict) else str(l) for l in locs]
                        loc_text = _clean_text(", ".join(n for n in loc_names if n))
                    else:
                        loc_text = _clean_text(str(job_detail.get("location") or row.get("region") or ""))
                    city = _extract_city(loc_text) or _extract_city(title)
                    loc_text = loc_text or city or "India"

                    wfh = str(job_detail.get("type") or row.get("region") or "").lower()
                    if "online" in wfh or "remote" in wfh or "work from home" in loc_text.lower():
                        remote_mode = "remote"
                    elif "hybrid" in wfh or "hybrid" in loc_text.lower():
                        remote_mode = "hybrid"
                    else:
                        remote_mode = "onsite" if loc_text != "India" else None

                    # Stipend / Salary
                    comp = None
                    min_pay = job_detail.get("min_salary") or job_detail.get("min_stipend")
                    max_pay = job_detail.get("max_salary") or job_detail.get("max_stipend")
                    pay_dur = str(job_detail.get("paid_unpaid") or "").lower()
                    if min_pay and max_pay:
                        comp = f"{min_pay} - {max_pay}"
                    elif min_pay:
                        comp = f"{min_pay}"
                    elif "unpaid" in pay_dur:
                        comp = "Unpaid"
                    elif job_detail.get("salary_range"):
                        comp = _clean_text(str(job_detail.get("salary_range")))

                    # Deadline (closes_at)
                    closes_at = None
                    raw_end = regn.get("end_regn_dt") or row.get("end_date")
                    if raw_end:
                        try:
                            closes_at = _parse_dt(raw_end)
                        except Exception:
                            closes_at = None

                    # Skills
                    raw_skills = row.get("required_skills") or job_detail.get("skills") or []
                    skills = []
                    if isinstance(raw_skills, list):
                        for s in raw_skills:
                            name = s.get("skill_name") or s.get("name") if isinstance(s, dict) else str(s)
                            if name and _clean_text(name):
                                skills.append(_clean_text(name))
                    if not skills:
                        desc_blob = f"{title} {row.get('seo_details', '')} {job_detail.get('description', '')}"
                        skills = _extract_skills(desc_blob)

                    # Eligibility
                    elig_parts = []
                    if job_detail.get("min_experience") is not None:
                        elig_parts.append(f"Exp: {job_detail.get('min_experience')}+ yrs")
                    if regn.get("eligibility"):
                        raw_e = regn.get("eligibility")
                        if isinstance(raw_e, str) and raw_e.strip().startswith("{"):
                            try:
                                raw_e = json.loads(raw_e)
                            except Exception:
                                pass
                        if isinstance(raw_e, dict):
                            if raw_e.get("sector"):
                                elig_parts.append("Sector: " + ", ".join(str(x).title() for x in raw_e["sector"]))
                            if raw_e.get("experience"):
                                elig_parts.append("Exp: " + ", ".join(str(x) for x in raw_e["experience"]))
                            if raw_e.get("studentPassoutYearsSelected"):
                                yrs = [str(y) for y in raw_e["studentPassoutYearsSelected"]]
                                if yrs and yrs != ["all"]:
                                    elig_parts.append("Batch: " + ", ".join(yrs))
                        else:
                            elig_parts.append(_clean_text(str(raw_e)))
                    if not elig_parts and row.get("filters"):
                        f_names = [f.get("name") for f in row.get("filters") if isinstance(f, dict) and f.get("name")]
                        if f_names:
                            elig_parts.append(", ".join(f_names[:4]))
                    eligibility = " | ".join(elig_parts)[:220] if elig_parts else None

                    is_intern = opportunity_type == "internships" or "intern" in title.lower()
                    out.append({
                        "title": title,
                        "company": company,
                        "apply_url": full_url,
                        "source_url": full_url,
                        "source": "unstop",
                        "external_id": f"unstop:{opp_id or full_url}",
                        "job_type": "internship" if is_intern else "job",
                        "seniority": "entry",
                        "country": "India",
                        "city": city,
                        "location_text": loc_text,
                        "remote_mode": remote_mode,
                        "compensation_text": comp,
                        "closes_at": closes_at,
                        "skills": skills,
                        "eligibility": eligibility,
                        "posted_at": datetime.now(timezone.utc),
                    })
            except Exception:
                continue

    if out:
        return out

    # Fallback: original HTML scrape
    url = "https://unstop.com/internship/internship-for-fresher"
    html = _http_get_text(url, accept="text/html,application/xhtml+xml")
    items = _extract_json_ld_jobs(html, url, "unstop")
    if items:
        return items[:25]
    return out



def _parse_internshala_detail(full_url: str, fallback_title: str) -> dict[str, Any]:
    """Fetch an Internshala detail page and extract real metadata."""
    try:
        detail_html = _http_get_text(full_url, accept="text/html,application/xhtml+xml")
    except Exception:
        return {
            "title": fallback_title,
            "company": "Internshala Listing",
            "location_text": "India",
            "city": _extract_city(fallback_title),
            "skills": _extract_skills(fallback_title),
        }

    # Use JSON-LD only for fallback company/location; always parse HTML for stipend, deadline, skills, eligibility
    ld_items = _extract_json_ld_jobs(detail_html, full_url, "internshala")
    ld_item = ld_items[0] if ld_items else {}

    # Company name from slug or HTML
    company = None
    m_comp = re.search(r"""class=["'][^"']*company_name[^"']*["'][^>]*>(.*?)</""", detail_html, re.I | re.S)
    if m_comp:
        company = _clean_text(m_comp.group(1))
    if not company:
        m_slug = re.search(r'-at-([a-z0-9-]+?)(?:\d+)?$', full_url.rstrip('/'), re.I)
        if m_slug:
            company = m_slug.group(1).replace('-', ' ').title()
    company = company or "Internshala Listing"

    # Location & remote mode
    location_text = None
    m_loc = re.search(r"""id=["']location_names["'][^>]*>(.*?)</div>""", detail_html, re.I | re.S)
    if m_loc:
        location_text = _clean_text(m_loc.group(1))
    if not location_text:
        m_loc2 = re.search(r'location_names[^>]*>(.*?)</span>', detail_html, re.I | re.S)
        if m_loc2:
            location_text = _clean_text(m_loc2.group(1))
    location_text = location_text or "India"

    remote_mode = None
    lower_loc = location_text.lower()
    if "work from home" in lower_loc or "remote" in lower_loc:
        remote_mode = "remote"
    elif "hybrid" in lower_loc:
        remote_mode = "hybrid"
    else:
        remote_mode = "onsite" if location_text != "India" else None

    # Stipend / Compensation
    compensation_text = None
    m_stip = re.search(r"""class=["'][^"']*stipend[^"']*["'][^>]*>(.*?)</""", detail_html, re.I | re.S)
    if m_stip:
        compensation_text = _clean_text(m_stip.group(1)) or None
    if not compensation_text:
        m_stip2 = re.search(r'(\u20b9\s*[\d,]+(?:\s*[-\u2013]\s*\u20b9?\s*[\d,]+)?\s*/\s*month|Unpaid)', detail_html, re.I)
        if m_stip2:
            compensation_text = _clean_text(m_stip2.group(1))

    # Apply by date -> closes_at
    closes_at = None
    m_close = re.search(r"""Apply\s+by.*?(\d{1,2}\s+[A-Za-z]{3,9}'?\s*\d{2,4})""", detail_html, re.I | re.S)
    if m_close:
        raw_date = m_close.group(1).replace("'", " 20").replace("  ", " ").strip()
        for fmt in ("%d %b %Y", "%d %B %Y", "%d %b %y"):
            try:
                closes_at = datetime.strptime(raw_date, fmt).replace(tzinfo=timezone.utc)
                break
            except ValueError:
                continue

    # Skills
    skills: list[str] = []
    m_skills_block = re.search(r'Skill\(s\)\s+required(.*?)</div>', detail_html, re.I | re.S)
    if m_skills_block:
        skills = [_clean_text(s) for s in re.findall(r'round_tabs[^>]*>(.*?)</span>', m_skills_block.group(1), re.I | re.S)]
        skills = [s for s in skills if s]
    if not skills:
        skills = _extract_skills(fallback_title)

    # Eligibility
    eligibility = None
    m_elig = re.search(r'Who\s+can\s+apply(.*?)</(?:div|section)>', detail_html, re.I | re.S)
    if m_elig:
        raw_elig = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", m_elig.group(1), flags=re.I | re.S)
        raw_elig = _clean_text(raw_elig)
        # Cut before JSON-LD, Stipend, Deadline, Skills, About Company, or inline JS
        for stop in ("Stipend:", "Deadline:", "Other perks:", "Skills required:", "About Company:", '{"@context"', "(function("):
            if stop in raw_elig:
                raw_elig = raw_elig.split(stop)[0]
        raw_elig = re.sub(r"^\s*[:\-•]+\s*", "", raw_elig).strip()
        if len(raw_elig) > 220:
            raw_elig = raw_elig[:220].rsplit(" ", 1)[0] + "..."
        eligibility = raw_elig or None


    return {
        "title": fallback_title,
        "company": company,
        "location_text": location_text,
        "city": _extract_city(location_text),
        "remote_mode": remote_mode,
        "compensation_text": compensation_text,
        "closes_at": closes_at,
        "skills": skills,
        "eligibility": eligibility,
    }


def collect_internshala_jobs() -> list[dict[str, Any]]:
    url = "https://internshala.com/internships/fresher-job-internships/"
    html = _http_get_text(url, accept="text/html,application/xhtml+xml")
    # Always enrich from each detail page for real skills, eligibility, stipend, and deadline
    out: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for m in re.finditer(r"""href=["']([^"']*/internship/detail/[^"']*)["'][^>]*>(.*?)</a>""", html, re.I | re.S):
        title = _clean_text(m.group(2))
        if len(title) < 4:
            continue
        full_url = urljoin(url, m.group(1))
        if full_url in seen_urls:
            continue
        seen_urls.add(full_url)
        details = _parse_internshala_detail(full_url, title)
        out.append({
            "title": details["title"],
            "company": details["company"],
            "apply_url": full_url,
            "source_url": full_url,
            "source": "internshala",
            "external_id": f"internshala:{full_url}",
            "job_type": "internship",
            "seniority": "entry",
            "country": "India",
            "city": details.get("city"),
            "location_text": details.get("location_text") or "India",
            "remote_mode": details.get("remote_mode"),
            "compensation_text": details.get("compensation_text"),
            "closes_at": details.get("closes_at"),
            "skills": details.get("skills") or [],
            "eligibility": details.get("eligibility"),
            "posted_at": datetime.now(timezone.utc),
        })
        if len(out) >= 25:
            break
    return out


def collect_company_career_feeds() -> list[dict[str, Any]]:
    raw_env = os.getenv("JOB_COMPANY_FEEDS", "").strip()
    feeds = [{"company": u.strip(), "url": u.strip()} for u in raw_env.split(",") if u.strip()] or DEFAULT_COMPANY_FEEDS
    out: list[dict[str, Any]] = []
    for feed in feeds:
        try:
            data = json.loads(_http_get_text(feed["url"], accept="application/json,*/*"))
        except Exception:
            continue
        jobs = data.get("jobs") if isinstance(data, dict) else data
        if not isinstance(jobs, list):
            continue
        for job in jobs:
            if not isinstance(job, dict):
                continue
            title = _clean_text(str(job.get("title") or ""))
            loc_obj = job.get("location")
            loc_text = _clean_text(str(loc_obj.get("name") if isinstance(loc_obj, dict) else (loc_obj or "")))
            apply_url = str(job.get("absolute_url") or job.get("apply_url") or "").strip()
            if not title or not apply_url.startswith("http"):
                continue
            if "india" not in loc_text.lower() and not _extract_city(loc_text):
                continue
            if not any(k in f"{title} {loc_text}".lower() for k in STUDENT_FRESHER_KEYWORDS):
                continue
            out.append({
                "title": title,
                "company": feed["company"],
                "apply_url": apply_url,
                "source_url": feed["url"],
                "source": "company_feeds",
                "external_id": f"company_feeds:{job.get('id') or apply_url}",
                "job_type": "internship" if "intern" in title.lower() else "job",
                "seniority": "entry",
                "country": "India",
                "city": _extract_city(loc_text),
                "location_text": loc_text or "India",
                "skills": _extract_skills(f"{title} {loc_text}"),
                "posted_at": _parse_dt(job.get("updated_at") or job.get("created_at")),
            })
    return out[:30]


CollectorFn = Callable[[], list[dict[str, Any]]]
COLLECTORS: tuple[tuple[str, CollectorFn], ...] = (
    ("unstop", collect_unstop_jobs),
    ("internshala", collect_internshala_jobs),
    ("company_feeds", collect_company_career_feeds),
)


def _dedupe(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for r in records:
        key = f"{str(r.get('source') or '').lower()}::{str(r.get('external_id') or '').lower()}::{str(r.get('apply_url') or '').lower()}"
        if key not in seen:
            seen.add(key)
            out.append(r)
    return out


def fetch_candidate_jobs_with_stats(*, enable_live: bool | None = None) -> tuple[list[dict[str, Any]], dict[str, int]]:
    use_live = ENABLE_LIVE_COLLECTORS if enable_live is None else enable_live
    counts = {"unstop": 0, "internshala": 0, "company_feeds": 0, "baseline_feed": 0}
    collected: list[dict[str, Any]] = []
    if use_live:
        for name, fn in COLLECTORS:
            try:
                items = _dedupe(fn() or [])
                for item in items:
                    item.setdefault("source", name)
                counts[name] = len(items)
                collected.extend(items)
                print(f"[collector:{name}] fetched={len(items)}")
            except Exception as exc:
                print(f"[collector:{name}] failed (continuing): {exc}", file=sys.stderr)
    final = _dedupe(collected)
    if not final:
        fallback = [dict(j) for j in BASELINE_JOBS]
        counts["baseline_feed"] = len(fallback)
        print(f"[collector:baseline_feed] using baseline fallback ({len(fallback)} jobs)")
        return fallback, counts
    return final, counts


def fetch_candidate_jobs(*, enable_live: bool | None = None) -> list[dict[str, Any]]:
    records, _ = fetch_candidate_jobs_with_stats(enable_live=enable_live)
    return records


def execute_once(db: Session | None = None, records: list[dict[str, Any]] | None = None) -> int:
    payloads, counts = (fetch_candidate_jobs_with_stats(), {}) if records is not None else (None, None)
    if records is None:
        payloads, counts = fetch_candidate_jobs_with_stats()
    else:
        payloads, counts = records, {}

    owns_session = db is None
    session = db if db is not None else SessionLocal()
    try:
        result = run_job_ingestion(payloads, db=session, source="worker")
        if owns_session:
            session.commit()
        else:
            session.flush()
        if result["status"] == "failed" and result["items_seen"] > 0:
            print(f"Job ingestion failed ({result['items_failed']} errors)", file=sys.stderr)
            return 1
        counts_str = ", ".join(f"{k}={v}" for k, v in counts.items())
        suffix = f" ({counts_str})" if counts_str else ""
        print(
            f"Job ingestion {result['status']}: seen={result['items_seen']} "
            f"new={result['items_new']} updated={result['items_updated']} "
            f"failed={result['items_failed']}{suffix}"
        )
        return 0
    except Exception as exc:
        session.rollback()
        print(f"Job ingestion failed; transaction rolled back: {exc}", file=sys.stderr)
        return 1
    finally:
        if owns_session:
            session.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Jobs and internships ingestion worker.")
    parser.add_argument("--once", action="store_true", help="Run a single ingestion cycle and exit.")
    parser.add_argument("--interval-seconds", type=int, default=INTERVAL_SECONDS)
    args = parser.parse_args(argv)
    if args.once:
        return execute_once()
    while True:
        execute_once()
        time.sleep(max(1, args.interval_seconds))


if __name__ == "__main__":
    raise SystemExit(main())