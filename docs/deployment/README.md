# Deployment

## Default stack

```sh
cp .env.example .env.production   # review every value
docker compose --env-file .env.production up -d --build
```

Services: `backend` (Django/gunicorn), `db` (PostgreSQL 16), `frontend` (nginx). The existing
`backend_static`, `postgres_data` and new `private_media` volumes persist data.

## Research platform environment

| Variable | Purpose |
|---|---|
| `PLATFORM_MEDIA_ROOT` | Private document/dataset/export storage |
| `PLATFORM_MAX_DOCUMENT_BYTES` / `PLATFORM_MAX_DATASET_BYTES` | Upload limits |
| `PLATFORM_STORAGE_QUOTA_BYTES` | Per-user private-document quota (0 disables) |
| `PLATFORM_EAGER_JOBS` | `False` in production |
| `CELERY_BROKER_URL` / `CELERY_RESULT_BACKEND` | Durable workers; empty = thread fallback |
| `PLATFORM_EMBEDDING_PROVIDER` | `none` or `ollama` |
| `PLATFORM_EMBEDDING_MODEL`, `OLLAMA_EMBEDDING_URL` | Optional passage embeddings |
| `PLATFORM_RESEARCH_LLM_ENABLED` | Optional LLM polish over extractive evidence |
| `PLATFORM_REQUIRE_EMAIL_VERIFICATION` | Require verified email before login |
| `PLATFORM_FRONTEND_URL` | Links in verification/reset/invitation emails |
| `EMAIL_*`, `PLATFORM_EMAIL_FROM` | SMTP delivery; console backend is development-only |
| `OPENALEX_MAILTO`, `CROSSREF_MAILTO` | Polite provider identification |
| `SEMANTIC_SCHOLAR_API_KEY`, `CORE_API_KEY`, `DOAJ_API_KEY`, `PUBMED_API_KEY` | Optional provider keys |
| `PLATFORM_NOTEBOOK_EXECUTION_ENABLED` | Must stay false without an isolated runtime |

## Durable workers

```sh
# .env.production
CELERY_BROKER_URL=redis://redis:6379/0
CELERY_RESULT_BACKEND=redis://redis:6379/1

docker compose --env-file .env.production --profile workers up -d
```

Run the alert scheduler from cron or Celery beat:

```sh
docker compose exec backend python manage.py run_search_alerts
```

## Migrations and seeding

```sh
docker compose exec backend python manage.py migrate
docker compose exec backend python manage.py sync_academy
docker compose exec backend python manage.py seed_publication_venues   # unverified seed data
```

## Health and readiness

- Liveness: `GET /api/v1/health/`
- Readiness: `GET /api/v1/health/ready/` (database and configured dependencies)
- Worker health: check Celery/Redis monitoring; the new platform does not add a worker health
  endpoint yet.

## Backups

- PostgreSQL: schedule dumps/PITR; test restoration.
- `private_media`: snapshot/versioning; test restoration.
- ChromaDB and MinIO: keep existing backup procedures.
- Configuration/secrets: encrypted backup outside the repository.

## Notes

- The frontend nginx proxies `/api/`; no nginx route serves private media.
- Do not use `docker compose down -v` as a migration or rollback strategy.
- `SQLITE_PATH` is a local-development convenience; production uses PostgreSQL.