import { EmptyState, PageHeader } from "@/components/page-header";
import { requireUser } from "@/lib/auth/session";
import { db } from "@/lib/db";

export default async function LeadsPage() {
  await requireUser();
  const count = await db().lead.count();
  return (
    <>
      <PageHeader title="Leads" description="Lookalike business accounts, qualified and tracked." />
      {count === 0 && <EmptyState title="No leads yet">Lead discovery arrives in Phase 7.</EmptyState>}
    </>
  );
}
