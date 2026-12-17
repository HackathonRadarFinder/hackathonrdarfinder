from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import MetaData, Table, inspect, or_, select
from sqlalchemy.exc import NoSuchTableError
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.models.hackathon import Hackathon
from app.models.institution import Institution
from app.models.investor import Investor, Fund

v1_router = APIRouter()

SEARCHABLE_COLUMNS = {
    "title", "name", "company", "company_name",
    "description", "location", "city", "state",
    "district", "category", "university",
    "industry", "country", "organization",
}


def get_value(row, *column_names):
    """Return the first available non-empty value."""
    for name in column_names:
        if name in row and row[name] is not None:
            return row[name]
    return None


def search_optional_table(db, table_name, entity_type, keyword):
    """Search jobs/internships only when their tables exist."""
    bind = db.get_bind()

    if not inspect(bind).has_table(table_name):
        return []

    try:
        table = Table(table_name, MetaData(), autoload_with=bind)
    except NoSuchTableError:
        return []

    conditions = [
        table.c[name].ilike(keyword)
        for name in SEARCHABLE_COLUMNS
        if name in table.c
    ]

    query = select(table)

    if keyword != "%%" and conditions:
        query = query.where(or_(*conditions))

    results = []

    for row in db.execute(query).mappings():
        title = get_value(row, "title", "name", "company", "company_name")

        results.append({
            "type": entity_type,
            "id": str(row.get("id", "")),
            "title": title,
            "description": get_value(row, "description"),
            "location": get_value(row, "location", "city"),
            "url": get_value(row, "url", "website", "application_url"),
        })

    return results


@v1_router.get("")
def unified_search(
    q: str = Query("", description="Search keyword"),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    entity_type: Optional[str] = Query(None, alias="type"),
    db: Session = Depends(get_db),
):
    keyword = f"%{q.strip()}%"
    selected_type = entity_type.lower() if entity_type else "all"

    results = []

    # 1. Hackathons
    if selected_type in ("all", "hackathon", "hackathons"):
        query = db.query(Hackathon)

        if q.strip():
            query = query.filter(
                or_(
                    Hackathon.title.ilike(keyword),
                    Hackathon.description.ilike(keyword),
                    Hackathon.location.ilike(keyword),
                )
            )

        for item in query.all():
            results.append({
                "type": "hackathon",
                "id": str(item.id),
                "title": item.title,
                "description": item.description,
                "location": item.location,
                "url": item.url,
            })

    # 2. Institutions / Colleges
    if selected_type in ("all", "college", "institution", "institutions"):
        query = db.query(Institution)

        if q.strip():
            query = query.filter(
                or_(
                    Institution.name.ilike(keyword),
                    Institution.city.ilike(keyword),
                    Institution.state.ilike(keyword),
                    Institution.district.ilike(keyword),
                    Institution.category.ilike(keyword),
                    Institution.university.ilike(keyword),
                    Institution.country.ilike(keyword),
                )
            )

        for item in query.all():
            results.append({
                "type": "college",
                "id": str(item.id),
                "title": item.name,
                "description": None,
                "location": item.city or item.district or item.state,
                "url": item.website,
            })

    # 3. Investors and their associated funds
    if selected_type in ("all", "investor", "investors"):
        query = db.query(Investor).options(
            selectinload(Investor.funds)
        )

        if q.strip():
            query = query.filter(
                or_(
                    Investor.name.ilike(keyword),
                    Investor.funds.any(Fund.name.ilike(keyword)),
                )
            )

        for item in query.all():
            results.append({
                "type": "investor",
                "id": str(item.id),
                "title": item.name,
                "description": None,
                "location": None,
                "url": None,
                "funds": [fund.name for fund in item.funds],
            })

    # 4. Jobs - skip safely until the table exists
    if selected_type in ("all", "job", "jobs"):
        results.extend(
            search_optional_table(db, "jobs", "job", keyword)
        )

    # 5. Internships - skip safely until the table exists
    if selected_type in ("all", "internship", "internships"):
        results.extend(
            search_optional_table(db, "internships", "internship", keyword)
        )

    results.sort(key=lambda item: (item["title"] or "").lower())

    total = len(results)
    start = (page - 1) * page_size

    return {
        "query": q,
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": (total + page_size - 1) // page_size,
        "results": results[start:start + page_size],
    }