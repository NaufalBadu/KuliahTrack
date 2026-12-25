"""Keamanan: CSRF, pemuatan pengguna, kontrol akses berbasis role (RBAC),
pembatasan percobaan login, dan audit log."""
import hashlib
import logging
import re
import secrets
import time
from functools import wraps
from urllib.parse import urlsplit

from flask import (
    abort, flash, g, jsonify, redirect, request, session, url_for,
)

from db import get_db_cursor

ROLES = ("admin", "dosen", "mahasiswa")
MIN_PASSWORD = 8
EMAIL_REGEX = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
NIM_REGEX = re.compile(r"^\d{5,20}$")
NIDN_REGEX = re.compile(r"^\d{5,20}$")

log = logging.getLogger(__name__)


# ---------------------------------------------------------------- CSRF
def generate_csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(32)
    return session["csrf_token"]


def wants_json():
    return request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.is_json


def verify_csrf():
    if request.method != "POST":
        return None
    session_token = session.get("csrf_token")
    form_token = request.form.get("csrf_token") or request.headers.get("X-CSRFToken")
    if not session_token or not form_token or not secrets.compare_digest(session_token.encode(), form_token.encode()):
        if wants_json():
            return jsonify({"success": False, "message": "Token keamanan (CSRF) tidak valid. Muat ulang halaman."}), 403
        flash("Sesi formulir kedaluwarsa atau tidak valid. Silakan coba lagi.", "danger")
        return redirect(referrer_aman(url_for("auth.login")))
    return None


def referrer_aman(cadangan):
    """Kembali ke halaman asal hanya bila masih di situs ini (cegah open redirect)."""
    asal = request.referrer
    if asal:
        bagian = urlsplit(asal)
        if bagian.scheme in ("http", "https") and bagian.netloc == request.host:
            return asal
    return cadangan


# ------------------------------------------------------- pengguna aktif
def sidik_password(hash_password):
    """Sidik singkat hash password. Sesi lama gugur begitu password diganti atau direset."""
    return hashlib.sha256(hash_password.encode()).hexdigest()[:32]


def load_current_user():
    """Memuat pengguna dari DATABASE pada setiap request. Role dan status selalu
    diambil dari database, bukan dari cookie, sehingga akun yang dinonaktifkan
    atau diubah role-nya langsung berlaku tanpa menunggu login ulang."""
    g.user = None
    if request.endpoint == "static":
        return
    user_id = session.get("id_user")
    if not user_id:
        return
    with get_db_cursor() as (_, cur):
        cur.execute(
            "SELECT u.id_user, u.nama_lengkap, u.email, u.role, u.status, u.password, u.foto, COALESCE(m.nim, d.nidn) AS nomor "
            "FROM users u LEFT JOIN mahasiswa m ON m.id_user = u.id_user LEFT JOIN dosen d ON d.id_user = u.id_user "
            "WHERE u.id_user = %s",
            (user_id,),
        )
        user = cur.fetchone()
    if (not user or user["status"] != "aktif"
            or session.get("sidik") != sidik_password(user.pop("password"))):
        session.clear()
        return
    g.user = user


def login_user(user):
    session.clear()  # cegah session fixation
    session["id_user"] = user["id_user"]
    session["sidik"] = sidik_password(user["password"])


def logout_user():
    session.clear()


def dashboard_url():
    user = g.get("user")
    if not user:
        return url_for("auth.login")
    return url_for(f"{user['role']}.dashboard")


def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not g.get("user"):
            if wants_json():
                return jsonify({"success": False, "message": "Silakan login terlebih dahulu."}), 401
            flash("Silakan login terlebih dahulu.", "warning")
            return redirect(url_for("auth.login"))
        return f(*args, **kwargs)
    return wrapper


def role_required(*roles):
    """Batasi route untuk role tertentu. Contoh: @role_required("admin")"""
    for r in roles:
        assert r in ROLES, f"role tidak dikenal: {r}"

    def decorator(f):
        @wraps(f)
        @login_required
        def wrapper(*args, **kwargs):
            if g.user["role"] not in roles:
                audit("akses_ditolak", "route", None, f"{g.user['role']} membuka {request.path}")
                abort(403)
            return f(*args, **kwargs)
        return wrapper
    return decorator


# -------------------------------------------------- batas percobaan login
class Pembatas:
    """Kunci sementara setelah beberapa percobaan. Disimpan di tabel `percobaan`,
    sehingga tetap berlaku setelah server dimulai ulang."""

    def __init__(self, max_attempts=5, window=900, lock_seconds=900):
        self.max_attempts = max_attempts
        self.window = window
        self.lock_seconds = lock_seconds

    @staticmethod
    def _hash(key):
        return hashlib.sha256(key.encode("utf-8", "surrogatepass")).hexdigest()

    def remaining_lock(self, key):
        """Sisa detik terkunci (0 bila tidak terkunci)."""
        with get_db_cursor() as (_, cur):
            cur.execute("SELECT waktu FROM percobaan WHERE kunci = %s ORDER BY waktu DESC LIMIT %s",
                        (self._hash(key), self.max_attempts))
            waktu = [r["waktu"] for r in cur.fetchall()]
        if len(waktu) < self.max_attempts or waktu[0] - waktu[-1] >= self.window:
            return 0
        left = waktu[0] + self.lock_seconds - time.time()
        return int(left) + 1 if left > 0 else 0

    def register_failure(self, key):
        now = time.time()
        with get_db_cursor() as (_, cur):
            cur.execute("DELETE FROM percobaan WHERE waktu < %s", (now - 86400,))
            cur.execute("INSERT INTO percobaan (kunci, waktu) VALUES (%s, %s)", (self._hash(key), now))

    def reset(self, key):
        with get_db_cursor() as (_, cur):
            cur.execute("DELETE FROM percobaan WHERE kunci = %s", (self._hash(key),))


# ------------------------------------------------------------ audit log
def audit(aksi, objek=None, id_objek=None, ringkasan=None, user_id=None):
    """Catat aktivitas penting. Kegagalan mencatat tidak boleh merusak request."""
    try:
        if user_id is None and g.get("user"):
            user_id = g.user["id_user"]
        with get_db_cursor() as (_, cur):
            cur.execute(
                "INSERT INTO audit_log (id_user, aksi, objek, id_objek, ringkasan, ip) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (user_id, aksi, objek, id_objek, (ringkasan or "")[:255] or None, request.remote_addr),
            )
    except Exception:  # noqa: BLE001
        log.exception("Gagal menulis audit log")


def init_security(app):
    app.extensions["login_throttle"] = Pembatas()
    # Registrasi dibatasi per alamat IP. Cukup longgar untuk jaringan kampus bersama.
    app.extensions["batas_registrasi"] = Pembatas(max_attempts=10, window=3600, lock_seconds=3600)
    app.extensions["batas_lupa"] = Pembatas(max_attempts=5, window=3600, lock_seconds=3600)
    app.before_request(verify_csrf)
    app.before_request(load_current_user)

    @app.context_processor
    def inject_globals():
        return {
            "csrf_token": generate_csrf_token,
            "current_user": g.get("user"),
            "dashboard_url": dashboard_url,
        }
