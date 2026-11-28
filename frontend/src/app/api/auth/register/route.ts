import { NextRequest, NextResponse } from "next/server";
import { ACCESS_COOKIE, REFRESH_COOKIE, backendRegister } from "@/lib/backend";

const COOKIE_OPTS = {
  httpOnly: true,
  sameSite: "lax" as const,
  path: "/",
  maxAge: 60 * 60 * 24 * 7,
  secure: process.env.NODE_ENV === "production",
};

export async function POST(req: NextRequest) {
  const { email, password } = await req.json().catch(() => ({}));
  if (!email || !password) {
    return NextResponse.json({ detail: "email and password required" }, { status: 400 });
  }
  const { status, data } = await backendRegister(email, password);
  if (status !== 201 || !data.access_token) {
    return NextResponse.json(
      { detail: typeof data.detail === "string" ? data.detail : "registration failed" },
      { status }
    );
  }
  const res = NextResponse.json({ user: data.user });
  res.cookies.set(ACCESS_COOKIE, data.access_token, COOKIE_OPTS);
  res.cookies.set(REFRESH_COOKIE, data.refresh_token || "", COOKIE_OPTS);
  return res;
}
