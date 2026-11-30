import type { Metadata } from "next";
import { PasswordForm } from "./password-form";
import { PageHeader } from "@/components/page-header";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { MIN_PASSWORD_LENGTH } from "@/lib/auth/constants";
import { requireUser } from "@/lib/auth/dal";

export const metadata: Metadata = { title: "Change password · Lead Finder" };

export default async function ChangePasswordPage() {
  const user = await requireUser({ allowPasswordChange: true });

  return (
    <>
      <PageHeader title="Change password" description="Changing it signs out every other session." />
      {user.mustChangePassword ? (
        <Alert className="mb-6 max-w-sm">
          <AlertDescription>
            You are using the password generated on first start. Choose your own to continue.
          </AlertDescription>
        </Alert>
      ) : null}
      <PasswordForm minLength={MIN_PASSWORD_LENGTH} />
    </>
  );
}
