#!/usr/bin/env node
/**
 * Recommendica AgentJS.
 *
 * A dependency-free CLI and small agent runtime that talks to Recommendica via
 * the MCP server. Commands:
 *
 *   node agentjs/agent.mjs tools
 *   node agentjs/agent.mjs health
 *   node agentjs/agent.mjs call list_projects '{}'
 *   node agentjs/agent.mjs search --query "hybrid retrieval" --project <uuid> --import
 *   node agentjs/agent.mjs research --project <uuid> --query "How does ...?"
 *   node agentjs/agent.mjs run "Create a project and search for RAG evaluation papers"
 *   node agentjs/agent.mjs docs prd
 *
 * `run` uses an OpenAI-compatible function-calling endpoint when configured:
 *   AGENTJS_API_KEY, AGENTJS_BASE_URL (default https://api.openai.com/v1),
 *   AGENTJS_MODEL (required), AGENTJS_MAX_STEPS (default 8).
 */

import { McpClient, toolText } from "./lib/mcp-client.mjs";

function usage() {
  process.stdout.write(`Recommendica AgentJS

Commands:
  tools                                  List MCP tools
  health                                 Check backend and platform health
  call <tool> [json]                     Call any MCP tool
  search --query <q> [--project <id>] [--import]
  research --project <id> --query <q>    Start and follow a research run
  docs <slug>                            Read an MCP documentation resource
  run <goal>                             Use an LLM with MCP tools (optional)

Environment:
  RECOMMENDICA_API_URL     default http://127.0.0.1:8056/api/v1
  RECOMMENDICA_API_TOKEN   required for authenticated tools
  AGENTJS_DEBUG=1          forward MCP stderr
  AGENTJS_API_KEY/BASE_URL/MODEL   enable the "run" command
`);
}

function parseOptions(argv) {
  const options = { _: [] };
  for (let index = 0; index < argv.length; index += 1) {
    const value = argv[index];
    if (value === "--import") {
      options.import = true;
    } else if (value.startsWith("--")) {
      const key = value.slice(2);
      const next = argv[index + 1];
      if (next === undefined || next.startsWith("--")) {
        options[key] = true;
      } else {
        options[key] = next;
        index += 1;
      }
    } else {
      options._.push(value);
    }
  }
  return options;
}

async function printToolResult(client, name, args) {
  const result = await client.callTool(name, args);
  const text = toolText(result);
  if (result.isError) {
    process.stderr.write(`${text}\n`);
    process.exitCode = 1;
  } else {
    process.stdout.write(`${text}\n`);
  }
  return result;
}

async function commandTools(client) {
  const tools = await client.listTools();
  for (const tool of tools) {
    process.stdout.write(`${tool.name}\n  ${tool.description}\n`);
  }
}

async function commandHealth(client) {
  const health = await client.callTool("recommendica_health", {});
  const platform = await client.callTool("recommendica_platform_health", {});
  process.stdout.write(`backend: ${toolText(health)}\n`);
  process.stdout.write(`platform: ${toolText(platform)}\n`);
}

async function commandSearch(client, options) {
  const query = options.query;
  if (!query) throw new Error("search requires --query");
  await printToolResult(client, "discovery_search", {
    query,
    project_id: options.project,
    import_to_library: options.import === true,
    limit: Number(options.limit) || 20,
  });
}

async function commandResearch(client, options) {
  if (!options.project || !options.query) {
    throw new Error("research requires --project and --query");
  }
  const started = await client.callTool("create_research_run", {
    project_id: options.project,
    query: options.query,
  });
  if (started.isError) {
    process.stderr.write(`${toolText(started)}\n`);
    process.exitCode = 1;
    return;
  }
  const created = JSON.parse(toolText(started));
  const runId = created.run?.id || created.run_id;
  if (!runId) throw new Error("The platform did not return a research run id.");
  process.stdout.write(`run ${runId} created (${created.run?.status || "queued"})\n`);

  const deadline = Date.now() + 180000;
  let run = null;
  while (Date.now() < deadline) {
    const response = await client.callTool("get_research_run", { run_id: runId });
    const text = toolText(response);
    if (response.isError) throw new Error(text);
    run = JSON.parse(text);
    process.stdout.write(`status: ${run.status}\n`);
    if (["completed", "failed", "cancelled"].includes(run.status)) break;
    await new Promise((resolve) => setTimeout(resolve, 2500));
  }
  if (!run) throw new Error("Research run did not return a status.");
  if (run.status === "failed") {
    process.stderr.write(`Research run failed: ${run.error || "unknown error"}\n`);
    process.exitCode = 1;
    return;
  }
  if (run.result_summary?.answer) {
    process.stdout.write(`\n${run.result_summary.answer}\n\n`);
  }
  const evidence = await client.callTool("get_research_evidence", { run_id: runId });
  const claims = JSON.parse(toolText(evidence)).claims || [];
  process.stdout.write(`Evidence claims: ${claims.length}\n`);
  for (const claim of claims.slice(0, 10)) {
    const source = claim.references?.[0];
    process.stdout.write(
      `- [${claim.status}] ${claim.claim_text.slice(0, 220)}${
        source ? ` (${source.paper_title || "source"} p.${source.page_number ?? "?"})` : ""
      }\n`,
    );
  }
}

async function commandDocs(client, slug) {
  const uri = `recommendica://docs/${slug || "status"}`;
  process.stdout.write(`${await client.readResource(uri)}\n`);
}

async function commandRun(client, goal) {
  const apiKey = process.env.AGENTJS_API_KEY;
  const model = process.env.AGENTJS_MODEL;
  if (!apiKey || !model) {
    throw new Error(
      "The agent loop needs AGENTJS_API_KEY and AGENTJS_MODEL (OpenAI-compatible function calling).",
    );
  }
  const baseUrl = (process.env.AGENTJS_BASE_URL || "https://api.openai.com/v1").replace(
    /\/+$/,
    "",
  );
  const maxSteps = Number(process.env.AGENTJS_MAX_STEPS) || 8;
  const tools = (await client.listTools()).map((tool) => ({
    type: "function",
    function: {
      name: tool.name,
      description: tool.description,
      parameters: tool.inputSchema,
    },
  }));
  const instructions = await client.readResource("recommendica://docs/status");
  const messages = [
    {
      role: "system",
      content:
        "You are an external research-engineering agent operating Recommendica through MCP. " +
        "Use tools rather than guessing. Never fabricate evidence, measurements, citations or " +
        "venue metadata. Prefer project-scoped operations. If a tool returns an error, explain " +
        "it and choose a safe corrective step. Important implementation status:\n\n" +
        instructions.slice(0, 6000),
    },
    { role: "user", content: goal },
  ];

  for (let step = 0; step < maxSteps; step += 1) {
    const response = await fetch(`${baseUrl}/chat/completions`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${apiKey}`,
      },
      body: JSON.stringify({ model, messages, tools, tool_choice: "auto" }),
    });
    const payload = await response.json().catch(() => null);
    if (!response.ok) {
      throw new Error(
        `LLM request failed (${response.status}): ${
          payload?.error?.message || JSON.stringify(payload).slice(0, 300)
        }`,
      );
    }
    const message = payload?.choices?.[0]?.message;
    if (!message) throw new Error("LLM returned no message.");
    messages.push(message);
    const calls = message.tool_calls || [];
    if (!calls.length) {
      process.stdout.write(`${message.content || ""}\n`);
      return;
    }
    for (const call of calls) {
      const name = call.function?.name;
      let args = {};
      try {
        args = JSON.parse(call.function?.arguments || "{}");
      } catch {
        args = {};
      }
      process.stdout.write(`\n[tool] ${name} ${JSON.stringify(args)}\n`);
      const result = await client.callTool(name, args);
      const text = toolText(result);
      process.stdout.write(`${text.slice(0, 1200)}\n`);
      messages.push({ role: "tool", tool_call_id: call.id, content: text });
    }
  }
  process.stderr.write("Agent reached the step limit without a final answer.\n");
  process.exitCode = 1;
}

async function main() {
  const [command, ...rest] = process.argv.slice(2);
  if (!command || command === "help" || command === "--help") {
    usage();
    return;
  }
  const options = parseOptions(rest);
  const client = new McpClient();
  try {
    await client.start();
    switch (command) {
      case "tools":
        await commandTools(client);
        break;
      case "health":
        await commandHealth(client);
        break;
      case "call": {
        const name = options._[0];
        if (!name) throw new Error("call requires a tool name");
        const raw = options._[1] || "{}";
        await printToolResult(client, name, JSON.parse(raw));
        break;
      }
      case "search":
        await commandSearch(client, options);
        break;
      case "research":
        await commandResearch(client, options);
        break;
      case "docs":
        await commandDocs(client, options._[0]);
        break;
      case "run":
        await commandRun(client, options._.join(" "));
        break;
      default:
        usage();
        process.exitCode = 1;
    }
  } finally {
    await client.close();
  }
}

main().catch((error) => {
  process.stderr.write(`agentjs: ${error instanceof Error ? error.message : error}\n`);
  process.exitCode = 1;
});