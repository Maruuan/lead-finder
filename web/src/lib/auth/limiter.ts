import "server-only";
import { LoginRateLimiter, type CounterStore } from "@/lib/auth/rate-limit";
import { redis } from "@/lib/redis";

const store: CounterStore = {
  get: (key) => redis().get(key),
  ttl: (key) => redis().ttl(key),
  async incrWithExpiry(key, seconds) {
    // EXPIRE NX: the window starts at the first failure and is not extended.
    const res = await redis().multi().incr(key).expire(key, seconds, "NX").exec();
    return Number(res?.[0]?.[1] ?? 0);
  },
  del: (key) => redis().del(key),
};

export const loginLimiter = new LoginRateLimiter(store);
