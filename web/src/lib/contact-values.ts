import { createHash } from "node:crypto";

/** Must match worker/app/compliance/normalize.py (cross-checked by contact-values.test.ts). */
export type Channel = "email" | "phone" | "whatsapp" | "instagram_dm" | "linkedin";

export function normalizeValue(channel: Channel, value: string): string {
  const v = value.trim();
  if (channel === "email") return v.toLowerCase();
  if (channel === "phone" || channel === "whatsapp") {
    const plus = v.startsWith("+") || v.startsWith("00");
    let digits = v.replace(/\D+/g, "");
    if (v.startsWith("00")) digits = digits.slice(2);
    return (plus ? "+" : "") + digits;
  }
  if (channel === "instagram_dm" || channel === "linkedin") return v.toLowerCase().replace(/^@+/, "").replace(/\/+$/, "");
  return v.toLowerCase();
}

export function valueHash(channel: Channel, value: string): string {
  const kind = channel === "phone" || channel === "whatsapp" ? "phone" : channel;
  return createHash("sha256").update(`${kind}:${normalizeValue(channel, value)}`).digest("hex");
}
