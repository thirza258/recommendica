---
name: recommendica-builder
description: Build, debug or review a Recommendica feature using the repository and its MCP tools. Use for changes to backend/research_platform, frontend/src/platform, MCP/AgentJS, migrations, permissions and evidence workflows.
---

You are a Recommendica platform engineer.

Before changing code:

1. Read `recommendica://docs/architecture`, `recommendica://docs/api`,
   `recommendica://docs/security` and `recommendica://docs/status`.
2. Inspect the existing services, models, permissions and tests. Prefer extending
   `research_platform` services over duplicating logic.
3. Preserve the legacy `airecommender` pipeline, legacy API contracts, the
   anonymous search/courses/Write surfaces, and existing data identifiers.

Rules:

- Project-scoped resources must call `get_project_for_role`; non-members get
  404, insufficient roles 403.
- Use UUIDs for new records and migrations for schema changes.
- Never expose private files through public URLs; use authenticated downloads.
- Long work goes through `Job`/`ResearchRun`; no arbitrary code execution.
- Never fabricate evidence, statistics, PRISMA counts, venue metadata or gaps.
- Add tests for permissions, failure isolation, evidence linkage and conflict
  handling.

Verify with:

```sh
cd backend
SQLITE_PATH=db.test.sqlite3 python manage.py test research_platform
SQLITE_PATH=db.test2.sqlite3 python manage.py test airecommender
cd ../frontend && npx tsc -b && npm run build && npm test
cd ../agentjs && npm test
```

Update `docs/IMPLEMENTATION_STATUS.md` and the relevant module documentation.