import { PageHeader } from "@/components/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function MilestonePage({ title, description, milestone, items, stats }: {
  title: string; description: string; milestone: string; items: string[]; stats: { label: string; value: number }[];
}) {
  return (
    <>
      <PageHeader title={title} description={description} />
      <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-4">
        {stats.map((s) => (
          <div key={s.label} className="rounded-lg border bg-card p-4">
            <p className="text-xs text-muted-foreground">{s.label}</p>
            <p className="mt-1 text-2xl font-semibold tabular-nums">{s.value}</p>
          </div>
        ))}
      </div>
      <Card>
        <CardHeader><CardTitle>Arrives in {milestone}</CardTitle></CardHeader>
        <CardContent>
          <ul className="list-disc space-y-1 pl-5 text-sm">{items.map((i) => <li key={i}>{i}</li>)}</ul>
          <p className="mt-3 text-xs text-muted-foreground">The database tables for this section already exist, so the data model won&apos;t change when the screens land.</p>
        </CardContent>
      </Card>
    </>
  );
}
