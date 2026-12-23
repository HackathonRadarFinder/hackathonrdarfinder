# Hackathon Radar Finder

React/Vite frontend, FastAPI backend and PostgreSQL 16 for governed event discovery, review, saved events and explainable recommendations.

## Local setup

Use Python 3.12, Node 24 and Docker Desktop. From this release worktree:

```powershell
Copy-Item backend/.env.example backend/.env
# Set independent local secrets and matching PostgreSQL credentials in backend/.env.
docker compose -p hackathonradarfinder up -d --build
```

For an existing installation, preserve backend/.env and the PostgreSQL volume. Back up before migrations; do not run volume reset commands. Compose runs the migration service before starting the backend. `/ready` requires current migrations.

- Frontend: http://127.0.0.1:5173
- API: http://127.0.0.1:8000/docs
- Proxied readiness: http://127.0.0.1:5173/api/ready

Register an ordinary account through React. Existing administrator roles are checked from the database on every protected operation. Public registration cannot assign privileged roles. Administrator provisioning must use the existing authorized database administration process; no default admin password is shipped.

The administrator Sources tab supports CSV/XLSX uploads into a review queue. Register a current, permission-backed source first; upload with its exact approval reference. Approvals publish events; imports alone do not. Duplicate merges retain snapshots and provenance. Annual editions sharing a landing URL require explicit review or edition-specific URLs.

```powershell
# Optional in-app reminder scheduler. No SMTP transport is used.
docker compose -p hackathonradarfinder --profile workers up -d in-app-reminders
# Safe email dry-run: no delivery or claims.
docker compose -p hackathonradarfinder run --rm --no-deps -e EMAIL_MODE=dry-run backend python -m workers.email_reminders
```

Live collection stays disabled unless explicitly configured with valid source permission, robots approval and `DISCOVERY_ENABLED=true`. Run `python -m workers.discovery --watch` in an authorized worker environment; `--allow-live` remains separately required. See [India discovery](docs/operations/INDIA-DISCOVERY.md).

## Validation and release status

See [FINAL_RELEASE_REPORT.md](FINAL_RELEASE_REPORT.md) for verified counts, commands, limitations and deployment guidance. [RELEASE_CHECKPOINT.md](RELEASE_CHECKPOINT.md) records exact follow-up actions. See [DEMO_CHECKLIST.md](DEMO_CHECKLIST.md) for startup and fixture demonstrations and [REMAINING_BLOCKERS.md](REMAINING_BLOCKERS.md) for external dependencies. Public university browsing is at `/universities`; signed-in Preferences includes display-name editing. Source-backed stored facts can be stale; check organizer pages. Public ML forecasts remain withheld until temporal evidence and calibration support them.

## Live Production (Railway)

- **URL:** https://frontend-production-b0c70db6.up.railway.app
- **Architecture:** 3-service Railway Free-tier deployment (Frontend, Backend, and private Postgres via postgres.railway.internal).
- **Health check:** GET /api/ready (returns status=ready, database=connected, migrations=current).
- **Analytics snapshot:** GET /api/analytics/summary

### Verified Live Snapshot (December 23, 2026)

| Metric | Live Value |
| :--- | :--- |
| Total Hackathons (308 live, 153 upcoming) | 313 |
| Indexed Colleges (AISHE/UGC) | 70,542 |
| Active Jobs & Internships (14-day window) | 267 (114 jobs + 153 internships) |
| Curated Investor Profiles | 19 |
| Last Automated Jobs Ingest | 2026-12-23T08:33:10Z (hourly lifespan loop in backend/app/main.py) |

## Completed & Deployed

- **Railway Deployment:** Both Frontend and Backend services are deployed and online, connected to private Postgres with current Alembic migrations.
- **Automated Jobs Ingestion:** Hourly in-app lifespan loop runs inside backend/app/main.py and skips startup when PYTEST_CURRENT_TEST is set so pytest/CI runs finish quickly.
- **Jobs & Internships Portal (/jobs, /internships):** Strict backend separation (job/apprenticeship vs internship), deterministic pagination, View details modal (JOB-03), automatic page-1 reset on filter/query changes, and dark-mode contrast overrides in frontend/src/pages/jobs-portal.css.
- **Colleges / Universities Search (/universities, /api/colleges):** Expanded q search matches name, city, district, university, and identifier across all 36 states/UTs.
- **Explore & Events (/explore, /events):** Default sort=latest, upcoming filter (period=upcoming), and deterministic pagination.
- **Investors (/investors):** 19 curated investor profiles with industry and stage metadata.

## Not Yet Completed / External Dependencies

- **Restricted Source Metadata (Compliant per SRS v4.1 HAC-02, NFR-05):** Missing dates, descriptions, and categories on Devfolio, Unstop, and Brabble intentionally remain null or unknown per approvals.json.
- **Email Reminders (workers.email_reminders):** Worker code is implemented, but outbound delivery stays disabled until external SMTP_HOST, SMTP_USER, and SMTP_PASS credentials are configured in Railway.
- **Signed-In & Mobile QA Retesting:** Authenticated account flows on staging (Login -> Save event -> Preferences) and mobile viewport walkthroughs remain pending QA/DevOps follow-up.

## Deploying Updates to Railway

Both services are configured with their root directories in Railway. From the repository root on an updated develop branch:

    git checkout develop
    git pull origin develop
    railway up --service Backend
    railway up --service Frontend

