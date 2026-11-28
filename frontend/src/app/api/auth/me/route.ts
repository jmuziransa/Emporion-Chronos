import { NextRequest, NextResponse } from "next/server";
import {
  ACCESS_COOKIE,
  BACKEND_URL,
  BackendUser,
} from "@/lib/backend";

/** GET /api/auth/me — resolves the current session from the httpOnly cookie. */
export async function GET(req: NextRequest) {
  const token = req.cookies.get(ACCESS_COOKIE)?.value;
  if (!token) return NextResponse.json({ user: null }, { status: 200 });

  const res = await fetch(`${BACKEND_URL}/auth/me`, {
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
  });
  if (!res.ok) return NextResponse.json({ user: null }, { status: 200 });
  const user = (await res.json()) as BackendUser;
  return NextResponse.json({ user });
}
