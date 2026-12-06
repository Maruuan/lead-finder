# Online demo on Vercel (fictional data)

The demo is the website only, with **fictional clinics**. Imports, Instagram scraping and background jobs work only in the full app (on your computer or a server). Don't enter real clinic or contact data in the demo.

1. **Import the repo.** In vercel.com, go to Add New → Project → Import Git Repository and pick **Maruuan/VC-pulse**. If it isn't listed, click "Adjust GitHub App Permissions" and allow that repo.
2. **Root Directory.** On the configure screen, set Root Directory to `ig-lead-finder/web`. Leave the framework (Next.js) and the build settings as they are; the project's `vercel-build` script handles them.
3. **Environment Variables.** Add these:
   - `DEMO_MODE` = `true`
   - `ADMIN_INITIAL_PASSWORD` = a password you choose (12+ characters). Your login is `admin` plus this password.
4. Click **Deploy**. The first deploy fails, because there's no database yet. That's expected.
5. **Database.** Open the project's **Storage** tab, then Create Database → **Neon** (Postgres, free plan). Connect it to the project for all environments. This adds `DATABASE_URL` automatically.
6. **Branch.** The code is on the branch `claude/admiring-thompson-2bwd6m`. In Settings → Environments → Production (or Settings → Git on older layouts), set the production branch to it.
7. Go to **Deployments** → … → **Redeploy**. The build creates the tables, loads the fictional clinics once, and the site goes live at `https://<project>.vercel.app`.
