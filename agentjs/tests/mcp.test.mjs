import { after, before, test } from "node:test";
import assert from "node:assert/strict";
import http from "node:http";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { McpClient, toolText } from "../lib/mcp-client.mjs";

const execFileAsync = promisify(execFile);
const REPO_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const TOKEN = "test-token";

let apiServer;
let apiBase;
let client;

function json(response, status, payload) {
  const body = JSON.stringify(payload);
  response.writeHead(status, {
    "Content-Type": "application/json",
    "Content-Length": Buffer.byteLength(body),
  });
  response.end(body);
}

function authorized(request) {
  return request.headers.authorization === `Token ${TOKEN}`;
}

before(async () => {
  apiServer = http.createServer(async (request, response) => {
    const url = new URL(request.url, "http://127.0.0.1");
    if (request.method === "GET" && url.pathname === "/api/v1/health/") {
      return json(response, 200, { status: "ok" });
    }
    if (request.method === "GET" && url.pathname === "/api/v1/health/platform/") {
      return json(response, 200, {
        status: "ok",
        checks: { database: { ok: true }, private_storage: { ok: true } },
      });
    }
    if (url.pathname.startsWith("/api/v1/") && !authorized(request)) {
      return json(response, 401, { error: "Authentication credentials were not provided." });
    }
    if (request.method === "GET" && url.pathname === "/api/v1/projects/") {
      return json(response, 200, {
        count: 1,
        next: null,
        previous: null,
        results: [{ id: "project-1", title: "Retrieval research", status: "planning" }],
      });
    }
    if (request.method === "GET" && url.pathname === "/api/v1/auth/me/") {
      return json(response, 200, { id: 1, email: "agent@example.com", display_name: "Agent" });
    }
    if (request.method === "POST" && url.pathname === "/api/v1/discovery/search/") {
      return json(response, 200, {
        query: "retrieval",
        results: [{ title: "A paper", doi: "10.1/example", sources: [] }],
        provider_status: { openalex: { ok: true, count: 1 } },
        failed_providers: [],
        duplicate_count: 0,
      });
    }
    return json(response, 404, { error: "not found" });
  });
  await new Promise((resolve) => apiServer.listen(0, "127.0.0.1", resolve));
  const address = apiServer.address();
  apiBase = `http://127.0.0.1:${address.port}/api/v1`;
  client = new McpClient({
    env: {
      ...process.env,
      RECOMMENDICA_API_URL: apiBase,
      RECOMMENDICA_API_TOKEN: TOKEN,
    },
  });
  await client.start();
});

after(async () => {
  await client?.close();
  await new Promise((resolve) => apiServer.close(resolve));
});

test("MCP initialize negotiates tools, resources and prompts", async () => {
  assert.equal(client.initialized, true);
  assert.equal(client.serverInfo.name, "recommendica-mcp");
  const tools = await client.listTools();
  assert.ok(tools.some((tool) => tool.name === "discovery_search"));
  assert.ok(tools.every((tool) => tool.inputSchema.type === "object"));
  const resources = await client.listResources();
  assert.ok(resources.some((resource) => resource.uri === "recommendica://docs/prd"));
  const prompts = await client.listPrompts();
  assert.ok(prompts.some((prompt) => prompt.name === "recommendica-orient"));
});

test("public health tools work without authentication", async () => {
  const health = await client.callTool("recommendica_health", {});
  assert.equal(health.isError, undefined);
  assert.match(toolText(health), /"status": "ok"/);
  const platform = await client.callTool("recommendica_platform_health", {});
  assert.match(toolText(platform), /private_storage/);
});

test("authenticated tools call the Recommendica API", async () => {
  const projects = await client.callTool("list_projects", {});
  assert.equal(projects.isError, undefined);
  assert.match(toolText(projects), /Retrieval research/);
  const search = await client.callTool("discovery_search", {
    query: "retrieval",
    project_id: "project-1",
  });
  assert.match(toolText(search), /A paper/);
});

test("missing token produces an actionable tool error", async () => {
  const anonymous = new McpClient({
    env: { ...process.env, RECOMMENDICA_API_URL: apiBase, RECOMMENDICA_API_TOKEN: "" },
  });
  try {
    await anonymous.start();
    const result = await anonymous.callTool("list_projects", {});
    assert.equal(result.isError, true);
    assert.match(toolText(result), /RECOMMENDICA_API_TOKEN/);
  } finally {
    await anonymous.close();
  }
});

test("resources expose the project documentation", async () => {
  const text = await client.readResource("recommendica://docs/prd");
  assert.match(text, /Recommendica/);
  const status = await client.readResource("recommendica://docs/status");
  assert.match(status, /Implementation status/i);
  await assert.rejects(() => client.readResource("recommendica://docs/missing"), /Unknown resource/);
});

test("prompts render required arguments", async () => {
  const prompt = await client.getPrompt("recommendica-research", {
    project_id: "project-1",
    question: "Does retrieval help?",
  });
  assert.equal(prompt.messages[0].role, "user");
  assert.match(prompt.messages[0].content.text, /project-1/);
  assert.match(prompt.messages[0].content.text, /Does retrieval help\?/);
});

test("unknown tools are rejected", async () => {
  await assert.rejects(() => client.callTool("not_a_tool", {}), /Unknown tool/);
});

test("the AgentJS CLI can call MCP tools", async () => {
  const { stdout } = await execFileAsync(
    process.execPath,
    [path.join(REPO_ROOT, "agentjs", "agent.mjs"), "call", "list_projects", "{}"],
    {
      cwd: REPO_ROOT,
      env: {
        ...process.env,
        RECOMMENDICA_API_URL: apiBase,
        RECOMMENDICA_API_TOKEN: TOKEN,
      },
    },
  );
  assert.match(stdout, /Retrieval research/);
});