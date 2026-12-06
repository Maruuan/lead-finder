import { PageHeader } from "@/components/page-header";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { requireUser } from "@/lib/auth/session";
import { db } from "@/lib/db";
import { FlagForm, SuppressionForm } from "./forms";

const fmt = new Intl.DateTimeFormat("en-GB", { dateStyle: "short", timeStyle: "short" });

export default async function CompliancePage() {
  await requireUser();
  const [flags, suppressions, suppressionCount, logs, permissionCount] = await Promise.all([
    db().systemFlag.findMany({ orderBy: { key: "asc" } }),
    db().suppressionEntry.findMany({ orderBy: { createdAt: "desc" }, take: 20 }),
    db().suppressionEntry.count(),
    db().auditLog.findMany({ orderBy: { at: "desc" }, take: 30 }),
    db().permission.count({ where: { status: "active" } }),
  ]);
  return (
    <>
      <PageHeader title="Compliance" description="Sending gate, data rules, do-not-contact list and audit trail. Not legal advice — apply your lawyer's conclusions here." />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>System switches</CardTitle>
            <CardDescription>Both ship OFF. Turning one on is logged with your name.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {flags.map((f) => <FlagForm key={f.key} flagKey={f.key} value={f.value} note={f.note} updatedBy={f.updatedBy} />)}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Sending gate</CardTitle>
            <CardDescription>Every outbound message is re-checked at send time. It is blocked unless all are true:</CardDescription>
          </CardHeader>
          <CardContent>
            <ol className="list-decimal space-y-1 pl-5 text-sm">
              <li>Sending switch is on</li>
              <li>Campaign and this template version are approved by you</li>
              <li>An active permission with written evidence covers this exact contact point and channel</li>
              <li>The clinic, person or number/email is not on the do-not-contact list</li>
            </ol>
            <p className="mt-3 text-sm text-muted-foreground">Active permissions on record: {permissionCount}. Blocked attempts are logged below.</p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Do-not-contact list ({suppressionCount})</CardTitle>
            <CardDescription>Only a fingerprint (hash) of the number/email is stored. Imports skip these and outreach is blocked.</CardDescription>
          </CardHeader>
          <CardContent>
            <SuppressionForm />
            {suppressions.length > 0 && (
              <ul className="mt-4 divide-y text-sm">
                {suppressions.map((s) => (
                  <li key={String(s.id)} className="flex justify-between gap-2 py-1.5">
                    <span>{s.reason.replaceAll("_", " ")} <span className="text-muted-foreground">· {s.source}</span></span>
                    <span className="text-muted-foreground">{fmt.format(s.createdAt)}</span>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Audit trail</CardTitle>
            <CardDescription>Append-only: the database refuses edits and deletions.</CardDescription>
          </CardHeader>
          <CardContent>
            {logs.length === 0 ? <p className="text-sm text-muted-foreground">Nothing yet.</p> : (
              <ul className="divide-y text-sm">
                {logs.map((l) => (
                  <li key={String(l.id)} className="py-1.5">
                    <span className="font-mono text-xs">{l.action}</span> · {l.entity}{l.entityId ? ` #${l.entityId}` : ""}
                    <span className="block text-xs text-muted-foreground">{fmt.format(l.at)} · {l.actor}</span>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>
    </>
  );
}
