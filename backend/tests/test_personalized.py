from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import pytest
from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import Session
from app.core.database import Base
from app.models.core import User, SavedItem, Notification, Preference
from app.models.hackathon import Hackathon
from app.models.job import Employer, Job
from app.models.organization import Organization
from app.services.personalized import recommendations, update_preferences, get_preferences
from app.api.routes.personalized import DiscoveryPreferences
from app.services.in_app_reminders import enqueue_in_app


@pytest.fixture
def context():
    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        user = User(name='Test account', email='preferences@example.com', password_hash='test-only')
        other = User(name='Other account', email='other@example.com', password_hash='test-only')
        org = Organization(name='Fixture organizers')
        db.add_all([user, other, org]); db.flush()
        now = datetime(2026, 10, 26, 12, tzinfo=timezone.utc)
        events = [Hackathon(title=title, organization_id=org.id, start_date=(now + timedelta(hours=hours)).replace(tzinfo=None), mode='Online', location='Delhi', description=description)
            for title, hours, description in [('Saved AI event', 3, ''), ('Relevant AI event', 6, ''), ('Past AI event', -24, ''), ('Date-only event', 8, 'Date precision: day')]]
        db.add_all(events); db.flush()
        db.add(SavedItem(user_id=user.id, hackathon_id=events[0].id)); db.commit()
        yield db, user, other, events, now
    engine.dispose()


def test_personalization_uses_private_preferences_and_excludes_saved_and_past(context):
    db, user, other, events, now = context
    update_preferences(db, user.id, DiscoveryPreferences(interests='AI', preferred_location='Delhi', in_app_reminders=False))
    assert get_preferences(db, user.id)['in_app_reminders'] is False
    assert get_preferences(db, other.id)['interests'] == ''
    result = recommendations(db, user.id, now=now)
    assert [row['event'].id for row in result['data']] == [events[1].id, events[3].id]
    assert result['data'][0]['reasons'] and result['method'] == 'deterministic_preference_matching'
    assert recommendations(db, other.id, now=now)['data'] == []


def test_scheduled_in_app_notices_are_idempotent_and_respect_opt_out(context):
    db, user, other, events, now = context
    assert enqueue_in_app(db, now)['inserted'] == 1
    assert enqueue_in_app(db, now)['inserted'] == 0
    notice = db.scalar(select(Notification))
    assert notice.user_id == user.id and not notice.is_read
    db.add(SavedItem(user_id=user.id, hackathon_id=events[3].id)); db.commit()
    assert enqueue_in_app(db, now)['inserted'] == 0
    db.add(SavedItem(user_id=other.id, hackathon_id=events[0].id))
    db.add(Preference(user_id=other.id, key='in_app_reminders', value='false')); db.commit()
    assert enqueue_in_app(db, now)['inserted'] == 0
    assert db.scalar(select(func.count()).select_from(Notification)) == 1
    with pytest.raises(ValueError):
        enqueue_in_app(db, now.replace(tzinfo=None))


# --- Jobs and internships -------------------------------------------------------------------
# No jobs table is connected yet, so these tests feed job-like rows straight into the scorer.

def make_job(job_id, title, now, days_ago=1, **extra):
    fields = dict(id=job_id, kind='job', title=title, description='', location='Delhi', remote_mode='onsite',
                  employer='Acme Labs', seniority='Entry', skills='', is_active=True, source='Example Jobs',
                  apply_url=f'https://example.com/jobs/{job_id}', updated_at=now.replace(tzinfo=None), posted_at=(now - timedelta(days=days_ago)).replace(tzinfo=None))
    return SimpleNamespace(**{**fields, **extra})


JOB_PREFERENCES = DiscoveryPreferences(skills='python, sql', preferred_roles='backend', preferred_location='Delhi',
                                       remote_preference='remote')
POINTS = {'Matches your preferred role': 4, 'Matches your preferred location': 3,
          'Matches your remote preference': 3, 'Matches your preferred job type': 2,
          'Same employer as an event you saved': 3, 'Same location as an event you saved': 1}


def points_from_reasons(reasons):
    total = 0
    for reason in reasons:
        if reason.startswith('Matches your skills: '):
            total += 3 * len(reason[len('Matches your skills: '):].split(' (+')[0].split(', '))
        else:
            total += next(value for prefix, value in POINTS.items() if reason.startswith(prefix))
    return total


def test_jobs_are_ranked_with_a_reason_for_every_point(context):
    db, user, other, events, now = context
    update_preferences(db, user.id, JOB_PREFERENCES)
    jobs = [make_job(3, 'Data Analyst Intern', now, 5, kind='internship', skills='SQL'),
            make_job(1, 'Backend Developer Intern', now, 2, kind='internship', skills='Python, SQL, Git'),
            make_job(2, 'Backend Engineer', now, 1, location='Remote', remote_mode='remote', skills='Python'),
            make_job(4, 'Marketing Intern', now, 1, location='Mumbai')]
    result = recommendations(db, user.id, now=now, jobs=jobs)
    assert [row['job']['id'] for row in result['jobs']] == [1, 2, 3]
    assert [row['relevance_score'] for row in result['jobs']] == [14, 10, 7]
    assert result['jobs'][0]['reasons'] == ['Matches your skills: python, sql', 'Matches your preferred role: backend',
        'Matches your preferred location', 'Same location as an event you saved']
    assert result['jobs'][1]['reasons'] == ['Matches your skills: python', 'Matches your preferred role: backend',
        'Matches your remote preference: remote']
    assert result['jobs'][2]['reasons'] == ['Matches your skills: sql', 'Matches your preferred location',
        'Same location as an event you saved']
    for row in result['jobs']:
        assert row['relevance_score'] == points_from_reasons(row['reasons'])
    assert result['jobs'][0]['job']['apply_url'] == 'https://example.com/jobs/1'
    assert result['jobs_scanned'] == 4


def test_only_active_recent_not_senior_only_jobs_are_scored(context):
    db, user, other, events, now = context
    update_preferences(db, user.id, DiscoveryPreferences(skills='python'))
    naive = now.replace(tzinfo=None)
    jobs = [make_job(10, 'Dev', now, 2),
            make_job(11, 'Dev', now, 2, is_active=False),
            make_job(12, 'Dev', now, 14),                                    # exactly 14 days: kept
            make_job(13, 'Dev', now, 0, posted_at=naive - timedelta(days=14, seconds=1)),
            make_job(14, 'Dev', now, 1, posted_at=None),                     # unknown date: never guessed
            make_job(16, 'Dev', now, 1, seniority='Senior'),
            make_job(17, 'Dev', now, 1, seniority='Lead'),
            make_job(18, 'Dev', now, 1, seniority=None),                     # unknown seniority stays in
            make_job(19, 'Dev', now, 1, seniority='Senior / Entry level'),
            make_job(20, 'Dev', now, 1, seniority='Fresher')]
    for job in jobs:
        job.skills = 'Python'
    result = recommendations(db, user.id, now=now, jobs=jobs)
    assert {row['job']['id'] for row in result['jobs']} == {10, 12, 18, 19, 20}
    assert result['jobs_scanned'] == 5


def test_equal_scores_order_by_newest_then_id(context):
    db, user, other, events, now = context
    update_preferences(db, user.id, DiscoveryPreferences(skills='python'))
    jobs = [make_job(7, 'Dev', now, 3, skills='Python'), make_job(9, 'Dev', now, 1, skills='Python'),
            make_job(8, 'Dev', now, 1, skills='Python')]
    assert [row['job']['id'] for row in recommendations(db, user.id, now=now, jobs=jobs)['jobs']] == [8, 9, 7]
    assert len(recommendations(db, user.id, limit=2, now=now, jobs=jobs)['jobs']) == 2


def test_no_preferences_or_no_job_source_returns_empty_lists_gracefully(context):
    db, user, other, events, now = context
    jobs = [make_job(1, 'Backend Developer', now, skills='Python')]
    result = recommendations(db, other.id, now=now, jobs=jobs)
    assert result['jobs'] == [] and result['data'] == [] and result['jobs_scanned'] == 1
    empty_table = recommendations(db, user.id, now=now)             # real loader: the jobs table exists but holds no rows
    assert empty_table['jobs'] == [] and empty_table['jobs_scanned'] == 0
    assert 'No job data source is connected' not in empty_table['jobs_message']


def test_job_matching_does_not_change_hackathon_results(context):
    db, user, other, events, now = context
    update_preferences(db, user.id, DiscoveryPreferences(interests='AI', preferred_location='Delhi', skills='python'))
    plain = recommendations(db, user.id, now=now)
    with_jobs = recommendations(db, user.id, now=now, jobs=[make_job(1, 'Dev', now, skills='Python')])
    assert [(row['event'].id, row['reasons'], row['relevance_score']) for row in plain['data']] == \
           [(row['event'].id, row['reasons'], row['relevance_score']) for row in with_jobs['data']]
    for key in ('method', 'scanned', 'truncated', 'message'):
        assert plain[key] == with_jobs[key]
    assert with_jobs['jobs']


def test_missing_job_fields_are_unknown_not_invented(context):
    db, user, other, events, now = context
    update_preferences(db, user.id, DiscoveryPreferences(skills='python'))
    bare = SimpleNamespace(id=5, title='Python Intern', is_active=True, posted_at=now - timedelta(days=1))
    payload = recommendations(db, user.id, now=now, jobs=[bare])['jobs'][0]['job']
    assert payload['posted_at'] == (now - timedelta(days=1)).replace(tzinfo=None).isoformat()
    for name in ('kind', 'role', 'employer', 'location', 'remote_mode', 'employment_type', 'skills', 'updated_at', 'apply_url', 'source'):
        assert payload[name] == 'unknown'


def test_skill_matching_uses_whole_phrases_and_reports_uncounted_matches(context):
    db, user, other, events, now = context
    update_preferences(db, user.id, DiscoveryPreferences(skills='c, c++'))
    jobs = [make_job(1, 'Dev', now, skills='C++', location='Pune'), make_job(2, 'Dev', now, skills='C#', location='Pune'),
            make_job(3, 'Dev', now, skills='C, Linux', location='Pune')]
    rows = {row['job']['id']: row for row in recommendations(db, user.id, now=now, jobs=jobs)['jobs']}
    assert set(rows) == {1, 3} and rows[1]['reasons'] == ['Matches your skills: c++'] and rows[3]['reasons'] == ['Matches your skills: c']
    update_preferences(db, user.id, DiscoveryPreferences(skills='a1, b2, c3, d4, e5'))
    row = recommendations(db, user.id, now=now, jobs=[make_job(1, 'Dev', now, skills='a1 b2 c3 d4 e5', location='Pune')])['jobs'][0]
    assert row['relevance_score'] == 9
    assert row['reasons'] == ['Matches your skills: a1, b2, c3 (+2 more matched, not scored)']


def test_remote_preference_never_matches_unknown_remote_status(context):
    db, user, other, events, now = context
    update_preferences(db, user.id, DiscoveryPreferences(remote_preference='remote', skills='python'))
    unknown = make_job(1, 'Dev', now, skills='Python', remote_mode=None, location='Pune')
    row = recommendations(db, user.id, now=now, jobs=[unknown])['jobs'][0]
    assert row['relevance_score'] == 3 and not any('remote preference' in reason for reason in row['reasons'])
    assert row['job']['remote_mode'] == 'unknown'
    update_preferences(db, user.id, DiscoveryPreferences(remote_preference='onsite', skills='python'))
    onsite = recommendations(db, user.id, now=now, jobs=[make_job(2, 'Dev', now, skills='Python', remote_mode='On-site', location='Pune')])['jobs'][0]
    assert 'Matches your remote preference: on-site' in onsite['reasons']


@pytest.fixture
def api(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from sqlalchemy.pool import StaticPool
    from app.api.routes import personalized as routes
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    now = datetime.now(timezone.utc)
    with Session(engine) as db:
        user = User(name='Route account', email='route@example.com', password_hash='test-only')
        org = Organization(name='Route organizers')
        db.add_all([user, org]); db.flush()
        db.add(Hackathon(title='Delhi AI Hackathon', organization_id=org.id, mode='Online', location='Delhi',
                         description='', start_date=(now + timedelta(days=3)).replace(tzinfo=None)))
        db.commit()
        monkeypatch.setattr(routes.personalized, 'load_active_jobs', lambda session, at: [
            make_job(1, 'Backend Developer Intern', now, 2, kind='internship', skills='Python, SQL'),
            make_job(2, 'Senior Backend Lead', now, 1, seniority='Senior', skills='Python'),
            make_job(3, 'Data Analyst', now, 4, skills='SQL', location='Pune')])
        app = FastAPI(); app.include_router(routes.router)
        # Override the exact callables the router depends on, so other tests reloading app modules cannot detach them.
        source = getattr(routes, 'v1_router', routes.router)          # the router that holds the real route objects
        dependencies = {dep.call.__name__: dep.call for route in source.routes for dep in route.dependant.dependencies}
        app.dependency_overrides[dependencies['get_db']] = lambda: db
        app.dependency_overrides[dependencies['get_current_db_user']] = lambda: SimpleNamespace(id=user.id)
        yield TestClient(app)
    engine.dispose()


def test_recommendations_endpoint_returns_ranked_hackathons_and_jobs(api):
    empty = api.get('/account/recommendations').json()
    assert empty['data'] == [] and empty['jobs'] == []
    body = dict(preferred_location='Delhi', interests='AI', skills='python, sql', preferred_roles='backend')
    assert api.put('/account/discovery-preferences', json=body).status_code == 200
    saved = api.get('/account/discovery-preferences').json()
    assert saved['skills'] == 'python, sql' and saved['preferred_roles'] == 'backend' and saved['remote_preference'] == ''
    result = api.get('/account/recommendations').json()
    assert [row['event']['title'] for row in result['data']] == ['Delhi AI Hackathon']
    assert [row['job']['id'] for row in result['jobs']] == [1, 3]       # senior-only job 2 is excluded
    assert result['jobs'][0]['relevance_score'] == 13 and result['jobs'][1]['reasons'] == ['Matches your skills: sql']
    assert all(row['reasons'] for row in result['data'] + result['jobs'])
    assert api.get('/account/recommendations?limit=1').json()['jobs'][0]['job']['id'] == 1


def test_preference_validation_and_openapi_document_the_jobs_list(api):
    assert api.put('/account/discovery-preferences', json={'remote_preference': 'anywhere'}).status_code == 422
    assert api.put('/account/discovery-preferences', json={'remote_preference': 'hybrid'}).status_code == 200
    assert api.put('/account/discovery-preferences', json={'skills': 'bad\x00skill'}).status_code == 422
    assert api.put('/account/discovery-preferences', json={'unknown_field': 'x'}).status_code == 422
    schemas = api.get('/openapi.json').json()['components']['schemas']
    assert {'JobRecommendation', 'JobSummary', 'Recommendations'} <= set(schemas)
    assert 'jobs' in schemas['Recommendations']['properties']


def test_job_type_and_same_employer_signals_have_their_own_reasons(context):
    db, user, other, events, now = context
    update_preferences(db, user.id, DiscoveryPreferences(skills='python', preferred_job_type='internship'))
    saved_employer = db.get(Organization, events[0].organization_id).name            # the saved hackathon's organizer
    jobs = [make_job(1, 'Dev', now, kind='internship', skills='Python', location='Pune', employer=saved_employer.upper()),
            make_job(2, 'Dev', now, kind='job', skills='Python', location='Pune', employer='Someone Else'),
            make_job(3, 'Dev', now, kind=None, employment_type='Summer Internship', location='Pune', employer=None)]
    rows = recommendations(db, user.id, now=now, jobs=jobs)['jobs']
    assert [(row['job']['id'], row['relevance_score']) for row in rows] == [(1, 8), (2, 3), (3, 2)]
    assert rows[0]['reasons'] == ['Matches your skills: python', 'Matches your preferred job type: internship',
                                  'Same employer as an event you saved']
    assert rows[2]['reasons'] == ['Matches your preferred job type: internship'] and rows[2]['job']['kind'] == 'internship'
    assert all(row['relevance_score'] == points_from_reasons(row['reasons']) for row in rows)


def test_closed_and_archived_jobs_are_excluded_and_missing_columns_do_not_exclude(context):
    db, user, other, events, now = context
    update_preferences(db, user.id, DiscoveryPreferences(skills='python'))
    def row(job_id, **extra):
        job = make_job(job_id, 'Dev', now, skills='Python', location='Pune', **extra)
        if extra.get('drop_active'):
            del job.drop_active, job.is_active
        return job
    jobs = [row(1, drop_active=True, status='open'), row(2, drop_active=True, status='Closed'),
            row(3, drop_active=True, status='archived'), row(4, archived_at=now.replace(tzinfo=None)),
            row(5, is_closed=True), row(6, closed_at=now.replace(tzinfo=None)), row(7, is_archived=True),
            row(8, drop_active=True), row(9, is_active=False)]
    assert {r['job']['id'] for r in recommendations(db, user.id, now=now, jobs=jobs)['jobs']} == {1, 8}


def test_saving_old_style_preferences_keeps_the_new_ones(context):
    db, user, other, events, now = context
    update_preferences(db, user.id, DiscoveryPreferences(skills='python', preferred_roles='backend',
                                                          remote_preference='remote', preferred_job_type='internship'))
    old_client = DiscoveryPreferences(preferred_location='Delhi', preferred_mode='Online', interests='AI', in_app_reminders=True)
    saved = update_preferences(db, user.id, old_client)
    assert saved['interests'] == 'AI' and saved['skills'] == 'python' and saved['preferred_roles'] == 'backend'
    assert saved['remote_preference'] == 'remote' and saved['preferred_job_type'] == 'internship'
    update_preferences(db, user.id, DiscoveryPreferences(skills=''))      # sent explicitly: this one does clear
    after = get_preferences(db, user.id)
    assert after['skills'] == '' and after['preferred_roles'] == 'backend' and after['interests'] == ''


def test_endpoint_is_backward_compatible_for_clients_that_only_know_the_old_keys(api):
    new_keys = dict(skills='python', preferred_roles='backend', remote_preference='onsite', preferred_job_type='job')
    assert api.put('/account/discovery-preferences', json={**new_keys, 'interests': 'AI'}).status_code == 200
    old = api.put('/account/discovery-preferences', json={'preferred_location': 'Delhi', 'preferred_mode': 'Online',
                                                           'interests': 'Buildathon', 'in_app_reminders': True})
    assert old.status_code == 200 and old.json()['skills'] == 'python'
    stored = api.get('/account/discovery-preferences').json()
    assert {key: stored[key] for key in new_keys} == new_keys and stored['interests'] == 'Buildathon'
    assert api.put('/account/discovery-preferences', json={'preferred_job_type': 'freelance'}).status_code == 422


def test_skill_matching_ignores_case_and_punctuation(context):
    db, user, other, events, now = context
    update_preferences(db, user.id, DiscoveryPreferences(skills='Node.js; PYTHON, Machine-Learning'))
    jobs = [make_job(1, 'Dev', now, skills='node js, python', location='Pune'),
            make_job(2, 'Dev', now, skills='NodeJS', location='Pune'),
            make_job(3, 'Dev', now, skills='Node  JS', location='Pune'),
            make_job(4, 'Dev', now, description='Experience with Python.', location='Pune'),
            make_job(5, 'Machine Learning Intern', now, location='Pune'),
            make_job(6, 'Dev', now, skills='Java, JavaScript', location='Pune')]
    rows = {row['job']['id']: row['reasons'] for row in recommendations(db, user.id, now=now, jobs=jobs)['jobs']}
    # Reasons show each skill the way the user typed it, whatever the job's own spelling.
    assert rows == {1: ['Matches your skills: Node.js, PYTHON'], 2: ['Matches your skills: Node.js'],
                    3: ['Matches your skills: Node.js'], 4: ['Matches your skills: PYTHON'],
                    5: ['Matches your skills: Machine-Learning']}
    update_preferences(db, user.id, DiscoveryPreferences(skills='node js'))
    typed_plainly = recommendations(db, user.id, now=now, jobs=[make_job(1, 'Dev', now, skills='Node.JS', location='Pune')])
    assert typed_plainly['jobs'][0]['reasons'] == ['Matches your skills: node js']
    update_preferences(db, user.id, DiscoveryPreferences(skills='python, Python, PYTHON'))   # duplicates count once
    deduped = recommendations(db, user.id, now=now, jobs=[make_job(1, 'Dev', now, skills='python', location='Pune')])['jobs'][0]
    assert deduped['relevance_score'] == 3


def test_role_matching_also_ignores_case_and_punctuation(context):
    db, user, other, events, now = context
    update_preferences(db, user.id, DiscoveryPreferences(preferred_roles='Back-End Developer'))
    row = recommendations(db, user.id, now=now, jobs=[make_job(1, 'BACKEND developer (Intern)', now, location='Pune')])['jobs'][0]
    assert row['reasons'] == ['Matches your preferred role: Back-End Developer'] and row['relevance_score'] == 4


def test_scores_are_whole_explainable_points_never_percentages_or_probabilities(context):
    db, user, other, events, now = context
    update_preferences(db, user.id, JOB_PREFERENCES)
    result = recommendations(db, user.id, now=now, jobs=[make_job(1, 'Backend Developer', now, skills='Python, SQL')])
    rows = result['data'] + result['jobs']
    assert rows and all(type(row['relevance_score']) is int and row['relevance_score'] > 0 for row in rows)
    assert not any('%' in reason or 'probab' in reason.lower() or 'percent' in reason.lower() for row in rows for reason in row['reasons'])
    assert 'not probabilities' in result['message'] and 'not probabilities' in result['jobs_message']
    assert set(result['jobs'][0]) == {'job', 'reasons', 'relevance_score'}      # no hidden confidence or match-percent field


def test_old_response_contract_is_unchanged_for_the_frontend(api):
    api.put('/account/discovery-preferences', json={'preferred_location': 'Delhi', 'preferred_mode': 'Online',
                                                    'interests': 'AI', 'in_app_reminders': True})
    body = api.get('/account/recommendations').json()
    assert {'data', 'method', 'scanned', 'truncated', 'message'} <= set(body)          # every old key still present
    assert set(body) - {'data', 'method', 'scanned', 'truncated', 'message'} == {'jobs', 'jobs_scanned', 'jobs_message'}
    assert body['method'] == 'deterministic_preference_matching' and body['data']
    item = body['data'][0]
    assert set(item) == {'event', 'reasons', 'relevance_score'}                          # what LivePlatform.jsx reads
    assert item['event']['title'] == 'Delhi AI Hackathon' and isinstance(item['event']['id'], int) and item['reasons']
    prefs = api.get('/account/discovery-preferences').json()
    assert {'preferred_location', 'preferred_mode', 'interests', 'in_app_reminders'} <= set(prefs)
    assert prefs['preferred_location'] == 'Delhi' and prefs['in_app_reminders'] is True


def test_hackathons_also_match_skills_and_preferred_roles(context):
    db, user, other, events, now = context
    update_preferences(db, other.id, DiscoveryPreferences(skills='Node.js, Python, Rust, Go, SQL', preferred_roles='Backend Developer'))
    db.add(Hackathon(title='API Sprint', organization_id=events[0].organization_id, mode='Online', location='Pune',
                     description='Build with node js, PYTHON, rust and go. Open to back-end developers.',
                     start_date=now.replace(tzinfo=None) + timedelta(days=5)))
    db.commit()
    row = next(row for row in recommendations(db, other.id, now=now, jobs=[])['data'] if row['event'].title == 'API Sprint')
    assert row['reasons'] == ['Matches your skills: Go, Node.js, Python (+1 more matched, not scored)',
                              'Mentions your preferred role: Backend Developer']
    assert row['relevance_score'] == 8            # 3 counted skills x 2 + role 2, one reason per point


def test_users_without_skills_or_roles_get_the_old_hackathon_reasons_only(context):
    db, user, other, events, now = context
    update_preferences(db, user.id, DiscoveryPreferences(preferred_location='Delhi', interests='AI'))
    for row in recommendations(db, user.id, now=now, jobs=[])['data']:
        assert not any(reason.startswith(('Matches your skills', 'Mentions your preferred role')) for reason in row['reasons'])


def test_plural_forms_match_but_unrelated_words_do_not(context):
    db, user, other, events, now = context
    update_preferences(db, user.id, DiscoveryPreferences(skills='APIs, Class'))
    jobs = [make_job(1, 'Dev', now, skills='API, Docker', location='Pune'),
            make_job(2, 'Dev', now, skills='Classes', location='Pune')]
    rows = {row['job']['id']: row['reasons'] for row in recommendations(db, user.id, now=now, jobs=jobs)['jobs']}
    assert rows == {1: ['Matches your skills: APIs']}         # "Class" is not treated as the plural of "Clas"


def test_job_fields_follow_the_frontend_contract_and_fall_back_like_the_portal(context):
    db, user, other, events, now = context
    update_preferences(db, user.id, DiscoveryPreferences(skills='python', remote_preference='hybrid', preferred_job_type='job'))
    posted = (now - timedelta(days=3)).replace(tzinfo=None)
    portal_style = SimpleNamespace(id=9, kind='job', title='Python Developer', company='Globex', mode='Hybrid', skills=['Python', 'SQL'],
                                   published_at=posted, url='https://example.com/apply/9', source_refreshed_at=posted)
    row = recommendations(db, user.id, now=now, jobs=[portal_style])['jobs'][0]
    assert row['reasons'] == ['Matches your skills: python', 'Matches your remote preference: hybrid', 'Matches your preferred job type: job']
    assert row['job'] == {'id': 9, 'kind': 'job', 'title': 'Python Developer', 'role': 'unknown', 'employer': 'Globex',
                          'location': 'unknown', 'remote_mode': 'Hybrid', 'employment_type': 'unknown', 'skills': ['Python', 'SQL'],
                          'posted_at': posted.isoformat(), 'updated_at': posted.isoformat(), 'apply_url': 'https://example.com/apply/9',
                          'source': 'unknown'}


def test_senior_only_is_detected_from_the_title_when_there_is_no_seniority_field(context):
    db, user, other, events, now = context
    update_preferences(db, user.id, DiscoveryPreferences(skills='python'))
    def titled(job_id, title, **extra):
        job = make_job(job_id, title, now, skills='Python', location='Pune', **extra)
        del job.seniority
        return job
    jobs = [titled(1, 'Senior Python Engineer'), titled(2, 'Sr. Python Developer'), titled(3, 'Principal Engineer'),
            titled(4, 'Python Developer'), titled(5, 'Lead Generation Python Intern'),
            titled(6, 'Senior Python Intern', kind='internship'),          # internships are never excluded by a title
            titled(7, 'VP Engineering'), titled(8, 'Head of Python'), titled(9, 'Python Developer (10+ yrs)')]
    assert {row['job']['id'] for row in recommendations(db, user.id, now=now, jobs=jobs)['jobs']} == {4, 5, 6}




# --- Real jobs table (Job and Employer models), no stand-in objects --------------------------------

def add_job(db, employer, now, title, days_ago=1, **extra):
    naive = now.replace(tzinfo=None)
    fields = dict(employer_id=employer.id, title=title, job_type='job', source='Example Jobs', apply_url=f'https://example.com/{title}',
                  first_published_at=naive - timedelta(days=days_ago), posted_at=naive - timedelta(days=days_ago))
    job = Job(**{**fields, **extra})
    db.add(job); db.commit()
    return job


def add_employer(db, name):
    employer = Employer(name=name, normalized_name=name.casefold())
    db.add(employer); db.commit()
    return employer


def test_real_jobs_table_is_ranked_with_reasons_and_unknowns(context):
    db, user, other, events, now = context
    update_preferences(db, user.id, JOB_PREFERENCES)
    organizer = add_employer(db, db.get(Organization, events[0].organization_id).name)   # same name as a saved event's organizer
    other_employer = add_employer(db, 'Globex')
    first = add_job(db, organizer, now, 'Backend Developer Intern', 2, job_type='internship', location_text='Delhi',
                    remote_mode='onsite', skills=['Python', 'SQL', 'Git'])
    second = add_job(db, other_employer, now, 'Backend Engineer', 1, location_text='Remote', remote_mode='remote', skills=['Python'])
    third = add_job(db, other_employer, now, 'Data Analyst Intern', 5, job_type='internship', city='Delhi', country='India',
                    posted_at=None, skills=['SQL'])                      # no posting date: the 14-day clock uses first_published_at
    result = recommendations(db, user.id, now=now)
    assert [(row['job']['id'], row['relevance_score']) for row in result['jobs']] == [(str(first.id), 17), (str(second.id), 10), (str(third.id), 6)]
    assert result['jobs'][0]['reasons'] == ['Matches your skills: python, sql', 'Matches your preferred role: backend',
        'Matches your preferred location', 'Same employer as an event you saved', 'Same location as an event you saved']
    assert result['jobs'][2]['reasons'] == ['Matches your skills: sql', 'Matches your preferred location']
    assert all(row['relevance_score'] == points_from_reasons(row['reasons']) for row in result['jobs'])
    top = result['jobs'][0]['job']
    assert top['kind'] == 'internship' and top['employer'] == organizer.name and top['skills'] == ['Python', 'SQL', 'Git']
    assert top['apply_url'] == 'https://example.com/Backend Developer Intern' and top['source'] == 'Example Jobs'
    assert result['jobs'][2]['job']['location'] == 'Delhi, India' and result['jobs'][2]['job']['remote_mode'] == 'unknown'
    assert result['jobs_scanned'] == 3 and 'not probabilities' in result['jobs_message']


def test_real_jobs_table_applies_the_14_day_archived_closed_and_senior_rules(context):
    db, user, other, events, now = context
    update_preferences(db, user.id, DiscoveryPreferences(skills='python'))
    employer, naive = add_employer(db, 'Acme'), now.replace(tzinfo=None)
    keep = {add_job(db, employer, now, 'On the line', 14, skills=['Python']).id,                          # exactly 14 days is kept
            add_job(db, employer, now, 'Fresh', 1, skills=['Python'], seniority='entry').id,
            add_job(db, employer, now, 'Mid level', 2, skills=['Python'], seniority='mid').id,
            add_job(db, employer, now, 'Closes later', 2, skills=['Python'], closes_at=naive + timedelta(days=3)).id,
            add_job(db, employer, now, 'Lead Generation Intern', 2, skills=['Python']).id,
            add_job(db, employer, now, 'Senior Python Intern', 2, skills=['Python'], job_type='internship').id,   # internships are kept
            add_job(db, employer, now, 'One year needed', 2, skills=['Python'], experience_min_years=1).id,
            add_job(db, employer, now, 'Old post, new listing', 1, skills=['Python'], posted_at=naive - timedelta(days=30)).id}  # clock = first_published_at
    add_job(db, employer, now, 'Too old', 0, skills=['Python'], posted_at=naive - timedelta(days=14, seconds=1),
            first_published_at=naive - timedelta(days=14, seconds=1))
    add_job(db, employer, now, 'New post, old listing', 20, skills=['Python'], posted_at=naive - timedelta(days=1))
    add_job(db, employer, now, 'Archived', 1, skills=['Python'], archived_at=naive)
    add_job(db, employer, now, 'Already closed', 1, skills=['Python'], closes_at=naive - timedelta(hours=1))
    add_job(db, employer, now, 'Senior flagged', 1, skills=['Python'], seniority='senior')
    add_job(db, employer, now, 'Lead level', 1, skills=['Python'], seniority='lead')
    add_job(db, employer, now, 'Senior Python Engineer', 1, skills=['Python'])                                  # senior in the title only
    add_job(db, employer, now, 'Experienced hire', 1, skills=['Python'], experience_min_years=3)
    rows = recommendations(db, user.id, now=now)['jobs']
    assert {row['job']['id'] for row in rows} == {str(job_id) for job_id in keep}


def test_recommendations_see_exactly_the_jobs_the_jobs_pages_show(context):
    from app.schemas.job import JobListParams
    from app.services.job_service import list_listings
    from app.services.personalized import _job_row, job_is_eligible, load_active_jobs
    db, user, other, events, now = context
    employer, naive = add_employer(db, 'Parity Co'), now.replace(tzinfo=None)
    days = lambda number, **extra: dict(first_published_at=naive - timedelta(days=number), posted_at=None, **extra)
    cases = [dict(title='Fresh', **days(1)), dict(title='Exactly 14 days', **days(14)),
             dict(title='Just expired', first_published_at=naive - timedelta(days=14, seconds=1), posted_at=None),
             dict(title='Archived', archived_at=naive, **days(1)), dict(title='Closes now', closes_at=naive, **days(1)),
             dict(title='Closed a second ago', closes_at=naive - timedelta(seconds=1), **days(1)),
             dict(title='Senior', seniority='senior', **days(1)), dict(title='Lead', seniority='lead', **days(1)),
             dict(title='Principal', seniority='principal', **days(1)), dict(title='Executive', seniority='executive', **days(1)),
             dict(title='Entry', seniority='entry', **days(1)), dict(title='Mid', seniority='mid', **days(1)),
             dict(title='Zero years', experience_min_years=0, **days(1)), dict(title='Two years', experience_min_years=2, **days(1)),
             dict(title='Senior Analyst', **days(1)), dict(title='Sr. Analyst', **days(1)), dict(title='Director of Data', **days(1)),
             dict(title='Head of Growth', **days(1)), dict(title='VP Sales', **days(1)), dict(title='Analyst 10+ yrs', **days(1)),
             dict(title='Senior Intern', job_type='internship', **days(1)),
             dict(title='Senior Intern with experience', job_type='internship', experience_min_years=3, **days(1)),
             dict(title='Senior Apprentice', job_type='apprenticeship', **days(1)),
             dict(title='Senior but entry level', seniority='entry', **days(1)),
             dict(title='Old post, new listing', first_published_at=naive - timedelta(days=1), posted_at=naive - timedelta(days=40)),
             dict(title='New post, old listing', first_published_at=naive - timedelta(days=30), posted_at=naive - timedelta(days=1))]
    for case in cases:
        title = case.pop('title')
        fields = {'job_type': 'job', **case}
        db.add(Job(employer_id=employer.id, title=title, source='Parity', apply_url=f'https://example.com/{title}', **fields))
    db.commit()
    page = JobListParams(page_size=100)
    portal = {str(item.id) for kind in ('jobs', 'internships') for item in list_listings(db, kind, page, now=naive)[0]}
    loaded = load_active_jobs(db, naive)
    assert 3 < len(portal) < len(cases)                              # a real mix of shown and hidden rows
    assert {row.id for row in loaded} == portal                      # the SQL filter is the jobs pages' filter
    everything = [_job_row(job, 'Parity Co') for job in db.scalars(select(Job)).all()]
    assert {row.id for row in everything if job_is_eligible(row, naive)} == portal    # the Python twin agrees too


def test_without_the_jobs_tables_jobs_are_empty_and_the_message_says_why():
    from sqlalchemy.pool import StaticPool
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine, tables=[table for table in Base.metadata.sorted_tables if table.name not in ('jobs', 'employers')])
    with Session(engine) as db:
        result = recommendations(db, 1, now=datetime(2026, 11, 1, tzinfo=timezone.utc))
    assert result['jobs'] == [] and result['jobs_scanned'] == 0 and 'No job data source is connected' in result['jobs_message']
    engine.dispose()
