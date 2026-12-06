import "server-only";
import { DEMO_MESSAGE, env } from "@/lib/env";

/** Asks the internal worker-api to enqueue an existing `jobs` row. */
export async function enqueueJob(jobId: string): Promise<void> {
  if (env().DEMO_MODE) throw new Error(DEMO_MESSAGE);
  let lastErr: unknown;
  for (let attempt = 0; attempt < 3; attempt++) {
    try {
      const res = await fetch(`${env().WORKER_API_URL}/jobs/${jobId}/enqueue`, {
        method: "POST",
        headers: { "X-Internal-Token": env().INTERNAL_API_TOKEN },
        signal: AbortSignal.timeout(5000),
        cache: "no-store",
      });
      if (res.ok) return;
      if (res.status < 500) throw new Error(`worker-api ${res.status}: ${await res.text()}`);
      lastErr = new Error(`worker-api ${res.status}`);
    } catch (e) {
      lastErr = e;
    }
    await new Promise((r) => setTimeout(r, 300 * 2 ** attempt));
  }
  throw lastErr instanceof Error ? lastErr : new Error(String(lastErr));
}

export async function workerHealth(): Promise<boolean> {
  if (env().DEMO_MODE) return false;
  try {
    const res = await fetch(`${env().WORKER_API_URL}/health`, { signal: AbortSignal.timeout(2000), cache: "no-store" });
    return res.ok;
  } catch {
    return false;
  }
}
