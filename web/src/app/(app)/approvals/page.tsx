import { MilestonePage } from "@/components/milestone-page";
import { requireUser } from "@/lib/auth/session";
import { db } from "@/lib/db";

export default async function ApprovalsPage() {
  await requireUser();
  const [pending, decided] = await Promise.all([
    db().approval.count({ where: { status: "pending" } }),
    db().approval.count({ where: { status: { not: "pending" } } }),
  ]);
  return (
    <MilestonePage title="Founder approvals" description="The system prepares decisions; you make them." milestone="M4"
      stats={[{ label: "Waiting for you", value: pending }, { label: "Decided", value: decided }]}
      items={["One queue for campaigns, templates, qualified opportunities, meetings and proposals", "Each item shows clinic profile, verified contact + how obtained, permission history, research rationale and a suggested next step",
        "Your decisions: approve meeting, request more research, approve proposal, return to follow-up, reject/close", "Every decision is audited"]} />
  );
}
