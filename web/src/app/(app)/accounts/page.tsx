import { EmptyState, PageHeader } from "@/components/page-header";
import { requireUser } from "@/lib/auth/session";
import { db } from "@/lib/db";

export default async function AccountsPage() {
  await requireUser();
  const count = await db().account.count({ where: { isSeed: true } });
  return (
    <>
      <PageHeader title="Accounts" description="Seed brands you analyze." />
      {count === 0 && <EmptyState title="No accounts yet">The “Add account” form arrives in Phase 3.</EmptyState>}
    </>
  );
}
