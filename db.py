"""Database layer: SQLite for local use, MySQL (PyMySQL) on Wasmer Edge.

MySQL is used automatically when Wasmer's database variables are present (DB_HOST, DB_PORT, DB_NAME,
DB_USERNAME, DB_PASSWORD) or when PIXEL_DB_ENGINE=mysql. Otherwise a local SQLite file is used.
"""
import os
import re
import sqlite3
import hashlib

MYSQL_HOST = os.environ.get("DB_HOST", "")
ENGINE = os.environ.get("PIXEL_DB_ENGINE") or ("mysql" if MYSQL_HOST else "sqlite")
IS_MYSQL = ENGINE == "mysql"


class Row(dict):
    """A result row usable by column name (row["id"]) or position (row[0])."""
    def __getitem__(self, k):
        if isinstance(k, int):
            return list(self.values())[k]
        return super().__getitem__(k)


def secret_fallback():
    """Same secret on every Wasmer instance when PIXEL_SECRET_KEY is not set (derived from the DB password)."""
    seed = f"pixelcore|{os.environ.get('DB_NAME','')}|{os.environ.get('DB_PASSWORD','')}"
    return hashlib.sha256(seed.encode()).hexdigest()


class _Cursor:
    def __init__(self, cur):
        self._c = cur

    def fetchall(self):
        return [Row(r) for r in self._c.fetchall()]

    @property
    def lastrowid(self):
        return self._c.lastrowid

    @property
    def rowcount(self):
        return self._c.rowcount


def tls_mode():
    """Wasmer databases accept TLS with a private CA, so remote hosts use TLS without chain verification.
    PIXEL_DB_SSL: off | verify | noverify (default: noverify for remote hosts, off for localhost)."""
    m = os.environ.get("PIXEL_DB_SSL", "").strip().lower()
    if m in ("0", "off", "false", "no", "disable"):
        return ""
    if m in ("1", "true", "yes", "verify", "noverify"):
        return "verify" if m in ("1", "true", "yes", "verify") else "noverify"
    return "" if MYSQL_HOST in ("", "127.0.0.1", "localhost", "::1") else "noverify"


class MySQLConn:
    def __init__(self):
        import pymysql
        from pymysql.constants import CLIENT
        self._pymysql = pymysql
        kw = dict(host=MYSQL_HOST, port=int(os.environ.get("DB_PORT", "3306")), user=os.environ.get("DB_USERNAME", ""),
                  password=os.environ.get("DB_PASSWORD", ""), database=os.environ.get("DB_NAME", ""),
                  charset="utf8mb4", cursorclass=pymysql.cursors.DictCursor, client_flag=CLIENT.FOUND_ROWS,
                  connect_timeout=10, autocommit=False)
        mode = tls_mode()
        if mode:
            try:
                kw["ssl"] = self._ssl_ctx(mode)
            except ImportError:  # this Python has no ssl module
                mode = ""
        try:
            self._db = pymysql.connect(**kw)
        except RuntimeError as exc:
            # MySQL 8 "caching_sha2_password" needs TLS when the 'cryptography' package is unavailable
            if "cryptography" in str(exc) and not mode:
                kw["ssl"] = self._ssl_ctx("noverify")
                self._db = pymysql.connect(**kw)
            else:
                raise

    @staticmethod
    def _ssl_ctx(mode):
        import ssl
        ctx = ssl.create_default_context()
        if mode != "verify":
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        return ctx

    def execute(self, sql, args=()):
        cur = self._db.cursor()
        cur.execute(sql.replace("%", "%%").replace("?", "%s"), tuple(args))
        return _Cursor(cur)

    def commit(self):
        self._db.commit()

    def rollback(self):
        self._db.rollback()

    def close(self):
        try:
            self._db.close()
        except Exception:
            pass


class SQLiteConn:
    def __init__(self, path):
        self._db = sqlite3.connect(path)
        self._db.row_factory = lambda cur, row: Row(zip([d[0] for d in cur.description], row))
        self._db.execute("PRAGMA foreign_keys=ON")

    def execute(self, sql, args=()):
        return _SQLiteCursor(self._db.execute(sql, tuple(args)))

    def commit(self):
        self._db.commit()

    def rollback(self):
        self._db.rollback()

    def close(self):
        self._db.close()


class _SQLiteCursor(_Cursor):
    pass


def connect(sqlite_path):
    return MySQLConn() if IS_MYSQL else SQLiteConn(sqlite_path)


def schema_statements(schema):
    """Split the schema into statements, adapting the dialect for MySQL."""
    out = []
    for stmt in schema.split(";"):
        stmt = re.sub(r"--[^\n]*", "", stmt).strip()
        if not stmt:
            continue
        if IS_MYSQL:
            stmt = stmt.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "INT AUTO_INCREMENT PRIMARY KEY")
            stmt = re.sub(r"\bINTEGER\b", "INT", stmt)
            stmt += " ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
        out.append(stmt)
    return out
