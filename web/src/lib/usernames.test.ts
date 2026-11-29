import { describe, expect, it } from "vitest";
import { normalizeUsername } from "./usernames";

describe("normalizeUsername (must match worker + actor)", () => {
  it.each([
    ["@Acme.Bakery", "acme.bakery"],
    ["https://www.instagram.com/acme_bakery/", "acme_bakery"],
    ["https://instagram.com/acme?igsh=abc", "acme"],
    ["https://www.instagram.com/p/ABC123/", null],
    ["explore", null],
    ["bad name!", null],
    ["x".repeat(31), null],
  ])("%s -> %s", (raw, want) => expect(normalizeUsername(raw)).toBe(want));
});
