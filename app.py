import os
import re
import time
import sqlite3
from functools import wraps
from datetime import datetime, timezone

from flask import Flask, g, render_template, request, redirect, url_for, session, abort, flash
from dotenv import load_dotenv

load_dotenv()

APP_SECRET = os.getenv("SECRET_KEY", "dev-secret")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin")
DB_PATH = os.getenv("DB_PATH","yearbook.db")
GROUP_PASSWORD = os.getenv("GROUP_PASSWORD","")


app= Flask(__name__)
app.secret_key=APP_SECRET

RATE_WINDOW_SC=300
RATE_MAX=5
_ip_hits={}

def rate_limited(ip:str)->bool:
    now=time.time()
    hits=_ip_hits.get(ip,[])
    hits=[t for t in hits if now - t < RATE_WINDOW_SC]
    if len(hits) >= RATE_MAX:
        _ip_hits[ip] = hits
        return True
    hits.append(now)
    _ip_hits[ip] = hits
    return False

def get_db():
    if "db" not in g:
        g.db=sqlite3.connect(DB_PATH)
        g.db.row_factory=sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(_exc):
    db=g.pop("db",None)
    if db is not None:
        db.close()

def init_db():
    db=get_db()
    db.execute("""
CREATE TABLE IF NOT EXISTS entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    message TEXT NOT NULL,
    created_at TEXT NOT NULL,
    author_ip TEXT
);
""")

    db.commit()

@app.before_request
def _ensure_db():
    init_db()

def is_valid_name(name: str) -> bool:
    # Allow letters (incl Turkish), spaces, dot, apostrophe, hyphen
    name = name.strip()
    if len(name) < 2 or len(name) > 60:
        return False
    return re.fullmatch(r"[A-Za-zÇĞİÖŞÜçğıöşü.\-'\s]+", name) is not None

def is_valid_message(msg: str) -> bool:
    msg = msg.strip()
    return 5 <= len(msg) <= 800

def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("is_admin"):
            return redirect(url_for("admin_flow", next=request.path))
        return fn(*args, **kwargs)
    return wrapper

@app.get("/")
def index():
    db = get_db()
    entries = db.execute("""
        SELECT id, name, message, created_at
        FROM entries
        ORDER BY datetime(created_at) DESC
    """).fetchall()
    return render_template("index.html", entries=entries)

@app.get("/write")
def write_get():
    return render_template("write.html")


@app.post("/write")
def write_post():
    ip = request.headers.get("X-Forwarded-For", request.remote_addr) or "unknown"
    if rate_limited(ip):
        abort(429, "Too many attempts. Try again later.")

    group_pw = (request.form.get("group_password") or "").strip()
    name = (request.form.get("name") or "").strip()
    message = (request.form.get("message") or "").strip()

    # B-lite gate
    if GROUP_PASSWORD and group_pw != GROUP_PASSWORD:
        flash("Yıllık anahtarı yanlış 😅 (gruptaki şifreyi kopyala-yapıştır).", "error")
        return redirect(url_for("write_get"))

    # Name must look like a real name
    if not is_valid_name(name) or len(name.split()) < 2:
        flash("Ad Soyad şeklinde yaz lütfen (en az 2 kelime).", "error")
        return redirect(url_for("write_get"))

    if not is_valid_message(message):
        flash("Mesaj 5–800 karakter arası olmalı.", "error")
        return redirect(url_for("write_get"))

    now_iso = datetime.now(timezone.utc).isoformat()

    db = get_db()
    db.execute("""
        INSERT INTO entries (name, message, created_at, author_ip)
        VALUES (?, ?, ?, ?)
    """, (name, message, now_iso, ip))
    db.commit()

    flash("Yazın kaydedildi! Yıllık sayfasında görünmeli 👀", "ok")
    return redirect(url_for("index"))


@app.get("/admin/login")
def admin_flow():
    if session.get("is_admin"):
        return redirect(url_for("admin_panel"))
    return render_template("admin_flow.html")


@app.post("/admin/login")
def admin_flow_post():
    pw = request.form.get("password") or ""
    if pw == ADMIN_PASSWORD:
        session["is_admin"] = True
        return redirect(url_for("admin_panel"))
    flash("Şifre yanlış.", "error")
    return redirect(url_for("admin_flow"))

@app.post("/admin/logout")
def admin_logout():
    session.clear()
    return redirect(url_for("index"))

@app.get("/admin")
@admin_required
def admin_panel():
    db = get_db()
    entries = db.execute("""
        SELECT id, name, message, created_at
        FROM entries
        ORDER BY datetime(created_at) DESC
    """).fetchall()

    return render_template("admin.html", entries=entries)



@app.post("/admin/delete/<int:entry_id>")
@admin_required
def admin_delete(entry_id: int):
    db = get_db()
    db.execute("DELETE FROM entries WHERE id = ?", (entry_id,))
    db.commit()
    flash("Silindi.", "ok")
    return redirect(url_for("admin_panel"))

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5050, debug=True)
