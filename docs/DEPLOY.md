# Deploy to a server (HTTPS link)

The result is the whole app on one small server at `https://…`, with an automatic certificate. Only ports 22, 80 and 443 are open. You need about 20 minutes.

## 1. Create the server
Any provider works if it gives you **Ubuntu 24.04** and at least **2 vCPU / 4 GB RAM**. Some examples:
- **Hetzner Cloud**: CX22 or bigger, a few € per month. Cheapest.
- **DigitalOcean**: Basic droplet with 4 GB.

When you create it, add your SSH key if you have one. Otherwise the provider emails you a root password. Note the server's **IP address**.

## 2. Connect to it
In a terminal (on Windows, use PowerShell), connect as root:

```bash
ssh root@YOUR_SERVER_IP
```

Everything below runs **on the server**.

## 3. Let the server read the code (read-only deploy key)
The code is in a private GitHub repo, so the server needs its own read-only key. Create it on the server and print the public half:

```bash
ssh-keygen -t ed25519 -N "" -f ~/.ssh/igl_deploy -C igl-server && cat ~/.ssh/igl_deploy.pub
```

Copy the printed line, which starts with `ssh-ed25519`. Then on GitHub:

1. Open **Maruuan/VC-pulse → Settings → Deploy keys → Add deploy key**.
2. Title: `igl-server`. Key: paste the line.
3. Leave **"Allow write access" unchecked**, then click **Add key**.

The private half never leaves the server. Don't paste it anywhere.

## 4. Download the code
Clone the repo with the deploy key:

```bash
GIT_SSH_COMMAND="ssh -i ~/.ssh/igl_deploy -o StrictHostKeyChecking=accept-new" git clone -b claude/admiring-thompson-2bwd6m git@github.com:Maruuan/VC-pulse.git /opt/vc-pulse
```

Make later `git pull` calls use the same key:

```bash
git -C /opt/vc-pulse config core.sshCommand "ssh -i ~/.ssh/igl_deploy"
```

## 5. Install and start

```bash
cd /opt/vc-pulse/ig-lead-finder && bash deploy/install.sh
```

The script asks a few questions:

| Question | What to answer |
|---|---|
| **Domain** | Press **Enter** to use a free address like `https://203-0-113-7.sslip.io`. To use your own domain (e.g. `leads.example.com`), first create a DNS **A record** pointing it at the server IP, then type it in. |
| **Admin username** | Press Enter for `admin`, or type your own. |
| **Demo mode?** | **y** gives you fake Instagram data and no Apify costs, which is good for a first look. **n** uses real Apify, which needs a token. |
| **Apify token / actor id** | Press Enter to skip for now. |

The first build takes 5–10 minutes. At the end the script prints your link and the admin password. **The password is shown only once**, so log in and change it under Settings → Password.

## Later

To update to the newest version (your data is kept):

```bash
cd /opt/vc-pulse/ig-lead-finder && bash deploy/update.sh
```

To switch demo mode, set the domain, or add an Apify token, run the installer again. It keeps your existing secrets and data:

```bash
bash deploy/install.sh
```

To check status and read logs:

```bash
docker compose ps
```

```bash
docker compose logs -f web worker
```

## What the setup does
- Installs Docker from Docker's official script.
- Turns on the firewall (`ufw`) and allows only SSH, HTTP and HTTPS.
- Adds 2 GB of swap on servers with less than 3.5 GB RAM.
- Writes `.env` with random secrets, readable by root only.
- Starts the stack with Caddy in front. Caddy gets and renews the HTTPS certificate on its own and redirects HTTP to HTTPS.
- Sets `PUBLIC_BASE_URL` to your HTTPS address, so Apify reports finished runs back by webhook instead of the app checking every minute.
- Keeps the app's own ports (3000, 8000), the database and Redis off the internet.

Backups and data retention arrive in Phase 9. Until then, your provider's server snapshots are the easiest safety net.
