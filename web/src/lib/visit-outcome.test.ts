import { describe, expect, it } from "vitest";
import { nextClinicStatus, outcomeSchema, retainUntil, routeLink } from "./visit-outcome";

const base = { visitId: "12", notes: "" };

describe("outcomeSchema", () => {
  it("requires evidence, channel, value, purpose and a person for a permission", () => {
    const r = outcomeSchema.safeParse({ ...base, outcome: "permission_obtained", permChannel: "whatsapp", permValue: "+20 100 1", permEvidence: "ok" });
    expect(r.success).toBe(false);
    const paths = r.success ? [] : r.error.issues.map((i) => i.path[0]);
    expect(paths).toEqual(expect.arrayContaining(["permPurpose", "permEvidence", "personName"]));
    const ok = outcomeSchema.safeParse({
      ...base, outcome: "permission_obtained", personName: "Dr. Mona", permChannel: "whatsapp", permValue: "+20 100 555 1212",
      permPurpose: "Marketing proposal", permEvidence: "Dr. Mona agreed at reception on 6 Dec to get our proposal on WhatsApp.",
    });
    expect(ok.success).toBe(true);
  });
  it("needs a date to come back and a name for meetings", () => {
    expect(outcomeSchema.safeParse({ ...base, outcome: "asked_to_return" }).success).toBe(false);
    expect(outcomeSchema.safeParse({ ...base, outcome: "asked_to_return", followUpOn: "2026-12-20" }).success).toBe(true);
    expect(outcomeSchema.safeParse({ ...base, outcome: "decision_maker_met" }).success).toBe(false);
    expect(outcomeSchema.safeParse({ ...base, outcome: "no_relevant_person", followUpOn: "", permChannel: "" }).success).toBe(true);
  });
  it("rejects unknown outcomes and bad ids", () => {
    expect(outcomeSchema.safeParse({ ...base, outcome: "sold" }).success).toBe(false);
    expect(outcomeSchema.safeParse({ ...base, visitId: "1;drop", outcome: "not_interested" }).success).toBe(false);
  });
});

describe("nextClinicStatus", () => {
  it("moves forward only from early statuses; no-contact always closes", () => {
    expect(nextClinicStatus("researching", "decision_maker_met")).toBe("qualified");
    expect(nextClinicStatus("new", "not_interested")).toBe("deprioritized");
    expect(nextClinicStatus("client", "not_interested")).toBe("client");
    expect(nextClinicStatus("client", "requested_no_contact")).toBe("closed");
    expect(nextClinicStatus("new", "asked_to_return")).toBe("new");
  });
});

describe("helpers", () => {
  it("builds a Maps route with waypoints", () => {
    const u = routeLink([{ lat: 30.1, lng: 31.2, address: "" }, { lat: null, lng: null, address: "9 Road 9, Maadi" }])!;
    expect(u).toContain("destination=9+Road+9%2C+Maadi");
    expect(u).toContain("waypoints=30.1%2C31.2");
    expect(routeLink([])).toBeNull();
  });
  it("keeps permission records 3 years", () => {
    expect(retainUntil(new Date("2026-12-06T10:00:00Z")).toISOString()).toBe("2029-12-06T10:00:00.000Z");
  });
});
