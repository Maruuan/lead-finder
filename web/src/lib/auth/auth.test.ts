import { describe, expect, it } from "vitest";
import { checkPasswordPolicy, generatePassword, hashPassword, verifyPassword } from "./password";
import { LoginRateLimiter, MemoryCounterStore } from "./rate-limit";
import { newSessionToken, sessionIdFromToken } from "./tokens";

describe("generatePassword", () => {
  it("is 24 chars from the unambiguous alphabet and unique", () => {
    const a = generatePassword();
    expect(a).toHaveLength(24);
    expect(a).toMatch(/^[A-HJ-NP-Za-km-z2-9]+$/);
    expect(generatePassword()).not.toBe(a);
  });
});

describe("argon2id hashing", () => {
  it("hashes with argon2id and verifies", async () => {
    const h = await hashPassword("correct horse battery staple");
    expect(h.startsWith("$argon2id$")).toBe(true);
    expect(await verifyPassword(h, "correct horse battery staple")).toBe(true);
    expect(await verifyPassword(h, "wrong")).toBe(false);
  });
  it("returns false (not throw) for a malformed hash", async () => {
    expect(await verifyPassword("not-a-hash", "x")).toBe(false);
  });
});

describe("checkPasswordPolicy", () => {
  it("enforces length, username and repetition", () => {
    expect(checkPasswordPolicy("short", "admin")).toMatch(/at least 12/);
    expect(checkPasswordPolicy("myadminpassword1", "admin")).toMatch(/username/);
    expect(checkPasswordPolicy("aaaaaaaaaaaaaaaa", "admin")).toMatch(/repetitive/);
    expect(checkPasswordPolicy("Tr0ub4dor&3-plus", "admin")).toBeNull();
  });
});

describe("session tokens", () => {
  it("are 256-bit and stored only as sha256", () => {
    const t = newSessionToken();
    expect(Buffer.from(t, "base64url")).toHaveLength(32);
    expect(sessionIdFromToken(t)).toMatch(/^[0-9a-f]{64}$/);
    expect(sessionIdFromToken(t)).not.toContain(t);
  });
});

describe("LoginRateLimiter (5 / 15 min / IP)", () => {
  it("blocks the 6th attempt after 5 failures and unblocks after the window", async () => {
    let now = 0;
    const rl = new LoginRateLimiter(new MemoryCounterStore(() => now));
    for (let i = 0; i < 5; i++) {
      expect((await rl.check("1.2.3.4")).allowed).toBe(true);
      await rl.fail("1.2.3.4");
    }
    const blocked = await rl.check("1.2.3.4");
    expect(blocked.allowed).toBe(false);
    expect(blocked.retryAfterSec).toBe(900);
    expect((await rl.check("5.6.7.8")).allowed).toBe(true); // per IP
    now += 15 * 60 * 1000;
    expect((await rl.check("1.2.3.4")).allowed).toBe(true);
  });

  it("success clears the counter", async () => {
    const rl = new LoginRateLimiter(new MemoryCounterStore());
    for (let i = 0; i < 4; i++) await rl.fail("ip");
    await rl.succeed("ip");
    for (let i = 0; i < 4; i++) await rl.fail("ip");
    expect((await rl.check("ip")).allowed).toBe(true);
  });
});
