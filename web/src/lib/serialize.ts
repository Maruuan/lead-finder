import type { Job } from "@/generated/prisma/client";

/** JSON-safe job view (no stack traces; Decimal/BigInt → number). */
export function serializeJob(j: Job) {
  return {
    id: j.id,
    type: j.type,
    status: j.status,
    progress: j.progress,
    stage: j.stage,
    error: j.error,
    result: (j.result ?? null) as Record<string, unknown> | null,
    params: (j.params ?? {}) as Record<string, unknown>,
    spentUsd: Number(j.spentUsd),
    createdAt: j.createdAt.toISOString(),
    startedAt: j.startedAt?.toISOString() ?? null,
    finishedAt: j.finishedAt?.toISOString() ?? null,
  };
}
