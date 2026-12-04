import { NextRequest, NextResponse } from "next/server";
import {
  ACCESS_COOKIE,
  REFRESH_COOKIE,
  backendProxy,
  backendRefresh,
} from "@/lib/backend";

const COOKIE_OPTS = {
  httpOnly: true,
  sameSite: "lax" as const,
  path: "/",
  maxAge: 60 * 60 * 24 * 7,
  secure: process.env.NODE_ENV === "production",
};

/**
 * Generic authenticated proxy:  /api/proxy/<backend-path>
 *
 * Browser -> this handler (httpOnly cookie JWT) -> FastAPI.
 * Transparently refreshes an expired access token once, then retries.
 */
async function handle(req: NextRequest, path: string[]) {
  const url = new URL(req.url);
  const target = path.join("/");
  const query = url.searchParams.toString();
  const targetPath = query ? `${target}?${query}` : target;
  const method = req.method;
  const body = method === "GET" || method === "HEAD" ? undefined : await req.text();

  let token = req.cookies.get(ACCESS_COOKIE)?.value;
  const refresh = req.cookies.get(REFRESH_COOKIE)?.value;

  if (!token) {
    return NextResponse.json({ detail: "Not authenticated" }, { status: 401 });
  }

  let result = await backendProxy(targetPath, method, token, body);

  // access token expired -> rotate once via the refresh token, then retry
  if (result.status === 401 && refresh) {
    const rot = await backendRefresh(refresh);
    if (rot.ok && rot.data.access_token) {
      token = rot.data.access_token as string;
      result = await backendProxy(targetPath, method, token, body);
      const res = NextResponse.json(result.data, { status: result.status });
      res.cookies.set(ACCESS_COOKIE, token, COOKIE_OPTS);
      res.cookies.set(REFRESH_COOKIE, (rot.data.refresh_token as string) || "", COOKIE_OPTS);
      return res;
    }
    const res = NextResponse.json({ detail: "session expired" }, { status: 401 });
    res.cookies.set(ACCESS_COOKIE, "", { path: "/", maxAge: 0 });
    res.cookies.set(REFRESH_COOKIE, "", { path: "/", maxAge: 0 });
    return res;
  }

  return NextResponse.json(result.data, { status: result.status });
}

export async function GET(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  const { path } = await ctx.params;
  return handle(req, path);
}

export async function POST(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  const { path } = await ctx.params;
  return handle(req, path);
}

export async function PATCH(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  const { path } = await ctx.params;
  return handle(req, path);
}

export async function PUT(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  const { path } = await ctx.params;
  return handle(req, path);
}

export async function DELETE(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  const { path } = await ctx.params;
  return handle(req, path);
}
