# Deploying ASTRA VAULT on Railway

Railway only keeps files that live on a **Volume**. Point the SQLite database to it (uploaded images are stored inside the database).

1. Put the code on GitHub (`git init`, `git add .`, `git commit -m "ASTRA VAULT"`, add your remote, `git push`). `.gitignore` already keeps the database, secret key and uploads out of git.
2. Railway → **New Project → Deploy from GitHub repo**. The `Procfile` starts gunicorn.
3. Service → **Settings → Volumes**: add a volume mounted at `/data`. Keep **1 replica**.
4. Service → **Variables**:

| Name | Value |
|---|---|
| `PIXEL_DB` | `/data/astravault.db` |
| `PIXEL_SECRET_KEY` | a long random string |
| `PIXEL_ADMIN_EMAIL` | the Vault Master's email |
| `PIXEL_ADMIN_PASSWORD` | a strong password |
| `PIXEL_BEHIND_PROXY` | `1` |

Set the admin variables **before the first successful start** (they are only used when the database is created).
5. **Settings → Networking → Generate Domain**, then open the `*.up.railway.app` URL. Optional health check path: `/healthz`.

Updates: push to GitHub and Railway redeploys; data on `/data` is kept. Back up `astravault.db` and `uploads/` regularly.
