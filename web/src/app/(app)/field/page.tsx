import { MilestonePage } from "@/components/milestone-page";
import { requireUser } from "@/lib/auth/session";
import { db } from "@/lib/db";

export default async function FieldPage() {
  await requireUser();
  const [planned, done, permissions] = await Promise.all([
    db().fieldVisit.count({ where: { status: "planned" } }),
    db().fieldVisit.count({ where: { status: "done" } }),
    db().permission.count({ where: { method: "field_visit" } }),
  ]);
  return (
    <MilestonePage title="Field operations" description="Geographic visit queue driven by priority scores." milestone="M3"
      stats={[{ label: "Planned visits", value: planned }, { label: "Completed visits", value: done }, { label: "Permissions from visits", value: permissions }]}
      items={["Visit queue by area and priority, clustered into routes", "Visit brief: address + Google Maps, research summary, why selected, contact history, suggested introduction, questions to find the marketing contact",
        "Mobile outcome form with the 7 outcomes (decision-maker met … requested no contact)", "Permission capture with evidence, follow-up scheduling, automatic suppression on 'no contact'"]} />
  );
}
