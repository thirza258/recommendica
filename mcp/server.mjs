#!/usr/bin/env node
/**
 * Recommendica MCP stdio server.
 *
 * MCP uses newline-delimited JSON-RPC 2.0 on stdio. stdout carries protocol
 * messages only; diagnostics go to stderr so a client cannot be corrupted by
 * logs.
 */

import { createInterface } from "node:readline";
import { handleMessage, SERVER_NAME, SERVER_VERSION, API_URL } from "./lib.mjs";

process.stderr.write(
  `[${SERVER_NAME}] v${SERVER_VERSION} ready; API ${API_URL}; token ${
    process.env.RECOMMENDICA_API_TOKEN ? "configured" : "not configured"
  }\n`,
);

const input = createInterface({ input: process.stdin, crlfDelay: Infinity });

input.on("line", async (line) => {
  const trimmed = line.trim();
  if (!trimmed) return;
  let message;
  try {
    message = JSON.parse(trimmed);
  } catch (error) {
    process.stdout.write(
      `${JSON.stringify({
        jsonrpc: "2.0",
        id: null,
        error: { code: -32700, message: `Parse error: ${error.message}` },
      })}\n`,
    );
    return;
  }
  try {
    const response = await handleMessage(message);
    if (response !== null && response !== undefined) {
      process.stdout.write(`${JSON.stringify(response)}\n`);
    }
  } catch (error) {
    process.stdout.write(
      `${JSON.stringify({
        jsonrpc: "2.0",
        id: message?.id ?? null,
        error: {
          code: -32603,
          message: `Internal error: ${error instanceof Error ? error.message : error}`,
        },
      })}\n`,
    );
  }
});

input.on("close", () => process.exit(0));