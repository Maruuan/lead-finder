import { createHash, randomBytes } from "node:crypto";

/** 256-bit random session token (sent to the browser). */
export function newSessionToken(): string {
  return randomBytes(32).toString("base64url");
}

/** Only the hash is stored, so a DB leak does not leak live sessions. */
export function sessionIdFromToken(token: string): string {
  return createHash("sha256").update(token).digest("hex");
}
