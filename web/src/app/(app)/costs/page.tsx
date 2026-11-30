import type { Metadata } from "next";
import { CircleDollarSign } from "lucide-react";
import { EmptyState } from "@/components/empty-state";
import { PageHeader } from "@/components/page-header";
import { requireUser } from "@/lib/auth/dal";

export const metadata: Metadata = { title: "Costs · Lead Finder" };

export default async function Page() {
  await requireUser();
  return (
    <>
      <PageHeader title="Costs" description="Spend by provider this month, against your budget." />
      <EmptyState icon={CircleDollarSign} title="No spend yet">
        Every external call (Apify, AI models, search APIs) is logged with its cost and shown here.
      </EmptyState>
    </>
  );
}
