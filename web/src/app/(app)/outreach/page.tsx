import { MilestonePage } from "@/components/milestone-page";
import { requireUser } from "@/lib/auth/session";
import { db } from "@/lib/db";

export default async function OutreachPage() {
  await requireUser();
  const [campaigns, drafts, blocked, sent] = await Promise.all([
    db().campaign.count(),
    db().outreachMessage.count({ where: { state: { in: ["drafted", "approved", "eligible"] } } }),
    db().outreachMessage.count({ where: { state: "blocked" } }),
    db().outreachMessage.count({ where: { state: "sent" } }),
  ]);
  return (
    <MilestonePage title="Remote outreach" description="Permission-aware outreach. Sending is OFF until the compliance gate is cleared." milestone="M5"
      stats={[{ label: "Campaigns", value: campaigns }, { label: "Drafts", value: drafts }, { label: "Blocked by gate", value: blocked }, { label: "Sent", value: sent }]}
      items={["Campaigns with versioned templates (Arabic/English), each version approved by you", "Drafts personalised from research by local AI (never sent automatically)",
        "Reply classification (interested, referral, wrong contact, info request, not interested, unsubscribe)", "Unsubscribe → do-not-contact list automatically; sending gate enforced on every message"]} />
  );
}
