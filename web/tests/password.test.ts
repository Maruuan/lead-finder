import { describe, expect, it } from "vitest";
import { hashPassword, verifyPassword } from "@/lib/auth/password";

// Produced by worker/app/auth/passwords.py (argon2-cffi), the module that
// creates the first-boot admin password.
const PYTHON_HASH =
  "$argon2id$v=19$m=19456,t=2,p=1$+4caJ/H9MY0ZfZbxG+RWdg$5GbjldN+pDo6Vi6UGVw28uOdPpHpOUNhv8E0s8fkCco";

describe("password hashing", () => {
  it("verifies a hash created by the Python worker", async () => {
    expect(await verifyPassword(PYTHON_HASH, "cross-language test password")).toBe(true);
    expect(await verifyPassword(PYTHON_HASH, "wrong")).toBe(false);
  });

  it("creates Argon2id hashes with the same parameters as the worker", async () => {
    const h = await hashPassword("another password");
    expect(h.startsWith("$argon2id$v=19$m=19456,t=2,p=1$")).toBe(true);
    expect(await verifyPassword(h, "another password")).toBe(true);
  });

  it("returns false for unknown users and malformed hashes", async () => {
    expect(await verifyPassword(null, "anything")).toBe(false);
    expect(await verifyPassword("garbage", "anything")).toBe(false);
  });
});
