import type { Metadata } from "next";
import { Users } from "lucide-react";
import { EmptyState } from "@/components/empty-state";
import { PageHeader } from "@/components/page-header";
import { requireUser } from "@/lib/auth/dal";

export const metadata: Metadata = { title: "Leads · Lead Finder" };

export default async function Page() {
  await requireUser();
  return (
    <>
      <PageHeader title="Leads" description="Lookalike business accounts, their scores and your outreach status." />
      <EmptyState icon={Users} title="No leads yet">
        Lead discovery arrives in Phase 7 and qualification in Phase 8.
      </EmptyState>
    </>
  );
}
