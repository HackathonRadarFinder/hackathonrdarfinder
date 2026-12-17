"""Explainable deterministic matching of real catalog events to account facts."""
import re
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from sqlalchemy import func, inspect, or_, select
from app.models.core import Preference, SavedItem
from app.models.hackathon import Hackathon
from app.models.job import Employer, Job
# The jobs pages (/jobs, /internships) decide what is visible and what is fresher-friendly. Recommendations reuse
# exactly those rules, so a recommended job is always one the jobs pages also show.
from app.services.job_service import (DISPLAY_WINDOW, ENTRY_LEVELS, FRESHER_MAX_EXPERIENCE_YEARS, KIND_TYPES, SENIOR_LEVELS,
                                      SENIOR_TITLE_MARKERS, _active_clause, _fresher_clause)
from app.models.organization import Organization
from app.services.database import database_operation
from app.services.event_service import with_attribution

KEYS = ('preferred_location', 'preferred_mode', 'interests', 'in_app_reminders',
        'skills', 'preferred_roles', 'remote_preference', 'preferred_job_type')
# Added after the first release: a client that omits these keeps the stored value instead of blanking it.
OPTIONAL_KEYS = ('skills', 'preferred_roles', 'remote_preference', 'preferred_job_type')
CLOSED_STATUSES = {'closed', 'archived'}
JOB_WINDOW_DAYS = DISPLAY_WINDOW.days
JOB_SCAN_LIMIT = 1000
JOB_FIELDS = ('id', 'kind', 'title', 'role', 'employer', 'location', 'remote_mode', 'employment_type', 'skills',
              'posted_at', 'updated_at', 'apply_url', 'source')
# Field names follow what the frontend jobs portal already reads from /jobs and /internships.
JOB_ALIASES = {'employer': ('employer', 'company', 'organization'), 'remote_mode': ('remote_mode', 'mode'),
               'posted_at': ('posted_at', 'published_at', 'first_published_at', 'created_at'),
               'first_published_at': ('first_published_at', 'posted_at', 'published_at', 'created_at'),
               'updated_at': ('last_updated', 'updated_at', 'source_refreshed_at', 'last_checked_at', 'last_seen_at'),
               'apply_url': ('apply_url', 'url', 'source_url')}


def get_preferences(db, user_id):
    with database_operation(db):
        stored = dict(db.execute(select(Preference.key, Preference.value).where(
            Preference.user_id == user_id, Preference.key.in_(KEYS))).all())
        return {**{key: stored.get(key) or '' for key in KEYS if key != 'in_app_reminders'}, 'in_app_reminders': stored.get('in_app_reminders', 'true') != 'false'}


def update_preferences(db, user_id, body):
    with database_operation(db, 'Preferences changed concurrently; reload and retry'):
        for key, value in body.model_dump().items():
            if key in OPTIONAL_KEYS and key not in body.model_fields_set:
                continue
            row = db.scalar(select(Preference).where(Preference.user_id == user_id, Preference.key == key))
            if row is None:
                row = Preference(user_id=user_id, key=key)
                db.add(row)
            row.value = str(value).lower() if isinstance(value, bool) else value
        db.commit()
    return get_preferences(db, user_id)


def normalize(value):
    return ' '.join((value or '').casefold().split())


def _job_row(job, employer_name):
    location = job.location_text or ', '.join(part for part in (job.city, job.country) if part)
    return SimpleNamespace(
        id=str(job.id), kind=job.job_type, title=job.title, employer=employer_name, location=location or None,
        remote_mode=job.remote_mode, skills=job.skills if isinstance(job.skills, list) else None, description=job.eligibility,
        seniority=job.seniority, posted_at=job.posted_at or job.first_published_at, first_published_at=job.first_published_at,
        experience_min_years=job.experience_min_years, updated_at=job.last_checked_at,
        apply_url=job.apply_url, source=job.source, closes_at=job.closes_at, archived_at=job.archived_at)


def load_active_jobs(db, now):
    """Active, fresher-friendly jobs and internships, newest first, or None when the jobs table is not migrated yet.

    The filters are the jobs pages' own (job_service): not archived, first published at most 14 days ago, closing date not
    passed, and not senior-only. job_is_eligible mirrors them in Python for rows that do not come from this query.
    """
    tables = inspect(db.connection())
    if not (tables.has_table(Job.__tablename__) and tables.has_table(Employer.__tablename__)):
        return None
    kinds = tuple(kind for types in KIND_TYPES.values() for kind in types)
    published = func.coalesce(Job.posted_at, Job.first_published_at)
    rows = db.execute(
        select(Job, Employer.name).join(Employer, Employer.id == Job.employer_id)
        .where(Job.job_type.in_(kinds), _active_clause(now), _fresher_clause())
        .order_by(published.desc(), Job.id).limit(JOB_SCAN_LIMIT)).all()
    return [_job_row(job, employer_name) for job, employer_name in rows]


def _job_value(job, name):
    for attribute in JOB_ALIASES.get(name, (name,)):
        value = getattr(job, attribute, None)
        if value is not None and value != '' and value != []:
            return value
    return None


def _job_kind(job):
    for attribute in ('kind', 'job_type'):
        kind = normalize(getattr(job, attribute, None))
        if kind in ('job', 'internship', 'apprenticeship'):
            return kind
    return 'internship' if 'intern' in normalize(_job_value(job, 'employment_type')) else None


def _remote_mode(job):
    mode = ''.join(_tokens(_job_value(job, 'remote_mode')))     # "On-site", "on site" and "onsite" are one value
    return mode if mode in ('remote', 'hybrid', 'onsite') else None


def _tokens(value):
    """Lower-case word tokens with punctuation ignored, but c++, c# and .net kept distinct from c and net."""
    text = normalize(value)
    text = re.sub(r'(?<=\w)\+\+', 'plusplus', text)
    text = re.sub(r'(?<=\w)#', 'sharp', text)
    text = re.sub(r'(?<!\w)\.net\b', 'dotnet', text)
    return re.findall(r'[^\W_]+', text)


def _terms(value):
    """Comma/semicolon/newline separated terms as (compact key, text as the user typed it), deduplicated and sorted."""
    found = {}
    for part in re.split(r'[,;\n]', value or ''):
        key = ''.join(_tokens(part))
        if key:
            found.setdefault(key, (_tokens(part), ' '.join(part.split())))
    return [(tokens, shown) for _, (tokens, shown) in sorted(found.items())]


def _singular(word):
    # Plain English plurals match their singular ("developers" ~ "developer"); "class" and "business" are left alone.
    return word[:-1] if len(word) > 3 and word.endswith('s') and not word.endswith('ss') else word


def _term_in(text_tokens, term_tokens):
    """Case-, punctuation- and plural-insensitive: "Node.js", "node js" and "nodejs" are the same skill."""
    compact = _singular(''.join(term_tokens))
    for size in range(1, len(term_tokens) + 3):
        for start in range(len(text_tokens) - size + 1):
            if _singular(''.join(text_tokens[start:start + size])) == compact:
                return True
    return False


def _naive_utc(value):
    if isinstance(value, datetime) and value.tzinfo:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def job_is_open(job, now=None):
    """Open means: not flagged inactive, closed or archived. A column the row does not have is not a reason to exclude."""
    closes = _naive_utc(getattr(job, 'closes_at', None))
    if now is not None and isinstance(closes, datetime) and closes < now:
        return False
    if hasattr(job, 'is_active') and not job.is_active:
        return False
    if normalize(getattr(job, 'status', None)) in CLOSED_STATUSES:
        return False
    if getattr(job, 'is_closed', False) or getattr(job, 'is_archived', False):
        return False
    return getattr(job, 'closed_at', None) is None and getattr(job, 'archived_at', None) is None


def job_is_fresher_friendly(job):
    """Python twin of job_service._fresher_clause: not a senior level, at most 1 year required, no senior title."""
    seniority = normalize(getattr(job, 'seniority', None))
    years = getattr(job, 'experience_min_years', None)
    if seniority in SENIOR_LEVELS or (years is not None and years > FRESHER_MAX_EXPERIENCE_YEARS):
        return False
    if _job_kind(job) in ('internship', 'apprenticeship') or seniority in ENTRY_LEVELS:
        return True
    title = normalize(getattr(job, 'title', None))
    return not any(marker in title for marker in SENIOR_TITLE_MARKERS)


def job_is_eligible(job, now):
    """Open, first published within the last 14 days (inclusive; an unknown date is excluded, never guessed), fresher-friendly."""
    published = _naive_utc(_job_value(job, 'first_published_at'))
    if not job_is_open(job, now) or not isinstance(published, datetime) or published < now - DISPLAY_WINDOW:
        return False
    return job_is_fresher_friendly(job)


def score_job(job, preferences, saved_locations, saved_employers=frozenset()):
    """Return (score, reasons); every point added has exactly one reason that explains it."""
    score, reasons = 0, []
    title = f"{getattr(job, 'title', None) or ''} {getattr(job, 'role', None) or ''}"
    skills_text = getattr(job, 'skills', None)
    if isinstance(skills_text, (list, tuple, set)):
        skills_text = ', '.join(map(str, skills_text))
    text = _tokens(f'{title} {getattr(job, "description", None) or ""} {skills_text or ""}')
    location = normalize(getattr(job, 'location', None))
    skills = [shown for tokens, shown in _terms(preferences['skills']) if _term_in(text, tokens)]
    if skills:
        counted = skills[:3]
        score += 3 * len(counted)
        reason = 'Matches your skills: ' + ', '.join(counted)
        if len(skills) > len(counted):
            reason += f' (+{len(skills) - len(counted)} more matched, not scored)'
        reasons.append(reason)
    title_tokens = _tokens(title)
    roles = [shown for tokens, shown in _terms(preferences['preferred_roles']) if _term_in(title_tokens, tokens)]
    if roles:
        score += 4; reasons.append('Matches your preferred role: ' + roles[0])
    preferred_location = normalize(preferences['preferred_location'])
    if preferred_location and preferred_location in location:
        score += 3; reasons.append('Matches your preferred location')
    remote_preference, mode = normalize(preferences['remote_preference']), _remote_mode(job)
    if remote_preference and remote_preference == mode:
        score += 3; reasons.append('Matches your remote preference: ' + ('on-site' if mode == 'onsite' else mode))
    preferred_type, kind = normalize(preferences['preferred_job_type']), _job_kind(job)
    if preferred_type and preferred_type == kind:
        score += 2; reasons.append('Matches your preferred job type: ' + kind)
    employer = normalize(_job_value(job, 'employer'))
    if employer and employer in saved_employers:
        score += 3; reasons.append('Same employer as an event you saved')
    if location and location in saved_locations:
        score += 1; reasons.append('Same location as an event you saved')
    return score, reasons


def job_payload(job):
    def field(name):
        value = _job_kind(job) if name == 'kind' else _job_value(job, name)
        if value is None or value == '' or value == []:
            return 'unknown'
        if name == 'skills':
            parts = value if isinstance(value, (list, tuple, set)) else str(value).split(',')
            return [str(part).strip() for part in parts if str(part).strip()] or 'unknown'
        return _naive_utc(value).isoformat() if isinstance(value, datetime) else value
    return {name: field(name) for name in JOB_FIELDS}


def rank_jobs(jobs, preferences, saved_locations, now, limit, saved_employers=frozenset()):
    eligible = [job for job in jobs if job_is_eligible(job, now)]
    ranked = []
    for job in eligible:
        score, reasons = score_job(job, preferences, saved_locations, saved_employers)
        if score:
            ranked.append((score, job, reasons))
    # Stable passes: id, then newest posting, then highest score.
    ranked.sort(key=lambda row: str(getattr(row[1], 'id', '')))
    ranked.sort(key=lambda row: _naive_utc(_job_value(row[1], 'posted_at')), reverse=True)
    ranked.sort(key=lambda row: row[0], reverse=True)
    return [dict(job=job_payload(job), reasons=reasons, relevance_score=score)
            for score, job, reasons in ranked[:limit]], len(eligible)


def recommendations(db, user_id, limit=12, now=None, jobs=None):
    now = now or datetime.now(timezone.utc)
    if now.tzinfo:
        now = now.astimezone(timezone.utc).replace(tzinfo=None)
    with database_operation(db):
        preferences = get_preferences(db, user_id)
        saved_query = select(SavedItem.hackathon_id).where(SavedItem.user_id == user_id)
        saved = db.scalars(select(Hackathon).where(Hackathon.id.in_(saved_query))).all()
        organizations = {row.organization_id for row in saved if row.organization_id}
        locations = {normalize(row.location) for row in saved if row.location}
        modes = {normalize(row.mode) for row in saved if row.mode}
        preferred_location = normalize(preferences['preferred_location'])
        preferred_mode = normalize(preferences['preferred_mode'])
        interests = sorted({normalize(value) for value in preferences['interests'].split(',') if normalize(value)})
        skill_terms, role_terms = _terms(preferences['skills']), _terms(preferences['preferred_roles'])
        # A declared end time can establish that an already-started event is ongoing.
        # Without an end time we do not assume it is still running.
        eligible = db.scalars(select(Hackathon).where(Hackathon.start_date.is_not(None),
            or_(Hackathon.start_date >= now, Hackathon.end_date >= now),
            or_(Hackathon.end_date.is_(None), Hackathon.end_date >= Hackathon.start_date),
            Hackathon.id.not_in(saved_query)).order_by(Hackathon.start_date, Hackathon.id).limit(1001)).all()
        truncated = len(eligible) > 1000
        eligible = eligible[:1000]
        ranked = []
        for event in eligible:
            score, reasons = 0, []
            location, mode = normalize(event.location), normalize(event.mode)
            if preferred_location and preferred_location in location:
                score += 4; reasons.append('Matches your preferred location')
            if preferred_mode and preferred_mode == mode:
                score += 3; reasons.append('Matches your preferred mode')
            tokens = set(re.findall(r'\w+', normalize(f'{event.title} {event.description or ""} {event.eligibility or ""}')))
            matched = [interest for interest in interests if set(re.findall(r'\w+', interest)).issubset(tokens) and re.search(r'\w', interest)]
            if matched:
                score += min(len(matched), 3) * 2
                reasons.append('Matches your interests: ' + ', '.join(matched))
            if event.organization_id in organizations:
                score += 3; reasons.append('Same organizer as an event you saved')
            if location and location in locations:
                score += 1; reasons.append('Same location as an event you saved')
            if mode and mode in modes:
                score += 1; reasons.append('Same mode as an event you saved')
            if skill_terms or role_terms:
                event_tokens = _tokens(f'{event.title} {event.description or ""} {event.eligibility or ""}')
                event_skills = [shown for term, shown in skill_terms if _term_in(event_tokens, term)]
                if event_skills:
                    counted = event_skills[:3]
                    score += 2 * len(counted)
                    reason = 'Matches your skills: ' + ', '.join(counted)
                    if len(event_skills) > len(counted):
                        reason += f' (+{len(event_skills) - len(counted)} more matched, not scored)'
                    reasons.append(reason)
                event_roles = [shown for term, shown in role_terms if _term_in(event_tokens, term)]
                if event_roles:
                    score += 2; reasons.append('Mentions your preferred role: ' + event_roles[0])
            if score:
                ranked.append((score, event, reasons))
        ranked.sort(key=lambda row: (-row[0], row[1].start_date, row[1].id))
        chosen = ranked[:limit]
        with_attribution(db, [row[1] for row in chosen])
        jobs = load_active_jobs(db, now) if jobs is None else jobs
        employers = {normalize(name) for name in db.scalars(select(Organization.name).where(Organization.id.in_(organizations)))} \
            if organizations else set()
        job_rows, jobs_scanned = rank_jobs(jobs or [], preferences, locations, now, limit, employers)
        return {'data': [dict(event=event, reasons=reasons, relevance_score=score) for score, event, reasons in chosen],
            'method': 'deterministic_preference_matching', 'scanned': len(eligible), 'truncated': truncated,
            'message': 'Matches use your saved events and stated preferences; scores are not probabilities',
            'jobs': job_rows, 'jobs_scanned': jobs_scanned,
            'jobs_message': ('No job data source is connected yet; no jobs were scanned' if jobs is None else
                'Job matches use your skills, preferred roles, location, remote preference, job type and saved events; only open '
                f'(active, not closed or archived) jobs and internships first published in the last {JOB_WINDOW_DAYS} days '
                '(the same rules as the jobs pages) and not senior-only are scored; '
                'scores are not probabilities')}
