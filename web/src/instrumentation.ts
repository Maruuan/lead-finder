export async function register(): Promise<void> {
  if (process.env.NEXT_RUNTIME !== "nodejs") return;
  const { bootstrap } = await import("@/lib/auth/bootstrap");
  try {
    await bootstrap();
  } catch (e) {
    // Don't keep serving in a broken state: exit so Docker's restart policy starts a fresh container
    // (e.g. after the database or the container network was not ready).
    console.error(JSON.stringify({ level: "error", svc: "web", msg: "startup failed, exiting for restart", err: String(e) }));
    process.exit(1);
  }
}
