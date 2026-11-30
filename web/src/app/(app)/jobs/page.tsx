import type { Metadata } from "next";
import { ListChecks } from "lucide-react";
import { EmptyState } from "@/components/empty-state";
import { PageHeader } from "@/components/page-header";
import { requireUser } from "@/lib/auth/dal";

export const metadata: Metadata = { title: "Jobs · Lead Finder" };

export default async function Page() {
  await requireUser();
  return (
    <>
      <PageHeader title="Jobs" description="Scrapes, analyses and searches, with live progress." />
      <EmptyState icon={ListChecks} title="No jobs yet">
        Every scrape, analysis and lead search will be listed here with its progress and cost.
      </EmptyState>
    </>
  );
}
