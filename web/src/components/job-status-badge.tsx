import { Badge } from "@/components/ui/badge";

const TONE = {
  queued: "neutral",
  running: "info",
  waiting_external: "info",
  succeeded: "success",
  failed: "danger",
  canceled: "neutral",
  aborted_budget: "warning",
} as const;

export function JobStatusBadge({ status }: { status: keyof typeof TONE }) {
  return <Badge tone={TONE[status]}>{status.replace("_", " ")}</Badge>;
}
