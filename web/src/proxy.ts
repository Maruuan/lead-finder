import { NextResponse, type NextRequest } from "next/server";

/**
 * Optimistic gate only (cookie presence). Real validation happens in requireUser()
 * on every page/action and in authed() on every API route — per Next.js guidance,
 * Proxy is not a full authorization layer.
 */
const PUBLIC = [/^\/login$/, /^\/api\/health$/, /^\/api\/webhooks\/apify$/];

export function proxy(req: NextRequest) {
  const { pathname } = req.nextUrl;
  if (PUBLIC.some((re) => re.test(pathname))) return NextResponse.next();
  if (req.cookies.has("igl_session")) return NextResponse.next();
  if (pathname.startsWith("/api/")) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  const url = req.nextUrl.clone();
  url.pathname = "/login";
  url.search = "";
  return NextResponse.redirect(url);
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico|robots.txt).*)"],
};
