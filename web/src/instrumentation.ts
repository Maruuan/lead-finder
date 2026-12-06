export async function register(): Promise<void> {
  if (process.env.NEXT_RUNTIME !== "nodejs") return;
  const { bootstrapOrExit } = await import("@/lib/auth/bootstrap");
  await bootstrapOrExit();
}
