
"""Incremental, atomic directory imports, coverage metrics and confident institution linking."""
import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from difflib import SequenceMatcher

from sqlalchemy import func, select, or_

from app.models.institution import Institution, Announcement
from app.models.discovery import DiscoverySource, DiscoveryRun
from app.schemas.institution import DirectoryImport
from app.services.institution_publication import public_institution_filters


def import_directory(db, body):
    body = DirectoryImport.model_validate(body)
    connection = db.connection()
    if connection.dialect.name == 'sqlite' and not connection.connection.driver_connection.in_transaction:
        connection.exec_driver_sql('BEGIN IMMEDIATE')
    counts = dict(inserted=0, updated=0, unchanged=0, stale=0)
    existing = {row.identifier: row for row in db.scalars(select(Institution).where(
        Institution.identifier.in_([item.identifier for item in body.records])).with_for_update())}
    sources = None
    status = 'approved' if body.publication_approved else 'awaiting_permission'
    for item in body.records:
        values = {key: value for key, value in item.model_dump(mode='json').items() if not (key == 'university' and value is None)}
        if body.publication_approved:
            values['publication_approved'] = True
        checksum = hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()
        row = existing.get(item.identifier)
        verified = item.verified_at.astimezone(timezone.utc).replace(tzinfo=None)
        if row and row.last_verified_at > verified:
            counts['stale'] += 1
            continue
        if row and isinstance(row.provenance, dict) and row.provenance.get('checksum') == checksum:
            counts['unchanged'] += 1
            continue
        if row and row.last_verified_at == verified:
            raise ValueError('Conflicting directory facts at the same verification time')
        if row is None:
            row = Institution(identifier=item.identifier, permission_status=status)
            db.add(row)
            counts['inserted'] += 1
        else:
            counts['updated'] += 1
            if sources is None:
                sources = db.scalars(select(DiscoverySource)).all()
            for source in sources:
                if source.config.get('institution_id') == row.id:
                    source.enabled = False
            row.permission_status = status
        for key in ('name', 'state', 'district', 'city', 'category', 'university', 'country', 'external_id', 'website', 'event_urls'):
            setattr(row, key, getattr(item, key))
        row.website_verified_at = item.website_verified_at.astimezone(timezone.utc).replace(tzinfo=None) if item.website_verified_at else None
        row.last_verified_at = verified
        row.provenance = dict(
            provider=body.provider, source_url=body.source_url,
            license_reference=body.license_reference, reviewed_by=body.reviewed_by,
            website_evidence_url=item.website_evidence_url, checksum=checksum,
            reuse_permitted=body.reuse_permitted,
            directory_publication_approved=body.publication_approved
        )
    db.flush()
    return counts


def coverage(db):
    now = datetime.now(timezone.utc)
    sources = db.scalars(select(DiscoverySource)).all()
    approved = []
    from app.schemas.discovery import SourcePolicy
    from app.services.discovery_service import policy_reason
    for row in sources:
        policy = SourcePolicy.model_validate(row.config)
        if row.enabled and policy.adapter != 'curated-v1' and not policy_reason(policy, now, True):
            approved.append(row)
    total = lambda model: db.scalar(select(func.count()).select_from(model))
    collected = or_(DiscoveryRun.metrics['operation'].as_string().is_(None),
                    DiscoveryRun.metrics['operation'].as_string() != 'review_publication')
    successful = select(DiscoveryRun.source_id).where(
        DiscoveryRun.status == 'success', collected
    ).distinct().subquery()
    last = db.scalar(select(func.max(DiscoveryRun.finished_at)).where(
        DiscoveryRun.status == 'success', collected
    ))
    live_successful = db.scalar(select(func.count()).select_from(successful).where(
        successful.c.source_id.in_([
            row.source_id for row in sources
            if row.config.get('adapter') != 'curated-v1'
        ])
    ))
    statuses = dict(db.execute(
        select(Announcement.status, func.count()).group_by(Announcement.status)
    ).all())
    duplicates = 0
    for metrics in db.scalars(select(DiscoveryRun.metrics)):
        duplicates += int(metrics.get('unchanged', 0)) + int(metrics.get('candidate_duplicates', 0))
    return dict(
        institutions_indexed=total(Institution),
        institutions_with_verified_websites=db.scalar(
            select(func.count()).select_from(Institution).where(
                Institution.website_verified_at.is_not(None)
            )
        ),
        approved_sources=len(approved),
        institutions_with_approved_sources=len({
            row.config.get('institution_id') for row in approved
            if row.config.get('institution_id')
        }),
        sources_successfully_checked=live_successful,
        events_discovered=total(Announcement),
        validated_events=statuses.get('approved', 0),
        pending_review=statuses.get('pending', 0),
        rejected_events=statuses.get('rejected', 0),
        duplicate_records=duplicates,
        failed_collections=db.scalar(
            select(func.count()).select_from(DiscoveryRun).where(
                DiscoveryRun.status == 'failed'
            )
        ),
        sources_awaiting_permission=sum(
            not row.config.get('terms_permit', False)
            for row in sources if row.config.get('adapter') != 'curated-v1'
        ),
        last_successful_collection=last,
        institutions_by_state=dict(
            db.execute(select(Institution.state, func.count()).group_by(Institution.state)).all()
        ),
        note='Institution coverage and source checks do not imply hackathon coverage; discoveries count announcement revisions.'
    )


def verified_event_coverage(db):
    """Only explicit, human-reviewed publication links count as verified coverage."""
    from app.models.hackathon import Hackathon
    linked = select(Hackathon.institution_id).join(
        Announcement,
        (Announcement.hackathon_id == Hackathon.id)
        & (Announcement.institution_id == Hackathon.institution_id)
    ).join(
        Institution, Institution.id == Hackathon.institution_id
    ).where(
        Announcement.status == 'approved',
        Hackathon.institution_id.is_not(None),
        *public_institution_filters()
    )
    upcoming = linked.where(
        func.coalesce(Hackathon.end_date, Hackathon.start_date)
        >= datetime.now(timezone.utc).replace(tzinfo=None)
    )
    return dict(
        total_universities=db.scalar(
            select(func.count()).select_from(Institution).where(
                *public_institution_filters(),
                func.lower(Institution.category) == 'university'
            )
        ),
        universities_with_verified_hackathons=db.scalar(
            select(func.count()).select_from(linked.distinct().subquery())
        ),
        universities_with_upcoming_verified_hackathons=db.scalar(
            select(func.count()).select_from(upcoming.distinct().subquery())
        )
    )


# ---------------------------------------------------------------------------
# DAT-05: Confident AISHE institution matching
# ---------------------------------------------------------------------------

CONFIDENCE_THRESHOLD = 0.90
AMBIGUITY_MARGIN = 0.04

_ABBREV = {
    'govt': 'government', 'gov': 'government',
    'engg': 'engineering', 'eng': 'engineering',
    'inst': 'institute', 'univ': 'university',
    'coll': 'college', 'tech': 'technology',
    'technological': 'technology', 'dept': 'department',
    'mgmt': 'management', 'pvt': 'private', 'ltd': 'limited'
}

_STOP = {'the', 'of', 'and', 'for', 'in', 'at'}
_INDIA = {'india', 'in', 'ind', 'bharat'}


def normalize_name(text):
    """Normalize institution names and expand common abbreviations."""
    if not text:
        return ''
    text = unicodedata.normalize('NFKD', str(text)).encode(
        'ascii', 'ignore'
    ).decode().lower().replace('&', ' and ')
    tokens = [
        _ABBREV.get(token, token)
        for token in re.sub(r'[^a-z0-9 ]+', ' ', text).split()
    ]
    return ' '.join(token for token in tokens if token not in _STOP)


def name_similarity(a, b):
    """Calculate similarity between two normalized institution names."""
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    ta, tb = set(a.split()), set(b.split())
    score = (
        0.6 * SequenceMatcher(None, a, b).ratio()
        + 0.4 * len(ta & tb) / len(ta | tb)
    )
    if ta != tb and (ta <= tb or tb <= ta):
        score = min(score, 0.85)
    return score


@dataclass
class InstitutionMatch:
    institution_id: int | None
    score: float
    status: str
    matched_name: str | None = None


def is_india(country):
    return not country or normalize_name(country) in _INDIA


def match_institution(
    name, institutions, state=None, country=None,
    threshold=CONFIDENCE_THRESHOLD, margin=AMBIGUITY_MARGIN
):
    """Match a college name only when one institution clearly wins."""
    if not is_india(country):
        return InstitutionMatch(None, 0.0, 'non_india')

    query = normalize_name(name)
    if not query:
        return InstitutionMatch(None, 0.0, 'unlinked')

    q_state = normalize_name(state)
    best = {}

    for row in institutions:
        row_state = normalize_name(getattr(row, 'state', None))
        if q_state and row_state and q_state != row_state:
            continue

        provenance = getattr(row, 'provenance', None) or {}
        for candidate in [row.name, *(provenance.get('aliases') or [])]:
            score = name_similarity(query, normalize_name(candidate))
            if score > best.get(row.id, (0.0, None))[0]:
                best[row.id] = (score, candidate)

    ranked = sorted(
        best.items(), key=lambda item: item[1][0], reverse=True
    )

    if not ranked or ranked[0][1][0] < threshold:
        return InstitutionMatch(
            None, ranked[0][1][0] if ranked else 0.0, 'unlinked'
        )

    top_id, (top_score, top_name) = ranked[0]

    if len(ranked) > 1 and top_score - ranked[1][1][0] <= margin:
        return InstitutionMatch(None, top_score, 'ambiguous')

    return InstitutionMatch(top_id, top_score, 'matched', top_name)


def link_hackathon_institution(
    db, hackathon, college_name, state=None, country=None,
    external_institution_id=None
):
    """Link confidently to AISHE; retain external IDs for non-India colleges."""
    if (
        getattr(hackathon, 'institution_id', None) is not None
        and getattr(hackathon, 'institution_match_status', None) is None
    ):
        return InstitutionMatch(hackathon.institution_id, 1.0, 'matched')

    if not is_india(country):
        hackathon.institution_id = None
        hackathon.institution_country = country
        hackathon.external_institution_id = external_institution_id
        hackathon.institution_match_score = None
        hackathon.institution_match_status = 'non_india'
        return InstitutionMatch(None, 0.0, 'non_india')

    result = match_institution(
        college_name,
        db.scalars(select(Institution)).all(),
        state=state,
        country=country
    )

    hackathon.institution_id = (
        result.institution_id if result.status == 'matched' else None
    )
    hackathon.institution_country = country or 'India'
    hackathon.external_institution_id = None
    hackathon.institution_match_score = round(result.score, 4)
    hackathon.institution_match_status = result.status
    return result
