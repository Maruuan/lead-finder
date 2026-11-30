import type { Metadata } from "next";
import { LayoutDashboard } from "lucide-react";
import { EmptyState } from "@/components/empty-state";
import { PageHeader } from "@/components/page-header";
import { requireUser } from "@/lib/auth/dal";

export const metadata: Metadata = { title: "Overview · Lead Finder" };

export default async function OverviewPage() {
  await requireUser();
  return (
    <>
      <PageHeader title="Overview" description="Recent jobs, live progress and this month's spend." />
      <EmptyState icon={LayoutDashboard} title="Nothing here yet">
        Recent jobs and spending will appear here once you analyze your first account.
      </EmptyState>
    </>
  );
}
