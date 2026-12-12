# Migration plan and backward compatibility

## 1. Principles

- Additive migrations only; no destructive volume operations.
- Existing `airecommender` APIs/models remain in place.
- New platform tables use new UUID-keyed models; no legacy table is renamed.
- Every migration is applied to a copy of realistic data before production.
- Roll back by reverting the release and restoring the pre-migration backup; forward-only schema
  changes are documented.

## 2. Existing deployment inventory

Preserved paths and behaviours:

- `POST /api/v1/prompt/`, `POST /api/v1/prompt/stream/`, `POST /api/v1/assistant/`
- `GET /api/v1/health/`, `GET /api/v1/health/ready/`, `GET /api/v1/stats/`
- `GET /api/v1/research/`, assets, donation config/checkout/webhook
- Adaptive, fast and deep modes; SSE; Stop Search; answer evaluation; arXiv fallback; Chroma
  recycling
- Research Academy course/lesson IDs and browser progress
- Write editor IndexedDB documents, LaTeX, bibliography and asset storage
- Desktop local paper storage and exports
- ChromaDB collection (`COLLECTION_NAME`) and existing embeddings
- MinIO assets and private storage configuration

## 3. Deployment steps

1. **Backup**
   - PostgreSQL dump or snapshot.
   - Copy `private_media` / object storage.
   - Snapshot ChromaDB data if it is used.
   - Save the current `.env.production` and Compose config.
2. **Install dependencies**
   ```sh
   cd backend && pip install -r requirements.txt
   cd ../frontend && npm ci && npm run build
   ```
3. **Apply migrations**
   ```sh
   cd backend
   python manage.py migrate
   ```
   This adds `rest_framework.authtoken` tables and `research_platform` tables. It does not alter
   `airecommender` tables.
4. **Seed the Academy**
   ```sh
   # from frontend/, regenerate the export after curriculum changes
   node --experimental-strip-types scripts/export-academy.mjs
   # from backend/
   python manage.py sync_academy
   ```
   Existing stable course/lesson IDs are preserved; re-running is idempotent.
5. **Venue catalogue**
   ```sh
   python manage.py seed_publication_venues
   ```
   Seed rows are unverified; administrators must verify before relying on them.
6. **Restart backend/frontend.** Existing routes and assets continue to work.
7. **Optional durable workers**
   - Set `CELERY_BROKER_URL=redis://redis:6379/0` and `CELERY_RESULT_BACKEND=redis://redis:6379/1`.
   - Start `docker compose --profile workers up -d`.
   - Without a broker, jobs use the bounded thread path; this is not durable across process
     restarts and is not recommended for production.
8. **Persist private media.** Compose defines a `private_media` volume mounted at
   `/app/private_media`; include it in backups.
9. **Schedule alerts** (cron or Celery beat):
   ```sh
   python manage.py run_search_alerts
   ```

## 4. Local development

- The deployment-owned `backend/db.sqlite3` may be read-only. Use a writable database:
  ```sh
  SQLITE_PATH=db.local.sqlite3 python manage.py migrate
  SQLITE_PATH=db.local.sqlite3 python manage.py runserver
  ```
  `SQLITE_PATH` accepts a relative path under `backend/` or an absolute path.
- Tests use a separate test database and a temporary media root:
  ```sh
  SQLITE_PATH=db.test.sqlite3 python manage.py test research_platform
  ```
- Frontend: `npm run dev`; the Vite proxy forwards `/api` to the backend.

## 5. Data migration and coexistence

- Legacy documents/papers in ChromaDB are **not** imported automatically. The new library is
  additive. An operator can import metadata via DOI/BibTeX and upload PDFs; embeddings are optional.
- Existing anonymous users continue to use search, courses and Write. Account creation is optional.
- Browser course progress can be merged into an account via
  `POST /api/v1/academy/progress/merge/`.
- Existing manuscript documents in browser storage can be imported into the new manuscript
  workspace through the classic Write editor export/import; no destructive migration is applied.
- Desktop remains local-first. The backend sync API is available; desktop integration uses the same
  resource identifiers and conflict envelopes.

## 6. Rollback

1. Stop new workers and web processes.
2. Restore the pre-migration database snapshot and private media copy.
3. Deploy the previous application release.
4. Restore the previous Compose configuration.
5. Verify legacy search, health, courses, Write and donations.

Do not drop `private_media`, `postgres_data` or ChromaDB volumes as a rollback shortcut.

## 7. Verification after migration

- `GET /api/v1/health/` and `/health/ready/` succeed.
- Legacy prompt/stream search still returns results and SSE.
- Existing course links and progress load.
- Existing Write documents and exports still work.
- New registration/login/me works.
- Project create, upload, ingestion and research run work.
- `python manage.py test research_platform` passes.
- Audit and job rows are created; private files are not reachable by public URL.