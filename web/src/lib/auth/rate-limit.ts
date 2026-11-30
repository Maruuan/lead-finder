import { LOGIN_LIMIT } from "@/lib/auth/constants";

/** The subset of Redis the limiter needs (ioredis satisfies it; tests use a fake). */
export interface CounterStore {
  get(key: string): Promise<string | null>;
  ttl(key: string): Promise<number>;
  incrWithExpiry(key: string, seconds: number): Promise<number>;
  del(key: string): Promise<number>;
}

export type LimitStatus = { allowed: true } | { allowed: false; retryAfterSeconds: number };

const ipKey = (ip: string) => `lf:login:fail:ip:${ip}`;
const GLOBAL_KEY = "lf:login:fail:global";

/**
 * Fixed-window limiter on FAILED logins: 5 per IP per 15 minutes, plus a global
 * backstop. The window starts at the first failure; a successful login clears
 * the IP's counter.
 */
export class LoginRateLimiter {
  constructor(
    private readonly store: CounterStore,
    private readonly limits: { perIp: number; global: number; windowSeconds: number } = LOGIN_LIMIT,
  ) {}

  async check(ip: string): Promise<LimitStatus> {
    for (const [key, max] of [
      [ipKey(ip), this.limits.perIp],
      [GLOBAL_KEY, this.limits.global],
    ] as const) {
      const count = Number((await this.store.get(key)) ?? 0);
      if (count >= max) {
        const ttl = await this.store.ttl(key);
        return { allowed: false, retryAfterSeconds: ttl > 0 ? ttl : this.limits.windowSeconds };
      }
    }
    return { allowed: true };
  }

  async recordFailure(ip: string): Promise<void> {
    await this.store.incrWithExpiry(ipKey(ip), this.limits.windowSeconds);
    await this.store.incrWithExpiry(GLOBAL_KEY, this.limits.windowSeconds);
  }

  async recordSuccess(ip: string): Promise<void> {
    await this.store.del(ipKey(ip));
  }
}
