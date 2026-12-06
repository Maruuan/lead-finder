/** Simple descriptive metrics until the Phase 5 scoring system lands. Nulls (hidden) are excluded, never counted as 0. */
export function median(values: (number | null | undefined)[]): number | null {
  const v = values.filter((x): x is number => typeof x === "number").sort((a, b) => a - b);
  if (v.length === 0) return null;
  const mid = Math.floor(v.length / 2);
  return v.length % 2 ? v[mid]! : (v[mid - 1]! + v[mid]!) / 2;
}

type P = { likes: number | null; comments: number | null; views: number | null; type: string };

export function accountMetrics(posts: P[], followers: number | null) {
  const er = posts.map((p) =>
    followers && p.likes != null && p.comments != null ? (p.likes + p.comments) / followers : null,
  );
  return {
    medianLikes: median(posts.map((p) => p.likes)),
    medianComments: median(posts.map((p) => p.comments)),
    medianViews: median(posts.filter((p) => p.type === "reel" || p.type === "video").map((p) => p.views)),
    medianEngagementRate: median(er),
    hiddenLikes: posts.filter((p) => p.likes == null).length,
  };
}
