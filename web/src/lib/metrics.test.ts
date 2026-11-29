import { describe, expect, it } from "vitest";
import { accountMetrics, median } from "./metrics";

describe("metrics", () => {
  it("median ignores nulls", () => {
    expect(median([3, null, 1, 2])).toBe(2);
    expect(median([4, 1, 3, 2])).toBe(2.5);
    expect(median([null, undefined])).toBeNull();
  });
  it("hidden likes are excluded, not zero", () => {
    const m = accountMetrics(
      [
        { likes: 100, comments: 10, views: null, type: "image" },
        { likes: null, comments: 5, views: null, type: "carousel" },
        { likes: 300, comments: 30, views: 9000, type: "reel" },
      ],
      1000,
    );
    expect(m.medianLikes).toBe(200);
    expect(m.hiddenLikes).toBe(1);
    expect(m.medianViews).toBe(9000);
    expect(m.medianEngagementRate).toBeCloseTo((0.11 + 0.33) / 2);
  });
});
