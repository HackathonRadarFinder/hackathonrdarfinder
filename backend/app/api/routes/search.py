from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import MetaData, Table, func, inspect, literal, or_, select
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

TITLE_COLUMNS = ("title", "name", "company", "company_name")


def get_value(row, *column_names):
    """Return the first available non-empty value."""
    for name in column_names:
        if name in row and row[name] is not None:
            return row[name]
    return None


def _sort_key(column):
    """Case-insensitive sort key; NULL counts as '' (same as the old Python sort)."""
    return func.lower(func.coalesce(column, ""))


# Each *_source() helper returns (total, fetch):
#   total     - number of matching rows, from a COUNT(*) query (no rows loaded)
#   fetch(n)  - the first n matching rows, ordered by title and cut off by
#               LIMIT in SQL, so the database never returns the full table.
# The endpoint then merges the (small) per-type lists, exactly like before.


def _hackathon_source(db, q, keyword):
    conditions = []
    if q.strip():
        conditions.append(
            or_(
                Hackathon.title.ilike(keyword),
                Hackathon.description.ilike(keyword),
                Hackathon.location.ilike(keyword),
            )
        )

    total = db.query(func.count(Hackathon.id)).filter(*conditions).scalar() or 0

    def fetch(limit):
        rows = (
            db.query(Hackathon)
            .filter(*conditions)
            .order_by(Hackathon.start_date.desc().nulls_last(), Hackathon.last_seen_at.desc().nulls_last(), Hackathon.id.desc())
            .limit(limit)
        )
        return [
            {
                "type": "hackathon",
                "id": str(item.id),
                "title": item.title,
                "description": item.description,
                "location": item.location,
                "url": item.url,
            }
            for item in rows
        ]

    return total, fetch


def _institution_source(db, q, keyword):
    conditions = []
    if q.strip():
        conditions.append(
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

    total = db.query(func.count(Institution.id)).filter(*conditions).scalar() or 0

    def fetch(limit):
        rows = (
            db.query(Institution)
            .filter(*conditions)
            .order_by(_sort_key(Institution.name), Institution.id)
            .limit(limit)
        )
        return [
            {
                "type": "college",
                "id": str(item.id),
                "title": item.name,
                "description": None,
                "location": item.city or item.district or item.state,
                "url": item.website,
            }
            for item in rows
        ]

    return total, fetch


def _investor_source(db, q, keyword):
    conditions = []
    if q.strip():
        conditions.append(
            or_(
                Investor.name.ilike(keyword),
                Investor.funds.any(Fund.name.ilike(keyword)),
            )
        )

    total = db.query(func.count(Investor.id)).filter(*conditions).scalar() or 0

    def fetch(limit):
        rows = (
            db.query(Investor)
            .options(selectinload(Investor.funds))
            .filter(*conditions)
            .order_by(_sort_key(Investor.name), Investor.id)
            .limit(limit)
        )
        return [
            {
                "type": "investor",
                "id": str(item.id),
                "title": item.name,
                "description": None,
                "location": None,
                "url": None,
                "funds": [fund.name for fund in item.funds],
            }
            for item in rows
        ]

    return total, fetch


def _optional_table_source(db, table_name, entity_type, keyword):
    """Jobs/internships: searched only when their tables exist."""
    bind = db.get_bind()

    if not inspect(bind).has_table(table_name):
        return 0, None

    try:
        table = Table(table_name, MetaData(), autoload_with=bind)
    except NoSuchTableError:
        return 0, None

    search_conditions = [
        table.c[name].ilike(keyword)
        for name in SEARCHABLE_COLUMNS
        if name in table.c
    ]

    where = []
    if keyword != "%%" and search_conditions:
        where.append(or_(*search_conditions))

    # First non-NULL of title/name/company/company_name, like get_value() below.
    title_columns = [table.c[name] for name in TITLE_COLUMNS if name in table.c]
    if len(title_columns) > 1:
        title_expr = func.coalesce(*title_columns)
    elif title_columns:
        title_expr = title_columns[0]
    else:
        title_expr = literal("")

    order_by = [_sort_key(title_expr)]
    if "id" in table.c:
        order_by.append(table.c.id)

    total = db.execute(
        select(func.count()).select_from(table).where(*where)
    ).scalar() or 0

    def fetch(limit):
        query = select(table).where(*where).order_by(*order_by).limit(limit)
        results = []

        for row in db.execute(query).mappings():
            title = get_value(row, *TITLE_COLUMNS)

            results.append({
                "type": entity_type,
                "id": str(row.get("id", "")),
                "title": title,
                "description": get_value(row, "description"),
                "location": get_value(row, "location", "city"),
                "url": get_value(row, "url", "website", "application_url"),
            })

        return results

    return total, fetch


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

    sources = []

    # 1. Hackathons
    if selected_type in ("all", "hackathon", "hackathons"):
        sources.append(_hackathon_source(db, q, keyword))

    # 2. Institutions / Colleges
    if selected_type in ("all", "college", "institution", "institutions"):
        sources.append(_institution_source(db, q, keyword))

    # 3. Investors and their associated funds
    if selected_type in ("all", "investor", "investors"):
        sources.append(_investor_source(db, q, keyword))

    # 4. Jobs - skip safely until the table exists
    if selected_type in ("all", "job", "jobs"):
        sources.append(_optional_table_source(db, "jobs", "job", keyword))

    # 5. Internships - skip safely until the table exists
    if selected_type in ("all", "internship", "internships"):
        sources.append(
            _optional_table_source(db, "internships", "internship", keyword)
        )

    total = sum(source_total for source_total, _ in sources)
    start = (page - 1) * page_size

    results = []

    # Nothing to fetch when the requested page is past the last result.
    if start < total:
        # The page can only contain rows ranked within the first
        # (start + page_size) of the merged order, so each type never needs
        # to supply more than that many rows.
        fetch_limit = start + page_size

        for source_total, fetch in sources:
            if source_total and fetch is not None:
                results.extend(fetch(fetch_limit))

        results.sort(key=lambda item: (item["title"] or "").lower())
        results = results[start:start + page_size]

    return {
        "query": q,
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": (total + page_size - 1) // page_size,
        "results": results,
    }