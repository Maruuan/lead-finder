// Loads fictional demo data — only when DEMO_MODE=true and only into an empty database.
import { execFileSync } from "node:child_process";

if (!/^(true|1)$/.test(process.env.DEMO_MODE ?? "")) {
  console.log("demo-seed: DEMO_MODE is not true, skipping");
  process.exit(0);
}
execFileSync("npx", ["prisma", "db", "execute", "--file", "prisma/demo-seed.sql"], { stdio: "inherit" });
console.log("demo-seed: done (fictional data loaded if the database was empty)");
