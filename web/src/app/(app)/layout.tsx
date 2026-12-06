import Link from "next/link";
import { logoutAction } from "@/app/actions/auth";
import { Nav } from "@/components/nav";
import { Button } from "@/components/ui/button";
import { requireUser } from "@/lib/auth/session";
import { db } from "@/lib/db";
import { isDemo } from "@/lib/env";

export const dynamic = "force-dynamic";

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const user = await requireUser();
  const sending = await db().systemFlag.findUnique({ where: { key: "sending_enabled" } });
  return (
    <div className="flex min-h-dvh flex-col md:flex-row">
      <aside className="border-b p-3 md:w-56 md:shrink-0 md:border-b-0 md:border-r md:p-4">
        <p className="mb-3 px-3 text-sm font-semibold md:mb-6">Menes Lab <span className="font-normal text-muted-foreground">| Acquisition</span></p>
        <Nav />
        <form action={logoutAction} className="mt-3 md:mt-8">
          <p className="mb-2 hidden px-3 text-xs text-muted-foreground md:block">Signed in as {user.username}</p>
          <Button type="submit" variant="ghost" size="sm" className="w-full justify-start">
            Log out
          </Button>
        </form>
      </aside>
      <main className="min-w-0 flex-1 p-4 md:p-8">
        {isDemo() && (
          <div role="status" className="mb-4 rounded-md border border-sky-300 bg-sky-50 px-4 py-2 text-sm text-sky-900 dark:border-sky-800 dark:bg-sky-950 dark:text-sky-200">
            <strong>Online demo</strong> with fictional clinics. Imports, scraping and background jobs run only in the full app. Don&apos;t enter real clinic or contact data here.
          </div>
        )}
        {sending?.value && (
          <div role="status" className="mb-4 rounded-md border border-red-300 bg-red-50 px-4 py-2 text-sm text-red-900 dark:border-red-800 dark:bg-red-950 dark:text-red-200">
            Outbound sending is <strong>ENABLED</strong>. <Link className="underline" href="/compliance">Compliance settings</Link>
          </div>
        )}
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
