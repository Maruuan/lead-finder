"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  BarChart3, Building2, ChartLine, Camera, Gauge, ListChecks, MapPin, Send, Settings, ShieldCheck, SquareCheck, SquareKanban,
} from "lucide-react";
import { cn } from "@/lib/utils";

const GROUPS = [
  {
    label: "Acquisition",
    items: [
      { href: "/", label: "Dashboard", icon: Gauge },
      { href: "/clinics", label: "Market intelligence", icon: Building2 },
      { href: "/field", label: "Field operations", icon: MapPin },
      { href: "/outreach", label: "Remote outreach", icon: Send },
      { href: "/approvals", label: "Founder approvals", icon: SquareCheck },
      { href: "/pipeline", label: "Sales pipeline", icon: SquareKanban },
      { href: "/analytics", label: "Analytics", icon: ChartLine },
    ],
  },
  {
    label: "Research",
    items: [{ href: "/accounts", label: "Instagram", icon: Camera }],
  },
  {
    label: "Admin",
    items: [
      { href: "/compliance", label: "Compliance", icon: ShieldCheck },
      { href: "/jobs", label: "Jobs", icon: ListChecks },
      { href: "/costs", label: "Costs", icon: BarChart3 },
      { href: "/settings", label: "Settings", icon: Settings },
    ],
  },
] as const;

export function Nav() {
  const path = usePathname();
  return (
    <nav aria-label="Main" className="flex gap-1 overflow-x-auto md:flex-col md:gap-4">
      {GROUPS.map((g) => (
        <div key={g.label} className="flex gap-1 md:flex-col">
          <p className="hidden px-3 pb-1 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground md:block">{g.label}</p>
          {g.items.map(({ href, label, icon: Icon }) => {
            const active = href === "/" ? path === "/" : path === href || path.startsWith(`${href}/`);
            return (
              <Link
                key={href}
                href={href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "flex items-center gap-2 whitespace-nowrap rounded-md px-3 py-2 text-sm text-muted-foreground hover:bg-accent hover:text-accent-foreground",
                  active && "bg-accent font-medium text-accent-foreground",
                )}
              >
                <Icon className="size-4" aria-hidden />
                {label}
              </Link>
            );
          })}
        </div>
      ))}
    </nav>
  );
}
