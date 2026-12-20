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

// A page-level copy: some embeddings (a sandboxed preview iframe, a private
// window) refuse storage outright, and a thrown SecurityError inside
// `getToken` would break every request rather than one sign-in.
let memoryToken: string | null = null;

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage.getItem(TOKEN_KEY) ?? memoryToken;
  } catch {
    return memoryToken;
  }
}

export function setToken(token: string) {
  memoryToken = token;
  window.localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken() {
  memoryToken = null;
  try {
    window.localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* nothing to remove if the browser never let us write */
  }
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

type Options = {
  /** 401 is an answer to read, not a reason to send the browser to the door.
   * The sign-in screen uses this for its own post-login checks. */
  quiet?: boolean;
};

async function request(method: string, path: string, body?: unknown,
                        opts: Options = {}): Promise<any> {
  const headers: Record<string, string> = {};
  const token = getToken();
  if (token) headers["Authorization"] = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";

  const resp = await fetch(url(path), {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const text = await resp.text();
  const data = text ? JSON.parse(text) : null;

  // A 401 on a data call means the session is gone → back to the door, and
  // say which call and which refusal, so the door can explain itself.
  // A 401 from `/api/auth/*` is an *answer* — "wrong password", "send the
  // code" — and reloading the page on it wiped the form and the message,
  // which is why a wrong password looked like a broken login.
  if (resp.status === 401 && !opts.quiet && !path.startsWith("/api/auth/")
      && typeof window !== "undefined") {
    const detail = (data as any)?.detail;
    const why = typeof detail === "string" ? detail : detail?.reason ?? "";
    window.location.href =
      `/login?expired=${encodeURIComponent(path)}`
      + (why ? `&why=${encodeURIComponent(why)}` : "");
  }
  if (!resp.ok) throw new ApiError(resp.status, data ?? text);
  return data;
}

/* -- turning an error into something a person can read --------------------- */

/** FastAPI's 422 packs one entry per bad field: `loc` names the field, `msg`
 * says what is wrong. The forms show them under the right input. */
export function fieldErrors(err: unknown): Record<string, string> {
  const body: any = err instanceof ApiError ? err.detail : null;
  const detail = body?.detail ?? body;
  const out: Record<string, string> = {};
  if (!Array.isArray(detail)) return out;
  for (const item of detail) {
    const loc: unknown[] = Array.isArray(item?.loc) ? item.loc : [];
    const field = String(loc[loc.length - 1] ?? "");
    if (field && field !== "body") out[field] = humanize(String(item?.msg ?? "invalid"));
  }
  return out;
}

function humanize(msg: string): string {
  const atLeast = msg.match(/at least (\d+) characters?/i);
  if (atLeast) return `at least ${atLeast[1]} characters`;
  if (/valid email/i.test(msg)) return "that is not a valid email address";
  if (/field required/i.test(msg)) return "this is required";
  return msg.replace(/^String /, "").replace(/^value is /, "").toLowerCase();
}

/** One sentence for any failure: the rail's reason and remedy when the API
 * names them (§48.9), the field errors when it is a validation refusal, and
 * the plain detail otherwise — never a JSON blob. */
export function messageOf(err: unknown): string {
  if (err instanceof ApiError) {
    const rail = err.rejection;
    if (rail) return [rail.reason, rail.remedy].filter(Boolean).join(" — ");
    const fields = fieldErrors(err);
    const names = Object.keys(fields);
    if (names.length) return names.map((k) => `${k}: ${fields[k]}`).join("; ");
    if (err.status >= 500) {
      // the core's own traceback is not a sentence for a person; say what
      // happened to the request and leave the detail in the console
      return `the core failed on that request (${err.status}) — nothing was changed`;
    }
    const detail = (err.detail as any)?.detail ?? err.detail;
    if (typeof detail === "string") return detail;
    return err.message;
  }
  const e = err as Error;
  if (e?.name === "TypeError") return "the core is unreachable — is the API running?";
  return e?.message ?? String(err);
}

export const api = {
  get: (path: string, opts?: Options) => request("GET", path, undefined, opts),
  post: (path: string, body?: unknown, opts?: Options) => request("POST", path, body, opts),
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
