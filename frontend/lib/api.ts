"use client";

/**
 * The terminal's one API client (§29): same-origin (D43), bearer token in
 * localStorage, and every error surfaced with its shape — §48.9's rule
 * that a rejection names its rail, its reason, and its remedy.
 */

const TOKEN_KEY = "emporion.token";

/**
 * The API base (§29, D43): same-origin through the edge by default; set
 * NEXT_PUBLIC_API_URL (e.g. http://localhost:8000) to bind the terminal
 * to the API's own port directly — the API is its own service, and any
 * other consumer can do the same through the documented OpenAPI surface.
 */
const API_BASE = (process.env.NEXT_PUBLIC_API_URL ?? "").replace(/\/$/, "");

function url(path: string): string {
  return path.startsWith("http") ? path : API_BASE + path;
}

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string) {
  window.localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken() {
  window.localStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  status: number;
  detail: any;

  constructor(status: number, detail: any) {
    super(typeof detail === "string" ? detail : JSON.stringify(detail));
    this.status = status;
    this.detail = detail;
  }

  /** §48.9's rejection catalog: rail / reason / remedy, when present. */
  get rejection(): { rail: string; reason: string; remedy: string } | null {
    const d = this.detail?.detail ?? this.detail;
    if (d && typeof d === "object" && d.rail) {
      return { rail: d.rail, reason: d.reason ?? "", remedy: d.remedy ?? "" };
    }
    return null;
  }
}

async function request(method: string, path: string, body?: unknown): Promise<any> {
  const headers: Record<string, string> = {};
  const token = getToken();
  if (token) headers["Authorization"] = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";

  const resp = await fetch(url(path), {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (resp.status === 401 && typeof window !== "undefined") {
    window.location.href = "/login";
    throw new ApiError(401, "unauthenticated");
  }
  const text = await resp.text();
  const data = text ? JSON.parse(text) : null;
  if (!resp.ok) throw new ApiError(resp.status, data ?? text);
  return data;
}

export const api = {
  get: (path: string) => request("GET", path),
  post: (path: string, body?: unknown) => request("POST", path, body),
  patch: (path: string, body?: unknown) => request("PATCH", path, body),
  delete: (path: string) => request("DELETE", path),
};

/** Subscribe to an SSE stream with the bearer header (EventSource cannot
 * send headers, so this reads text/event-stream by hand). Returns an
 * unsubscriber. */
export function stream(
  path: string,
  onEvent: (payload: any) => void,
): () => void {
  const controller = new AbortController();
  const token = getToken();
  (async () => {
    try {
      const resp = await fetch(url(path), {
        headers: {
          Accept: "text/event-stream",
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        signal: controller.signal,
      });
      if (!resp.ok || !resp.body) throw new Error(`stream ${resp.status}`);
      const reader = resp.body.getReader();
      const decoder = new TextDecoder();
      let buf = "";
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        let at: number;
        while ((at = buf.indexOf("\n\n")) >= 0) {
          const chunk = buf.slice(0, at);
          buf = buf.slice(at + 2);
          for (const line of chunk.split("\n")) {
            if (line.startsWith("data:")) {
              const raw = line.slice(5).trim();
              try {
                onEvent(JSON.parse(raw));
              } catch {
                onEvent(raw);
              }
            }
          }
        }
      }
    } catch {
      /* aborted or the server went away; callers own the retry policy */
    }
  })();
  return () => controller.abort();
}
