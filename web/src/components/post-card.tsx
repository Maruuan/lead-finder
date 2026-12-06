import { Film, Heart, Images, MessageCircle, Play } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { compact, mediaUrl } from "@/lib/format";

type Media = { kind: string; localPath: string | null; slideIndex: number };
type PostView = {
  shortcode: string | null;
  type: string;
  caption: string | null;
  postedAt: Date | null;
  likes: number | null;
  comments: number | null;
  views: number | null;
  media: Media[];
};

const fmt = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric" });

export function PostCard({ post }: { post: PostView }) {
  const cover = post.media.find((m) => m.kind === "thumbnail") ?? post.media.find((m) => m.kind === "image");
  const src = mediaUrl(cover?.localPath);
  const href = post.shortcode ? `https://www.instagram.com/p/${post.shortcode}/` : undefined;
  const Icon = post.type === "carousel" ? Images : post.type === "reel" ? Film : post.type === "video" ? Play : null;
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className="group block overflow-hidden rounded-lg border bg-card">
      <div className="relative aspect-square bg-muted">
        {src ? (
          // eslint-disable-next-line @next/next/no-img-element -- auth-protected local media
          <img src={src} alt={post.caption?.slice(0, 120) ?? `${post.type} post`} className="h-full w-full object-cover" loading="lazy" />
        ) : (
          <span className="flex h-full items-center justify-center text-xs text-muted-foreground">No media</span>
        )}
        {Icon && <Icon className="absolute right-2 top-2 size-5 text-white drop-shadow" aria-label={post.type} />}
      </div>
      <div className="space-y-1 p-3 text-xs">
        <div className="flex items-center justify-between">
          <Badge>{post.type}</Badge>
          <span className="text-muted-foreground">{post.postedAt ? fmt.format(post.postedAt) : ""}</span>
        </div>
        <div className="flex flex-wrap gap-3 tabular-nums">
          <span className="inline-flex items-center gap-1" title={post.likes == null ? "Likes hidden" : "Likes"}>
            <Heart className="size-3.5" aria-hidden /> {post.likes == null ? "hidden" : compact(post.likes)}
          </span>
          <span className="inline-flex items-center gap-1" title="Comments"><MessageCircle className="size-3.5" aria-hidden /> {compact(post.comments)}</span>
          {post.views != null && <span className="inline-flex items-center gap-1" title="Views"><Play className="size-3.5" aria-hidden /> {compact(post.views)}</span>}
        </div>
        {post.caption && <p className="line-clamp-2 text-muted-foreground">{post.caption}</p>}
      </div>
    </a>
  );
}
