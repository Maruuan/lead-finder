import { redirect } from "next/navigation";
import { getCurrentUser } from "@/lib/auth/session";
import { LoginForm } from "./login-form";

export const dynamic = "force-dynamic";

export default async function LoginPage() {
  if (await getCurrentUser()) redirect("/");
  return (
    <main className="flex min-h-dvh items-center justify-center p-4">
      <div className="w-full max-w-sm">
        <h1 className="mb-1 text-xl font-semibold">IG Lead Finder</h1>
        <p className="mb-6 text-sm text-muted-foreground">Sign in to continue.</p>
        <LoginForm />
      </div>
    </main>
  );
}
