# Local running and validation

Use Python 3.12, Node 24, and a running Docker engine. Existing databases and
backend/.env must be preserved. If backend/.env does not exist, create it from
backend/.env.example and replace credential placeholders with generated values.
Compose loads backend/.env; DATABASE_URL must address db:5432 within Docker.
For a host-run backend, use the appropriate host/database connection separately.
Never overwrite a populated environment file or publish its contents.

With explicit approval to start the local application stack:

```bash
docker compose config --quiet
docker compose up -d --build
docker compose ps
```

Frontend: http://localhost:5173; backend: http://localhost:8000;
health: /health and /api/v1/health; PostgreSQL host port: 127.0.0.1:5433.
The existing radar_postgres_data named volume is retained. Do not use down -v.
The frontend Nginx server listens internally on 8080 and proxies /api/ to the
backend, removing only that prefix. The current frontend auth service is still
mocked; wiring it to /api/auth is a separate task.

Schema migration is an explicit operator step, never an automatic API startup
operation. Run against only the reviewed target after backup and approval.
No schema changes are needed merely to validate the local test suite.

Backend validation with the existing virtual environment:

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests -q
.\.venv\Scripts\python.exe -m pip check
```

The tests supply isolated settings and temporary databases. Use python -m pytest
so the backend package is importable. The separate source-registry module has
its own app package and database side effects; do not combine its suite with
the main backend suite without isolation.

Frontend validation with installed dependencies:

```bash
cd frontend
npm run lint
npm run build
```

Only on a fresh checkout with no dependencies use npm ci. It replaces
node_modules; do not run it over another developer's active dependency work.
See docs/operations/OPS-001-INTEGRATION-REVIEW.md for validation limits.


## Discovery Worker and Migration Rollback — v4.1

### 1. Discovery Worker

Worker location: `backend/workers/discovery.py`

The worker is disabled by default. Set `DISCOVERY_ENABLED=true` before running it.

Run from the backend directory using the existing virtual environment.

**One-time execution:**

```powershell
$env:DISCOVERY_ENABLED = "true"
.\.venv\Scripts\python.exe -B -m workers.discovery --batch-size 10
```

**Continuous execution:**

```powershell
.\.venv\Scripts\python.exe -B -m workers.discovery --watch --poll-seconds 30 --batch-size 10
```

Press Ctrl+C to stop continuous execution.

Worker options:
- `--batch-size`: 1–100, default 10.
- `--poll-seconds`: 5–60, default 30.
- `--watch`: Enables continuous polling.
- `--allow-live`: Requests live collection, subject to recorded source permission and robots approval.

Collection concurrency remains bounded at one.

Live collection must not be enabled without documented source permission and approval.

### 2. Discovery Migration

- Migration revision: `d9e0f1a2b3c4`
- Previous revision: `c8d9e0f1a2b3`

The migration creates five tables:
- `discovery_sources`
- `discovery_runs`
- `discovery_lock`
- `discovery_events`
- `discovery_evidence`

It also adds `snapshot` and `changes` JSON columns to `event_versions`.

### 3. Migration Rollback

Before rollback:

1. Stop all discovery workers.
2. Confirm no discovery process is active.
3. Create and verify a database backup.
4. Check the current Alembic revision.
5. Obtain database owner approval.

If the current revision is `d9e0f1a2b3c4`, the rollback target is its parent revision:

```powershell
python -m alembic downgrade c8d9e0f1a2b3
```

**Warning:** This downgrade deletes all five discovery tables and both added columns. Discovery policies, run history, evidence, event identity records and stored snapshots in those structures will be lost unless separately preserved.

Do not downgrade earlier migrations as part of this procedure.

After rollback, verify the Alembic revision and application health. Never delete the PostgreSQL data volume to reverse a migration.

### 4. Worker Monitoring

The worker prints JSON execution results and updates a heartbeat file.

The default heartbeat location is the system temporary directory. The location can be changed using `COLLECTOR_HEARTBEAT`.

If a worker fails, inspect its status and error code before restarting it. Do not assume a successful worker execution means all discovered records have been verified.
