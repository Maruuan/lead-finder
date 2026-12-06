import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { describe, expect, it } from "vitest";

/**
 * Guard rail: every page/API route must be protected. Public routes are an explicit allowlist.
 * If you add a public route, add it here on purpose.
 */
const APP = join(import.meta.dirname, "../../app");
const PUBLIC_API = new Set(["api/health/route.ts", "api/webhooks/apify/route.ts"]);
const PUBLIC_PAGES = new Set(["login/page.tsx"]);

function walk(dir: string): string[] {
  return readdirSync(dir).flatMap((n) => {
    const p = join(dir, n);
    return statSync(p).isDirectory() ? walk(p) : [p];
  });
}
const files = walk(APP).map((f) => relative(APP, f).split("\\").join("/"));

describe("route protection", () => {
  it("every API route handler is wrapped in authed()", () => {
    const routes = files.filter((f) => f.startsWith("api/") && f.endsWith("route.ts") && !PUBLIC_API.has(f));
    expect(routes.length).toBeGreaterThan(0);
    for (const f of routes) {
      const src = readFileSync(join(APP, f), "utf8");
      const exported = [...src.matchAll(/export\s+(?:async\s+function|const)\s+(GET|POST|PUT|PATCH|DELETE)\b/g)];
      for (const m of exported) {
        expect(src, `${f} ${m[1]} must use authed()`).toMatch(new RegExp(`export const ${m[1]} = authed`));
      }
    }
  });

  it("every page calls requireUser()", () => {
    const pages = files.filter((f) => f.endsWith("page.tsx") && !PUBLIC_PAGES.has(f));
    expect(pages.length).toBeGreaterThan(0);
    for (const f of pages) expect(readFileSync(join(APP, f), "utf8"), f).toContain("await requireUser()");
  });

  it("every server action module checks auth (except login)", () => {
    for (const f of files.filter((x) => x.startsWith("actions/"))) {
      const src = readFileSync(join(APP, f), "utf8");
      const fns = [...src.matchAll(/export async function (\w+)\([^)]*\)[^{]*\{([\s\S]*?)\n\}/g)];
      for (const [, name, body] of fns) {
        if (name === "loginAction" || name === "logoutAction") continue;
        expect(body, `${f}:${name}`).toMatch(/await requireUser\(\)/);
      }
    }
  });
});
