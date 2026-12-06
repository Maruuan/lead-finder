import "server-only";
import { Redis } from "ioredis";
import { env } from "@/lib/env";
import { log } from "@/lib/log";

const globalForRedis = globalThis as unknown as { redis?: Redis };

export function redis(): Redis {
  if (!env().REDIS_URL) throw new Error("Redis not configured (demo mode)");
  if (!globalForRedis.redis) {
    const client = new Redis(env().REDIS_URL, {
      maxRetriesPerRequest: 1,
      connectTimeout: 2000,
      enableOfflineQueue: false,
      lazyConnect: false,
    });
    client.on("error", (err: Error) => log.warn("redis error", { err: err.message }));
    globalForRedis.redis = client;
  }
  return globalForRedis.redis;
}
