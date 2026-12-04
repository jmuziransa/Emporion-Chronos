/**
 * Backend connection helpers (server-side only).
 *
 * The browser NEVER sees JWTs: they live in httpOnly cookies set by the
 * auth route handlers, and every data call is proxied server-side to the
 * FastAPI backend (same security decision as the original trading-bot plan).
 */
export const BACKEND_URL =
  process.env.BACKEND_URL || process.env.NEXT_PUBLIC_BACKEND_URL || "http://localhost:8000";

export const ACCESS_COOKIE = "ec_at";
export const REFRESH_COOKIE = "ec_rt";

export interface BackendUser {
  id: string;
  email: string;
  role: string;
  created_at: string;
}

async function backendFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const res = await fetch(`${BACKEND_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init.headers || {}),
    },
    cache: "no-store",
  });
  return res;
}

export async function backendLogin(email: string, password: string): Promise<{
  ok: boolean;
  status: number;
  data: { access_token?: string; refresh_token?: string; user?: BackendUser; detail?: string };
}> {
  const res = await backendFetch("/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  return { ok: res.ok, status: res.status, data: await res.json() };
}

export async function backendRegister(email: string, password: string) {
  const res = await backendFetch("/auth/register", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  return { ok: res.ok, status: res.status, data: await res.json() };
}

export async function backendRefresh(refreshToken: string) {
  const res = await backendFetch("/auth/refresh", {
    method: "POST",
    body: JSON.stringify({ refresh_token: refreshToken }),
  });
  return { ok: res.ok, status: res.status, data: await res.json() };
}

/** Server-side proxy call with the caller's access token. */
export async function backendProxy(
  path: string,
  method: string,
  accessToken: string,
  body?: string
): Promise<{ status: number; data: unknown }> {
  const res = await fetch(`${BACKEND_URL}/${path.replace(/^\//, "")}`, {
    method,
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${accessToken}`,
    },
    body: method === "GET" || method === "HEAD" ? undefined : body,
    cache: "no-store",
  });
  let data: unknown = null;
  const text = await res.text();
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { detail: text };
  }
  return { status: res.status, data };
}
