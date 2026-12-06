import { describe, expect, it } from "vitest";
import { campaignSchema, replyEffects, templateSchema, templateVariables, unknownVariables } from "./outreach";

describe("templates", () => {
  it("finds variables and rejects unknown ones", () => {
    expect(templateVariables("Hi {{ contact_name }}, {{clinic_name}} {{contact_name}}")).toEqual(["contact_name", "clinic_name"]);
    expect(unknownVariables("{{price}} {{clinic_name}}")).toEqual(["price"]);
    const r = templateSchema.safeParse({ campaignId: "1", language: "en", body: "Hello {{price}}, reply STOP to opt out of messages." });
    expect(r.success).toBe(false);
  });
  it("requires an opt-out line (English or Arabic)", () => {
    expect(templateSchema.safeParse({ campaignId: "1", language: "en", body: "Hello {{contact_name}}, here is our proposal." }).success).toBe(false);
    expect(templateSchema.safeParse({ campaignId: "1", language: "en", body: "Hello {{contact_name}}, here is our proposal. Reply STOP to opt out." }).success).toBe(true);
    expect(templateSchema.safeParse({ campaignId: "1", language: "ar", body: "مرحبا {{contact_name}}، هذا عرضنا. للإيقاف أرسل كلمة توقف." }).success).toBe(true);
  });
});

describe("campaignSchema", () => {
  it("parses cities and score", () => {
    const r = campaignSchema.safeParse({ name: "Pilot", channel: "whatsapp", purpose: "Marketing proposal", minScore: "60", cities: "Cairo, Giza," });
    expect(r.success && r.data.cities).toEqual(["Cairo", "Giza"]);
    expect(r.success && r.data.minScore).toBe(60);
    expect(campaignSchema.safeParse({ name: "P", channel: "fax", purpose: "x" }).success).toBe(false);
  });
});

describe("replyEffects", () => {
  it("unsubscribe suppresses; positive replies open a deal", () => {
    expect(replyEffects("unsubscribe")).toEqual({ messageState: "replied", suppress: true, openDeal: false });
    expect(replyEffects("interested").openDeal).toBe(true);
    expect(replyEffects("not_interested")).toEqual({ messageState: "replied", suppress: false, openDeal: false });
  });
});
