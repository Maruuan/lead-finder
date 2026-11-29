import Link from "next/link";
import { PageHeader } from "@/components/page-header";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { requireUser } from "@/lib/auth/session";

const SECTIONS = [
  { title: "Password", desc: "Change the admin password.", href: "/settings/password" },
  { title: "API keys", desc: "Status of Apify, Gemini and SERP keys (Phase 9)." },
  { title: "Models", desc: "Model per stage (Phase 4)." },
  { title: "Scoring weights", desc: "Engagement / views / conversation (Phase 5)." },
  { title: "Budgets & cache", desc: "Caps, confirmation threshold, cache window (Phase 3)." },
  { title: "Branding", desc: "Logo and colors for PDF reports (Phase 6)." },
] as const;

export default async function SettingsPage() {
  await requireUser();
  return (
    <>
      <PageHeader title="Settings" />
      <div className="grid gap-4 md:grid-cols-2">
        {SECTIONS.map((s) => {
          const body = (
            <Card className={"href" in s ? "transition-colors hover:bg-accent" : "opacity-60"}>
              <CardHeader>
                <CardTitle>{s.title}</CardTitle>
                <CardDescription>{s.desc}</CardDescription>
              </CardHeader>
            </Card>
          );
          return "href" in s ? (
            <Link key={s.title} href={s.href} className="rounded-lg focus-visible:outline-2">
              {body}
            </Link>
          ) : (
            <div key={s.title} aria-disabled="true">
              {body}
            </div>
          );
        })}
      </div>
    </>
  );
}
