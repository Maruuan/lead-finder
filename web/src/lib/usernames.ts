/** Same rules as the worker and the actor: lowercase, no "@", [a-z0-9._]{1,30}, not a reserved path. */
const USERNAME_RE = /^[a-z0-9._]{1,30}$/;
const URL_USER_RE = /instagram\.com\/([A-Za-z0-9._]{1,30})\/?(?:[?#].*)?$/i;
const RESERVED = new Set(["p", "reel", "reels", "explore", "stories", "tv", "accounts", "about", "legal", "direct", "developer"]);

export function normalizeUsername(raw: string): string | null {
  let s = raw.trim();
  const m = URL_USER_RE.exec(s);
  if (m?.[1]) s = m[1];
  s = s.replace(/^@+/, "").toLowerCase();
  return RESERVED.has(s) || !USERNAME_RE.test(s) ? null : s;
}
