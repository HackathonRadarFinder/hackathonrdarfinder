# Render and Cloudflare Deployment

`render.yaml` defines the backend web service and an independent hourly
discovery Cron service. Both use the backend Docker image and Supabase
PostgreSQL; the cron command runs without a browser session or API request.
Render runs Alembic migrations before deploying the web service and checks
`/ready` for backend health.

Configure `DATABASE_URL` on both Render services with the Supabase PostgreSQL
URL and `sslmode=require`. Set `SECRET_KEY` on both services. The Cron service
also requires `MAINTAINER_ALERT_WEBHOOK_URL`, an HTTPS webhook endpoint; alerts
contain only the worker name, safe error codes, and timestamp. Set
`DISCOVERY_ENABLED=true` and review each source's recorded permission and run
interval before enabling live collection.

Create a Cloudflare Pages project with the repository's `frontend` directory
as its root, `npm run build` as its build command, and `dist` as its output
directory. Set the Pages Function environment variable `RENDER_BACKEND_URL` to
the HTTPS origin of the Render web service. The `/api/*` Pages Function proxies
API requests to that origin while other paths remain static SPA routes.

The release configuration is declarative, but external DNS, Supabase
credentials, Render webhook delivery, and live Cloudflare routing still require
operator setup and cannot be verified by the offline repository checks.