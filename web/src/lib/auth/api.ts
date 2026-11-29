import "server-only";
import { NextResponse, type NextRequest } from "next/server";
import { SESSION_COOKIE, validateSessionToken, type SessionUser } from "@/lib/auth/session";
import { sameOrigin } from "@/lib/auth/request";

type Ctx<P> = { params: Promise<P> };
type Handler<P> = (req: NextRequest, ctx: Ctx<P> & { user: SessionUser }) => Promise<Response>;

const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);

/**
 * Wrap EVERY non-public API route handler with this.
 * Validates the session (not just cookie presence) and enforces same-origin on mutations.
 * A unit test fails if a route under src/app/api is not wrapped (see routes-protected.test.ts).
 */
export function authed<P = Record<string, string>>(handler: Handler<P>) {
  return async (req: NextRequest, ctx: Ctx<P>): Promise<Response> => {
    const user = await validateSessionToken(req.cookies.get(SESSION_COOKIE)?.value);
    if (!user) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
    if (!SAFE_METHODS.has(req.method) && !sameOrigin(req.headers)) {
      return NextResponse.json({ error: "bad origin" }, { status: 403 });
    }
    return handler(req, { ...ctx, user });
  };
}
