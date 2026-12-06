import { describe, expect, it } from "vitest";
import { compact, mediaUrl, relativeDays } from "./format";

describe("format", () => {
  it("never shows unknown as 0", () => {
    expect(compact(null)).toBe("—");
    expect(compact(0)).toBe("0");
    expect(compact(12400)).toBe("12.4K");
  });
  it("relative days", () => {
    const now = new Date("2026-11-29T12:00:00Z");
    expect(relativeDays(null, now)).toBe("never");
    expect(relativeDays(new Date("2026-11-29T01:00:00Z"), now)).toBe("today");
    expect(relativeDays(new Date("2026-11-26T12:00:00Z"), now)).toBe("3 days ago");
  });
  it("media urls are encoded per segment", () => {
    expect(mediaUrl("accounts/1/posts/2/0 a.png")).toBe("/api/media/accounts/1/posts/2/0%20a.png");
    expect(mediaUrl(null)).toBeNull();
  });
});
