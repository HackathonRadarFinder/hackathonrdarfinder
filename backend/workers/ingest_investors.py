from __future__ import annotations

import re
from sqlalchemy import select
from app.core.database import SessionLocal
from app.models.investor import Fund, Investment, Investor, Startup


def _norm(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip().lower())


SEED_DATA = [
    {
        "fund": {
            "name": "Peak XV Partners",
            "website": "https://www.peakxv.com",
            "source_url": "https://www.peakxv.com/companies/",
            "country": "India",
            "city": "Bengaluru",
            "industries": ["SaaS", "Fintech", "Consumer", "AI"],
            "stages": ["Seed", "Series A", "Growth"],
            "kind": "firm",
        },
        "investors": ["Shailendra Singh", "Rajan Anandan"],
        "startups": [
            {"name": "Razorpay", "industry": "Fintech", "country": "India", "stage": "Growth", "website": "https://razorpay.com"},
            {"name": "Groww", "industry": "Fintech", "country": "India", "stage": "Growth", "website": "https://groww.in"},
        ],
    },
    {
        "fund": {
            "name": "Accel India",
            "website": "https://www.accel.com",
            "source_url": "https://www.accel.com/relationships",
            "country": "India",
            "city": "Bengaluru",
            "industries": ["SaaS", "B2B", "Fintech", "AI"],
            "stages": ["Seed", "Series A", "Series B"],
            "kind": "firm",
        },
        "investors": ["Prashanth Prakash", "Subrata Mitra"],
        "startups": [
            {"name": "Freshworks", "industry": "SaaS", "country": "India", "stage": "Growth", "website": "https://www.freshworks.com"},
            {"name": "Swiggy", "industry": "Consumer", "country": "India", "stage": "Growth", "website": "https://www.swiggy.com"},
        ],
    },
    {
        "fund": {
            "name": "Blume Ventures",
            "website": "https://blume.vc",
            "source_url": "https://blume.vc/portfolio",
            "country": "India",
            "city": "Mumbai",
            "industries": ["DeepTech", "EdTech", "Fintech", "SaaS"],
            "stages": ["Pre-Seed", "Seed", "Series A"],
            "kind": "firm",
        },
        "investors": ["Karthik Reddy", "Sanjay Nath"],
        "startups": [
            {"name": "Unacademy", "industry": "EdTech", "country": "India", "stage": "Series A", "website": "https://unacademy.com"},
            {"name": "Slice", "industry": "Fintech", "country": "India", "stage": "Seed", "website": "https://www.sliceit.com"},
        ],
    },
    {
        "fund": {
            "name": "Kalaari Capital",
            "website": "https://www.kalaari.com",
            "source_url": "https://www.kalaari.com/portfolio/",
            "country": "India",
            "city": "Bengaluru",
            "industries": ["Consumer", "Fintech", "AI", "Healthcare"],
            "stages": ["Seed", "Series A"],
            "kind": "firm",
        },
        "investors": ["Vani Kola"],
        "startups": [
            {"name": "Dream11", "industry": "Consumer", "country": "India", "stage": "Series A", "website": "https://www.dream11.com"},
        ],
    },
    {
        "fund": {
            "name": "Elevation Capital",
            "website": "https://elevationcapital.com",
            "source_url": "https://elevationcapital.com/portfolio",
            "country": "India",
            "city": "Gurugram",
            "industries": ["Fintech", "SaaS", "Consumer"],
            "stages": ["Seed", "Series A", "Series B"],
            "kind": "firm",
        },
        "investors": ["Ravi Adusumalli", "Mukul Arora"],
        "startups": [
            {"name": "Meesho", "industry": "Consumer", "country": "India", "stage": "Series A", "website": "https://www.meesho.com"},
        ],
    },
    {
        "fund": {
            "name": "Lightspeed India Partners",
            "website": "https://lsip.com",
            "source_url": "https://lsip.com/companies/",
            "country": "India",
            "city": "Bengaluru",
            "industries": ["AI", "SaaS", "Fintech", "Enterprise"],
            "stages": ["Seed", "Series A", "Growth"],
            "kind": "firm",
        },
        "investors": ["Bejul Somaia", "Dev Khare"],
        "startups": [
            {"name": "ShareChat", "industry": "Consumer", "country": "India", "stage": "Series A", "website": "https://sharechat.com"},
        ],
    },
    {
        "fund": {
            "name": "Z47",
            "website": "https://www.z47.com",
            "source_url": "https://www.z47.com/portfolio",
            "country": "India",
            "city": "Mumbai",
            "industries": ["Fintech", "Consumer", "B2B", "AI"],
            "stages": ["Seed", "Series A", "Series B"],
            "kind": "firm",
        },
        "investors": ["Tarun Davda", "Avnish Bajaj"],
        "startups": [
            {"name": "Ola", "industry": "Mobility", "country": "India", "stage": "Series A", "website": "https://www.olacabs.com"},
        ],
    },
    {
        "fund": {
            "name": "Y Combinator",
            "website": "https://www.ycombinator.com",
            "source_url": "https://www.ycombinator.com/companies",
            "country": "United States",
            "city": "San Francisco",
            "industries": ["AI", "SaaS", "Developer Tools", "Fintech"],
            "stages": ["Pre-Seed", "Seed"],
            "kind": "firm",
        },
        "investors": ["Garry Tan", "Dalton Caldwell"],
        "startups": [
            {"name": "Stripe", "industry": "Fintech", "country": "United States", "stage": "Seed", "website": "https://stripe.com"},
            {"name": "Airbnb", "industry": "Consumer", "country": "United States", "stage": "Seed", "website": "https://www.airbnb.com"},
        ],
    },
    {
        "fund": {
            "name": "Antler India",
            "website": "https://www.antler.co/location/india",
            "source_url": "https://www.antler.co/portfolio",
            "country": "India",
            "city": "Bengaluru",
            "industries": ["AI", "SaaS", "Fintech", "Climate"],
            "stages": ["Pre-Seed", "Seed"],
            "kind": "firm",
        },
        "investors": ["Nitin Sharma", "Rajiv Srivatsa"],
        "startups": [],
    },
    {
        "fund": {
            "name": "Speciale Invest",
            "website": "https://www.specialeinvest.com",
            "source_url": "https://www.specialeinvest.com/portfolio",
            "country": "India",
            "city": "Chennai",
            "industries": ["DeepTech", "SpaceTech", "AI", "EV"],
            "stages": ["Pre-Seed", "Seed"],
            "kind": "firm",
        },
        "investors": ["Vishesh Rajaram", "Arjun Rao"],
        "startups": [
            {"name": "Agnikul Cosmos", "industry": "SpaceTech", "country": "India", "stage": "Seed", "website": "https://agnikul.in"},
        ],
    },
]


def run() -> dict[str, int]:
    db = SessionLocal()
    funds_added = investors_added = startups_added = investments_added = 0
    try:
        for entry in SEED_DATA:
            fdata = entry["fund"]
            fnorm = _norm(fdata["name"])
            fund = db.scalar(select(Fund).where(Fund.normalized_name == fnorm))
            if fund is None:
                fund = Fund(normalized_name=fnorm, **fdata)
                db.add(fund)
                db.flush()
                funds_added += 1

            for inv_name in entry["investors"]:
                inorm = _norm(inv_name)
                investor = db.scalar(select(Investor).where(Investor.normalized_name == inorm))
                if investor is None:
                    investor = Investor(
                        name=inv_name,
                        normalized_name=inorm,
                        website=fdata["website"],
                        source_url=fdata["source_url"],
                        country=fdata["country"],
                        city=fdata["city"],
                        industries=fdata["industries"],
                        stages=fdata["stages"],
                    )
                    db.add(investor)
                    db.flush()
                    investors_added += 1
                if fund not in investor.funds:
                    investor.funds.append(fund)

            for sdata in entry["startups"]:
                snorm = _norm(sdata["name"])
                startup = db.scalar(select(Startup).where(Startup.normalized_name == snorm))
                if startup is None:
                    startup = Startup(
                        name=sdata["name"],
                        normalized_name=snorm,
                        industry=sdata["industry"],
                        country=sdata["country"],
                        website=sdata["website"],
                        source_url=fdata["source_url"],
                    )
                    db.add(startup)
                    db.flush()
                    startups_added += 1

                exists = db.scalar(
                    select(Investment.id).where(
                        Investment.fund_id == fund.id,
                        Investment.startup_id == startup.id,
                    )
                )
                if exists is None:
                    db.add(
                        Investment(
                            fund_id=fund.id,
                            startup_id=startup.id,
                            stage=sdata["stage"],
                        )
                    )
                    investments_added += 1

        db.commit()
        return {
            "funds_added": funds_added,
            "investors_added": investors_added,
            "startups_added": startups_added,
            "investments_added": investments_added,
        }
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    counts = run()
    print(f"Investor ingestion success: {counts}")
