import type { Metadata } from "next";
import Link from "next/link";
import { PageHeader } from "@/components/page-header";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { requireUser } from "@/lib/auth/dal";

export const metadata: Metadata = { title: "Settings · Lead Finder" };

export default async function SettingsPage({
  searchParams,
}: {
  searchParams: Promise<{ password?: string }>;
}) {
  const user = await requireUser();
  const { password } = await searchParams;

  return (
    <>
      <PageHeader
        title="Settings"
        description="API key status, models, scoring weights, budgets and branding arrive in later phases."
      />
      {password === "changed" ? (
        <Alert className="mb-6 max-w-xl" aria-live="polite">
          <AlertDescription>Password changed. Other sessions were signed out.</AlertDescription>
        </Alert>
      ) : null}
      <Card className="max-w-xl">
        <CardHeader>
          <CardTitle>
            <h2>Account</h2>
          </CardTitle>
          <CardDescription>Signed in as {user.username}.</CardDescription>
        </CardHeader>
        <CardContent>
          <Link href="/settings/password" className={buttonVariants({ variant: "outline" })}>
            Change password
          </Link>
        </CardContent>
      </Card>
    </>
  );
}
