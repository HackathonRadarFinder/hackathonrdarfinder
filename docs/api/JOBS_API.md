# Jobs & Internships API (JOB-01, JOB-02, JOB-03)

Routes are served unprefixed (like `/events`) and under `/api/v1`. Swagger: `/docs`.

| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/jobs` | public | Active jobs, apprenticeships, entry-level roles |
| GET | `/jobs/{id}` | public | Active job detail (404 once expired/closed) |
| GET | `/jobs/archive`, `/jobs/archive/{id}` | public | Expired/closed history |
| GET | `/internships`, `/internships/{id}` | public | Same, internships only |
| GET | `/internships/archive`, `/internships/archive/{id}` | public | Internship history |
| POST | `/admin/jobs` | source_manager / administrator | Idempotent create-or-update used by collectors (201 created, 200 updated) |
| POST | `/admin/jobs/{id}/close` | source_manager / administrator | Mark closed at the source (idempotent) |

## List query parameters (all combine with AND)
`role` (title substring) · `skills` (repeat or comma list) · `skills_match=any|all` · `remote_mode=remote|hybrid|onsite` ·
`location` (substring of location or country) · `country` · `employer` (name substring) · `employer_id` ·
`posted_within_days` (1-365) **or** `posted_after=YYYY-MM-DD` · `fresher_only` (default `true`) ·
`sort=posted_desc|posted_asc|expiring_soon|title` · `page` (>=1) · `page_size` (1-100, default 20).
`/jobs` also accepts `job_type=job|apprenticeship|entry_level`; archive endpoints accept `reason=closed|expired`.
Unknown parameters return 422.

Response: `{message, data: [...], total, page, page_size}`; detail: `{message, data}`; errors use the existing
`{code, message, details, request_id, timestamp}` envelope. Every record carries `source`, `last_checked_at`,
`application_url` (external link; nothing is applied for in-portal) and `unknown_fields` (values the source did not
publish are `null`, never guessed). Datetimes are UTC with a `Z` suffix.

## Business rules
* **14-day window (JOB-02):** `visible_until = min(first_published_at + 14 days, closing_date)`. A listing is active while
  `status = open AND visible_until > now`, evaluated on every query, so expiry needs no sweeper. Everything else is the
  archive. `first_published_at` is set on first ingestion and never reset by re-collection.
* **Fresher focus (JOB-01):** internships/apprenticeships qualify; others are excluded when `seniority` is senior/lead/executive,
  `experience_min_years > 1`, or (seniority unknown) the title contains senior/sr/principal/director/VP/head of —
  unless `fresher_exception=true`. `fresher_only=false` returns everything.
* **Deduplication (JOB-02):** employer + `requisition_id`, then `canonical_url` (tracking params/fragment/trailing slash
  ignored), then employer + title + location among still-active listings (a repost after expiry becomes a new listing).
* Re-collection refreshes `last_checked_at`; omitted fields never erase known data; `skills`, when supplied, replace the set.

## Database
Migration `f1a2b3c4d5e6_jobs_and_internships` (down_revision `e0f1a2b3c4d5`) adds `employers`, `jobs`, `job_skills`.
Apply: `alembic upgrade head` · Roll back: `alembic downgrade e0f1a2b3c4d5`.

## Assumptions
Integer IDs and naive-UTC datetimes follow existing tables. Detail for an expired id is 404 on the active route and served by
`/archive/{id}`. Closing a listing does not reopen on re-collection. `/admin/jobs` is added so collectors (and Postman)
can load data; the hourly scheduler itself belongs to the data-collection workstream and calls `ingest_listing()`.

## Not in scope / limitations
Bookmarks, user alerts, frontend screens, source adapters and the hourly scheduler (other JOB-02/03 workstreams); API rate
limiting; PostgreSQL run of the migration (verified on SQLite only).

## Postman
Import `jobs.postman_collection.json`; set `baseUrl` and `token` (a source_manager/administrator access token) variables.
