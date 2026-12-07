"""Approved public catalog and isolated private-schema authorization contracts."""
from datetime import datetime, timezone
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text, event
from sqlalchemy.orm import Session
from app.core.database import Base, get_db
from app.main import app
from app.models.core import User, Role, Source
from app.models.hackathon import Hackathon
from app.models.institution import Institution, Announcement
from app.core.security import create_access_token
from app.schemas.institution import DirectoryRecord


def test_public_and_private_directories_are_separate(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'directory.db'}", connect_args={'check_same_thread': False})
    statements = []

    def capture_sql(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", capture_sql)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        source = Source(name='Unit test source')
        db.add(source)
        db.flush()
        db.execute(text("ATTACH DATABASE ':memory:' AS aishe_staging"))
        db.execute(text('CREATE TABLE aishe_staging.colleges (identifier TEXT UNIQUE, name TEXT, state TEXT, district TEXT, permission_status TEXT)'))
        db.execute(text("INSERT INTO aishe_staging.colleges VALUES ('AISHE:PRIVATE-TEST','Private unit-test college','Assam','Kamrup','awaiting_permission')"))
        for i, approved in enumerate((False, True)):
            db.add(Institution(identifier=f'OFFICIAL:PUBLIC-TEST-{i}', name=f'Public fixture {i}', state='Assam',
                district='Kamrup', category='University', university='Test University',
                country='India', external_id=f'INTL:TEST-{i}',
                last_verified_at=datetime(2026,1,1),
                permission_status='approved' if approved else 'awaiting_permission',
                provenance={'reuse_permitted': True, 'directory_publication_approved': True}))
        db.add(Institution(
            identifier='OFFICIAL:PUBLIC-TEST-2',
            name='Public fixture 2',
            state='Assam',
            district='Dibrugarh',
            category='College',
            university='Other University',
            country='Canada',
            external_id='CA:UNIVERSITY-2',
            last_verified_at=datetime(2026, 1, 1),
            permission_status='approved',
            provenance={
                'reuse_permitted': True,
                'directory_publication_approved': True
            }
        ))
        db.flush()
        public_college = db.query(Institution).filter_by(identifier='OFFICIAL:PUBLIC-TEST-1').one()
        hackathon = Hackathon(title='Test Hackathon', institution_id=public_college.id)
        db.add(hackathon)
        db.flush()
        announcement = Announcement(
            source_id=source.id,
            institution_id=public_college.id,
            hackathon_id=hackathon.id,
            fingerprint='test-hackathon-fingerprint-001',
            payload={},
            evidence={},
            status='approved',
            observed_at=datetime(2026,1,1),
            last_seen_at=datetime(2026,1,1)
        )
        db.add(announcement)
        headers = {}
        for name in ('administrator', 'user', 'source_manager'):
            user = User(name='Unit test', email=f'{name}@example.org', password_hash='unused', roles=[Role(name=name)])
            db.add(user); db.flush()
            headers[name] = {'Authorization':'Bearer '+create_access_token(str(user.id),'administrator')}
        db.commit()
        app.dependency_overrides[get_db] = lambda: db
        try:
            with TestClient(app) as client:
                for path in ('/colleges', '/institutions'):
                    result = client.get(path, params={'state':'assam','district':'kamrup'}).json()
                    assert result['total'] == 1

                    external = client.get(path, params={'external_id': 'INTL:TEST-1'}).json()
                    assert external['total'] == 1
                    assert external['data'][0]['external_id'] == 'INTL:TEST-1'
                    assert client.get(path, params={'external_id': 'UNKNOWN'}).json()['total'] == 0
                    university = client.get(path, params={'university': 'Test University'}).json()
                    assert university['total'] == 1
                    country = client.get(path, params={'country': 'India'}).json()
                    assert country['total'] == 1
                    canada = client.get(path, params={'country': 'Canada'}).json()
                    assert canada['total'] == 1
                    assert canada['data'][0]['external_id'] == 'CA:UNIVERSITY-2'
                    institution_type = client.get(path, params={'institution_type': 'University'}).json()
                    assert institution_type['total'] == 1
                    assert result['data'][0]['identifier'] == 'OFFICIAL:PUBLIC-TEST-1'
                    statements.clear()
                    page_one = client.get(path, params={'page': 1, 'page_size': 1}).json()
                    assert len(statements) == 3
                    assert any('LIMIT' in sql.upper() and 'OFFSET' in sql.upper() for sql in statements)
                    assert any('count(' in sql.lower() for sql in statements)
                    page_two = client.get(path, params={'page': 2, 'page_size': 1}).json()
                    assert page_one['total'] == 2
                    assert len(page_one['data']) == 1
                    assert len(page_two['data']) == 1
                    assert len(result['data'][0]['hackathons']) == 1
                    assert result['data'][0]['hackathons'][0]['title'] == 'Test Hackathon'
                    assert result['data'][0]['source_url'] is None
                    assert client.get(path+'?district=Other').json()['total'] == 0
                private = '/admin/discovery/institutions'
                assert client.get(private).status_code == 401
                for role in ('user', 'source_manager'):
                    assert client.get(private,headers=headers[role]).status_code == 403
                response = client.get(private,params={'q':'Private','state':'assam','district':'kamrup'},headers=headers['administrator'])
                assert response.status_code == 200 and response.headers['cache-control'] == 'no-store'
                assert response.json()['total'] == 1
                assert response.json()['data'][0]['identifier'] == 'AISHE:PRIVATE-TEST'
                assert client.get(private+'?q=%25',headers=headers['administrator']).json()['total'] == 0
                assert client.get(private+'?page=2',headers=headers['administrator']).json()['data'] == []
                assert client.get(private+'?page_size=101',headers=headers['administrator']).status_code == 422
                # Public query flags cannot select the private schema or override publication.
                assert client.get('/colleges?include_pending=true&q=Private').json()['total'] == 0
                assert client.get('/institutions/coverage').json()['total_universities'] == 1
        finally:
            app.dependency_overrides.clear()
    engine.dispose()

def test_foreign_institution_requires_external_id():
    record = {
        'identifier': 'OFFICIAL:FOREIGN-1',
        'name': 'Foreign University',
        'state': 'Ontario',
        'category': 'University',
        'country': 'Canada',
        'verified_at': datetime(2026, 1, 1, tzinfo=timezone.utc),
    }

    with pytest.raises(ValueError):
        DirectoryRecord(**record)

    record['external_id'] = 'CA:UNIVERSITY-123'
    institution = DirectoryRecord(**record)

    assert institution.external_id == 'CA:UNIVERSITY-123'
