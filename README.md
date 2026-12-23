# Hackathon Radar Finder

React/Vite frontend, FastAPI backend, and PostgreSQL 16 platform for hackathon discovery, college directory search, jobs & internships, curated investor profiles, saved events, and explainable recommendations.

## Live Production (Railway)

- **URL:** https://frontend-production-b0c70db6.up.railway.app
- **Architecture:** 3-service Railway Free-tier deployment (`Frontend`, `Backend`, and private `Postgres` via `postgres.railway.internal`).
- **Health check:** `GET /api/ready` (`{"status":"ready","database":"connected","migrations":"current"}`)
- **Analytics snapshot:** `GET /api/analytics/summary`

### Verified Live Snapshot (December 23, 2026)

| Metric | Live Value |
| :--- | :--- |
| Total Hackathons (`308` live, `153` upcoming) | `313` |
| Indexed Colleges (AISHE/UGC) | `70,542` |
| Active Jobs & Internships (14-day window) | `267` (`114` jobs + `153` internships) |
| Curated Investor Profiles | `19` |
| Last Automated Jobs Ingest | `2026-12-23T08:33:10Z` (hourly `lifespan` loop in `backend/app/main.py`) |

## Completed & Deployed

- **Railway Deployment:** Both `Frontend` and `Backend` services are deployed and online, connected to private `Postgres` with current Alembic migrations.
- **Automated Jobs Ingestion:** Hourly in-app `lifespan` ingestion loop runs inside `backend/app/main.py` and skips startup when `PYTEST_CURRENT_TEST` is set so pytest/CI runs finish quickly.
- **Jobs & Internships Portal (`/jobs`, `/internships`):** Strict backend separation (`job`/`apprenticeship` vs `internship`), deterministic pagination, click-to-open **View details** modal (`JOB-03`), automatic page-1 reset when filters or queries change, and dark-mode color-contrast overrides in `frontend/src/pages/jobs-portal.css`.
- **Colleges / Universities Search (`/universities`, `/api/colleges`):** Expanded `q` search matches `name`, `city`, `district`, `university`, and `identifier` across all 36 states/UTs.
- **Explore & Events (`/explore`, `/events`):** Default `sort=latest`, upcoming filter (`period=upcoming`), and deterministic pagination.
- **Investors (`/investors`):** 19 curated investor profiles with industry and stage metadata.

## Not Yet Completed / External Dependencies

- **Restricted Source Metadata (Compliant per SRS v4.1 `HAC-02`, `NFR-05`):** Missing dates, descriptions, and categories on `Devfolio`, `Unstop`, and `Brabble` intentionally remain `null` or `"unknown"` per `approvals.json`.
- **Email Reminders (`workers.email_reminders`):** Worker code is implemented, but outbound delivery remains disabled until external `SMTP_HOST`, `SMTP_USER`, and `SMTP_PASS` credentials are configured in Railway.
- **Signed-In & Mobile QA Retesting:** Authenticated account flows on staging (`Login` -> `Save event` -> `Preferences`) and mobile viewport walkthroughs remain pending QA/DevOps follow-up.

## Local Development

Use Python 3.12 (or 3.11), Node 24, and Docker Desktop:

    Copy-Item backend/.env.example backend/.env
    # Set independent local secrets and matching PostgreSQL credentials in backend/.env
    docker compose -p hackathonradarfinder up -d --build

- **Frontend:** http://127.0.0.1:5173
- **API Docs:** http://127.0.0.1:8000/docs
- **Proxied Readiness:** http://127.0.0.1:5173/api/ready

For an existing installation, preserve `backend/.env` and the PostgreSQL volume. Back up before migrations; do not run volume reset commands.

### Running Tests

    # Backend tests
    cd backend
    pytest

    # Frontend build
    cd frontend
    npm run build

## Deploying Updates to Railway

Both services are configured with their root directories in Railway. From the repository root (`hackathonrdarfinder`) on an updated `develop` branch:

    git checkout develop
    git pull origin develop
    railway up --service Backend
    railway up --service Frontend

## Documentation

- [Documentation Index](docs/README.md)
- [SRS Gap Analysis (historical v1.0 baseline + Dec 2026 note)](docs/SRS-GAP-ANALYSIS.md)
- [Fly.io Production Runbook (superseded by Railway)](docs/FLY_PRODUCTION.md)
