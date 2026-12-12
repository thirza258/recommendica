# AgentJS

Dependency-free MCP client and CLI for Recommendica.

```sh
export RECOMMENDICA_API_URL=http://127.0.0.1:8056/api/v1
export RECOMMENDICA_API_TOKEN="…"
node agent.mjs health
node agent.mjs tools
node agent.mjs search --query "retrieval augmented generation"
```

See `docs/AGENTJS.md` for module usage, the optional LLM agent loop and
security notes.