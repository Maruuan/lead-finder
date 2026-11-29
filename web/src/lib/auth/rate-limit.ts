/**
 * Login rate limit: 5 failed attempts per 15 minutes per IP.
 * Successful login clears the counter. Store is pluggable so it can be unit-tested
 * and so we fall back to memory if Redis is unreachable (single web instance).
 */
export const LOGIN_MAX_ATTEMPTS = 5;
export const LOGIN_WINDOW_SEC = 15 * 60;

export interface CounterStore {
  /** Increments and returns {count, ttlSec}; sets TTL on first increment. */
  incr(key: string, windowSec: number): Promise<{ count: number; ttlSec: number }>;
  get(key: string): Promise<{ count: number; ttlSec: number }>;
  del(key: string): Promise<void>;
}

export class MemoryCounterStore implements CounterStore {
  private m = new Map<string, { count: number; expiresAt: number }>();
  constructor(private now: () => number = Date.now) {}
  private live(key: string) {
    const e = this.m.get(key);
    if (e && e.expiresAt <= this.now()) {
      this.m.delete(key);
      return undefined;
    }
    return e;
  }
  async incr(key: string, windowSec: number) {
    const e = this.live(key) ?? { count: 0, expiresAt: this.now() + windowSec * 1000 };
    e.count += 1;
    this.m.set(key, e);
    return { count: e.count, ttlSec: Math.ceil((e.expiresAt - this.now()) / 1000) };
  }
  async get(key: string) {
    const e = this.live(key);
    return e ? { count: e.count, ttlSec: Math.ceil((e.expiresAt - this.now()) / 1000) } : { count: 0, ttlSec: 0 };
  }
  async del(key: string) {
    this.m.delete(key);
  }
}

export class LoginRateLimiter {
  constructor(
    private store: CounterStore,
    private max = LOGIN_MAX_ATTEMPTS,
    private windowSec = LOGIN_WINDOW_SEC,
  ) {}
  private key(ip: string) {
    return `rl:login:${ip}`;
  }
  async check(ip: string): Promise<{ allowed: boolean; retryAfterSec: number }> {
    const { count, ttlSec } = await this.store.get(this.key(ip));
    return count >= this.max ? { allowed: false, retryAfterSec: ttlSec } : { allowed: true, retryAfterSec: 0 };
  }
  async fail(ip: string): Promise<void> {
    await this.store.incr(this.key(ip), this.windowSec);
  }
  async succeed(ip: string): Promise<void> {
    await this.store.del(this.key(ip));
  }
}
