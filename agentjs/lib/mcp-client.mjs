/**
 * Minimal, dependency-free MCP stdio client for Node/AgentJS.
 *
 * Spawns the Recommendica MCP server, performs the initialize handshake and
 * exposes request/tool/resource/prompt helpers. It is suitable for CLI agents,
 * editor integrations and plugin hosts.
 */

import { spawn } from "node:child_process";
import { createInterface } from "node:readline";
import path from "node:path";
import { fileURLToPath } from "node:url";

const MODULE_DIR = path.dirname(fileURLToPath(import.meta.url));
export const REPO_ROOT = path.resolve(MODULE_DIR, "..", "..");
export const DEFAULT_SERVER = path.resolve(REPO_ROOT, "mcp", "server.mjs");

const PROTOCOL_VERSION = "2024-11-05";

export class McpClient {
  constructor({
    command = process.execPath,
    args = [DEFAULT_SERVER],
    cwd = REPO_ROOT,
    env = process.env,
    requestTimeoutMs = 60000,
  } = {}) {
    this.command = command;
    this.args = args;
    this.cwd = cwd;
    this.env = { ...env };
    this.requestTimeoutMs = requestTimeoutMs;
    this.pending = new Map();
    this.nextId = 1;
    this.process = null;
    this.stderr = "";
    this.initialized = false;
  }

  async start() {
    if (this.process) return this.initialized;
    this.process = spawn(this.command, this.args, {
      cwd: this.cwd,
      env: this.env,
      stdio: ["pipe", "pipe", "pipe"],
    });
    this.process.stderr.on("data", (chunk) => {
      const text = chunk.toString();
      this.stderr += text;
      if (this.stderr.length > 16000) this.stderr = this.stderr.slice(-16000);
      if (this.env.AGENTJS_DEBUG === "1") process.stderr.write(text);
    });
    this.process.on("exit", (code) => {
      for (const { reject, timer } of this.pending.values()) {
        clearTimeout(timer);
        reject(new Error(`MCP server exited with code ${code}. ${this.stderr.slice(-500)}`));
      }
      this.pending.clear();
      this.process = null;
      this.initialized = false;
    });
    const lines = createInterface({ input: this.process.stdout, crlfDelay: Infinity });
    lines.on("line", (line) => this._onLine(line));
    await this.initialize();
    return this.initialized;
  }

  _onLine(line) {
    if (!line.trim()) return;
    let message;
    try {
      message = JSON.parse(line);
    } catch {
      if (this.env.AGENTJS_DEBUG === "1") process.stderr.write(`[agentjs] bad MCP line: ${line}\n`);
      return;
    }
    if (message.id === undefined || message.id === null) return;
    const pending = this.pending.get(message.id);
    if (!pending) return;
    clearTimeout(pending.timer);
    this.pending.delete(message.id);
    if (message.error) {
      pending.reject(
        new Error(
          `${message.error.message || "MCP error"}${
            message.error.data ? ` (${JSON.stringify(message.error.data)})` : ""
          }`,
        ),
      );
    } else {
      pending.resolve(message.result);
    }
  }

  request(method, params = {}) {
    if (!this.process) throw new Error("MCP client is not started.");
    const id = this.nextId++;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        reject(new Error(`MCP request timed out: ${method}`));
      }, this.requestTimeoutMs);
      this.pending.set(id, { resolve, reject, timer });
      this.process.stdin.write(`${JSON.stringify({ jsonrpc: "2.0", id, method, params })}\n`);
    });
  }

  notify(method, params = {}) {
    if (!this.process) throw new Error("MCP client is not started.");
    this.process.stdin.write(`${JSON.stringify({ jsonrpc: "2.0", method, params })}\n`);
  }

  async initialize() {
    const result = await this.request("initialize", {
      protocolVersion: PROTOCOL_VERSION,
      capabilities: {},
      clientInfo: { name: "recommendica-agentjs", version: "0.1.0" },
    });
    this.serverInfo = result.serverInfo;
    this.instructions = result.instructions || "";
    this.notify("notifications/initialized", {});
    this.initialized = true;
    return result;
  }

  async listTools() {
    return (await this.request("tools/list", {})).tools;
  }

  async callTool(name, args = {}) {
    return this.request("tools/call", { name, arguments: args });
  }

  async listResources() {
    return (await this.request("resources/list", {})).resources;
  }

  async readResource(uri) {
    const result = await this.request("resources/read", { uri });
    return result.contents?.[0]?.text ?? "";
  }

  async listPrompts() {
    return (await this.request("prompts/list", {})).prompts;
  }

  async getPrompt(name, args = {}) {
    return this.request("prompts/get", { name, arguments: args });
  }

  async close() {
    for (const { reject, timer } of this.pending.values()) {
      clearTimeout(timer);
      reject(new Error("MCP client closed"));
    }
    this.pending.clear();
    if (this.process) {
      this.process.stdin.end();
      this.process.kill();
      this.process = null;
    }
    this.initialized = false;
  }
}

export function toolText(result) {
  if (!result || !Array.isArray(result.content)) return "";
  return result.content
    .filter((item) => item.type === "text")
    .map((item) => item.text)
    .join("\n");
}

export async function withClient(fn, options) {
  const client = new McpClient(options);
  try {
    await client.start();
    return await fn(client);
  } finally {
    await client.close();
  }
}