/**
 * Recommendica MCP server library.
 *
 * Implements the Model Context Protocol over stdio without third-party
 * dependencies. It exposes the live Recommendica HTTP API as MCP tools and the
 * project's specification/architecture documents as MCP resources, so external
 * agents can talk to the platform and understand how to build on it.
 *
 * Environment:
 *   RECOMMENDICA_API_URL    default http://127.0.0.1:8056/api/v1
 *   RECOMMENDICA_API_TOKEN  DRF token for authenticated tools
 */

import { readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

export const SERVER_NAME = "recommendica-mcp";
export const SERVER_VERSION = "0.1.0";
export const PROTOCOL_VERSION = "2024-11-05";

const MODULE_DIR = path.dirname(fileURLToPath(import.meta.url));
export const REPO_ROOT = path.resolve(MODULE_DIR, "..");

export const API_URL = (
  process.env.RECOMMENDICA_API_URL || "http://127.0.0.1:8056/api/v1"
).replace(/\/+$/, "");
export const API_TOKEN = process.env.RECOMMENDICA_API_TOKEN || "";

class ApiError extends Error {
  constructor(message, status = 0, payload = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.payload = payload;
  }
}

function withQuery(endpoint, query) {
  if (!query) return endpoint;
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value === undefined || value === null || value === "") continue;
    if (Array.isArray(value)) {
      for (const item of value) params.append(key, String(item));
    } else {
      params.set(key, String(value));
    }
  }
  const serialized = params.toString();
  return serialized ? `${endpoint}${endpoint.includes("?") ? "&" : "?"}${serialized}` : endpoint;
}

export async function apiRequest(
  endpoint,
  { method = "GET", query = null, body = undefined, auth = true } = {},
) {
  const url = `${API_URL}${withQuery(endpoint, query)}`;
  const headers = { Accept: "application/json" };
  if (auth && API_TOKEN) headers.Authorization = `Token ${API_TOKEN}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let response;
  try {
    response = await fetch(url, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (error) {
    throw new ApiError(
      `Cannot reach Recommendica at ${API_URL}: ${error instanceof Error ? error.message : error}`,
    );
  }
  const text = await response.text();
  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = text;
    }
  }
  if (!response.ok) {
    if (response.status === 401) {
      throw new ApiError(
        "Authentication required. Set RECOMMENDICA_API_TOKEN to a valid DRF token " +
          "(POST /api/v1/auth/token/ while logged in).",
        401,
        data,
      );
    }
    const message =
      data && typeof data === "object" && typeof data.error === "string"
        ? data.error
        : `Recommendica API returned HTTP ${response.status}`;
    throw new ApiError(message, response.status, data);
  }
  return data;
}

const str = (description) => ({ type: "string", description });
const int = (description) => ({ type: "integer", description });

function objectSchema(properties, required = []) {
  return {
    type: "object",
    properties,
    required,
    additionalProperties: false,
  };
}

function requireString(args, key) {
  const value = args?.[key];
  if (typeof value !== "string" || !value.trim()) {
    throw new Error(`Missing required string argument: ${key}`);
  }
  return value.trim();
}

function optionalString(args, key) {
  const value = args?.[key];
  return typeof value === "string" && value.trim() ? value.trim() : undefined;
}

function optionalId(args, key) {
  return optionalString(args, key);
}

export const TOOLS = [
  {
    name: "recommendica_health",
    description: "Check public liveness of the Recommendica backend.",
    inputSchema: objectSchema({}),
    async handler() {
      return apiRequest("/health/", { auth: false });
    },
  },
  {
    name: "recommendica_platform_health",
    description:
      "Check platform readiness: database, private storage, job backlog, research providers, background mode and embedding configuration.",
    inputSchema: objectSchema({}),
    async handler() {
      return apiRequest("/health/platform/", { auth: false });
    },
  },
  {
    name: "current_user",
    description: "Return the authenticated researcher's profile and preferences.",
    inputSchema: objectSchema({}),
    async handler() {
      return apiRequest("/auth/me/");
    },
  },
  {
    name: "list_projects",
    description: "List the research projects visible to the authenticated researcher.",
    inputSchema: objectSchema({
      archived: {
        type: "boolean",
        description: "Include only archived projects when true, active projects when false.",
      },
      q: str("Optional title/description/domain substring."),
      page_size: int("Page size, max 200 (default 100)."),
    }),
    async handler(args) {
      return apiRequest("/projects/", {
        query: {
          archived:
            args?.archived === true ? 1 : args?.archived === false ? 0 : undefined,
          q: optionalString(args, "q"),
          page_size: Math.min(Number(args?.page_size) || 100, 200),
        },
      });
    },
  },
  {
    name: "get_project",
    description: "Read one research project by UUID.",
    inputSchema: objectSchema({ project_id: str("Project UUID.") }, ["project_id"]),
    async handler(args) {
      return apiRequest(`/projects/${encodeURIComponent(requireString(args, "project_id"))}/`);
    },
  },
  {
    name: "create_project",
    description: "Create a persistent research project in the authenticated workspace.",
    inputSchema: objectSchema(
      {
        title: str("Project title."),
        description: str("Optional description."),
        research_domain: str("Optional research domain."),
        objectives: str("Optional objectives."),
        keywords: {
          type: "array",
          items: { type: "string" },
          description: "Optional keywords.",
        },
      },
      ["title"],
    ),
    async handler(args) {
      return apiRequest("/projects/", {
        method: "POST",
        body: {
          title: requireString(args, "title"),
          description: optionalString(args, "description") || "",
          research_domain: optionalString(args, "research_domain") || "",
          objectives: optionalString(args, "objectives") || "",
          keywords: Array.isArray(args?.keywords) ? args.keywords : [],
        },
      });
    },
  },
  {
    name: "discovery_search",
    description:
      "Search arXiv, OpenAlex, Crossref, Semantic Scholar, PubMed, CORE and DOAJ through the unified discovery engine. Returns normalised, deduplicated results with provider provenance.",
    inputSchema: objectSchema(
      {
        query: str("Search query."),
        providers: {
          type: "array",
          items: { type: "string" },
          description: "Optional provider names.",
        },
        filters: {
          type: "object",
          description:
            "Optional filters: year_from, year_to, publication_type, open_access, min_citations, language.",
        },
        limit: int("Results per provider, default 20, max 50."),
        project_id: str("Optional project to record the search against."),
        import_to_library: {
          type: "boolean",
          description: "Import results into the project library (requires project_id + editor role).",
        },
      },
      ["query"],
    ),
    async handler(args) {
      return apiRequest("/discovery/search/", {
        method: "POST",
        body: {
          query: requireString(args, "query"),
          providers: Array.isArray(args?.providers) ? args.providers : undefined,
          filters: args?.filters && typeof args.filters === "object" ? args.filters : {},
          limit: Math.min(Number(args?.limit) || 20, 50),
          project_id: optionalId(args, "project_id"),
          import_to_library: args?.import_to_library === true,
        },
      });
    },
  },
  {
    name: "import_paper",
    description:
      "Resolve a DOI, arXiv id or title through the provider registry and add it to a project library.",
    inputSchema: objectSchema(
      {
        identifier: str("DOI, arXiv id or title."),
        project_id: str("Project UUID to import into."),
        provider: str("Optional provider override."),
      },
      ["identifier", "project_id"],
    ),
    async handler(args) {
      return apiRequest("/discovery/papers/import/", {
        method: "POST",
        body: {
          identifier: requireString(args, "identifier"),
          project_id: requireString(args, "project_id"),
          provider: optionalString(args, "provider") || undefined,
        },
      });
    },
  },
  {
    name: "library_search",
    description: "Search indexed passages in the private research library.",
    inputSchema: objectSchema(
      {
        q: str("Passage search query."),
        project_id: str("Optional project UUID."),
      },
      ["q"],
    ),
    async handler(args) {
      return apiRequest("/library/search/", {
        query: { q: requireString(args, "q"), project_id: optionalId(args, "project_id") },
      });
    },
  },
  {
    name: "list_library",
    description: "List library records for the authenticated researcher.",
    inputSchema: objectSchema({
      project_id: str("Optional project UUID."),
      q: str("Optional title/abstract/DOI filter."),
    }),
    async handler(args) {
      return apiRequest("/library/", {
        query: { project_id: optionalId(args, "project_id"), q: optionalString(args, "q") },
      });
    },
  },
  {
    name: "list_documents",
    description: "List ingested PDFs/documents and their processing status.",
    inputSchema: objectSchema({ project_id: str("Optional project UUID.") }),
    async handler(args) {
      return apiRequest("/library/documents/", {
        query: { project_id: optionalId(args, "project_id") },
      });
    },
  },
  {
    name: "create_research_run",
    description:
      "Start an evidence-first AI research run over a project's indexed passages. Returns a run id, stream URL and status URL.",
    inputSchema: objectSchema(
      {
        project_id: str("Project UUID."),
        query: str("Research question."),
        conversation_id: str("Optional existing conversation UUID."),
      },
      ["project_id", "query"],
    ),
    async handler(args) {
      const projectId = requireString(args, "project_id");
      return apiRequest(
        `/projects/${encodeURIComponent(projectId)}/research-runs/`,
        {
          method: "POST",
          body: {
            query: requireString(args, "query"),
            conversation_id: optionalId(args, "conversation_id"),
          },
        },
      );
    },
  },
  {
    name: "get_research_run",
    description: "Read a research run's status, plan, agent executions and result summary.",
    inputSchema: objectSchema({ run_id: str("Research run UUID.") }, ["run_id"]),
    async handler(args) {
      return apiRequest(`/research-runs/${encodeURIComponent(requireString(args, "run_id"))}/`);
    },
  },
  {
    name: "get_research_evidence",
    description: "Read passage-level evidence claims and references for a research run.",
    inputSchema: objectSchema({ run_id: str("Research run UUID.") }, ["run_id"]),
    async handler(args) {
      return apiRequest(
        `/research-runs/${encodeURIComponent(requireString(args, "run_id"))}/evidence/`,
      );
    },
  },
  {
    name: "cancel_research_run",
    description: "Request cancellation of a queued or running research run.",
    inputSchema: objectSchema({ run_id: str("Research run UUID.") }, ["run_id"]),
    async handler(args) {
      return apiRequest(
        `/research-runs/${encodeURIComponent(requireString(args, "run_id"))}/cancel/`,
        { method: "POST", body: {} },
      );
    },
  },
  {
    name: "list_reviews",
    description: "List systematic literature reviews, optionally for one project.",
    inputSchema: objectSchema({ project_id: str("Optional project UUID.") }),
    async handler(args) {
      return apiRequest("/reviews/", {
        query: { project_id: optionalId(args, "project_id"), page_size: 100 },
      });
    },
  },
  {
    name: "get_review_prisma",
    description: "Derive PRISMA 2020 counts from recorded searches and screening decisions.",
    inputSchema: objectSchema({ review_id: str("Review UUID.") }, ["review_id"]),
    async handler(args) {
      return apiRequest(`/reviews/${encodeURIComponent(requireString(args, "review_id"))}/prisma/`);
    },
  },
  {
    name: "export_review",
    description: "Export a review as JSON or CSV text.",
    inputSchema: objectSchema(
      {
        review_id: str("Review UUID."),
        format: { type: "string", enum: ["json", "csv"], description: "Export format." },
      },
      ["review_id"],
    ),
    async handler(args) {
      return apiRequest(
        `/reviews/${encodeURIComponent(requireString(args, "review_id"))}/export/`,
        { query: { format: args?.format === "csv" ? "csv" : "json" } },
      );
    },
  },
  {
    name: "list_datasets",
    description: "List project datasets and their versions.",
    inputSchema: objectSchema({ project_id: str("Optional project UUID.") }),
    async handler(args) {
      return apiRequest("/datasets/", {
        query: { project_id: optionalId(args, "project_id"), page_size: 100 },
      });
    },
  },
  {
    name: "run_statistical_analysis",
    description:
      "Run a validated statistical analysis on a dataset version. Assumptions, warnings and interpretation limits are returned with the result.",
    inputSchema: objectSchema(
      {
        dataset_version_id: str("Dataset version UUID."),
        analysis_type: {
          type: "string",
          description:
            "descriptive, frequency, correlation, ttest, anova, chi_square, nonparametric, normality, confidence_interval, linear_regression, logistic_regression or power.",
        },
        variables: { type: "object", description: "Analysis variable mapping." },
        configuration: { type: "object", description: "Analysis configuration." },
      },
      ["dataset_version_id", "analysis_type"],
    ),
    async handler(args) {
      return apiRequest("/analyses/", {
        method: "POST",
        body: {
          dataset_version_id: requireString(args, "dataset_version_id"),
          analysis_type: requireString(args, "analysis_type"),
          variables: args?.variables && typeof args.variables === "object" ? args.variables : {},
          configuration:
            args?.configuration && typeof args.configuration === "object"
              ? args.configuration
              : {},
        },
      });
    },
  },
  {
    name: "list_manuscripts",
    description: "List manuscripts and their current versions.",
    inputSchema: objectSchema({ project_id: str("Optional project UUID.") }),
    async handler(args) {
      return apiRequest("/manuscripts/", {
        query: { project_id: optionalId(args, "project_id"), page_size: 100 },
      });
    },
  },
  {
    name: "validate_manuscript",
    description:
      "Run manuscript checks: sections, citations, DOI format, cross-references, numbering, word limits and evidence coverage.",
    inputSchema: objectSchema({ manuscript_id: str("Manuscript UUID.") }, ["manuscript_id"]),
    async handler(args) {
      return apiRequest(
        `/manuscripts/${encodeURIComponent(requireString(args, "manuscript_id"))}/validate/`,
        { method: "POST", body: {} },
      );
    },
  },
  {
    name: "export_manuscript",
    description:
      "Export a manuscript as text (markdown, latex, bibtex or html). Binary formats remain in the web/desktop UI.",
    inputSchema: objectSchema(
      {
        manuscript_id: str("Manuscript UUID."),
        format: {
          type: "string",
          enum: ["markdown", "latex", "bibtex", "html"],
          description: "Text export format.",
        },
      },
      ["manuscript_id"],
    ),
    async handler(args) {
      const format = ["markdown", "latex", "bibtex", "html"].includes(args?.format)
        ? args.format
        : "markdown";
      return apiRequest(
        `/manuscripts/${encodeURIComponent(requireString(args, "manuscript_id"))}/export/`,
        { query: { format } },
      );
    },
  },
  {
    name: "list_gap_reports",
    description: "List evidence-backed research-gap reports for a project.",
    inputSchema: objectSchema({ project_id: str("Project UUID.") }, ["project_id"]),
    async handler(args) {
      return apiRequest(
        `/projects/${encodeURIComponent(requireString(args, "project_id"))}/gaps/`,
      );
    },
  },
  {
    name: "expand_knowledge_graph",
    description: "Expand one neighbourhood of a project's knowledge graph with provenance.",
    inputSchema: objectSchema(
      {
        project_id: str("Project UUID."),
        entity_id: str("Optional central entity UUID."),
        relation_type: str("Optional relation type filter."),
        entity_type: str("Optional entity type filter."),
        limit: int("Maximum relations, default 60."),
      },
      ["project_id"],
    ),
    async handler(args) {
      return apiRequest(
        `/projects/${encodeURIComponent(requireString(args, "project_id"))}/graph/`,
        {
          query: {
            entity_id: optionalId(args, "entity_id"),
            relation_type: optionalString(args, "relation_type"),
            entity_type: optionalString(args, "entity_type"),
            limit: Math.min(Number(args?.limit) || 60, 200),
          },
        },
      );
    },
  },
  {
    name: "academy_courses",
    description: "List the Research Academy catalogue and the caller's progress.",
    inputSchema: objectSchema({}),
    async handler() {
      // The endpoint is public; sending the token also adds this researcher's progress.
      return apiRequest("/academy/courses/");
    },
  },
  {
    name: "list_notifications",
    description: "List in-app notifications for the authenticated researcher.",
    inputSchema: objectSchema({ unread: { type: "boolean", description: "Only unread." } }),
    async handler(args) {
      return apiRequest("/notifications/", {
        query: { unread: args?.unread === true ? 1 : undefined, page_size: 100 },
      });
    },
  },
];

const TOOL_MAP = new Map(TOOLS.map((tool) => [tool.name, tool]));

const DOC_RESOURCES = [
  ["prd", "Product requirements", "docs/PRD.md"],
  ["advanced-prd", "Advanced modules 5-10 PRD", "docs/ADVANCED_PRD.md"],
  ["architecture", "Architecture and module map", "docs/ARCHITECTURE.md"],
  ["database", "Database design", "docs/DATABASE_DESIGN.md"],
  ["api", "API specification", "docs/API_SPECIFICATION.md"],
  ["security", "Security and research integrity", "docs/SECURITY.md"],
  ["migration", "Migration and compatibility plan", "docs/MIGRATION_PLAN.md"],
  ["testing", "Testing strategy", "docs/TESTING_STRATEGY.md"],
  ["status", "Implementation status and gaps", "docs/IMPLEMENTATION_STATUS.md"],
  ["roadmap", "Implementation roadmap", "docs/IMPLEMENTATION_ROADMAP.md"],
  ["mcp", "MCP server guide", "docs/MCP.md"],
  ["agentjs", "AgentJS guide", "docs/AGENTJS.md"],
];

const RESOURCE_MAP = new Map();
for (const [slug, name, relativePath] of DOC_RESOURCES) {
  RESOURCE_MAP.set(`recommendica://docs/${slug}`, {
    uri: `recommendica://docs/${slug}`,
    name,
    description: `Recommendica documentation: ${name}.`,
    mimeType: "text/markdown",
    path: path.resolve(REPO_ROOT, relativePath),
  });
}

export const RESOURCES = [...RESOURCE_MAP.values()].map(({ path: _path, ...resource }) => resource);

export const PROMPTS = [
  {
    name: "recommendica-orient",
    title: "Orient in Recommendica",
    description:
      "Read the platform's PRD, architecture and implementation status, then summarize what exists and what is still missing.",
    arguments: [],
    messages: [
      {
        role: "user",
        content: {
          type: "text",
          text:
            "You are working with Recommendica, an evidence-first research platform. Read the " +
            "MCP resources recommendica://docs/prd, recommendica://docs/architecture, " +
            "recommendica://docs/advanced-prd and recommendica://docs/status. Then summarize: " +
            "the architecture, implemented modules, key gaps, and the safest next step. Do not " +
            "assume a documented feature is implemented; verify against the status/resource text.",
        },
      },
    ],
  },
  {
    name: "recommendica-research",
    title: "Run a project research workflow",
    description:
      "Guide an external agent through a project-scoped evidence search and research run.",
    arguments: [
      { name: "project_id", description: "Project UUID.", required: true },
      { name: "question", description: "Research question.", required: true },
    ],
    messages: [
      {
        role: "user",
        content: {
          type: "text",
          text:
            "Using the Recommendica MCP tools: inspect project {project_id}, list its library and " +
            "documents, start a research run for the question \"{question}\", poll " +
            "get_research_run until it reaches a terminal status, then read get_research_evidence. " +
            "Report only claims supported by the returned passages; explicitly label unsupported " +
            "or pending claims and include page-level source references. Do not invent evidence.",
        },
      },
    ],
  },
  {
    name: "recommendica-build",
    title: "Build an extension safely",
    description:
      "Instructions for an external coding agent extending Recommendica without breaking the legacy platform.",
    arguments: [],
    messages: [
      {
        role: "user",
        content: {
          type: "text",
          text:
            "You are extending Recommendica. Read recommendica://docs/architecture, " +
            "recommendica://docs/api and recommendica://docs/status first. Preserve the legacy " +
            "airecommender pipeline and API contracts. Add project-scoped endpoints and " +
            "permission checks through research_platform services. Use UUIDs and migrations for " +
            "new models. Never trust client-supplied project ids; use get_project_for_role. Add " +
            "tests and update docs. Never fabricate evidence, PRISMA counts or venue metadata. " +
            "Verify with the platform and legacy test suites before claiming completion.",
        },
      },
    ],
  },
];

export const PROMPT_MAP = new Map(PROMPTS.map((prompt) => [prompt.name, prompt]));

function jsonRpcError(id, code, message, data = undefined) {
  return {
    jsonrpc: "2.0",
    id: id ?? null,
    error: { code, message, ...(data === undefined ? {} : { data }) },
  };
}

function renderPrompt(prompt, args = {}) {
  return {
    description: prompt.description,
    messages: prompt.messages.map((message) => ({
      role: message.role,
      content: {
        type: "text",
        text: message.content.text
          .replaceAll("{project_id}", args.project_id || "<project_id>")
          .replaceAll("{question}", args.question || "<question>"),
      },
    })),
  };
}

export async function readResource(uri) {
  const resource = RESOURCE_MAP.get(uri);
  if (!resource) throw new Error(`Unknown resource: ${uri}`);
  const text = await readFile(resource.path, "utf8");
  return {
    contents: [{ uri: resource.uri, mimeType: resource.mimeType, text }],
  };
}

export async function handleMessage(message) {
  if (!message || message.jsonrpc !== "2.0" || typeof message.method !== "string") {
    return jsonRpcError(message?.id, -32600, "Invalid Request");
  }
  const hasId = Object.prototype.hasOwnProperty.call(message, "id");
  const id = message.id;
  const params = message.params || {};

  if (!hasId) {
    // Notifications (initialized, cancelled, exit) receive no response.
    return null;
  }

  switch (message.method) {
    case "initialize":
      return {
        jsonrpc: "2.0",
        id,
        result: {
          protocolVersion: params.protocolVersion || PROTOCOL_VERSION,
          capabilities: {
            tools: { listChanged: false },
            resources: { subscribe: false, listChanged: false },
            prompts: { listChanged: false },
          },
          serverInfo: { name: SERVER_NAME, version: SERVER_VERSION },
          instructions:
            "Recommendica research platform. Read recommendica://docs/* for the PRD, API and " +
            "status. Authenticated tools require RECOMMENDICA_API_TOKEN. Never present AI " +
            "judgments as scientific facts; inspect passage evidence and label uncertainty.",
        },
      };
    case "ping":
      return { jsonrpc: "2.0", id, result: {} };
    case "tools/list":
      return {
        jsonrpc: "2.0",
        id,
        result: {
          tools: TOOLS.map(({ handler: _handler, ...tool }) => tool),
        },
      };
    case "tools/call": {
      const name = params.name;
      const tool = TOOL_MAP.get(name);
      if (!tool) return jsonRpcError(id, -32602, `Unknown tool: ${name}`);
      try {
        const result = await tool.handler(params.arguments || {});
        return {
          jsonrpc: "2.0",
          id,
          result: {
            content: [
              {
                type: "text",
                text:
                  typeof result === "string"
                    ? result
                    : JSON.stringify(result, null, 2),
              },
            ],
          },
        };
      } catch (error) {
        return {
          jsonrpc: "2.0",
          id,
          result: {
            content: [
              {
                type: "text",
                text: `Error: ${error instanceof Error ? error.message : String(error)}`,
              },
            ],
            isError: true,
          },
        };
      }
    }
    case "resources/list":
      return { jsonrpc: "2.0", id, result: { resources: RESOURCES } };
    case "resources/read": {
      try {
        return { jsonrpc: "2.0", id, result: await readResource(params.uri) };
      } catch (error) {
        return jsonRpcError(id, -32602, error instanceof Error ? error.message : String(error));
      }
    }
    case "prompts/list":
      return {
        jsonrpc: "2.0",
        id,
        result: {
          prompts: PROMPTS.map(({ messages: _messages, ...prompt }) => prompt),
        },
      };
    case "prompts/get": {
      const prompt = PROMPT_MAP.get(params.name);
      if (!prompt) return jsonRpcError(id, -32602, `Unknown prompt: ${params.name}`);
      return { jsonrpc: "2.0", id, result: renderPrompt(prompt, params.arguments || {}) };
    }
    case "logging/setLevel":
    case "shutdown":
      return { jsonrpc: "2.0", id, result: {} };
    default:
      return jsonRpcError(id, -32601, `Method not found: ${message.method}`);
  }
}