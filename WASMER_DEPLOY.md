# Deploying ASTRA VAULT on Wasmer Edge (with Wasmer's managed MySQL database)

Everything is stored in the database: users, orders, tickets, settings **and the uploaded product images**.
No volume is needed. (Wasmer volumes are not meant for databases, so SQLite is not used there.)

The app switches to MySQL by itself when Wasmer provides `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USERNAME`, `DB_PASSWORD`.
Tables are created automatically on first start.

## Option A: from GitHub (no command line)
1. Push this folder to a GitHub repo (`app.py` and `requirements.txt` must be at the repo root).
2. On wasmer.io: log in, **Import from Git**, choose the repo. Wasmer detects Python/Flask from `requirements.txt`.
3. In the **Enable Database** section choose **MySQL**.
4. Add the environment variables (use secrets for the sensitive ones):

| Name | Value |
|---|---|
| `PIXEL_DB_ENGINE` | `mysql` |
| `PIXEL_ADMIN_EMAIL` | the Vault Master's email |
| `PIXEL_ADMIN_PASSWORD` | a strong password |
| `PIXEL_SECRET_KEY` | a long random string |
| `PIXEL_BEHIND_PROXY` | `1` |

5. Deploy, open the app URL and log in with the admin email/password.

## Option B: command line
Install Wasmer, run `wasmer login`, copy `app.yaml.example` to `app.yaml` (edit the name), set the secrets in the dashboard, then `wasmer deploy`.

## If you see "Error 500" (Application: Error)
1. **Read the logs**: Wasmer dashboard, open your app, **Logs**. Or from the terminal: `wasmer app logs astra-vault` (use your app name). The app prints the reason there, starting with `[ASTRA VAULT]`.
2. **Check the Databases tab**: the app needs a database (MySQL). Without it `DB_HOST` is empty. After creating it, redeploy.
3. **Quick report**: add the variable `PIXEL_DIAGNOSTICS=1`, redeploy, open `https://YOUR-APP.wasmer.app/_diag` and read the last lines (python version, whether `DB_*` variables exist, the last database error). Remove the variable afterwards.
4. While the database is unreachable the site answers "The store is starting up" (HTTP 503) instead of crashing, and retries every few seconds.
5. Wasmer databases require TLS with a private certificate authority. The app already connects with TLS (no chain verification) to any non-local host. `PIXEL_DB_SSL=off` turns that off, `verify` verifies the chain.
6. Databases are currently only offered in the `fr-roub1` region (Roubaix, France), and an app can have one database.

## Notes
- `PIXEL_ADMIN_EMAIL` / `PIXEL_ADMIN_PASSWORD` are only used the first time (when the database is empty). To promote an existing account later, run in the database:
  `UPDATE users SET is_admin=1, is_manager=1 WHERE email='someone@example.com';`
- If `PIXEL_SECRET_KEY` is missing the app derives one from the database password, so all instances still share it. Set your own anyway.
- Images are limited to 5 MB each and are kept in the database.
- Connection error mentioning `cryptography`/authentication: set `PIXEL_DB_SSL=noverify` (the app also retries this automatically).
- Need the DB credentials? `wasmer app database list --with-password`.
- Run locally with MySQL by exporting the same `DB_*` variables and `PIXEL_DB_ENGINE=mysql`; without them the app uses a local SQLite file (`astravault.db`).
