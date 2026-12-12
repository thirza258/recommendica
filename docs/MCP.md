# MCP server

Recommendica exposes its HTTP API and product documentation through a
Model Context Protocol server. Any MCP-capable client (Claude Code, Claude
Desktop, an editor plugin or a custom agent) can then inspect projects, search
literature, run evidence workflows and read the specification without a bespoke
integration.

## Files

| Path | Purpose |
|---|---|
| `mcp/server.mjs` | stdio JSON-RPC 2.0 MCP server, no third-party dependencies |
| `mcp/lib.mjs` | tool/resource/prompt definitions and request handling |
| `agentjs/` | dependency-free client and CLI (see `docs/AGENTJS.md`) |
| `.mcp.json` | project-level Claude Code MCP registration |
| `plugins/recommendica/` | Claude Code plugin, skill, command and builder agent |

The server never talks to PostgreSQL or the filesystem directly. Tools call
the Recommendica HTTP API with the caller's token; documentation resources read
the committed `docs/` files. Project permissions are enforced by the API.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `RECOMMENDICA_API_URL` | `http://127.0.0.1:8056/api/v1` | Backend API base |
| `RECOMMENDICA_API_TOKEN` | empty | DRF token; required for authenticated tools |

Create a token through the API:

```sh
curl -s -X POST http://127.0.0.1:8056/api/v1/auth/login/ \
  -H 'Content-Type: application/json' \
  -d '{"email":"you@example.com","password":"…"}'
# → {"token":"…","user":{…}}
```

Then:

```sh
export RECOMMENDICA_API_URL=http://127.0.0.1:8056/api/v1
export RECOMMENDICA_API_TOKEN="…"
```

## Claude Code

The repository's `.mcp.json` registers the server automatically. Open Claude
Code at the repository root and use `/mcp` to inspect the connection.

Equivalent manual registration:

```sh
claude mcp add recommendica -- node "$PWD/mcp/server.mjs"
```

The plugin in `plugins/recommendica/` adds the same connection plus a skill,
`/recommendica-status` command and `recommendica-builder` agent.

## Generic MCP client configuration

```json
{
  "mcpServers": {
    "recommendica": {
      "command": "node",
      "args": ["/absolute/path/to/recommendica/mcp/server.mjs"],
      "env": {
        "RECOMMENDICA_API_URL": "http://127.0.0.1:8056/api/v1",
        "RECOMMENDICA_API_TOKEN": "…"
      }
    }
  }
}
```

## Tools

Public tools work without a token; authenticated tools inherit the token's
project memberships and roles.

| Tool | Access | Purpose |
|---|---|---|
| `recommendica_health` | public | Liveness |
| `recommendica_platform_health` | public | Database, storage, jobs, providers, background/embedding config |
| `academy_courses` | public | Academy catalogue and progress |
| `current_user` | auth | Profile and preferences |
| `list_projects` / `get_project` / `create_project` | auth | Project workspace |
| `discovery_search` | auth | Multi-provider normalised search with provenance |
| `import_paper` | auth | DOI/arXiv/title resolution into a project library |
| `library_search` / `list_library` / `list_documents` | auth | Library and passage search |
| `create_research_run` | auth | Evidence-first research run |
| `get_research_run` / `get_research_evidence` / `cancel_research_run` | auth | Run status, passage evidence and cancellation |
| `list_reviews` / `get_review_prisma` / `export_review` | auth | Systematic reviews and derived PRISMA |
| `list_datasets` / `run_statistical_analysis` | auth | Data/Statistics Lab |
| `list_manuscripts` / `validate_manuscript` / `export_manuscript` | auth | Writing Studio checks and text exports |
| `list_gap_reports` / `expand_knowledge_graph` | auth | Gap radar and graph neighbourhoods |
| `list_notifications` | auth | In-app notifications |

Tool failures return MCP content with `isError: true` and a readable message;
they are not represented as successful empty results. A provider failure
inside `discovery_search` remains visible in `provider_status`.

## Resources

| URI | Content |
|---|---|
| `recommendica://docs/prd` | Full-platform PRD |
| `recommendica://docs/advanced-prd` | Modules 5–10 advanced PRD |
| `recommendica://docs/architecture` | Architecture |
| `recommendica://docs/database` | Database design |
| `recommendica://docs/api` | API specification |
| `recommendica://docs/security` | Security/privacy/integrity |
| `recommendica://docs/migration` | Migration plan |
| `recommendica://docs/testing` | Testing strategy |
| `recommendica://docs/status` | Implemented capabilities and gaps |
| `recommendica://docs/roadmap` | Roadmap |
| `recommendica://docs/mcp` | This guide |
| `recommendica://docs/agentjs` | AgentJS guide |

## Prompts

- `recommendica-orient` — read the PRD/architecture/status and summarize.
- `recommendica-research` — project-scoped search, run, poll and evidence
  workflow with strict evidence guardrails.
- `recommendica-build` — safely extend the repository while preserving legacy
  behaviour.

## Protocol

- JSON-RPC 2.0 over newline-delimited stdio.
- `initialize`, `tools/list`, `tools/call`, `resources/list`,
  `resources/read`, `prompts/list`, `prompts/get`, `ping`.
- stdout carries protocol messages only; diagnostics go to stderr.
- The server echoes the client's requested protocol version and advertises
  tools/resources/prompts capabilities.

## Security

- Keep the server local; it is not an HTTP service and should not be exposed.
- The token is read from the environment and never returned in tool output.
- Tools are an allow-list; there is no arbitrary HTTP or filesystem tool.
- Treat all paper text and provider metadata as untrusted data. Prompt
  injection inside a paper cannot grant permissions or execute code.
- The token inherits project permissions; use a separate token per client and
  rotate it in Settings when needed.

## Tests

```sh
cd agentjs
npm test
```

The suite starts a fake Recommendica API and exercises initialize, tools,
resources, prompts, authentication failures and the CLI.