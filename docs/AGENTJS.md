# AgentJS

`agentjs/` is a dependency-free Node.js client, CLI and optional LLM agent
runtime for the Recommendica MCP server. It lets plugins, skills, editors and
external agents operate the platform without reimplementing its business rules.

## Install / run

No `npm install` is required; only Node.js 20+.

```sh
cd agentjs
node agent.mjs tools
node agent.mjs health
```

Or from the repository root:

```sh
node agentjs/agent.mjs health
```

Set the connection:

```sh
export RECOMMENDICA_API_URL=http://127.0.0.1:8056/api/v1
export RECOMMENDICA_API_TOKEN="…"
```

## CLI

```sh
node agentjs/agent.mjs tools
node agentjs/agent.mjs call list_projects '{}'
node agentjs/agent.mjs call get_project '{"project_id":"<uuid>"}'

node agentjs/agent.mjs search --query "hybrid retrieval" \
  --project <uuid> --import

node agentjs/agent.mjs research --project <uuid> \
  --query "How does retrieval augmentation affect multi-hop accuracy?"

node agentjs/agent.mjs docs prd
node agentjs/agent.mjs docs status
```

`research` creates a run, polls its status, prints the answer and shows the
first evidence claims with their paper/page references. It does not upgrade an
unsupported or partial claim into a fact.

## As a module

```js
import { withClient, toolText } from "./agentjs/lib/mcp-client.mjs";

const summary = await withClient(async (client) => {
  const projects = await client.callTool("list_projects", {});
  return toolText(projects);
});
```

The client performs the MCP initialize handshake, sends
`notifications/initialized`, and exposes:

- `listTools()`, `callTool(name, args)`
- `listResources()`, `readResource(uri)`
- `listPrompts()`, `getPrompt(name, args)`
- `close()`

It fails with a readable error if the server exits, a request times out
(default 60s) or a JSON-RPC error is returned.

## LLM agent loop (optional)

`run` uses an OpenAI-compatible function-calling endpoint. The MCP tool
schemas are passed directly as tools, so the model can only act through the
same allow-list a human would use.

```sh
export AGENTJS_API_KEY="…"
export AGENTJS_MODEL="…"
export AGENTJS_BASE_URL="https://openrouter.ai/api/v1"   # or another compatible API
node agentjs/agent.mjs run "Create a project for RAG evaluation, search for recent papers, and summarize the evidence"
```

Optional: `AGENTJS_MAX_STEPS` (default 8), `AGENTJS_DEBUG=1` to forward MCP
stderr.

The system prompt includes the implementation-status resource and forbids
fabricated evidence, statistics, citations and venue metrics. Tool results are
returned to the model as data.

## Plugin and skill

- Repository skill: `.claude/skills/recommendica-platform/SKILL.md`.
- Plugin: `plugins/recommendica/` (MCP server registration, skill,
  `/recommendica-status` command and `recommendica-builder` agent).

Agents can therefore discover Recommendica, read its specification through MCP
resources, operate it through tools, and follow the same guardrails while
changing the repository.

## Tests

```sh
cd agentjs && npm test
```

Eight tests cover the initialize handshake, tools, resources, prompts,
authentication failures, unknown tools and the CLI against a fake API.