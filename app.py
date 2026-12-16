"""ASTRA VAULT - Discord digital store: games, subscriptions, Discord products and digital items.
Flask + SQLite. Ranks: Vault Master > Admin > Call center (+ custom roles made by the Manager)."""
import os
import re
import sys
import time
import traceback
import json
import secrets
import smtplib
import threading
import functools
from datetime import datetime, timedelta
from email.message import EmailMessage

from flask import (Flask, g, render_template, request, redirect, url_for, send_from_directory,
                   session, flash as _flask_flash, abort, jsonify, Response)
from werkzeug.exceptions import HTTPException
from werkzeug.security import generate_password_hash, check_password_hash

import db as dblayer
from i18n import tr, tr_dyn


def flash(msg, cat="message"):
    """Flash a message in the visitor's language (static texts are looked up in i18n.AR)."""
    _flask_flash(tr(msg), cat)


BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("PIXEL_DB", os.path.join(BASE, "astravault.db"))
UPLOAD_DIR = os.environ.get("PIXEL_UPLOAD_DIR", os.path.join(BASE, "static", "uploads"))
CURRENCY = os.environ.get("PIXEL_CURRENCY", "EGP")

STATUSES = [("pending", "Pending"), ("confirmed", "Confirmed"), ("delivered", "Delivered"), ("cancelled", "Cancelled")]
STATUS_LABELS = dict(STATUSES)
FLOW = ["pending", "confirmed", "delivered"]

# permissions that can be granted (Manager can grant all, Admin only ADMIN_GRANTABLE)
PERMS = [
    ("tickets", "Reply to tickets"),
    ("orders", "View orders"),
    ("orders_edit", "Update order status and details"),
    ("products", "Add and edit listings"),
    ("prices", "Change prices"),
    ("products_delete", "Delete listings"),
    ("customers", "View customers and message them"),
    ("ban", "Ban and unban users"),
    ("categories", "Manage categories"),
    ("fields", "Edit the info required from customers"),
]
PERM_KEYS = [k for k, _ in PERMS]
AGENT_BASE = {"tickets", "orders", "orders_edit"}
ADMIN_PERMS = {"tickets", "orders", "orders_edit", "products", "customers", "ban", "performance", "logs"}
ADMIN_GRANTABLE = ["products", "customers", "ban"]
BUILTIN_ROLES = {"user": "Customer", "agent": "Call center", "admin": "Admin", "manager": "Vault Master"}


def _secret_key():
    env = os.environ.get("PIXEL_SECRET_KEY")
    if env:
        return env
    if dblayer.IS_MYSQL:
        return dblayer.secret_fallback()
    path = os.path.join(os.path.dirname(os.path.abspath(DB_PATH)), ".secret_key")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not os.path.exists(path):
        with open(path, "w") as f:
            f.write(secrets.token_hex(32))
    with open(path) as f:
        return f.read().strip()


app = Flask(__name__)
app.secret_key = _secret_key()
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", MAX_CONTENT_LENGTH=6 * 1024 * 1024)
if os.environ.get("PIXEL_BEHIND_PROXY") == "1":
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
    app.config["SESSION_COOKIE_SECURE"] = True


@app.errorhandler(Exception)
def unhandled(e):
    if isinstance(e, HTTPException):
        return e
    if app.config.get("PROPAGATE_EXCEPTIONS") or app.debug:
        raise e
    print(f"[ASTRA VAULT] Unhandled error on {request.method} {request.path}\n" + _redact(traceback.format_exc()),
          file=sys.stderr, flush=True)
    try:
        return render_template("error.html", code=500, title="Something went wrong",
                               text="Something went wrong on our side. Please try again in a moment."), 500
    except Exception:
        return "Something went wrong.", 500


@app.errorhandler(403)
def forbidden(_e):
    return render_template("error.html", code=403, title="No access",
                           text="Your rank doesn't have permission to open this page."), 403


@app.errorhandler(404)
def not_found(_e):
    return render_template("error.html", code=404, title="Page not found",
                           text="The page you're looking for doesn't exist or was removed."), 404


@app.errorhandler(413)
def too_large(_e):
    return tr("File is too large (images are limited to 5 MB)."), 413


# ───────────────────────── Database ─────────────────────────
def get_db():
    if "db" not in g:
        g.db = dblayer.connect(DB_PATH)
    return g.db


@app.teardown_appcontext
def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def q(sql, args=(), one=False):
    rows = get_db().execute(sql, args).fetchall()
    if one:
        return rows[0] if rows else None
    return rows


def run(sql, args=()):
    db = get_db()
    cur = db.execute(sql, args)
    db.commit()
    return cur.lastrowid


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


SCHEMA = """
CREATE TABLE IF NOT EXISTS roles(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name_en VARCHAR(50) NOT NULL, name_ar VARCHAR(50) NOT NULL DEFAULT '',
  perms VARCHAR(255) NOT NULL DEFAULT '', created_at VARCHAR(16) NOT NULL
);
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name VARCHAR(100) NOT NULL, email VARCHAR(190) NOT NULL UNIQUE, password_hash VARCHAR(255) NOT NULL,
  is_admin INTEGER NOT NULL DEFAULT 0,      -- Admin or Vault Master
  is_manager INTEGER NOT NULL DEFAULT 0,    -- Vault Master (top rank)
  is_agent INTEGER NOT NULL DEFAULT 0,      -- Call center
  role_id INTEGER NULL,                     -- custom rank (roles.id)
  perms VARCHAR(255) NOT NULL DEFAULT '',   -- extra permissions granted on top of the rank
  banned INTEGER NOT NULL DEFAULT 0, ban_reason VARCHAR(200) NOT NULL DEFAULT '',
  created_at VARCHAR(16) NOT NULL
);
CREATE TABLE IF NOT EXISTS categories(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name_en VARCHAR(60) NOT NULL, name_ar VARCHAR(60) NOT NULL DEFAULT '',
  sort INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1, created_at VARCHAR(16) NOT NULL
);
CREATE TABLE IF NOT EXISTS products(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name VARCHAR(190) NOT NULL, name_ar VARCHAR(190) NOT NULL DEFAULT '',
  description TEXT NOT NULL, description_ar TEXT NOT NULL,
  price DOUBLE NOT NULL, stock INTEGER NOT NULL DEFAULT 0,
  image_url VARCHAR(500) NOT NULL DEFAULT '',
  active INTEGER NOT NULL DEFAULT 1, deleted INTEGER NOT NULL DEFAULT 0,
  kind VARCHAR(10) NOT NULL DEFAULT 'product',   -- product = limited stock (cart) | service = unlimited (order directly)
  category_id INTEGER NULL,
  created_at VARCHAR(16) NOT NULL
);
CREATE TABLE IF NOT EXISTS checkout_fields(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  fkey VARCHAR(40) NOT NULL UNIQUE,
  label_en VARCHAR(80) NOT NULL, label_ar VARCHAR(80) NOT NULL DEFAULT '',
  input VARCHAR(10) NOT NULL DEFAULT 'text',
  required INTEGER NOT NULL DEFAULT 1, enabled INTEGER NOT NULL DEFAULT 1, locked INTEGER NOT NULL DEFAULT 0,
  sort INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS orders(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  status VARCHAR(20) NOT NULL DEFAULT 'pending',
  total DOUBLE NOT NULL,
  discord VARCHAR(64) NOT NULL DEFAULT '',
  details TEXT NOT NULL,
  created_at VARCHAR(16) NOT NULL
);
CREATE TABLE IF NOT EXISTS order_items(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  order_id INTEGER NOT NULL, product_id INTEGER NOT NULL,
  product_name VARCHAR(190) NOT NULL, unit_price DOUBLE NOT NULL, qty INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS order_events(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  order_id INTEGER NOT NULL,
  status VARCHAR(20) NOT NULL,
  user_id INTEGER NULL,                     -- staff member who made the change (NULL = customer/system)
  created_at VARCHAR(16) NOT NULL
);
CREATE TABLE IF NOT EXISTS tickets(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL, order_id INTEGER NULL,
  subject VARCHAR(150) NOT NULL, status VARCHAR(10) NOT NULL DEFAULT 'open',
  created_at VARCHAR(16) NOT NULL, updated_at VARCHAR(16) NOT NULL
);
CREATE TABLE IF NOT EXISTS ticket_messages(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ticket_id INTEGER NOT NULL, sender_id INTEGER NOT NULL,
  body TEXT NOT NULL, created_at VARCHAR(16) NOT NULL
);
CREATE TABLE IF NOT EXISTS ticket_logs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ticket_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
  action VARCHAR(20) NOT NULL, detail VARCHAR(255) NOT NULL DEFAULT '', created_at VARCHAR(16) NOT NULL
);
CREATE TABLE IF NOT EXISTS notifications(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  text VARCHAR(300) NOT NULL, link VARCHAR(300) NOT NULL DEFAULT '/',
  is_read INTEGER NOT NULL DEFAULT 0, created_at VARCHAR(16) NOT NULL
);
CREATE TABLE IF NOT EXISTS uploads(
  name VARCHAR(64) NOT NULL PRIMARY KEY,
  mime VARCHAR(40) NOT NULL, data LONGBLOB NOT NULL, created_at VARCHAR(16) NOT NULL
);
CREATE TABLE IF NOT EXISTS warnings(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL, issued_by INTEGER NOT NULL,
  reason VARCHAR(300) NOT NULL, created_at VARCHAR(16) NOT NULL
)
"""

DEFAULT_CATEGORIES = [("Games", "ألعاب"), ("Subscriptions", "اشتراكات"),
                      ("Discord Products", "منتجات ديسكورد"), ("Digital Items", "منتجات رقمية")]
DEFAULT_FIELDS = [  # key, label_en, label_ar, input, required, locked
    ("discord", "Discord username", "اسم المستخدم في ديسكورد", "text", 1, 1),
    ("notes", "Notes (optional)", "ملاحظات (اختياري)", "textarea", 0, 0),
]
SAMPLES = [  # name, name_ar, description, description_ar, price, stock, kind, category index
    ("Sample Game Key", "مفتاح لعبة تجريبي", "A sample limited-stock listing. Edit or delete it from the admin panel.",
     "منتج تجريبي بكمية محدودة. عدّله أو احذفه من لوحة الأدمن.", 250, 10, "product", 0),
    ("Sample Subscription (1 month)", "اشتراك تجريبي (شهر)", "A sample unlimited listing, ordered directly with your Discord username.",
     "منتج تجريبي غير محدود بالكمية، يُطلب مباشرة باسم مستخدمك في ديسكورد.", 120, 0, "service", 1),
    ("Discord Server Setup", "تجهيز سيرفر ديسكورد", "Roles, channels, permissions and bots configured for your community.",
     "ضبط الرتب والقنوات والصلاحيات والبوتات لمجتمعك.", 900, 0, "service", 2),
    ("Sample Digital Item", "منتج رقمي تجريبي", "A sample digital item with limited stock.",
     "منتج رقمي تجريبي بكمية محدودة.", 80, 25, "product", 3),
]


def init_db():
    if not dblayer.IS_MYSQL:
        os.makedirs(os.path.dirname(os.path.abspath(DB_PATH)), exist_ok=True)
    db = dblayer.connect(DB_PATH)
    rows = lambda sql, a=(): db.execute(sql, a).fetchall()
    if dblayer.IS_MYSQL:  # several Wasmer instances may start at once: only one seeds
        try:
            db.execute("SELECT GET_LOCK('astravault_init', 60)")
        except Exception:
            pass  # not every managed MySQL supports advisory locks
    try:
        for stmt in dblayer.schema_statements(SCHEMA):
            db.execute(stmt)
        db.commit()
        # Seed a ready-made Vault Master on first run (only if none exists yet)
        if not rows("SELECT 1 FROM users WHERE is_manager=1"):
            email = os.environ.get("PIXEL_ADMIN_EMAIL", "admin@astravault.local").strip().lower()
            password = os.environ.get("PIXEL_ADMIN_PASSWORD", "admin12345")
            name = os.environ.get("PIXEL_ADMIN_NAME", "Vault Master")
            if rows("SELECT 1 FROM users WHERE email=?", (email,)):
                db.execute("UPDATE users SET is_admin=1, is_manager=1, is_agent=0, role_id=NULL WHERE email=?", (email,))
            else:
                db.execute("INSERT INTO users(name,email,password_hash,is_admin,is_manager,created_at) VALUES(?,?,?,?,?,?)",
                           (name, email, generate_password_hash(password), 1, 1, now()))
            db.commit()
            print(f"[ASTRA VAULT] Vault Master account created: {email}")
            if "PIXEL_ADMIN_PASSWORD" not in os.environ:
                print("[ASTRA VAULT] Default password is admin12345 - change it with PIXEL_ADMIN_PASSWORD")
        if not rows("SELECT 1 FROM categories"):
            for i, (en, ar) in enumerate(DEFAULT_CATEGORIES):
                db.execute("INSERT INTO categories(name_en,name_ar,sort,created_at) VALUES(?,?,?,?)", (en, ar, i, now()))
            db.commit()
        if not rows("SELECT 1 FROM checkout_fields"):
            for i, (k, en, ar, inp, req, lock) in enumerate(DEFAULT_FIELDS):
                db.execute("INSERT INTO checkout_fields(fkey,label_en,label_ar,input,required,locked,sort) VALUES(?,?,?,?,?,?,?)",
                           (k, en, ar, inp, req, lock, i))
            db.commit()
        if not rows("SELECT 1 FROM products"):
            cats = [r["id"] for r in rows("SELECT id FROM categories ORDER BY sort,id")]
            for n, nar, d, dar, pr, st, kind, ci in SAMPLES:
                db.execute("INSERT INTO products(name,name_ar,description,description_ar,price,stock,kind,category_id,created_at)"
                           " VALUES(?,?,?,?,?,?,?,?,?)", (n, nar, d, dar, pr, st, kind, cats[ci], now()))
            db.commit()
    finally:
        if dblayer.IS_MYSQL:
            try:
                db.execute("SELECT RELEASE_LOCK('astravault_init')")
            except Exception:
                pass
        db.close()


# ───────────────────────── Ranks & permissions ─────────────────────────
def rank(u):
    if not u:
        return 0
    if u["is_manager"]:
        return 4
    if u["is_admin"]:
        return 3
    if u["is_agent"] or u["role_id"]:
        return 2
    return 1


def is_staff(u):
    return rank(u) >= 2


def _role_perms(role_id):
    cache = g.setdefault("_role_perms", {})
    if role_id not in cache:
        r = q("SELECT perms FROM roles WHERE id=?", (role_id,), one=True)
        cache[role_id] = {x for x in (r["perms"] if r else "").split(",") if x}
    return cache[role_id]


def user_perms(u):
    """The full set of permissions a user has."""
    if not u:
        return set()
    if u["is_manager"]:
        return set(PERM_KEYS) | {"performance", "logs", "roles"}
    if u["is_admin"]:
        return set(ADMIN_PERMS) | ({x for x in (u["perms"] or "").split(",") if x} & set(PERM_KEYS))
    extras = {x for x in (u["perms"] or "").split(",") if x} & set(PERM_KEYS)
    if u["is_agent"]:
        return set(AGENT_BASE) | extras
    if u["role_id"]:
        return _role_perms(u["role_id"]) | extras
    return set()


def has_perm(u, perm):
    have = user_perms(u)
    if perm == "orders" and "orders_edit" in have:
        return True
    return perm in have


def role_label(u):
    if u["is_manager"]:
        return tr("Vault Master")
    if u["is_admin"]:
        return tr("Admin")
    if u["is_agent"]:
        return tr("Call center")
    if u["role_id"]:
        r = q("SELECT * FROM roles WHERE id=?", (u["role_id"],), one=True)
        if r:
            return r["name_ar"] if (g.get("lang") == "ar" and r["name_ar"]) else r["name_en"]
    return tr("Customer")


def role_key(u):
    if u["is_manager"]:
        return "manager"
    if u["is_admin"]:
        return "admin"
    if u["is_agent"]:
        return "agent"
    if u["role_id"]:
        return f"role:{u['role_id']}"
    return "user"


def users_with(perm, exclude=None):
    rows = q("SELECT * FROM users WHERE banned=0 AND (is_admin=1 OR is_agent=1 OR role_id IS NOT NULL)")
    return [u["id"] for u in rows if has_perm(u, perm) and u["id"] != exclude]


def lang_pick(row, en, ar):
    """Pick the Arabic text when the visitor reads Arabic and one exists, else English."""
    if row is None:
        return ""
    if g.get("lang") == "ar" and ar in row.keys() and row[ar]:
        return row[ar]
    return row[en]


# ───────────────────────── Notifications ─────────────────────────
def _send_mail(addresses, text, link):
    host = os.environ.get("PIXEL_SMTP_HOST")
    if not host or not addresses:
        return
    port = int(os.environ.get("PIXEL_SMTP_PORT", "587"))
    user = os.environ.get("PIXEL_SMTP_USER", "")
    pw = os.environ.get("PIXEL_SMTP_PASSWORD", "")
    sender = os.environ.get("PIXEL_MAIL_FROM", user or "no-reply@astravault.local")
    base = os.environ.get("PIXEL_BASE_URL", "").rstrip("/")
    try:
        smtp = smtplib.SMTP_SSL(host, port, timeout=15) if port == 465 else smtplib.SMTP(host, port, timeout=15)
        with smtp:
            if port != 465:
                smtp.starttls()
            if user:
                smtp.login(user, pw)
            for addr in addresses:
                msg = EmailMessage()
                msg["Subject"] = "ASTRA VAULT: " + " ".join(text.split())[:120]
                msg["From"], msg["To"] = sender, addr
                msg.set_content(f"{text}\n\n{base}{link}" if base else text)
                smtp.send_message(msg)
    except Exception as exc:  # never break a request because of mail
        print(f"[ASTRA VAULT] Email notification failed: {exc}")


def notify(user_ids, text, link="/"):
    ids = sorted({i for i in user_ids if i})
    if not ids:
        return
    db = get_db()
    for uid in ids:
        db.execute("INSERT INTO notifications(user_id,text,link,created_at) VALUES(?,?,?,?)", (uid, text[:300], link, now()))
    db.commit()
    if os.environ.get("PIXEL_SMTP_HOST"):
        marks = ",".join("?" * len(ids))
        emails = [r["email"] for r in db.execute(f"SELECT email FROM users WHERE id IN ({marks})", ids)]
        threading.Thread(target=_send_mail, args=(emails, text, link), daemon=True).start()


LOG_LABELS = {"opened": "Ticket opened", "reply": "Message sent", "closed": "Ticket closed", "reopened": "Ticket reopened"}


def log_ticket(tid, action, detail=""):
    run("INSERT INTO ticket_logs(ticket_id,user_id,action,detail,created_at) VALUES(?,?,?,?,?)",
        (tid, g.user["id"], action, detail[:200], now()))


# ───────────────────────── Session & security ─────────────────────────
_init = {"ok": False, "error": "", "t": 0.0}
_init_lock = threading.Lock()


def _redact(text):
    pw = os.environ.get("DB_PASSWORD", "")
    return text.replace(pw, "***") if pw else text


def ensure_db():
    """Create/seed the database once per process; if it fails, retry every few seconds instead of crashing."""
    if _init["ok"]:
        return True
    with _init_lock:
        if _init["ok"]:
            return True
        if time.time() - _init["t"] < 5 and _init["error"]:
            return False
        try:
            with app.app_context():
                init_db()
            _init.update(ok=True, error="")
        except Exception as exc:
            _init.update(error=_redact(f"{type(exc).__name__}: {exc}"), t=time.time())
            print("[ASTRA VAULT] Database initialisation failed:\n" + _redact(traceback.format_exc()), file=sys.stderr, flush=True)
        return _init["ok"]


@app.before_request
def db_ready():
    if request.endpoint in ("healthz", "diagnostics", "static"):
        return None
    if not ensure_db():
        detail = f"<pre>{_init['error']}</pre>" if os.environ.get("PIXEL_DIAGNOSTICS") == "1" else ""
        return Response("<!doctype html><meta charset=utf-8><title>ASTRA VAULT</title>"
                        "<body style='font-family:sans-serif;background:#0B0816;color:#F1ECFF;text-align:center;padding:60px'>"
                        "<h1>ASTRA VAULT</h1><p>The store is starting up. Please try again in a moment.</p>"
                        "<p dir=rtl>المتجر قيد التشغيل، حاول مرة أخرى بعد قليل.</p>" + detail, 503, mimetype="text/html")
    return None


@app.before_request
def load_user():
    g.lang = request.cookies.get("lang") if request.cookies.get("lang") in ("en", "ar") else "en"
    uid = session.get("uid")
    g.user = q("SELECT * FROM users WHERE id=?", (uid,), one=True) if uid else None
    if uid and g.user is None:
        session.pop("uid", None)
    elif g.user is not None and g.user["banned"]:
        session.clear()
        g.user = None
        flash("Your account has been banned.", "bad")
    if request.method == "POST":
        token = session.get("csrf")
        if not token or not secrets.compare_digest(token, request.form.get("_csrf", "")):
            abort(400)


@app.context_processor
def inject():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    cart = session.get("cart", {})
    me_ = g.get("user")
    unread = q("SELECT COUNT(*) c FROM notifications WHERE user_id=? AND is_read=0", (me_["id"],), one=True)["c"] if me_ else 0
    warn_count = q("SELECT COUNT(*) c FROM warnings WHERE user_id=?", (me_["id"],), one=True)["c"] if (me_ and is_staff(me_)) else 0
    cur = tr(CURRENCY) if CURRENCY in ("EGP", "USD", "SAR", "AED") else CURRENCY
    return dict(
        _=tr, tr_dyn=tr_dyn, lang=g.get("lang", "en"), currency=cur,
        unread=unread, warn_count=warn_count, csrf_token=session["csrf"], me=me_,
        staff=is_staff(me_), my_rank=rank(me_), can=lambda p: has_perm(g.get("user"), p),
        role_label=role_label, loc=lang_pick,
        PERMS=[(k, tr(v)) for k, v in PERMS],
        cart_count=sum(int(v) for v in cart.values()),
        LOG_LABELS={k: tr(v) for k, v in LOG_LABELS.items()},
        STATUSES=[(k, tr(v)) for k, v in STATUSES], STATUS_LABELS={k: tr(v) for k, v in STATUS_LABELS.items()}, FLOW=FLOW,
    )


@app.template_filter("todict")
def todict(row):
    return dict(row) if row is not None else {}


@app.template_filter("money")
def money(v):
    v = float(v)
    return f"{v:,.0f}" if v == int(v) else f"{v:,.2f}"


@app.template_filter("details")
def details_filter(o):
    try:
        return json.loads(o["details"] or "[]")
    except ValueError:
        return []


def login_required(f):
    @functools.wraps(f)
    def w(*a, **k):
        if not g.user:
            return redirect(url_for("login", next=request.full_path.rstrip("?")))
        return f(*a, **k)
    return w


def perm_required(perm):
    def deco(f):
        @functools.wraps(f)
        def w(*a, **k):
            if not g.user:
                return redirect(url_for("login", next=request.full_path.rstrip("?")))
            if not has_perm(g.user, perm):
                abort(403)
            return f(*a, **k)
        return w
    return deco


def rank_required(min_rank):
    def deco(f):
        @functools.wraps(f)
        def w(*a, **k):
            if not g.user:
                return redirect(url_for("login", next=request.full_path.rstrip("?")))
            if rank(g.user) < min_rank:
                abort(403)
            return f(*a, **k)
        return w
    return deco


def safe_next(n):
    if n and n.startswith("/") and not n.startswith("//") and "\\" not in n:
        return n
    return url_for("index")


# ───────────────────────── Accounts ─────────────────────────
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()[:100]
        email = request.form.get("email", "").strip().lower()
        pw = request.form.get("password", "")
        if not name or len(email) > 190 or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
            flash("Enter your name and a valid email.", "bad")
        elif len(pw) < 8:
            flash("Password must be at least 8 characters.", "bad")
        elif pw != request.form.get("confirm", ""):
            flash("Passwords do not match.", "bad")
        elif q("SELECT 1 FROM users WHERE email=?", (email,), one=True):
            flash("This email is already registered.", "bad")
        else:
            uid = run("INSERT INTO users(name,email,password_hash,created_at) VALUES(?,?,?,?)",
                      (name, email, generate_password_hash(pw), now()))
            session.clear()
            session["uid"] = uid
            flash("Your account has been created.", "ok")
            return redirect(url_for("index"))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    nxt = request.args.get("next", "")
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        u = q("SELECT * FROM users WHERE email=?", (email,), one=True)
        if u and check_password_hash(u["password_hash"], request.form.get("password", "")):
            if u["banned"]:
                reason = f" {tr('Reason:')} {u['ban_reason']}" if u["ban_reason"] else ""
                flash(tr("This account has been banned.") + reason, "bad")
                return render_template("login.html", next=nxt)
            cart = session.get("cart", {})
            session.clear()
            session["uid"] = u["id"]
            if cart:
                session["cart"] = cart
            return redirect(safe_next(request.form.get("next", "")))
        flash("Wrong email or password.", "bad")
    return render_template("login.html", next=nxt)


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("index"))


@app.route("/lang/<code>")
def set_lang(code):
    if code not in ("en", "ar"):
        abort(404)
    resp = redirect(safe_next(request.args.get("next", "").rstrip("?")))
    resp.set_cookie("lang", code, max_age=60 * 60 * 24 * 365, samesite="Lax")
    return resp


@app.route("/healthz")
def healthz():
    if ensure_db():
        return "ok"
    return "database unavailable", 503


@app.route("/_diag")
def diagnostics():
    """Troubleshooting page. Enabled only while PIXEL_DIAGNOSTICS=1 is set."""
    if os.environ.get("PIXEL_DIAGNOSTICS") != "1":
        abort(404)
    try:
        import pymysql
        pv = pymysql.__version__
    except Exception as exc:
        pv = f"not installed ({exc})"
    info = {
        "python": sys.version.split()[0], "engine": dblayer.ENGINE, "pymysql": pv,
        "tls_mode": dblayer.tls_mode() or "off",
        "DB_HOST set": bool(os.environ.get("DB_HOST")), "DB_PORT": os.environ.get("DB_PORT", ""),
        "DB_NAME set": bool(os.environ.get("DB_NAME")), "DB_USERNAME set": bool(os.environ.get("DB_USERNAME")),
        "DB_PASSWORD set": bool(os.environ.get("DB_PASSWORD")), "PIXEL_SECRET_KEY set": bool(os.environ.get("PIXEL_SECRET_KEY")),
        "database ready": _init["ok"], "last database error": _init["error"] or "-",
    }
    return Response("\n".join(f"{k}: {v}" for k, v in info.items()), mimetype="text/plain")


@app.route("/static/uploads/<path:filename>")
def uploaded_file(filename):
    row = q("SELECT mime, data FROM uploads WHERE name=?", (filename,), one=True)
    if row:
        return Response(row["data"], mimetype=row["mime"],
                        headers={"Cache-Control": "public, max-age=31536000, immutable"})
    path = os.path.join(UPLOAD_DIR, os.path.basename(filename))
    if os.path.isfile(path):  # legacy disk images
        return send_from_directory(UPLOAD_DIR, os.path.basename(filename))
    abort(404)


# ───────────────────────── Store ─────────────────────────
@app.route("/")
def index():
    term = request.args.get("q", "").strip()
    cats = q("SELECT * FROM categories WHERE active=1 ORDER BY sort,id")
    cat = request.args.get("cat", "")
    cat = int(cat) if cat.isdigit() and any(c["id"] == int(cat) for c in cats) else 0
    sql, args = "SELECT * FROM products WHERE active=1 AND deleted=0", []
    if cat:
        sql += " AND category_id=?"
        args.append(cat)
    if term:
        sql += " AND (name LIKE ? OR name_ar LIKE ? OR description LIKE ? OR description_ar LIKE ?)"
        args += [f"%{term}%"] * 4
    products = q(sql + " ORDER BY id DESC", args)
    return render_template("index.html", products=products, term=term, cats=cats, cat=cat)


@app.route("/about")
def about():
    return render_template("about.html")


@app.route("/product/<int:pid>")
def product(pid):
    p = q("SELECT * FROM products WHERE id=? AND active=1 AND deleted=0", (pid,), one=True)
    if not p:
        abort(404)
    cat = q("SELECT * FROM categories WHERE id=?", (p["category_id"],), one=True)
    return render_template("product.html", p=p, cat=cat, fields=get_fields())


def get_fields(enabled_only=True):
    sql = "SELECT * FROM checkout_fields" + (" WHERE enabled=1" if enabled_only else "") + " ORDER BY sort,id"
    return q(sql)


DISCORD_RX = re.compile(r"^[A-Za-z0-9_.]{2,32}(#[0-9]{4})?$")


def collect_details(form):
    """Read the info the Vault Master asks from customers. Returns (details, discord, error)."""
    details, discord = [], ""
    for f in get_fields():
        val = form.get("f_" + f["fkey"], "").strip()[:500 if f["input"] == "textarea" else 200]
        if f["fkey"] == "discord":
            val = val.lstrip("@")
            if not DISCORD_RX.match(val):
                return None, "", tr("Enter a valid Discord username (for example: astra_user).")
            discord = val
        elif f["required"] and not val:
            return None, "", tr("Please fill in: {name}", name=lang_pick(f, "label_en", "label_ar"))
        if val:
            details.append(dict(key=f["fkey"], label_en=f["label_en"], label_ar=f["label_ar"] or f["label_en"], value=val))
    return details, discord, None


def cart_lines():
    cart = session.get("cart", {})
    lines, total, changed = [], 0.0, False
    for pid, qty in list(cart.items()):
        p = q("SELECT * FROM products WHERE id=? AND active=1 AND deleted=0 AND kind='product'", (pid,), one=True)
        if not p or p["stock"] < 1:
            cart.pop(pid)
            changed = True
            continue
        n = max(1, min(int(qty), p["stock"]))
        if n != int(qty):
            cart[pid] = n
            changed = True
        line = p["price"] * n
        total += line
        lines.append(dict(id=p["id"], name=lang_pick(p, "name", "name_ar"), name_en=p["name"], price=p["price"], qty=n,
                          stock=p["stock"], image_url=p["image_url"], line=line))
    if changed:
        session["cart"] = cart
    return lines, total


@app.route("/cart")
def cart():
    lines, total = cart_lines()
    return render_template("cart.html", lines=lines, total=total, fields=get_fields())


@app.route("/cart/add/<int:pid>", methods=["POST"])
def cart_add(pid):
    p = q("SELECT * FROM products WHERE id=? AND active=1 AND deleted=0", (pid,), one=True)
    if not p:
        abort(404)
    if p["kind"] == "service":
        flash("This listing is ordered directly from its page, not through the cart.", "bad")
        return redirect(url_for("product", pid=pid))
    try:
        n = max(1, int(request.form.get("qty", 1)))
    except ValueError:
        n = 1
    cart_ = session.get("cart", {})
    new = min(int(cart_.get(str(pid), 0)) + n, p["stock"])
    if new < 1:
        flash("This item is sold out.", "bad")
        return redirect(url_for("product", pid=pid))
    cart_[str(pid)] = new
    session["cart"] = cart_
    flash("Added to cart.", "ok")
    return redirect(url_for("cart"))


@app.route("/cart/update", methods=["POST"])
def cart_update():
    cart_ = {}
    for key, val in request.form.items():
        if key.startswith("qty_") and key[4:].isdigit():
            try:
                n = int(val)
            except ValueError:
                continue
            if n > 0:
                cart_[key[4:]] = n
    session["cart"] = cart_
    return redirect(url_for("cart"))


@app.route("/cart/remove/<int:pid>", methods=["POST"])
def cart_remove(pid):
    cart_ = session.get("cart", {})
    cart_.pop(str(pid), None)
    session["cart"] = cart_
    return redirect(url_for("cart"))


def create_order(lines, total, details, discord):
    """Insert an order, take stock for limited items. Raises ValueError(name) if stock ran out."""
    db = get_db()
    try:
        cur = db.execute("INSERT INTO orders(user_id,status,total,discord,details,created_at) VALUES(?,?,?,?,?,?)",
                         (g.user["id"], "pending", total, discord, json.dumps(details, ensure_ascii=False), now()))
        oid = cur.lastrowid
        for l in lines:
            if l["limited"]:
                c = db.execute("UPDATE products SET stock=stock-? WHERE id=? AND active=1 AND stock>=?",
                               (l["qty"], l["id"], l["qty"]))
                if c.rowcount != 1:
                    raise ValueError(l["name"])
            db.execute("INSERT INTO order_items(order_id,product_id,product_name,unit_price,qty) VALUES(?,?,?,?,?)",
                       (oid, l["id"], l["name_en"], l["price"], l["qty"]))
        db.execute("INSERT INTO order_events(order_id,status,user_id,created_at) VALUES(?,?,NULL,?)", (oid, "pending", now()))
        db.commit()
    except ValueError:
        db.rollback()
        raise
    notify(users_with("orders", exclude=g.user["id"]), f"New order #{oid} from {g.user['name']}", url_for("admin_order", oid=oid))
    return oid


@app.route("/checkout", methods=["POST"])
@login_required
def checkout():
    lines, total = cart_lines()
    if not lines:
        flash("Your cart is empty.", "bad")
        return redirect(url_for("cart"))
    details, discord, err = collect_details(request.form)
    if err:
        flash(err, "bad")
        return redirect(url_for("cart"))
    try:
        oid = create_order([dict(l, limited=True) for l in lines], total, details, discord)
    except ValueError as e:
        flash(tr("Not enough stock for “{name}”. Please review your cart.", name=e), "bad")
        return redirect(url_for("cart"))
    session["cart"] = {}
    flash("Order placed. Our team will deliver it to you on Discord.", "ok")
    return redirect(url_for("order_detail", oid=oid))


@app.route("/order/<int:pid>", methods=["POST"])
@login_required
def direct_order(pid):
    p = q("SELECT * FROM products WHERE id=? AND active=1 AND deleted=0 AND kind='service'", (pid,), one=True)
    if not p:
        abort(404)
    details, discord, err = collect_details(request.form)
    if err:
        flash(err, "bad")
        return redirect(url_for("product", pid=pid))
    line = dict(id=p["id"], name=lang_pick(p, "name", "name_ar"), name_en=p["name"], price=p["price"], qty=1, limited=False)
    oid = create_order([line], p["price"], details, discord)
    flash("Order placed. Our team will contact you on Discord.", "ok")
    return redirect(url_for("order_detail", oid=oid))


# ───────────────────────── Customer orders ─────────────────────────
@app.route("/orders")
@login_required
def my_orders():
    return render_template("orders.html", orders=q("SELECT * FROM orders WHERE user_id=? ORDER BY id DESC", (g.user["id"],)))


def load_order(oid, owner_only=True):
    o = q("SELECT * FROM orders WHERE id=?", (oid,), one=True)
    if not o or (owner_only and o["user_id"] != g.user["id"]):
        abort(404)
    items = q("SELECT * FROM order_items WHERE order_id=?", (oid,))
    events = {e["status"]: e["created_at"] for e in q("SELECT * FROM order_events WHERE order_id=? ORDER BY id", (oid,))}
    return o, items, events


@app.route("/orders/<int:oid>")
@login_required
def order_detail(oid):
    o, items, events = load_order(oid)
    return render_template("order_detail.html", o=o, items=items, events=events)


def reserve_stock(oid):
    """Take the quantities again (order reactivated). Returns the first item short on stock, or None."""
    db = get_db()
    for it in q("SELECT * FROM order_items WHERE order_id=?", (oid,)):
        pr = q("SELECT kind FROM products WHERE id=?", (it["product_id"],), one=True)
        if pr and pr["kind"] == "service":
            continue
        c = db.execute("UPDATE products SET stock=stock-? WHERE id=? AND stock>=?", (it["qty"], it["product_id"], it["qty"]))
        if c.rowcount != 1:
            db.rollback()
            return it["product_name"]
    return None


def restore_stock(oid):
    for it in q("SELECT * FROM order_items WHERE order_id=?", (oid,)):
        get_db().execute("UPDATE products SET stock=stock+? WHERE id=? AND kind='product'", (it["qty"], it["product_id"]))


@app.route("/orders/<int:oid>/reorder", methods=["POST"])
@login_required
def order_reorder(oid):
    _, items, _ = load_order(oid)
    cart_, added, skipped, direct = session.get("cart", {}), 0, [], None
    for it in items:
        p = q("SELECT * FROM products WHERE id=? AND active=1 AND deleted=0", (it["product_id"],), one=True)
        if not p or (p["kind"] == "product" and p["stock"] < 1):
            skipped.append(it["product_name"])
        elif p["kind"] == "service":
            direct = p["id"]
        else:
            cart_[str(p["id"])] = min(int(cart_.get(str(p["id"]), 0)) + it["qty"], p["stock"])
            added += 1
    session["cart"] = cart_
    if skipped:
        flash(tr("Currently unavailable: {items}", items=", ".join(skipped)), "bad")
    if direct and not added:
        return redirect(url_for("product", pid=direct))
    if added:
        flash("Order items were added to your cart. Review the details and confirm.", "ok")
    return redirect(url_for("cart"))


@app.route("/orders/<int:oid>/cancel", methods=["POST"])
@login_required
def order_cancel(oid):
    o, _, _ = load_order(oid)
    if o["status"] != "pending":
        flash("You can't cancel an order once it is confirmed. Open a ticket and we'll help.", "bad")
    else:
        restore_stock(oid)
        get_db().execute("UPDATE orders SET status='cancelled' WHERE id=?", (oid,))
        get_db().execute("INSERT INTO order_events(order_id,status,user_id,created_at) VALUES(?,?,NULL,?)", (oid, "cancelled", now()))
        get_db().commit()
        flash("Order cancelled.", "ok")
    return redirect(url_for("order_detail", oid=oid))


# ───────────────────────── Tickets ─────────────────────────
@app.route("/tickets")
@login_required
def my_tickets():
    tickets = q("SELECT * FROM tickets WHERE user_id=? ORDER BY updated_at DESC, id DESC", (g.user["id"],))
    return render_template("tickets.html", tickets=tickets)


@app.route("/tickets/new", methods=["GET", "POST"])
@login_required
def ticket_new():
    orders = q("SELECT id FROM orders WHERE user_id=? ORDER BY id DESC", (g.user["id"],))
    preset = request.args.get("order", "")
    if request.method == "POST":
        subject = request.form.get("subject", "").strip()[:150]
        body = request.form.get("body", "").strip()
        oid = request.form.get("order_id", "")
        order_id = int(oid) if oid.isdigit() and q("SELECT 1 FROM orders WHERE id=? AND user_id=?", (oid, g.user["id"]), one=True) else None
        if not subject or not body:
            flash("Enter a subject and describe your problem.", "bad")
        else:
            t = now()
            tid = run("INSERT INTO tickets(user_id,order_id,subject,created_at,updated_at) VALUES(?,?,?,?,?)",
                      (g.user["id"], order_id, subject, t, t))
            run("INSERT INTO ticket_messages(ticket_id,sender_id,body,created_at) VALUES(?,?,?,?)", (tid, g.user["id"], body, t))
            log_ticket(tid, "opened", subject)
            notify(users_with("tickets", exclude=g.user["id"]), f"New ticket #{tid} from {g.user['name']}: {subject}",
                   url_for("ticket_view", tid=tid))
            flash("Your ticket is open. Our support team will reply soon.", "ok")
            return redirect(url_for("ticket_view", tid=tid))
    return render_template("ticket_new.html", orders=orders, preset=preset)


def get_ticket(tid):
    t = q("""SELECT t.*, u.name AS customer_name, u.email AS customer_email, o.status AS order_status
             FROM tickets t JOIN users u ON u.id=t.user_id LEFT JOIN orders o ON o.id=t.order_id WHERE t.id=?""", (tid,), one=True)
    if not t or (t["user_id"] != g.user["id"] and not has_perm(g.user, "tickets")):
        abort(404)
    return t


TICKET_MSG_MAX = 2000
POLL_SQL = """SELECT m.*, u.name, u.is_admin, u.is_manager, u.is_agent, u.role_id FROM ticket_messages m
              JOIN users u ON u.id=m.sender_id WHERE m.ticket_id=? AND m.id>? ORDER BY m.id"""


def msg_payload(m):
    """One chat message as JSON (what the live chat draws)."""
    if m["is_manager"]:
        badge, cls = tr("Vault Master"), "manager"
    elif m["is_admin"]:
        badge, cls = tr("Admin"), ""
    elif m["is_agent"] or m["role_id"]:
        badge, cls = tr("Support"), ""
    else:
        badge, cls = "", ""
    return {"id": m["id"], "name": m["name"], "body": m["body"], "at": m["created_at"],
            "mine": m["sender_id"] == g.user["id"], "badge": badge, "badge_cls": cls}


def notify_ticket(user_ids, text, tid):
    """Notify about a ticket, but only once while the person hasn't read the previous alert (live chat = many messages)."""
    link = url_for("ticket_view", tid=tid)
    fresh = [u for u in user_ids if not q("SELECT 1 FROM notifications WHERE user_id=? AND link=? AND is_read=0", (u, link), one=True)]
    notify(fresh, text, link)


def mark_ticket_read(tid):
    run("UPDATE notifications SET is_read=1 WHERE user_id=? AND link=? AND is_read=0",
        (g.user["id"], url_for("ticket_view", tid=tid)))


def post_ticket_message(t, body):
    """Store a chat message. Returns (message_row, error_text)."""
    body = (body or "").strip()[:TICKET_MSG_MAX]
    if t["status"] != "open":
        return None, "This ticket is closed. Only an Admin can reopen it."
    if not body:
        return None, "Write a reply."
    tid, ts = t["id"], now()
    mid = run("INSERT INTO ticket_messages(ticket_id,sender_id,body,created_at) VALUES(?,?,?,?)", (tid, g.user["id"], body, ts))
    run("UPDATE tickets SET updated_at=? WHERE id=?", (ts, tid))
    log_ticket(tid, "reply")
    if g.user["id"] == t["user_id"]:
        notify_ticket(users_with("tickets", exclude=g.user["id"]), f"{g.user['name']} replied on ticket #{tid}: {t['subject']}", tid)
    else:
        notify_ticket([t["user_id"]], f"Support replied on your ticket #{tid}: {t['subject']}", tid)
    return q(POLL_SQL.replace("m.id>?", "m.id=?"), (tid, mid), one=True), None


@app.route("/tickets/<int:tid>", methods=["GET", "POST"])
@login_required
def ticket_view(tid):
    t = get_ticket(tid)
    if request.method == "POST":  # fallback when JavaScript is off
        _row, err = post_ticket_message(t, request.form.get("body", ""))
        if err:
            flash(err, "bad")
        return redirect(url_for("ticket_view", tid=tid))
    mark_ticket_read(tid)
    msgs = q(POLL_SQL, (tid, 0))
    logs = q("""SELECT l.*, u.name FROM ticket_logs l JOIN users u ON u.id=l.user_id WHERE l.ticket_id=? ORDER BY l.id""",
             (tid,)) if has_perm(g.user, "tickets") else []
    return render_template("ticket.html", t=t, msgs=msgs, logs=logs, last_id=msgs[-1]["id"] if msgs else 0)


@app.route("/tickets/<int:tid>/poll")
@login_required
def ticket_poll(tid):
    """Live chat: new messages after ?after=<id> plus the ticket's current status."""
    t = get_ticket(tid)
    after = request.args.get("after", "0")
    rows = q(POLL_SQL, (tid, int(after) if after.isdigit() else 0))
    if rows:
        mark_ticket_read(tid)
    resp = jsonify(status=t["status"], messages=[msg_payload(m) for m in rows])
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.route("/tickets/<int:tid>/send", methods=["POST"])
@login_required
def ticket_send(tid):
    t = get_ticket(tid)
    row, err = post_ticket_message(t, request.form.get("body", ""))
    if err:
        return jsonify(error=tr(err), status=t["status"]), 409 if t["status"] != "open" else 400
    return jsonify(message=msg_payload(row), status="open")


@app.route("/tickets/<int:tid>/status", methods=["POST"])
@login_required
def ticket_status(tid):
    t = get_ticket(tid)
    if t["status"] == "closed" and rank(g.user) < 3:  # only Admin / Vault Master can reopen
        flash("Only an Admin can reopen a ticket.", "bad")
        return redirect(url_for("ticket_view", tid=tid))
    new = "closed" if t["status"] == "open" else "open"
    run("UPDATE tickets SET status=?, updated_at=? WHERE id=?", (new, now(), tid))
    verb = "closed" if new == "closed" else "reopened"
    log_ticket(tid, verb)
    if g.user["id"] == t["user_id"]:
        notify_ticket(users_with("tickets", exclude=g.user["id"]), f"{g.user['name']} {verb} ticket #{tid}: {t['subject']}", tid)
    else:
        notify_ticket([t["user_id"]], f"Support {verb} your ticket #{tid}: {t['subject']}", tid)
    return redirect(url_for("ticket_view", tid=tid))


@app.route("/tickets/<int:tid>/delete", methods=["POST"])
@rank_required(3)
def ticket_delete(tid):
    """Admin / Vault Master: delete a ticket and its whole conversation.
    The activity log rows stay, so Team performance numbers don't change."""
    if not q("SELECT 1 FROM tickets WHERE id=?", (tid,), one=True):
        abort(404)
    run("DELETE FROM ticket_messages WHERE ticket_id=?", (tid,))
    run("DELETE FROM tickets WHERE id=?", (tid,))
    run("DELETE FROM notifications WHERE link=?", (url_for("ticket_view", tid=tid),))
    flash(tr("Ticket #{id} was deleted.", id=tid), "ok")
    return redirect(url_for("staff_tickets", status="all"))


# ───────────────────────── Notifications ─────────────────────────
@app.route("/notifications")
@login_required
def notifications():
    return render_template("notifications.html",
                           items=q("SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 60", (g.user["id"],)))


@app.route("/notifications/<int:nid>/open")
@login_required
def notification_open(nid):
    n = q("SELECT * FROM notifications WHERE id=? AND user_id=?", (nid, g.user["id"]), one=True)
    if not n:
        abort(404)
    run("UPDATE notifications SET is_read=1 WHERE id=?", (nid,))
    return redirect(safe_next(n["link"]))


@app.route("/notifications/read-all", methods=["POST"])
@login_required
def notifications_read_all():
    run("UPDATE notifications SET is_read=1 WHERE user_id=?", (g.user["id"],))
    return redirect(url_for("notifications"))


@app.route("/notifications/count")
@login_required
def notifications_count():
    rows = q("SELECT id, text FROM notifications WHERE user_id=? AND is_read=0 ORDER BY id DESC", (g.user["id"],))
    return jsonify(unread=len(rows), latest_id=rows[0]["id"] if rows else 0, latest=tr_dyn(rows[0]["text"]) if rows else "")


# ───────────────────────── Support desk / dashboard ─────────────────────────
@app.route("/staff/tickets")
@perm_required("tickets")
def staff_tickets():
    flt = request.args.get("status", "open")
    sql = """SELECT t.*, u.name AS customer_name,
             (SELECT m.sender_id FROM ticket_messages m WHERE m.ticket_id=t.id ORDER BY m.id DESC LIMIT 1) AS last_sender
             FROM tickets t JOIN users u ON u.id=t.user_id"""
    if flt in ("open", "closed"):
        tickets = q(sql + " WHERE t.status=? ORDER BY t.updated_at DESC, t.id DESC", (flt,))
    else:
        flt = "all"
        tickets = q(sql + " ORDER BY t.updated_at DESC, t.id DESC")
    return render_template("staff_tickets.html", tickets=tickets, flt=flt)


@app.route("/admin")
@rank_required(3)
def admin_home():
    one = lambda sql: q(sql, one=True)["c"]
    stats = dict(
        pending=one("SELECT COUNT(*) c FROM orders WHERE status='pending'"),
        orders=one("SELECT COUNT(*) c FROM orders"),
        tickets=one("SELECT COUNT(*) c FROM tickets WHERE status='open'"),
        products=one("SELECT COUNT(*) c FROM products WHERE active=1 AND deleted=0"),
        users=one("SELECT COUNT(*) c FROM users"),
        sales=one("SELECT COALESCE(SUM(total),0) c FROM orders WHERE status!='cancelled'"),
    )
    recent = q("SELECT o.*, u.name AS customer FROM orders o JOIN users u ON u.id=o.user_id ORDER BY o.id DESC LIMIT 6")
    return render_template("admin_home.html", stats=stats, recent=recent)


@app.route("/admin/logs")
@perm_required("logs")
def admin_logs():
    tid = request.args.get("ticket", "")
    sql = """SELECT l.*, u.name AS actor, t.subject FROM ticket_logs l
             JOIN users u ON u.id=l.user_id JOIN tickets t ON t.id=l.ticket_id"""
    if tid.isdigit():
        rows = q(sql + " WHERE l.ticket_id=? ORDER BY l.id DESC LIMIT 300", (int(tid),))
    else:
        tid = ""
        rows = q(sql + " ORDER BY l.id DESC LIMIT 300")
    return render_template("admin_logs.html", rows=rows, tid=tid)


@app.route("/admin/performance")
@perm_required("performance")
def admin_performance():
    week = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d %H:%M")
    scope = "(u.is_agent=1 OR u.role_id IS NOT NULL)"
    if g.user["is_manager"]:
        scope = "(u.is_agent=1 OR u.role_id IS NOT NULL OR (u.is_admin=1 AND u.is_manager=0))"
    rows = q(f"""SELECT u.*,
      (SELECT COUNT(*) FROM ticket_logs l WHERE l.user_id=u.id AND l.action='reply') AS replies,
      (SELECT COUNT(*) FROM ticket_logs l WHERE l.user_id=u.id AND l.action='reply' AND l.created_at>=?) AS replies7,
      (SELECT COUNT(*) FROM ticket_logs l WHERE l.user_id=u.id AND l.action='closed') AS closed,
      (SELECT COUNT(*) FROM order_events e WHERE e.user_id=u.id) AS updates,
      (SELECT COUNT(*) FROM order_events e WHERE e.user_id=u.id AND e.created_at>=?) AS updates7,
      (SELECT MAX(created_at) FROM ticket_logs l WHERE l.user_id=u.id) AS last_log,
      (SELECT MAX(created_at) FROM order_events e WHERE e.user_id=u.id) AS last_event,
      (SELECT COUNT(*) FROM warnings w WHERE w.user_id=u.id) AS warns
      FROM users u WHERE {scope} AND u.banned=0 ORDER BY u.is_admin DESC, replies7 DESC, u.id""", (week, week))
    rows = [dict(r, last_active=max([x for x in (r["last_log"], r["last_event"]) if x] or [""])) for r in rows]
    return render_template("admin_performance.html", rows=rows, can_warn=can_warn)


# ───────────────────────── Listings (products & subscriptions) ─────────────────────────
def sniff_image(head):
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if head.startswith(b"GIF87a") or head.startswith(b"GIF89a"):
        return "gif"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    return None


MIMES = {"png": "image/png", "jpg": "image/jpeg", "gif": "image/gif", "webp": "image/webp"}


def save_upload(file):
    """Store an uploaded image in the database (works on any host, no disk needed)."""
    data = file.stream.read(5 * 1024 * 1024 + 1)
    ext = sniff_image(data[:12])
    if not ext:
        return None, "That file is not a supported image (png / jpg / gif / webp)."
    if len(data) > 5 * 1024 * 1024:
        return None, "File is too large (images are limited to 5 MB)."
    name = f"{secrets.token_hex(12)}.{ext}"
    run("INSERT INTO uploads(name,mime,data,created_at) VALUES(?,?,?,?)", (name, MIMES[ext], data, now()))
    return f"/static/uploads/{name}", None


def delete_upload(url):
    if url and url.startswith("/static/uploads/"):
        name = os.path.basename(url)
        run("DELETE FROM uploads WHERE name=?", (name,))
        path = os.path.join(UPLOAD_DIR, name)  # images saved by older versions on disk
        if os.path.isfile(path):
            os.remove(path)


def parse_listing_form(existing=None):
    f = request.form
    kind = existing["kind"] if existing else ("service" if f.get("kind") == "service" else "product")
    name = f.get("name", "").strip()[:190]
    cid = f.get("category_id", "")
    if not name or not (cid.isdigit() and q("SELECT 1 FROM categories WHERE id=?", (cid,), one=True)):
        return None, "Enter a name and choose a category."
    try:
        price = existing["price"] if (existing and not has_perm(g.user, "prices")) else float(f.get("price", ""))
        stock = 0 if kind == "service" else int(f.get("stock", ""))
    except ValueError:
        return None, "Price and stock must be numbers."
    if price < 0 or stock < 0:
        return None, "Price and stock must be numbers."
    img = f.get("image_url", "").strip()
    file = request.files.get("image_file")
    if file and file.filename:
        img, err = save_upload(file)
        if err:
            return None, err
    elif f.get("remove_image"):
        img = ""
    elif img and (len(img) > 500 or not re.match(r"^(https?://|/static/uploads/)", img)):
        return None, "Image URL must start with http:// or https://"
    return dict(name=name, name_ar=f.get("name_ar", "").strip()[:190], description=f.get("description", "").strip(),
                description_ar=f.get("description_ar", "").strip(), price=price, stock=stock, image_url=img,
                active=1 if f.get("active") else 0, kind=kind, category_id=int(cid)), None


@app.route("/admin/products")
@perm_required("products")
def admin_products():
    rows = q("""SELECT p.*, c.name_en AS cat_en, c.name_ar AS cat_ar FROM products p
                LEFT JOIN categories c ON c.id=p.category_id WHERE p.deleted=0 ORDER BY p.id DESC""")
    return render_template("admin_products.html", products=rows)


@app.route("/admin/products/new", methods=["GET", "POST"])
@perm_required("products")
def product_new():
    if request.method == "POST":
        d, err = parse_listing_form()
        if err:
            flash(err, "bad")
        else:
            run("""INSERT INTO products(name,name_ar,description,description_ar,price,stock,image_url,active,kind,category_id,created_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (d["name"], d["name_ar"], d["description"], d["description_ar"], d["price"], d["stock"], d["image_url"],
                 d["active"], d["kind"], d["category_id"], now()))
            flash("Listing added to the store.", "ok")
            return redirect(url_for("admin_products"))
    return render_template("product_form.html", p=None, cats=q("SELECT * FROM categories ORDER BY sort,id"))


@app.route("/admin/products/<int:pid>/edit", methods=["GET", "POST"])
@perm_required("products")
def product_edit(pid):
    p = q("SELECT * FROM products WHERE id=? AND deleted=0", (pid,), one=True)
    if not p:
        abort(404)
    if request.method == "POST":
        d, err = parse_listing_form(p)
        if err:
            flash(err, "bad")
        else:
            run("""UPDATE products SET name=?,name_ar=?,description=?,description_ar=?,price=?,stock=?,image_url=?,
                   active=?,category_id=? WHERE id=?""",
                (d["name"], d["name_ar"], d["description"], d["description_ar"], d["price"], d["stock"], d["image_url"],
                 d["active"], d["category_id"], pid))
            if p["image_url"] != d["image_url"]:
                delete_upload(p["image_url"])
            flash("Changes saved.", "ok")
            return redirect(url_for("admin_products"))
    return render_template("product_form.html", p=p, cats=q("SELECT * FROM categories ORDER BY sort,id"))


@app.route("/admin/products/<int:pid>/toggle", methods=["POST"])
@perm_required("products")
def product_toggle(pid):
    run("UPDATE products SET active=1-active WHERE id=? AND deleted=0", (pid,))
    return redirect(url_for("admin_products"))


@app.route("/admin/products/<int:pid>/delete", methods=["POST"])
@perm_required("products_delete")
def product_delete(pid):
    p = q("SELECT * FROM products WHERE id=? AND deleted=0", (pid,), one=True)
    if not p:
        abort(404)
    if q("SELECT 1 FROM order_items WHERE product_id=? LIMIT 1", (pid,), one=True):
        run("UPDATE products SET deleted=1, active=0, image_url='' WHERE id=?", (pid,))
        flash(tr("“{name}” was removed from the store. It stays visible inside past orders.", name=p["name"]), "ok")
    else:
        run("DELETE FROM products WHERE id=?", (pid,))
        flash(tr("“{name}” was deleted.", name=p["name"]), "ok")
    delete_upload(p["image_url"])
    return redirect(url_for("admin_products"))


# ───────────────────────── Orders (staff) ─────────────────────────
@app.route("/admin/orders")
@perm_required("orders")
def admin_orders():
    flt = request.args.get("status", "")
    sql = "SELECT o.*, u.name AS customer FROM orders o JOIN users u ON u.id=o.user_id"
    if flt in STATUS_LABELS:
        orders = q(sql + " WHERE o.status=? ORDER BY o.id DESC", (flt,))
    else:
        flt = ""
        orders = q(sql + " ORDER BY o.id DESC")
    return render_template("admin_orders.html", orders=orders, flt=flt)


@app.route("/admin/orders/<int:oid>")
@perm_required("orders")
def admin_order(oid):
    o, items, events = load_order(oid, owner_only=False)
    customer = q("SELECT * FROM users WHERE id=?", (o["user_id"],), one=True)
    tickets = q("SELECT * FROM tickets WHERE order_id=? ORDER BY id DESC", (oid,))
    return render_template("admin_order.html", o=o, items=items, events=events, customer=customer, tickets=tickets)


@app.route("/admin/orders/<int:oid>/status", methods=["POST"])
@perm_required("orders_edit")
def admin_order_status(oid):
    o, _, _ = load_order(oid, owner_only=False)
    new = request.form.get("status", "")
    if new not in STATUS_LABELS:
        abort(400)
    db = get_db()
    if o["status"] == "cancelled":
        if new == "cancelled":
            return redirect(url_for("admin_order", oid=oid))
        short = reserve_stock(oid)
        if short:
            flash(tr("Can't reactivate the order: not enough stock for “{name}”.", name=short), "bad")
            return redirect(url_for("admin_order", oid=oid))
        flash(tr("Order reactivated. Status is now: {status}", status=tr(STATUS_LABELS[new])), "ok")
    elif new != o["status"]:
        if new == "cancelled":
            restore_stock(oid)
        flash(tr("Status changed to: {status}", status=tr(STATUS_LABELS[new])), "ok")
    else:
        return redirect(url_for("admin_order", oid=oid))
    db.execute("UPDATE orders SET status=? WHERE id=?", (new, oid))
    db.execute("INSERT INTO order_events(order_id,status,user_id,created_at) VALUES(?,?,?,?)", (oid, new, g.user["id"], now()))
    db.commit()
    notify([o["user_id"]], f"Your order #{oid} is now: {STATUS_LABELS[new]}", url_for("order_detail", oid=oid))
    return redirect(url_for("admin_order", oid=oid))


@app.route("/admin/orders/<int:oid>/details", methods=["POST"])
@perm_required("orders_edit")
def admin_order_details(oid):
    o, _, _ = load_order(oid, owner_only=False)
    entries, discord = details_filter(o), o["discord"]
    for i, e in enumerate(entries):
        val = request.form.get(f"d_{i}", "").strip()[:500]
        if e["key"] == "discord":
            val = val.lstrip("@")
            if not DISCORD_RX.match(val):
                flash("Enter a valid Discord username (for example: astra_user).", "bad")
                return redirect(url_for("admin_order", oid=oid))
            discord = val
        e["value"] = val or e["value"]
    run("UPDATE orders SET details=?, discord=? WHERE id=?", (json.dumps(entries, ensure_ascii=False), discord, oid))
    flash("Order details saved.", "ok")
    return redirect(url_for("admin_order", oid=oid))


# ───────────────────────── Users, ranks, bans, warnings ─────────────────────────
def can_manage(actor, target):
    return actor["id"] != target["id"] and rank(actor) > rank(target)


def can_warn(actor, target):
    if rank(actor) < 3 or actor["id"] == target["id"]:
        return False
    return rank(target) in ((2, 3) if rank(actor) == 4 else (2,))


def role_choices(actor):
    if rank(actor) == 4:
        out = [("user", tr("Customer")), ("agent", tr("Call center")), ("admin", tr("Admin")), ("manager", tr("Vault Master"))]
        out += [(f"role:{r['id']}", lang_pick(r, "name_en", "name_ar")) for r in q("SELECT * FROM roles ORDER BY id")]
        return out
    return [("user", tr("Customer")), ("agent", tr("Call center"))]


def editable_perms(actor):
    return set(PERM_KEYS) if rank(actor) == 4 else set(ADMIN_GRANTABLE)


@app.route("/admin/users")
@perm_required("customers")
def admin_users():
    term = request.args.get("q", "").strip()
    if term:
        users = q("SELECT * FROM users WHERE name LIKE ? OR email LIKE ? ORDER BY id DESC", (f"%{term}%", f"%{term}%"))
    else:
        users = q("SELECT * FROM users ORDER BY is_manager DESC, is_admin DESC, is_agent DESC, id DESC LIMIT 300")
    warns = {}
    for w in q("""SELECT w.*, i.name AS issuer FROM warnings w JOIN users i ON i.id=w.issued_by ORDER BY w.id DESC"""):
        warns.setdefault(w["user_id"], []).append(w)
    me_ = g.user
    ed = editable_perms(me_)
    rows = []
    for u in users:
        mine = can_manage(me_, u)
        rows.append(dict(
            u=u, rank=rank(u), label=role_label(u), role=role_key(u), warns=warns.get(u["id"], []),
            can_role=rank(me_) >= 3 and mine,
            can_perms=rank(me_) >= 3 and mine and rank(u) in (2, 3),
            can_ban=has_perm(me_, "ban") and mine,
            can_warn=can_warn(me_, u),
            have={x for x in (u["perms"] or "").split(",") if x},
        ))
    return render_template("admin_users.html", rows=rows, term=term, role_opts=role_choices(me_),
                           editable=[(k, tr(v)) for k, v in PERMS if k in ed])


def apply_role(uid, role):
    flags = dict(is_admin=0, is_manager=0, is_agent=0, role_id=None)
    if role == "agent":
        flags["is_agent"] = 1
    elif role == "admin":
        flags["is_admin"] = 1
    elif role == "manager":
        flags["is_admin"] = flags["is_manager"] = 1
    elif role.startswith("role:"):
        flags["role_id"] = int(role[5:])
    run("UPDATE users SET is_admin=?, is_manager=?, is_agent=?, role_id=?, perms='' WHERE id=?",
        (flags["is_admin"], flags["is_manager"], flags["is_agent"], flags["role_id"], uid))


@app.route("/admin/users/<int:uid>/role", methods=["POST"])
@rank_required(3)
def user_role(uid):
    u = q("SELECT * FROM users WHERE id=?", (uid,), one=True)
    if not u:
        abort(404)
    role = request.form.get("role", "")
    if uid == g.user["id"]:
        flash("You can't change your own rank.", "bad")
    elif not can_manage(g.user, u) or role not in dict(role_choices(g.user)):
        abort(403)
    else:
        apply_role(uid, role)
        flash(tr("Rank changed to: {role}", role=dict(role_choices(g.user))[role]), "ok")
    return redirect(url_for("admin_users"))


@app.route("/admin/users/<int:uid>/perms", methods=["POST"])
@rank_required(3)
def user_perms_save(uid):
    u = q("SELECT * FROM users WHERE id=?", (uid,), one=True)
    if not u:
        abort(404)
    if not can_manage(g.user, u) or rank(u) not in (2, 3):
        abort(403)
    ed = editable_perms(g.user)
    have = {x for x in (u["perms"] or "").split(",") if x}
    chosen = {k for k in ed if request.form.get(k)}
    new = (have - ed) | chosen
    run("UPDATE users SET perms=? WHERE id=?", (",".join(sorted(new)), uid))
    flash(tr("Permissions saved for {name}.", name=u["name"]), "ok")
    return redirect(url_for("admin_users"))


@app.route("/admin/users/<int:uid>/ban", methods=["POST"])
@perm_required("ban")
def user_ban(uid):
    u = q("SELECT * FROM users WHERE id=?", (uid,), one=True)
    if not u:
        abort(404)
    if uid == g.user["id"]:
        flash("You can't ban your own account.", "bad")
    elif not can_manage(g.user, u):
        flash("You can only ban users ranked below you.", "bad")
    elif request.form.get("action") == "unban":
        run("UPDATE users SET banned=0, ban_reason='' WHERE id=?", (uid,))
        flash(tr("{name} was unbanned.", name=u["name"]), "ok")
    else:
        run("UPDATE users SET banned=1, ban_reason=? WHERE id=?", (request.form.get("reason", "").strip()[:200], uid))
        flash(tr("{name} was banned and can no longer log in.", name=u["name"]), "ok")
    return redirect(url_for("admin_users"))


@app.route("/admin/users/<int:uid>/warn", methods=["POST"])
@rank_required(3)
def user_warn(uid):
    u = q("SELECT * FROM users WHERE id=?", (uid,), one=True)
    if not u:
        abort(404)
    reason = request.form.get("reason", "").strip()[:300]
    if not can_warn(g.user, u):
        abort(403)
    if not reason:
        flash("Write the reason for the warning.", "bad")
    else:
        run("INSERT INTO warnings(user_id,issued_by,reason,created_at) VALUES(?,?,?,?)", (uid, g.user["id"], reason, now()))
        notify([uid], f"You received a warning: {reason}", url_for("my_warnings"))
        flash(tr("Warning sent to {name}.", name=u["name"]), "ok")
    return redirect(request.form.get("back") if (request.form.get("back") or "").startswith("/admin") else url_for("admin_users"))


@app.route("/warnings")
@login_required
def my_warnings():
    if not is_staff(g.user):
        abort(403)
    rows = q("""SELECT w.*, i.name AS issuer FROM warnings w JOIN users i ON i.id=w.issued_by
                WHERE w.user_id=? ORDER BY w.id DESC""", (g.user["id"],))
    return render_template("warnings.html", rows=rows)


@app.route("/warnings/<int:wid>/delete", methods=["POST"])
@rank_required(3)
def warning_delete(wid):
    w = q("SELECT * FROM warnings WHERE id=?", (wid,), one=True)
    if not w:
        abort(404)
    if not (g.user["is_manager"] or w["issued_by"] == g.user["id"]):
        abort(403)
    run("DELETE FROM warnings WHERE id=?", (wid,))
    flash("Warning removed.", "ok")
    return redirect(url_for("admin_users"))


@app.route("/admin/users/<int:uid>/message", methods=["GET", "POST"])
@perm_required("customers")
def admin_message(uid):
    u = q("SELECT * FROM users WHERE id=?", (uid,), one=True)
    if not u:
        abort(404)
    if request.method == "POST":
        subject = request.form.get("subject", "").strip()[:150]
        body = request.form.get("body", "").strip()
        if not subject or not body:
            flash("Enter a subject and a message.", "bad")
        else:
            t = now()
            tid = run("INSERT INTO tickets(user_id,subject,created_at,updated_at) VALUES(?,?,?,?)", (uid, subject, t, t))
            run("INSERT INTO ticket_messages(ticket_id,sender_id,body,created_at) VALUES(?,?,?,?)", (tid, g.user["id"], body, t))
            log_ticket(tid, "opened", f"Started by {g.user['name']}: {subject}")
            notify([uid], f"New message from support: {subject}", url_for("ticket_view", tid=tid))
            return redirect(url_for("ticket_view", tid=tid))
    return render_template("admin_message.html", u=u)


# ───────────────────────── Vault Master: categories, customer info, roles ─────────────────────────
@app.route("/admin/categories", methods=["GET", "POST"])
@perm_required("categories")
def admin_categories():
    if request.method == "POST":
        en, ar = request.form.get("name_en", "").strip()[:60], request.form.get("name_ar", "").strip()[:60]
        if not en:
            flash("Enter the category name (English).", "bad")
        else:
            nxt = q("SELECT COALESCE(MAX(sort),0)+1 n FROM categories", one=True)["n"]
            run("INSERT INTO categories(name_en,name_ar,sort,created_at) VALUES(?,?,?,?)", (en, ar, nxt, now()))
            flash("Category added.", "ok")
        return redirect(url_for("admin_categories"))
    rows = q("""SELECT c.*, (SELECT COUNT(*) FROM products p WHERE p.category_id=c.id AND p.deleted=0) AS n
                FROM categories c ORDER BY c.sort, c.id""")
    return render_template("admin_categories.html", rows=rows)


@app.route("/admin/categories/<int:cid>/save", methods=["POST"])
@perm_required("categories")
def category_save(cid):
    if not q("SELECT 1 FROM categories WHERE id=?", (cid,), one=True):
        abort(404)
    en = request.form.get("name_en", "").strip()[:60]
    try:
        sort = int(request.form.get("sort", "0"))
    except ValueError:
        sort = 0
    if not en:
        flash("Enter the category name (English).", "bad")
    else:
        run("UPDATE categories SET name_en=?, name_ar=?, sort=?, active=? WHERE id=?",
            (en, request.form.get("name_ar", "").strip()[:60], sort, 1 if request.form.get("active") else 0, cid))
        flash("Category saved.", "ok")
    return redirect(url_for("admin_categories"))


@app.route("/admin/categories/<int:cid>/delete", methods=["POST"])
@perm_required("categories")
def category_delete(cid):
    if q("SELECT 1 FROM products WHERE category_id=? LIMIT 1", (cid,), one=True):
        flash("This category still has listings. Move or delete them first, or hide the category.", "bad")
    else:
        run("DELETE FROM categories WHERE id=?", (cid,))
        flash("Category deleted.", "ok")
    return redirect(url_for("admin_categories"))


@app.route("/admin/fields", methods=["GET", "POST"])
@perm_required("fields")
def admin_fields():
    if request.method == "POST":
        en, ar = request.form.get("label_en", "").strip()[:80], request.form.get("label_ar", "").strip()[:80]
        inp = "textarea" if request.form.get("input") == "textarea" else "text"
        if not en:
            flash("Enter the field name (English).", "bad")
        else:
            nxt = q("SELECT COALESCE(MAX(sort),0)+1 n FROM checkout_fields", one=True)["n"]
            run("INSERT INTO checkout_fields(fkey,label_en,label_ar,input,required,sort) VALUES(?,?,?,?,?,?)",
                ("f" + secrets.token_hex(3), en, ar, inp, 1 if request.form.get("required") else 0, nxt))
            flash("Field added.", "ok")
        return redirect(url_for("admin_fields"))
    return render_template("admin_fields.html", rows=get_fields(enabled_only=False))


@app.route("/admin/fields/<int:fid>/save", methods=["POST"])
@perm_required("fields")
def field_save(fid):
    f = q("SELECT * FROM checkout_fields WHERE id=?", (fid,), one=True)
    if not f:
        abort(404)
    en = request.form.get("label_en", "").strip()[:80]
    try:
        sort = int(request.form.get("sort", "0"))
    except ValueError:
        sort = 0
    if not en:
        flash("Enter the field name (English).", "bad")
    else:
        locked = f["locked"]
        run("UPDATE checkout_fields SET label_en=?, label_ar=?, input=?, required=?, enabled=?, sort=? WHERE id=?",
            (en, request.form.get("label_ar", "").strip()[:80],
             "textarea" if request.form.get("input") == "textarea" else "text",
             1 if (locked or request.form.get("required")) else 0, 1 if (locked or request.form.get("enabled")) else 0, sort, fid))
        flash("Field saved.", "ok")
    return redirect(url_for("admin_fields"))


@app.route("/admin/fields/<int:fid>/delete", methods=["POST"])
@perm_required("fields")
def field_delete(fid):
    f = q("SELECT * FROM checkout_fields WHERE id=?", (fid,), one=True)
    if not f:
        abort(404)
    if f["locked"]:
        flash("This field is required by the store and can't be deleted.", "bad")
    else:
        run("DELETE FROM checkout_fields WHERE id=?", (fid,))
        flash("Field deleted.", "ok")
    return redirect(url_for("admin_fields"))


@app.route("/admin/roles", methods=["GET", "POST"])
@perm_required("roles")
def admin_roles():
    if request.method == "POST":
        en, ar = request.form.get("name_en", "").strip()[:50], request.form.get("name_ar", "").strip()[:50]
        if not en:
            flash("Enter the rank name (English).", "bad")
        else:
            perms = ",".join(k for k in PERM_KEYS if request.form.get(k))
            run("INSERT INTO roles(name_en,name_ar,perms,created_at) VALUES(?,?,?,?)", (en, ar, perms, now()))
            flash("Rank created. Assign it to people from the Users page.", "ok")
        return redirect(url_for("admin_roles"))
    rows = q("SELECT r.*, (SELECT COUNT(*) FROM users u WHERE u.role_id=r.id) AS members FROM roles r ORDER BY r.id")
    edit = request.args.get("edit", "")
    edit_row = q("SELECT * FROM roles WHERE id=?", (int(edit),), one=True) if edit.isdigit() else None
    return render_template("admin_roles.html", rows=rows, edit=edit_row,
                           edit_perms={x for x in (edit_row["perms"] if edit_row else "").split(",") if x})


@app.route("/admin/roles/<int:rid>/save", methods=["POST"])
@perm_required("roles")
def role_save(rid):
    if not q("SELECT 1 FROM roles WHERE id=?", (rid,), one=True):
        abort(404)
    en = request.form.get("name_en", "").strip()[:50]
    if not en:
        flash("Enter the rank name (English).", "bad")
        return redirect(url_for("admin_roles", edit=rid))
    run("UPDATE roles SET name_en=?, name_ar=?, perms=? WHERE id=?",
        (en, request.form.get("name_ar", "").strip()[:50], ",".join(k for k in PERM_KEYS if request.form.get(k)), rid))
    flash("Rank saved.", "ok")
    return redirect(url_for("admin_roles"))


@app.route("/admin/roles/<int:rid>/delete", methods=["POST"])
@perm_required("roles")
def role_delete(rid):
    run("UPDATE users SET role_id=NULL, perms='' WHERE role_id=?", (rid,))
    run("DELETE FROM roles WHERE id=?", (rid,))
    flash("Rank deleted. Its members are customers again.", "ok")
    return redirect(url_for("admin_roles"))


@app.errorhandler(400)
def bad_request(_e):
    return render_template("error.html", code=400, title="Request expired",
                           text="Your session expired or the form was invalid. Go back, refresh the page and try again."), 400


ensure_db()

if __name__ == "__main__":
    app.run(host=os.environ.get("PIXEL_HOST", "127.0.0.1"),
            port=int(os.environ.get("PIXEL_PORT") or os.environ.get("PORT") or "5000"),
            debug=os.environ.get("PIXEL_DEBUG") == "1")
