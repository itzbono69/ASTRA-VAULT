# ASTRA VAULT

Discord digital store for games, subscriptions, Discord products and digital items.
Flask + SQLite locally, MySQL on Wasmer Edge. Gaming theme in the logo colours (violet / lilac / pink). English + Arabic (RTL), switch from the top bar.

## Run
```
pip install -r requirements.txt
python app.py
```
Open http://127.0.0.1:5000

## First admin (Vault Master)
On first run a **Vault Master** account is created automatically (only if none exists). Set its credentials before the first run:
```
PIXEL_ADMIN_EMAIL=you@example.com
PIXEL_ADMIN_PASSWORD=a-strong-password
```
Defaults: `mohab@pixelcore.local` / `mohab123mohab` (change them before going live).

Make an existing account a Vault Master with SQLite:
```
sqlite3 astravault.db "UPDATE users SET is_admin=1, is_manager=1 WHERE email='someone@example.com';"
```
(`is_admin=1` alone makes a plain Admin.)

## Ranks
| Rank | What they can do |
|---|---|
| **Vault Master** (top) | Everything (including reopening and deleting tickets). Warn admins, create custom ranks with chosen permissions, add/edit categories, edit the info required from customers, add listings, change prices, delete listings, ban users, make anyone Admin or Vault Master. |
| **Admin** | Reopen and delete tickets, add listings, follow the call-center team (Team performance page), warn call-center members, ban users, give call-center members extra permissions (listings / customers / ban), turn customers into call center. Cannot change prices, delete listings, or touch categories / customer info / ranks. |
| **Call center** | Chat on tickets, close them, and update order status/details. Cannot reopen or delete tickets. |
| **Custom ranks** | Made by the Vault Master with any mix of permissions. |

Higher ranks can only act on lower ranks (e.g. an Admin can't ban another Admin).

## Listings
- **Limited stock**: goes through the cart, stock is tracked.
- **Unlimited**: ordered directly from its own page (subscriptions, services).
- Each listing has a category and optional Arabic name/description.
- The info asked from customers at order time (Discord username is always required) is edited by the Vault Master under **Customer info**.

## Other
**Tickets are a live chat** (new messages appear within ~2.5 s, no refresh; Enter sends). Only an **Admin / Vault Master** can **reopen** a closed ticket and **delete** a ticket (with its whole conversation; the activity log stays so Team performance numbers don't change). Notifications (bell + pop-up), ticket activity log, order tracker, product delete (kept inside old orders), image upload.

## Settings (environment variables)
`PIXEL_SECRET_KEY` · `PIXEL_DB` (SQLite file) · `PIXEL_DB_ENGINE` (`sqlite`/`mysql`) · `DB_HOST`/`DB_PORT`/`DB_NAME`/`DB_USERNAME`/`DB_PASSWORD` (MySQL) · `PIXEL_DB_SSL` (off/verify/noverify) · `PIXEL_DIAGNOSTICS=1` (enables /_diag) · `PIXEL_HOST` · `PIXEL_PORT` · `PIXEL_DEBUG=1` · `PIXEL_CURRENCY` (default EGP) · `PIXEL_BEHIND_PROXY=1` (HTTPS hosting)
Optional email copies of notifications: `PIXEL_SMTP_HOST`, `PIXEL_SMTP_PORT`, `PIXEL_SMTP_USER`, `PIXEL_SMTP_PASSWORD`, `PIXEL_MAIL_FROM`, `PIXEL_BASE_URL`.

## Hosting
- **Wasmer Edge (managed MySQL):** see `WASMER_DEPLOY.md`.
- **Railway:** `Procfile` + gunicorn are included, see `DEPLOY_RAILWAY.md`.
- Uploaded images are stored in the database, so no upload folder or volume is needed.
