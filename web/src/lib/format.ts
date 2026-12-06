const nf = new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 });

/** 12400 -> "12.4K"; null/undefined -> "—" (unknown/hidden is never shown as 0). */
export function compact(n: number | null | undefined): string {
  return n == null ? "—" : nf.format(n);
}

export function relativeDays(d: Date | null | undefined, now = new Date()): string {
  if (!d) return "never";
  const days = Math.floor((now.getTime() - d.getTime()) / 86_400_000);
  if (days <= 0) return "today";
  if (days === 1) return "yesterday";
  return `${days} days ago`;
}

export function mediaUrl(localPath: string | null | undefined): string | null {
  return localPath ? `/api/media/${localPath.split("/").map(encodeURIComponent).join("/")}` : null;
}
