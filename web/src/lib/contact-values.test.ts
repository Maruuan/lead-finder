import { describe, expect, it } from "vitest";
import { normalizeValue, valueHash } from "./contact-values";

// Vectors produced by worker/app/compliance/normalize.py — both sides must agree.
describe("contact value hashing matches the worker", () => {
  it.each([
    ["phone", "+20 100 123 4567", "+201001234567", "f0715c6b265d482bab9991ceb695e253c33b3085fa4f6fc73aeaa5935c7d21ac"],
    ["whatsapp", "0020-100-123-4567", "+201001234567", "f0715c6b265d482bab9991ceb695e253c33b3085fa4f6fc73aeaa5935c7d21ac"],
    ["email", "  Info@Clinic.EG ", "info@clinic.eg", "d41a16a3af7df811ffe226c50fa543e94282903ea9f82e76d974573d519b5021"],
    ["instagram_dm", "@Clinic.Cairo/", "clinic.cairo", "db65bbde2d5be1bfb08f63e2c2023d05db4d815f2203f7a728b45e1da930c90a"],
  ] as const)("%s %s", (ch, raw, norm, hash) => {
    expect(normalizeValue(ch, raw)).toBe(norm);
    expect(valueHash(ch, raw)).toBe(hash);
  });
});
