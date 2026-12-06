import "server-only";
import type { Prisma } from "@/generated/prisma/client";
import { db } from "@/lib/db";

/** Append-only (the DB rejects UPDATE/DELETE on audit_logs). */
export async function audit(e: { actor: string; action: string; entity: string; entityId?: string | number | bigint; before?: Prisma.InputJsonValue; after?: Prisma.InputJsonValue }) {
  await db().auditLog.create({
    data: { actor: e.actor, action: e.action, entity: e.entity, entityId: e.entityId == null ? null : String(e.entityId), before: e.before, after: e.after },
  });
}
