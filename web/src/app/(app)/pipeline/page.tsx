import { MilestonePage } from "@/components/milestone-page";
import { requireUser } from "@/lib/auth/session";
import { db } from "@/lib/db";

export default async function PipelinePage() {
  await requireUser();
  const [open, won, lost, field] = await Promise.all([
    db().opportunity.count({ where: { stage: { notIn: ["won", "lost"] } } }),
    db().opportunity.count({ where: { stage: "won" } }),
    db().opportunity.count({ where: { stage: "lost" } }),
    db().opportunity.count({ where: { sourceChannel: "field" } }),
  ]);
  return (
    <MilestonePage title="Sales pipeline" description="Qualified → meeting → audit → proposal → negotiation → won/lost." milestone="M4"
      stats={[{ label: "Open", value: open }, { label: "Won", value: won }, { label: "Lost", value: lost }, { label: "From field visits", value: field }]}
      items={["Board by stage with deal value (EGP) and source channel (remote / field / inbound)", "Stage changes only by you (AI never moves a deal)", "Feeds analytics: remote and field funnels reported separately"]} />
  );
}
