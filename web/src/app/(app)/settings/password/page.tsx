import { PageHeader } from "@/components/page-header";
import { requireUser } from "@/lib/auth/session";
import { ChangePasswordForm } from "./change-password-form";

export default async function PasswordPage() {
  await requireUser();
  return (
    <>
      <PageHeader title="Change password" description="At least 12 characters. All other sessions are signed out." />
      <ChangePasswordForm />
    </>
  );
}
