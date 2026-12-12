/** Typed client for the Recommendica research-platform API. */

const TOKEN_KEY = "recommendica.api_token";

export class ApiError extends Error {
  status: number;
  data: unknown;

  constructor(message: string, status: number, data: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.data = data;
  }
}

export function getToken(): string | null {
  try {
    return window.localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setToken(token: string): void {
  try {
    window.localStorage.setItem(TOKEN_KEY, token);
  } catch {
    // Private mode: the in-memory session still works for this page load.
  }
}

export function clearToken(): void {
  try {
    window.localStorage.removeItem(TOKEN_KEY);
  } catch {
    // Ignore storage failures.
  }
}

function errorMessage(data: unknown, fallback: string): string {
  if (typeof data === "string" && data.trim()) return data;
  if (data && typeof data === "object") {
    const record = data as Record<string, unknown>;
    if (typeof record.error === "string") return record.error;
    if (typeof record.detail === "string") return record.detail;
    if (record.error && typeof record.error === "object") {
      return JSON.stringify(record.error);
    }
    const first = Object.entries(record)[0];
    if (first) return `${first[0]}: ${String(first[1])}`;
  }
  return fallback;
}

export async function api<T = unknown>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  const token = getToken();
  if (token) headers.set("Authorization", `Token ${token}`);
  if (init.body && !(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(path, { ...init, headers });
  if (response.status === 204) return undefined as T;
  const contentType = response.headers.get("content-type") || "";
  const data = contentType.includes("application/json")
    ? await response.json().catch(() => null)
    : await response.text();
  if (!response.ok) {
    if (response.status === 401 && token && !path.startsWith("/api/v1/auth/")) {
      window.dispatchEvent(new CustomEvent("recommendica:unauthorized"));
    }
    throw new ApiError(
      errorMessage(data, `Request failed (${response.status})`),
      response.status,
      data,
    );
  }
  return data as T;
}

export function post<T = unknown>(path: string, body: unknown): Promise<T> {
  return api<T>(path, { method: "POST", body: JSON.stringify(body) });
}

export function patch<T = unknown>(path: string, body: unknown): Promise<T> {
  return api<T>(path, { method: "PATCH", body: JSON.stringify(body) });
}

export function put<T = unknown>(path: string, body: unknown): Promise<T> {
  return api<T>(path, { method: "PUT", body: JSON.stringify(body) });
}

export function del<T = unknown>(path: string): Promise<T> {
  return api<T>(path, { method: "DELETE" });
}

export function upload<T = unknown>(path: string, form: FormData): Promise<T> {
  return api<T>(path, { method: "POST", body: form });
}

export interface SSEEvent {
  type: string;
  [key: string]: unknown;
}

/**
 * Read an SSE response with fetch so the Authorization header can be sent
 * (EventSource cannot set headers). Returns an abort function.
 */
export function readSSE(
  path: string,
  onEvent: (event: SSEEvent) => void,
  onError?: (error: Error) => void,
): () => void {
  const controller = new AbortController();
  const token = getToken();

  const run = async () => {
    let buffer = "";
    try {
      const response = await fetch(path, {
        headers: token ? { Authorization: `Token ${token}` } : {},
        signal: controller.signal,
      });
      if (!response.ok || !response.body) {
        throw new Error(`Stream failed (${response.status})`);
      }
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let eventType = "message";
      let dataLines: string[] = [];
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split(/\r?\n/);
        buffer = lines.pop() || "";
        for (const line of lines) {
          if (line.startsWith("event:")) {
            eventType = line.slice(6).trim();
          } else if (line.startsWith("data:")) {
            dataLines.push(line.slice(5).trim());
          } else if (line === "") {
            if (dataLines.length) {
              try {
                onEvent({ type: eventType, ...JSON.parse(dataLines.join("\n")) });
              } catch {
                onEvent({ type: eventType, raw: dataLines.join("\n") });
              }
            }
            eventType = "message";
            dataLines = [];
          }
        }
      }
    } catch (error) {
      if ((error as Error).name !== "AbortError") onError?.(error as Error);
    }
  };

  void run();
  return () => controller.abort();
}

export function downloadUrl(path: string): string {
  return path;
}

export function formatDate(value?: string | null): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

export function formatDateTime(value?: string | null): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}