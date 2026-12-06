import { notFound } from "next/navigation";
import { refreshAccountAction } from "@/app/actions/accounts";
import { Avatar } from "@/components/avatar";
import { PostCard } from "@/components/post-card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { requireUser } from "@/lib/auth/session";
import { db } from "@/lib/db";
import { compact, relativeDays } from "@/lib/format";
import { accountMetrics } from "@/lib/metrics";
import { cacheWindowDays, estimateAnalyzeUsd } from "@/lib/settings";
import { normalizeUsername } from "@/lib/usernames";

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-lg border bg-card p-4">
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="mt-1 text-xl font-semibold tabular-nums">{value}</p>
      {hint && <p className="mt-0.5 text-xs text-muted-foreground">{hint}</p>}
    </div>
  );
}

export default async function AccountPage({ params, searchParams }: {
  params: Promise<{ username: string }>;
  searchParams: Promise<{ error?: string }>;
}) {
  await requireUser();
  const username = normalizeUsername((await params).username);
  if (!username) notFound();
  const acc = await db().account.findUnique({
    where: { username },
    include: {
      profilePicAsset: true,
      posts: { orderBy: { postedAt: "desc" }, include: { media: { orderBy: { slideIndex: "asc" } } } },
    },
  });
  if (!acc) notFound();
  const { error } = await searchParams;
  const [windowDays, refreshEstimate] = await Promise.all([cacheWindowDays(), estimateAnalyzeUsd(30)]);
  const m = accountMetrics(acc.posts, acc.followers);
  const fresh = acc.lastScrapedAt && Date.now() - acc.lastScrapedAt.getTime() < windowDays * 86_400_000;

  return (
    <>
      <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex gap-4">
          <Avatar path={acc.profilePicAsset?.localPath} name={acc.username} size={72} />
          <div className="min-w-0">
            <h1 className="text-2xl font-semibold tracking-tight">@{acc.username}</h1>
            {acc.fullName && <p className="text-sm">{acc.fullName}</p>}
            <div className="mt-2 flex flex-wrap gap-1.5">
              {acc.isBusiness && <Badge tone="info">Business</Badge>}
              {acc.isVerified && <Badge tone="info">Verified</Badge>}
              {acc.category && <Badge>{acc.category}</Badge>}
              {acc.detectedRegion && <Badge>Region {acc.detectedRegion}</Badge>}
              {acc.detectedLanguage && <Badge>Lang {acc.detectedLanguage}</Badge>}
            </div>
            {acc.bio && <p className="mt-3 max-w-2xl whitespace-pre-line text-sm">{acc.bio}</p>}
            <dl className="mt-3 grid gap-x-6 gap-y-1 text-sm sm:grid-cols-[auto_1fr]">
              {acc.email && (<><dt className="text-muted-foreground">Email</dt><dd><a className="underline" href={`mailto:${acc.email}`}>{acc.email}</a></dd></>)}
              {acc.phone && (<><dt className="text-muted-foreground">Phone</dt><dd>{acc.phone}</dd></>)}
              {acc.externalUrl && (<><dt className="text-muted-foreground">Website</dt><dd className="truncate"><a className="underline" href={acc.externalUrl} rel="noopener noreferrer nofollow" target="_blank">{acc.externalUrl}</a></dd></>)}
            </dl>
          </div>
        </div>
        <form action={refreshAccountAction} className="flex flex-col items-start gap-1 sm:items-end">
          <input type="hidden" name="username" value={acc.username} />
          <Button type="submit" variant="outline">Refresh (≈ ${refreshEstimate.toFixed(2)})</Button>
          <p className="text-xs text-muted-foreground">
            Scraped {relativeDays(acc.lastScrapedAt)}{fresh ? ` · cached for ${windowDays} days` : " · cache expired"}
          </p>
        </form>
      </div>
      {error && <p role="alert" className="mb-4 rounded-md bg-red-50 p-3 text-sm text-red-900 dark:bg-red-950 dark:text-red-200">{error}</p>}

      <section aria-label="Account metrics" className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <Stat label="Followers" value={compact(acc.followers)} />
        <Stat label="Following" value={compact(acc.following)} />
        <Stat label="Posts (total)" value={compact(acc.postsCount)} hint={`${acc.posts.length} saved here`} />
        <Stat label="Median likes" value={compact(m.medianLikes)} hint={m.hiddenLikes ? `${m.hiddenLikes} post(s) hide likes` : undefined} />
        <Stat label="Median views (reels)" value={compact(m.medianViews)} />
        <Stat label="Median engagement" value={m.medianEngagementRate == null ? "—" : `${(m.medianEngagementRate * 100).toFixed(2)}%`} hint="(likes + comments) / followers" />
      </section>

      <section className="mt-8" aria-labelledby="posts-h">
        <h2 id="posts-h" className="mb-3 text-lg font-semibold">Posts</h2>
        <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5">
          {acc.posts.map((p) => (
            <li key={String(p.id)}><PostCard post={p} /></li>
          ))}
        </ul>
      </section>
    </>
  );
}
