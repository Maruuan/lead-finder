import Link from "next/link";
import { EmptyState, PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import type { Prisma } from "@/generated/prisma/client";
import { requireUser } from "@/lib/auth/session";
import { db } from "@/lib/db";
import { isDemo } from "@/lib/env";
import { ImportForm } from "./import-form";
import { ResearchButton } from "./research-buttons";

const STATUSES = ["new", "researching", "qualified", "deprioritized", "client", "closed"] as const;
const PAGE = 50;

export default async function ClinicsPage({ searchParams }: { searchParams: Promise<{ q?: string; city?: string; status?: string; page?: string }> }) {
  await requireUser();
  const sp = await searchParams;
  const q = (sp.q ?? "").trim().slice(0, 100);
  const status = STATUSES.find((s) => s === sp.status);
  const page = Math.max(1, Number(sp.page) || 1);
  const where: Prisma.ClinicWhereInput = {
    ...(q ? { OR: [{ name: { contains: q, mode: "insensitive" } }, { websiteDomain: { contains: q.toLowerCase() } }] } : {}),
    ...(sp.city ? { branches: { some: { city: { equals: sp.city, mode: "insensitive" } } } } : {}),
    ...(status ? { status } : {}),
  };
  const [total, rows, cities, newCount] = await Promise.all([
    db().clinic.count({ where }),
    db().clinic.findMany({
      where,
      orderBy: { updatedAt: "desc" },
      take: PAGE,
      skip: (page - 1) * PAGE,
      include: {
        branches: { select: { city: true, area: true }, take: 3 },
        socialAccounts: { select: { username: true } },
        scores: { orderBy: { computedAt: "desc" }, take: 1 },
        _count: { select: { branches: true, contacts: true } },
      },
    }),
    db().branch.groupBy({ by: ["city"], _count: { _all: true }, where: { city: { not: null } }, orderBy: { _count: { city: "desc" } }, take: 30 }),
    db().clinic.count({ where: { status: "new" } }),
  ]);
  const pages = Math.max(1, Math.ceil(total / PAGE));
  const qs = (p: number) => `?${new URLSearchParams({ ...(q && { q }), ...(sp.city && { city: sp.city }), ...(status && { status }), page: String(p) })}`;

  return (
    <>
      <PageHeader title="Market intelligence" description={`${total} clinic record${total === 1 ? "" : "s"}. One record per business; locations are branches.`} />
      <ImportForm />
      {!isDemo() && total > 0 && (
        <div className="mt-4 flex flex-wrap items-start gap-3">
          <ResearchButton kind="allNew" label={`Research all new (${Math.min(newCount, 50)}${newCount > 50 ? ` of ${newCount}` : ""})`} />
          <ResearchButton kind="rescore" variant="outline" label="Recompute scores" />
          <p className="max-w-md text-xs text-muted-foreground">Research reads each clinic&apos;s website and linked Instagram data and asks the local AI for a cited brief. Recompute re-scores from saved data only (no network) — use it after changing scoring settings.</p>
        </div>
      )}

      <form className="mt-6 flex flex-wrap items-end gap-2" role="search">
        <Input name="q" defaultValue={q} placeholder="Search name or website" className="w-64" aria-label="Search clinics" />
        <select name="city" defaultValue={sp.city ?? ""} aria-label="City" className="h-9 rounded-md border border-input bg-transparent px-2 text-sm">
          <option value="">All cities</option>
          {cities.map((c) => <option key={c.city} value={c.city ?? ""}>{c.city} ({c._count._all})</option>)}
        </select>
        <select name="status" defaultValue={status ?? ""} aria-label="Status" className="h-9 rounded-md border border-input bg-transparent px-2 text-sm">
          <option value="">Any status</option>
          {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
        <Button type="submit" variant="outline">Filter</Button>
      </form>

      <section className="mt-4">
        {rows.length === 0 ? (
          <EmptyState title={total === 0 && !q ? "No clinics yet" : "No matches"}>
            {total === 0 && !q ? "Import your clinic list above to get started." : "Try a different search."}
          </EmptyState>
        ) : (
          <div className="overflow-x-auto rounded-lg border">
            <table className="w-full text-sm">
              <thead className="bg-muted/50 text-left text-muted-foreground">
                <tr>
                  <th scope="col" className="px-4 py-2 font-medium">Clinic</th>
                  <th scope="col" className="px-4 py-2 font-medium">Location</th>
                  <th scope="col" className="px-4 py-2 font-medium">Specialty</th>
                  <th scope="col" className="px-4 py-2 font-medium">Instagram</th>
                  <th scope="col" className="px-4 py-2 text-right font-medium">Score</th>
                  <th scope="col" className="px-4 py-2 font-medium">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {rows.map((c) => (
                  <tr key={String(c.id)} className="hover:bg-accent/50">
                    <td className="px-4 py-2">
                      <Link href={`/clinics/${c.id}`} className="font-medium underline-offset-4 hover:underline">{c.name}</Link>
                      <div className="text-xs text-muted-foreground">{c._count.branches} branch{c._count.branches === 1 ? "" : "es"} · {c.websiteDomain ?? "no website"}</div>
                    </td>
                    <td className="px-4 py-2 text-muted-foreground">{[...new Set(c.branches.map((b) => [b.area, b.city].filter(Boolean).join(", ")))].join(" · ") || "—"}</td>
                    <td className="px-4 py-2">{c.specialties.slice(0, 2).join(", ") || "—"}</td>
                    <td className="px-4 py-2">{c.socialAccounts[0] ? `@${c.socialAccounts[0].username}` : "—"}</td>
                    <td className="px-4 py-2 text-right tabular-nums">
                      {c.scores[0] ? <>{c.scores[0].total} <span className="text-xs text-muted-foreground">{c.scores[0].band}</span></> : "—"}
                    </td>
                    <td className="px-4 py-2"><Badge>{c.status}</Badge></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {pages > 1 && (
          <nav aria-label="Pagination" className="mt-3 flex items-center gap-3 text-sm">
            {page > 1 && <Link className="underline" href={qs(page - 1)}>Previous</Link>}
            <span className="text-muted-foreground">Page {page} of {pages}</span>
            {page < pages && <Link className="underline" href={qs(page + 1)}>Next</Link>}
          </nav>
        )}
      </section>
    </>
  );
}
