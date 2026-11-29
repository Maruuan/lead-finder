import { mediaUrl } from "@/lib/format";

export function Avatar({ path, name, size = 40 }: { path?: string | null; name: string; size?: number }) {
  const src = mediaUrl(path);
  const style = { width: size, height: size };
  return src ? (
    // eslint-disable-next-line @next/next/no-img-element -- auth-protected local media, no optimizer needed
    <img src={src} alt="" style={style} className="shrink-0 rounded-full border object-cover" />
  ) : (
    <span style={style} aria-hidden className="flex shrink-0 items-center justify-center rounded-full border bg-muted text-sm font-medium uppercase">
      {name.slice(0, 1)}
    </span>
  );
}
