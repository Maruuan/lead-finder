import { z } from "zod";

/** The 7 visit outcomes from the Menes Lab plan, with plain-language labels. */
export const OUTCOMES = {
  decision_maker_met: "Met the decision-maker",
  referred_to_marketing: "Referred to the marketing person",
  permission_obtained: "Permission to follow up obtained",
  asked_to_return: "Asked to come back later",
  no_relevant_person: "No relevant person available",
  not_interested: "Not interested",
  requested_no_contact: "Asked not to be contacted",
} as const;
export type Outcome = keyof typeof OUTCOMES;

const outcomeKeys = Object.keys(OUTCOMES) as [Outcome, ...Outcome[]];
const opt = (max: number) => z.string().trim().max(max).optional().transform((v) => (v ? v : undefined));

export const outcomeSchema = z
  .object({
    visitId: z.string().regex(/^\d{1,18}$/),
    outcome: z.enum(outcomeKeys),
    personName: opt(200),
    personRole: opt(200),
    notes: z.string().trim().max(4000).default(""),
    nextAction: opt(500),
    followUpOn: z.string().regex(/^\d{4}-\d{2}-\d{2}$/).optional().or(z.literal("").transform(() => undefined)),
    permChannel: z.enum(["email", "phone", "whatsapp", "instagram_dm", "linkedin"]).optional().or(z.literal("").transform(() => undefined)),
    permValue: opt(200),
    permPurpose: opt(300),
    permScope: opt(300),
    permEvidence: opt(2000),
  })
  .superRefine((v, ctx) => {
    if (v.outcome === "permission_obtained") {
      if (!v.permChannel) ctx.addIssue({ code: "custom", path: ["permChannel"], message: "Choose the channel they agreed to." });
      if (!v.permValue || v.permValue.length < 3) ctx.addIssue({ code: "custom", path: ["permValue"], message: "Enter the number, email or handle they gave." });
      if (!v.permPurpose) ctx.addIssue({ code: "custom", path: ["permPurpose"], message: "Say what they agreed to hear about." });
      if (!v.permEvidence || v.permEvidence.length < 15)
        ctx.addIssue({ code: "custom", path: ["permEvidence"], message: "Describe the evidence: who agreed, when, and their words (at least 15 characters)." });
      if (!v.personName) ctx.addIssue({ code: "custom", path: ["personName"], message: "Who gave the permission?" });
    }
    if (v.outcome === "asked_to_return" && !v.followUpOn)
      ctx.addIssue({ code: "custom", path: ["followUpOn"], message: "Pick the date to come back." });
    if ((v.outcome === "decision_maker_met" || v.outcome === "referred_to_marketing") && !v.personName)
      ctx.addIssue({ code: "custom", path: ["personName"], message: "Who did you meet or get referred to?" });
  });
export type OutcomeInput = z.infer<typeof outcomeSchema>;

/** Clinic status after a visit. Only moves forward from new/researching; "no contact" always closes. */
export function nextClinicStatus(current: string, outcome: Outcome): string {
  if (outcome === "requested_no_contact") return "closed";
  if (current !== "new" && current !== "researching") return current;
  if (outcome === "decision_maker_met" || outcome === "permission_obtained" || outcome === "referred_to_marketing") return "qualified";
  if (outcome === "not_interested") return "deprioritized";
  return current;
}

/** Google Maps directions link through the stops (max 9 waypoints per link). */
export function routeLink(stops: { lat: number | null; lng: number | null; address: string }[]): string | null {
  const pts = stops.map((s) => (s.lat != null && s.lng != null ? `${s.lat},${s.lng}` : s.address)).filter(Boolean);
  if (pts.length === 0) return null;
  const dest = pts[pts.length - 1]!;
  const way = pts.slice(0, -1).slice(0, 9);
  const p = new URLSearchParams({ api: "1", destination: dest, travelmode: "driving" });
  if (way.length) p.set("waypoints", way.join("|"));
  return `https://www.google.com/maps/dir/?${p}`;
}

export function retainUntil(from: Date): Date {
  const d = new Date(from);
  d.setUTCFullYear(d.getUTCFullYear() + 3);
  return d;
}
