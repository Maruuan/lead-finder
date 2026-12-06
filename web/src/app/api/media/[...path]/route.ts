import { createReadStream } from "node:fs";
import { stat } from "node:fs/promises";
import path from "node:path";
import { Readable } from "node:stream";
import { NextResponse } from "next/server";
import { authed } from "@/lib/auth/api";
import { env } from "@/lib/env";

export const dynamic = "force-dynamic";

const TYPES: Record<string, string> = {
  ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".heic": "image/heic", ".mp4": "video/mp4",
};

/** Serves files from MEDIA_ROOT to the signed-in user only. Path traversal is rejected. */
export const GET = authed<{ path: string[] }>(async (_req, { params }) => {
  const { path: parts } = await params;
  const root = path.resolve(env().MEDIA_ROOT);
  const file = path.resolve(root, ...parts.map((p) => decodeURIComponent(p)));
  const type = TYPES[path.extname(file).toLowerCase()];
  if (!file.startsWith(root + path.sep) || !type) return NextResponse.json({ error: "not found" }, { status: 404 });
  try {
    const st = await stat(file);
    if (!st.isFile()) throw new Error("not a file");
    const body = Readable.toWeb(createReadStream(file)) as ReadableStream;
    return new Response(body, {
      headers: { "Content-Type": type, "Content-Length": String(st.size), "Cache-Control": "private, max-age=86400", "X-Content-Type-Options": "nosniff" },
    });
  } catch {
    return NextResponse.json({ error: "not found" }, { status: 404 });
  }
});
