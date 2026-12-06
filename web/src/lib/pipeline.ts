import { z } from "zod";

export const STAGES = ["qualified", "meeting", "audit", "proposal", "negotiation", "won", "lost"] as const;
export type Stage = (typeof STAGES)[number];
export const OPEN_STAGES: Stage[] = ["qualified", "meeting", "audit", "proposal", "negotiation"];
export const STAGE_LABEL: Record<Stage, string> = {
  qualified: "Qualified", meeting: "Meeting", audit: "Audit", proposal: "Proposal", negotiation: "Negotiation", won: "Won", lost: "Lost",
};
export const CHANNEL_LABEL = { remote: "Remote", field: "Field visit", inbound: "Inbound" } as const;

/** Founder decisions on an opportunity approval (plan W6). */
export const DECISIONS = {
  approve_meeting: { label: "Approve a meeting", status: "approved", stage: "meeting" },
  approve_proposal: { label: "Approve a proposal", status: "approved", stage: "proposal" },
  more_research: { label: "Request more research", status: "changes_requested", stage: null },
  follow_up: { label: "Return to follow-up", status: "changes_requested", stage: null },
  reject: { label: "Reject / close", status: "rejected", stage: "lost" },
} as const satisfies Record<string, { label: string; status: "approved" | "changes_requested" | "rejected"; stage: Stage | null }>;
export type Decision = keyof typeof DECISIONS;

export const decisionSchema = z
  .object({
    approvalId: z.string().regex(/^\d{1,18}$/),
    decision: z.enum(Object.keys(DECISIONS) as [Decision, ...Decision[]]),
    note: z.string().trim().max(2000).default(""),
    followUpOn: z.string().regex(/^\d{4}-\d{2}-\d{2}$/).optional().or(z.literal("").transform(() => undefined)),
  })
  .superRefine((v, ctx) => {
    if (v.decision === "reject" && v.note.length < 3) ctx.addIssue({ code: "custom", path: ["note"], message: "Give a reason for closing." });
    if (v.decision === "follow_up" && !v.followUpOn) ctx.addIssue({ code: "custom", path: ["followUpOn"], message: "Pick a follow-up date." });
  });

const money = z
  .string()
  .trim()
  .transform((s) => s.replace(/[,\s]/g, ""))
  .pipe(z.union([z.literal(""), z.string().regex(/^\d{1,10}(\.\d{1,2})?$/, "Enter an amount in EGP, e.g. 15000")]))
  .transform((s) => (s === "" ? undefined : s));

export const stageSchema = z
  .object({
    opportunityId: z.string().regex(/^\d{1,18}$/),
    stage: z.enum(STAGES),
    valueEgp: money.optional(),
    lostReason: z.string().trim().max(500).optional().transform((v) => (v ? v : undefined)),
    nextStep: z.string().trim().max(300).optional().transform((v) => (v ? v : undefined)),
    nextStepOn: z.string().regex(/^\d{4}-\d{2}-\d{2}$/).optional().or(z.literal("").transform(() => undefined)),
  })
  .superRefine((v, ctx) => {
    if (v.stage === "won" && !v.valueEgp) ctx.addIssue({ code: "custom", path: ["valueEgp"], message: "A won deal needs its value (EGP)." });
    if (v.stage === "lost" && !v.lostReason) ctx.addIssue({ code: "custom", path: ["lostReason"], message: "Say why it was lost." });
  });

export type ContextFacts = {
  outcome?: string | null;
  permissions: { channel: string; status: string }[];
  verifiedPeople: number;
  score?: number | null;
};

/** Rule-based suggestion shown with an approval. It is a suggestion only — the founder decides. */
export function suggestNextStep(f: ContextFacts): { decision: Decision; why: string } {
  const active = f.permissions.filter((p) => p.status === "active");
  if (f.outcome === "permission_obtained" && active.length)
    return { decision: "approve_meeting", why: `Permission to follow up by ${active.map((p) => p.channel).join(", ")} is on file — ask for a meeting.` };
  if (f.outcome === "decision_maker_met")
    return { decision: "approve_meeting", why: "The decision-maker was met in person. No follow-up permission is recorded yet — get it at the meeting request." };
  if (f.outcome === "referred_to_marketing")
    return { decision: "follow_up", why: "We were referred to the marketing person. Reach them first, then decide on a meeting." };
  if ((f.score ?? 0) < 40) return { decision: "more_research", why: "The lead score is low or missing. Research before spending time on it." };
  return { decision: "follow_up", why: "No decision-maker contact yet." };
}

export function daysInStage(since: Date, now = new Date()): number {
  return Math.max(0, Math.floor((now.getTime() - since.getTime()) / 86400000));
}
