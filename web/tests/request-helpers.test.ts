import { describe, expect, it } from "vitest";
import { isPublicPath } from "@/lib/auth/constants";
import { clientIp } from "@/lib/auth/client-ip";
import { safeNextPath } from "@/lib/auth/safe-next";

describe("clientIp", () => {
  it("uses the last X-Forwarded-For entry (the one our proxy or Next.js added)", () => {
    expect(clientIp(new Headers({ "x-forwarded-for": "6.6.6.6, 203.0.113.9" }))).toBe("203.0.113.9");
  });
  it("normalizes IPv4-mapped IPv6", () => {
    expect(clientIp(new Headers({ "x-forwarded-for": "::ffff:127.0.0.1" }))).toBe("127.0.0.1");
  });
  it("falls back to x-real-ip, then 'unknown'", () => {
    expect(clientIp(new Headers({ "x-real-ip": "198.51.100.4" }))).toBe("198.51.100.4");
    expect(clientIp(new Headers())).toBe("unknown");
  });
});

describe("safeNextPath", () => {
  it.each([
    ["/leads?status=new", "/leads?status=new"],
    ["https://evil.example", "/"],
    ["//evil.example", "/"],
    ["/\\evil.example", "/"],
    ["/login", "/"],
    [undefined, "/"],
  ])("%s → %s", (input, expected) => {
    expect(safeNextPath(input)).toBe(expected);
  });
});

describe("isPublicPath", () => {
  it.each([
    ["/login", true],
    ["/api/health", true],
    ["/api/webhooks/apify", true],
    ["/api/healthz", false],
    ["/leads", false],
    ["/", false],
  ])("%s → %s", (path, expected) => {
    expect(isPublicPath(path)).toBe(expected);
  });
});
