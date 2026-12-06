import { z } from "zod";

/** Must match worker/app/outreach/render.py. */
export const ALLOWED_VARS = ["clinic_name", "contact_name", "area", "specialty", "personal_line", "sender_name"] as const;
export const VAR_HELP: Record<(typeof ALLOWED_VARS)[number], string> = {
  clinic_name: "Clinic name", contact_name: "Name of the person who gave permission", area: "Branch area",
  specialty: "Main specialty", personal_line: "One true observation written by the local AI from cited research (may be empty)",
  sender_name: "Your name / Menes Lab",
};

export function templateVariables(body: string): string[] {
  return [...new Set([...body.matchAll(/\{\{\s*([a-z_]+)\s*\}\}/g)].map((m) => m[1]!))];
}
export function unknownVariables(body: string): string[] {
  return templateVariables(body).filter((v) => !(ALLOWED_VARS as readonly string[]).includes(v));
}

export const CHANNELS = { whatsapp: "WhatsApp", email: "Email", phone: "Phone call (script)", instagram_dm: "Instagram DM", linkedin: "LinkedIn" } as const;
export type OutreachChannel = keyof typeof CHANNELS;

export const campaignSchema = z.object({
  name: z.string().trim().min(3, "Give the campaign a name.").max(120),
  channel: z.enum(Object.keys(CHANNELS) as [OutreachChannel, ...OutreachChannel[]]),
  purpose: z.string().trim().min(5, "Say what recipients agreed to hear about.").max(300),
  minScore: z.union([z.literal("").transform(() => undefined), z.coerce.number().int().min(0).max(100)]).optional(),
  cities: z.string().trim().max(300).optional().transform((s) => (s ? s.split(",").map((x) => x.trim()).filter(Boolean).slice(0, 20) : [])),
});

export const templateSchema = z
  .object({
    campaignId: z.string().regex(/^\d{1,18}$/),
    language: z.enum(["en", "ar"]),
    body: z.string().trim().min(20, "The message is too short.").max(2000, "Keep it under 2,000 characters."),
  })
  .superRefine((v, ctx) => {
    const bad = unknownVariables(v.body);
    if (bad.length) ctx.addIssue({ code: "custom", path: ["body"], message: `Unknown variable(s): ${bad.join(", ")}. Allowed: ${ALLOWED_VARS.join(", ")}.` });
    if (!/stop|إيقاف|توقف|unsubscribe|لا ترغب/i.test(v.body))
      ctx.addIssue({ code: "custom", path: ["body"], message: "Include an easy way to opt out, e.g. “Reply STOP and we won't message you again.”" });
  });

export const REPLY_LABELS = {
  interested: "Interested", referral_to_marketing: "Referred to marketing person", wrong_contact: "Wrong contact",
  info_request: "Asked for information", not_interested: "Not interested", unsubscribe: "Asked us to stop", no_response: "No real answer",
} as const;
export type ReplyLabel = keyof typeof REPLY_LABELS;

/** What confirming a reply does. Unsubscribe always wins; positive replies go to the founder desk. */
export function replyEffects(label: ReplyLabel): { messageState: "replied" | "escalated"; suppress: boolean; openDeal: boolean } {
  if (label === "unsubscribe") return { messageState: "replied", suppress: true, openDeal: false };
  if (label === "interested" || label === "info_request" || label === "referral_to_marketing") return { messageState: "escalated", suppress: false, openDeal: true };
  return { messageState: "replied", suppress: false, openDeal: false };
}

export const STATE_LABEL: Record<string, string> = {
  researched: "Researched", channel_checked: "Channel checked", drafted: "Draft", approved: "Approved", eligible: "Passed gate",
  sent: "Sent", replied: "Replied", escalated: "Escalated", blocked: "Blocked",
};
