import { beforeEach, describe, expect, it } from "vitest";
import { LoginRateLimiter, type CounterStore } from "@/lib/auth/rate-limit";

class FakeStore implements CounterStore {
  counts = new Map<string, number>();
  expiries = new Map<string, number>();
  now = 0;

  private live(key: string) {
    const exp = this.expiries.get(key);
    if (exp !== undefined && exp <= this.now) {
      this.counts.delete(key);
      this.expiries.delete(key);
    }
  }
  async get(key: string) {
    this.live(key);
    const v = this.counts.get(key);
    return v === undefined ? null : String(v);
  }
  async ttl(key: string) {
    this.live(key);
    const exp = this.expiries.get(key);
    return exp === undefined ? -2 : exp - this.now;
  }
  async incrWithExpiry(key: string, seconds: number) {
    this.live(key);
    const v = (this.counts.get(key) ?? 0) + 1;
    this.counts.set(key, v);
    if (!this.expiries.has(key)) this.expiries.set(key, this.now + seconds); // EXPIRE NX
    return v;
  }
  async del(key: string) {
    const had = this.counts.delete(key);
    this.expiries.delete(key);
    return had ? 1 : 0;
  }
}

describe("LoginRateLimiter", () => {
  let store: FakeStore;
  let limiter: LoginRateLimiter;

  beforeEach(() => {
    store = new FakeStore();
    limiter = new LoginRateLimiter(store, { perIp: 5, global: 50, windowSeconds: 900 });
  });

  it("allows 5 failures per IP, then blocks for the rest of the 15-minute window", async () => {
    for (let i = 0; i < 5; i++) {
      expect((await limiter.check("1.1.1.1")).allowed).toBe(true);
      await limiter.recordFailure("1.1.1.1");
    }
    store.now = 600;
    expect(await limiter.check("1.1.1.1")).toEqual({ allowed: false, retryAfterSeconds: 300 });
    expect((await limiter.check("2.2.2.2")).allowed).toBe(true);
  });

  it("does not extend the window on further failures and resets after it", async () => {
    for (let i = 0; i < 5; i++) await limiter.recordFailure("1.1.1.1");
    store.now = 800;
    await limiter.recordFailure("1.1.1.1");
    store.now = 900;
    expect((await limiter.check("1.1.1.1")).allowed).toBe(true);
  });

  it("clears the IP counter after a successful login", async () => {
    for (let i = 0; i < 4; i++) await limiter.recordFailure("1.1.1.1");
    await limiter.recordSuccess("1.1.1.1");
    for (let i = 0; i < 4; i++) await limiter.recordFailure("1.1.1.1");
    expect((await limiter.check("1.1.1.1")).allowed).toBe(true);
  });

  it("enforces the global backstop across many IPs", async () => {
    for (let i = 0; i < 50; i++) await limiter.recordFailure(`10.0.0.${i}`);
    const status = await limiter.check("10.0.1.1");
    expect(status.allowed).toBe(false);
  });
});
