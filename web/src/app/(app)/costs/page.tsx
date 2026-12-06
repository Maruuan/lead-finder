import { EmptyState, PageHeader } from "@/components/page-header";
import { requireUser } from "@/lib/auth/session";
import { spendByProviderThisMonth, usd } from "@/lib/queries";

export default async function CostsPage() {
  await requireUser();
  const rows = await spendByProviderThisMonth();
  return (
    <>
      <PageHeader title="Costs" description="Spend this month by provider (every external call is logged)." />
      {rows.length === 0 ? (
        <EmptyState title="No spend recorded this month" />
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table className="w-full text-sm">
            <thead className="bg-muted/50 text-left text-muted-foreground">
              <tr>
                <th scope="col" className="px-4 py-2 font-medium">Provider</th>
                <th scope="col" className="px-4 py-2 text-right font-medium">Calls</th>
                <th scope="col" className="px-4 py-2 text-right font-medium">Estimated</th>
                <th scope="col" className="px-4 py-2 text-right font-medium">Actual</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {rows.map((r) => (
                <tr key={r.provider}>
                  <td className="px-4 py-2">{r.provider}</td>
                  <td className="px-4 py-2 text-right tabular-nums">{r.calls}</td>
                  <td className="px-4 py-2 text-right tabular-nums">{usd(r.estimatedUsd)}</td>
                  <td className="px-4 py-2 text-right tabular-nums">{r.actualUsd == null ? "—" : usd(r.actualUsd)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
