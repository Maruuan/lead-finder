import { LogOut } from "lucide-react";
import { logout } from "./actions";
import { AppNav } from "@/components/app-nav";
import { Button } from "@/components/ui/button";
import { requireUser } from "@/lib/auth/dal";

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  // Pages check again themselves (layouts don't re-run on client navigation).
  const user = await requireUser({ allowPasswordChange: true });

  return (
    <div className="min-h-dvh md:grid md:grid-cols-[220px_1fr]">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-background focus:px-3 focus:py-2"
      >
        Skip to content
      </a>
      <aside className="flex flex-col gap-4 border-b p-3 md:min-h-dvh md:border-b-0 md:border-r">
        <div className="px-3 pt-1 text-sm font-semibold">Lead Finder</div>
        <AppNav />
        <div className="mt-auto hidden items-center justify-between gap-2 px-3 md:flex">
          <span className="truncate text-xs text-muted-foreground" title={user.username}>
            {user.username}
          </span>
          <form action={logout}>
            <Button type="submit" variant="ghost" size="sm">
              <LogOut aria-hidden="true" />
              Log out
            </Button>
          </form>
        </div>
      </aside>
      <main id="main" className="p-4 md:p-8">
        {children}
        <form action={logout} className="mt-10 md:hidden">
          <Button type="submit" variant="outline" size="sm">
            <LogOut aria-hidden="true" />
            Log out
          </Button>
        </form>
      </main>
    </div>
  );
}
