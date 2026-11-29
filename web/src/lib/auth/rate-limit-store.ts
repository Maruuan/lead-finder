import "server-only";
import { redis } from "@/lib/redis";
import { log } from "@/lib/log";
import { MemoryCounterStore, type CounterStore, LoginRateLimiter } from "@/lib/auth/rate-limit";

const memory = new MemoryCounterStore();

/** Redis-backed counters; falls back to in-process memory if Redis is down. */
class RedisCounterStore implements CounterStore {
  async incr(key: string, windowSec: number) {
    try {
      const r = redis();
      const res = await r.multi().incr(key).expire(key, windowSec, "NX").ttl(key).exec();
      const count = Number(res?.[0]?.[1] ?? 0);
      const ttlSec = Number(res?.[2]?.[1] ?? windowSec);
      return { count, ttlSec };
    } catch (e) {
      log.warn("rate-limit: redis unavailable, using memory", { err: String(e) });
      return memory.incr(key, windowSec);
    }
  }
  async get(key: string) {
    try {
      const r = redis();
      const [count, ttl] = await Promise.all([r.get(key), r.ttl(key)]);
      return { count: Number(count ?? 0), ttlSec: Math.max(0, ttl) };
    } catch {
      return memory.get(key);
    }
  }
  async del(key: string) {
    try {
      await redis().del(key);
    } catch {
      /* fall through */
    }
    await memory.del(key);
  }
}

export const loginLimiter = new LoginRateLimiter(new RedisCounterStore());
