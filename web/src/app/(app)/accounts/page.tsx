import type { Metadata } from "next";
import { BriefcaseBusiness } from "lucide-react";
import { EmptyState } from "@/components/empty-state";
import { PageHeader } from "@/components/page-header";
import { requireUser } from "@/lib/auth/dal";

export const metadata: Metadata = { title: "Accounts · Lead Finder" };

export default async function Page() {
  await requireUser();
  return (
    <>
      <PageHeader title="Accounts" description="Seed brands you have analyzed." />
      <EmptyState icon={BriefcaseBusiness} title="No accounts yet">
        Adding an Instagram account and analyzing its content arrives in Phase 3.
      </EmptyState>
    </>
  );
}
