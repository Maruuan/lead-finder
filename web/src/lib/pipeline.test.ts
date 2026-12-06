import { describe, expect, it } from "vitest";
import { daysInStage, decisionSchema, stageSchema, suggestNextStep } from "./pipeline";

describe("decisionSchema", () => {
  it("needs a reason to reject and a date to follow up", () => {
    expect(decisionSchema.safeParse({ approvalId: "3", decision: "reject", note: "" }).success).toBe(false);
    expect(decisionSchema.safeParse({ approvalId: "3", decision: "reject", note: "Too small" }).success).toBe(true);
    expect(decisionSchema.safeParse({ approvalId: "3", decision: "follow_up", note: "" }).success).toBe(false);
    expect(decisionSchema.safeParse({ approvalId: "3", decision: "follow_up", followUpOn: "2026-12-20" }).success).toBe(true);
    expect(decisionSchema.safeParse({ approvalId: "3", decision: "approve_meeting", followUpOn: "" }).success).toBe(true);
    expect(decisionSchema.safeParse({ approvalId: "x", decision: "approve_meeting" }).success).toBe(false);
  });
});

describe("stageSchema", () => {
  it("won needs a value, lost needs a reason; amounts are parsed", () => {
    expect(stageSchema.safeParse({ opportunityId: "1", stage: "won", valueEgp: "" }).success).toBe(false);
    const ok = stageSchema.safeParse({ opportunityId: "1", stage: "won", valueEgp: "25,000" });
    expect(ok.success && ok.data.valueEgp).toBe("25000");
    expect(stageSchema.safeParse({ opportunityId: "1", stage: "won", valueEgp: "abc" }).success).toBe(false);
    expect(stageSchema.safeParse({ opportunityId: "1", stage: "lost" }).success).toBe(false);
    expect(stageSchema.safeParse({ opportunityId: "1", stage: "lost", lostReason: "Chose another agency" }).success).toBe(true);
    expect(stageSchema.safeParse({ opportunityId: "1", stage: "audit", nextStepOn: "" }).success).toBe(true);
  });
});

describe("suggestNextStep", () => {
  it("suggests from the visit outcome and permissions", () => {
    expect(suggestNextStep({ outcome: "permission_obtained", permissions: [{ channel: "whatsapp", status: "active" }], verifiedPeople: 1 }).decision).toBe("approve_meeting");
    expect(suggestNextStep({ outcome: "referred_to_marketing", permissions: [], verifiedPeople: 1 }).decision).toBe("follow_up");
    expect(suggestNextStep({ outcome: null, permissions: [], verifiedPeople: 0, score: 20 }).decision).toBe("more_research");
  });
  it("counts days in stage", () => {
    expect(daysInStage(new Date("2026-12-01T00:00:00Z"), new Date("2026-12-06T12:00:00Z"))).toBe(5);
  });
});
