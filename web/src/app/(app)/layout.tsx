import Link from "next/link";
import { logoutAction } from "@/app/actions/auth";
import { Nav } from "@/components/nav";
import { Button } from "@/components/ui/button";
import { requireUser } from "@/lib/auth/session";

export const dynamic = "force-dynamic";

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const user = await requireUser();
  return (
    <div className="flex min-h-dvh flex-col md:flex-row">
      <aside className="border-b p-3 md:w-56 md:shrink-0 md:border-b-0 md:border-r md:p-4">
        <p className="mb-3 px-3 text-sm font-semibold md:mb-6">IG Lead Finder</p>
        <Nav />
        <form action={logoutAction} className="mt-3 md:mt-8">
          <p className="mb-2 hidden px-3 text-xs text-muted-foreground md:block">Signed in as {user.username}</p>
          <Button type="submit" variant="ghost" size="sm" className="w-full justify-start">
            Log out
          </Button>
        </form>
      </aside>
      <main className="min-w-0 flex-1 p-4 md:p-8">
        {user.mustChangePassword && (
          <div
            role="status"
            className="mb-6 rounded-md border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-200"
          >
            You are still using the generated password.{" "}
            <Link className="font-medium underline" href="/settings/password">
              Change it now
            </Link>
            .
          </div>
        )}
        {children}
      </main>
    </div>
  );
}
