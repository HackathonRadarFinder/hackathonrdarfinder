"""DAT-05: AISHE fuzzy matching links only when confident (HAC-05, NFR-05)."""
from datetime import datetime
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from app.core.database import Base
from app.models.hackathon import Hackathon
from app.models.institution import Institution
from app.services.institution_service import link_hackathon_institution, match_institution, normalize_name


def make(identifier, name, state, aliases=None):
    return Institution(identifier=identifier, name=name, state=state, category='University',
                       event_urls=[], provenance={'aliases': aliases or []},
                       last_verified_at=datetime(2026, 1, 1))


@pytest.fixture
def db():
    engine = create_engine('sqlite+pysqlite://', poolclass=StaticPool, connect_args={'check_same_thread': False})
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all([
            make('C-1', 'Indian Institute of Technology Madras', 'Tamil Nadu', ['IIT Madras']),
            make('C-2', 'Government College of Engineering', 'Tamil Nadu'),
            make('C-3', 'Government College of Engineering', 'Kerala'),
            make('C-4', 'Anna University', 'Tamil Nadu', ['Anna Univ']),
            make('C-5', 'Sri Ramaswamy Institute of Science and Technology', 'Tamil Nadu'),
            make('C-6', 'Sri Ramaswamy Institute of Science and Technology Women', 'Tamil Nadu'),
        ])
        session.commit()
        yield session
    engine.dispose()


def by_identifier(db, identifier):
    return db.query(Institution).filter_by(identifier=identifier).one()


def test_normalize_expands_abbreviations():
    assert normalize_name('Govt. Engg. College & Research') == 'government engineering college research'


@pytest.mark.parametrize('name,state,expected', [
    ('Indian Institute of Technology Madras', 'Tamil Nadu', 'C-1'),
    ('IIT Madras', None, 'C-1'),
    ('Anna Univ.', 'Tamil Nadu', 'C-4'),
    ('Govt College of Engg', 'Kerala', 'C-3'),
])
def test_positive_aishe_matches(db, name, state, expected):
    result = match_institution(name, db.query(Institution).all(), state=state)
    assert result.status == 'matched'
    assert result.institution_id == by_identifier(db, expected).id


def test_hackathon_linked_when_confident(db):
    hackathon = Hackathon(title='HackIIT')
    db.add(hackathon); db.flush()
    link_hackathon_institution(db, hackathon, 'IIT Madras', state='Tamil Nadu', country='India')
    assert hackathon.institution_id == by_identifier(db, 'C-1').id
    assert hackathon.institution_match_status == 'matched'


def test_non_india_institution_uses_external_identifier(db):
    hackathon = Hackathon(title='HackMIT')
    db.add(hackathon); db.flush()
    link_hackathon_institution(db, hackathon, 'Massachusetts Institute of Technology',
                               country='USA', external_institution_id='ror:042nb2s44')
    assert hackathon.institution_id is None
    assert hackathon.external_institution_id == 'ror:042nb2s44'
    assert hackathon.institution_match_status == 'non_india'


def test_ambiguous_same_name_stays_unlinked(db):
    hackathon = Hackathon(title='GCE Hack')
    db.add(hackathon); db.flush()
    result = link_hackathon_institution(db, hackathon, 'Government College of Engineering')
    assert result.status == 'ambiguous' and hackathon.institution_id is None


def test_low_confidence_stays_unlinked(db):
    hackathon = Hackathon(title='Club Hack')
    db.add(hackathon); db.flush()
    link_hackathon_institution(db, hackathon, 'Random Hackathon Club')
    assert hackathon.institution_id is None and hackathon.institution_match_status == 'unlinked'


def test_does_not_pick_variant_with_extra_distinguishing_word(db):
    result = match_institution('Sri Ramaswamy Institute of Science and Technology Women',
                               db.query(Institution).all(), state='Tamil Nadu')
    assert result.institution_id == by_identifier(db, 'C-6').id
    result = match_institution('Sri Ramaswamy Institute of Science', db.query(Institution).all(), state='Tamil Nadu')
    assert result.institution_id is None


def test_state_conflict_blocks_link(db):
    result = match_institution('Anna University', db.query(Institution).all(), state='Kerala')
    assert result.institution_id is None
