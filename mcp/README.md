# Recommendica MCP server

Start the server over stdio:

```sh
RECOMMENDICA_API_URL=http://127.0.0.1:8056/api/v1 \
RECOMMENDICA_API_TOKEN="…" \
node mcp/server.mjs
```

The repository-root `.mcp.json` registers it for Claude Code; the
`plugins/recommendica/` plugin adds a skill, status command and builder agent.
See `docs/MCP.md` for tools, resources, prompts and security.

Tests live in `agentjs/tests/`:

```sh
cd agentjs && npm test
```