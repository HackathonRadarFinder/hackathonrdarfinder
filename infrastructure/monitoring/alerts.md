# Alerts and coverage

The discovery worker sends a sanitized webhook notification after a failed
pass when `MAINTAINER_ALERT_WEBHOOK_URL` is configured. The Render Cron service
requires this HTTPS setting; webhook delivery itself must be verified by the
operator.

Monitor `/api/v1/health` or `/ready` for a 503. These probes report database
availability and the most recent discovery run; readiness enforces worker
freshness when `WORKER_FRESHNESS_REQUIRED=true`. The Render web service uses
`/ready` as its health check.

The example Prometheus ConfigMap includes RadarEndpointUnavailable and
RadarProbeExporterUnavailable rules, but requires externally managed
Prometheus, a blackbox exporter, and tested Alertmanager routing. Database
readiness, application 5xx rate, restarts, CPU/memory pressure, and backup
freshness still require that external monitoring stack and are not represented
as active alerts here.
