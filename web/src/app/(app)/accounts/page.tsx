import Link from "next/link";
import { EmptyState, PageHeader } from "@/components/page-header";
import { Avatar } from "@/components/avatar";
import { requireUser } from "@/lib/auth/session";
import { db } from "@/lib/db";
import { compact, relativeDays } from "@/lib/format";
import { analyzePrices } from "@/lib/settings";
import { AddAccountForm } from "./add-account-form";

export default async function AccountsPage() {
  await requireUser();
  const [accounts, prices] = await Promise.all([
    db().account.findMany({
      where: { isSeed: true },
      orderBy: { updatedAt: "desc" },
      include: { profilePicAsset: true, _count: { select: { posts: true } } },
    }),
    analyzePrices(),
  ]);
  return (
    <>
      <PageHeader title="Instagram" description="Analyze a clinic's Instagram: profile, posts and metrics. Results are cached; use Refresh to scrape again." />
      <AddAccountForm prices={prices} />
      <section className="mt-8" aria-labelledby="acc-list">
        <h2 id="acc-list" className="mb-3 text-lg font-semibold">Analyzed accounts</h2>
        {accounts.length === 0 ? (
          <EmptyState title="No accounts yet">Add one above to start.</EmptyState>
        ) : (
          <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {accounts.map((a) => (
              <li key={String(a.id)}>
                <Link href={`/accounts/${a.username}`} className="flex items-center gap-3 rounded-lg border bg-card p-4 transition-colors hover:bg-accent">
                  <Avatar path={a.profilePicAsset?.localPath} name={a.username} size={48} />
                  <div className="min-w-0">
                    <p className="truncate font-medium">@{a.username}</p>
                    <p className="truncate text-sm text-muted-foreground">
                      {compact(a.followers)} followers · {a._count.posts} posts saved
                    </p>
                    <p className="text-xs text-muted-foreground">Scraped {relativeDays(a.lastScrapedAt)}</p>
                  </div>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  );
}
