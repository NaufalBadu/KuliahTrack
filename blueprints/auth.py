"""Autentikasi: halaman awal, registrasi (khusus mahasiswa), login, dan logout."""
import mysql.connector
from flask import (
    Blueprint, current_app, flash, g, redirect, render_template, request, url_for,
)
from werkzeug.security import check_password_hash

from accounts import AccountError, create_user
from db import get_db_cursor
from security import audit, dashboard_url, login_required, login_user, logout_user

bp = Blueprint("auth", __name__)


@bp.route("/")
def home():
    return redirect(dashboard_url())


@bp.route("/register", methods=["GET", "POST"])
def register():
    if g.user:
        return redirect(dashboard_url())

    if request.method == "POST":
        # Role TIDAK diambil dari form: registrasi publik selalu menghasilkan mahasiswa.
        try:
            with get_db_cursor() as (_, cur):
                id_user = create_user(
                    cur,
                    role="mahasiswa",
                    nama_lengkap=request.form.get("nama_lengkap", ""),
                    email=request.form.get("email", ""),
                    password=request.form.get("password", ""),
                    nim=request.form.get("nim", ""),
                )
        except AccountError as err:
            flash(str(err), "danger")
            return render_template("register.html"), 400
        except mysql.connector.IntegrityError:
            flash("Email atau NIM sudah terdaftar.", "danger")
            return render_template("register.html"), 400

        audit("registrasi", "users", id_user, "Registrasi mahasiswa baru", user_id=id_user)
        flash("Registrasi berhasil! Silakan masuk dengan akun Anda.", "success")
        return redirect(url_for("auth.login"))

    return render_template("register.html")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(dashboard_url())

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Masukkan email dan password Anda.", "danger")
            return render_template("login.html"), 400

        throttle = current_app.extensions["login_throttle"]
        key = f"{request.remote_addr}|{email}"
        locked = throttle.remaining_lock(key)
        if locked:
            menit = max(1, (locked + 59) // 60)
            flash(f"Terlalu banyak percobaan login. Coba lagi dalam {menit} menit.", "danger")
            return render_template("login.html"), 429

        with get_db_cursor() as (_, cur):
            cur.execute("SELECT * FROM users WHERE email = %s", (email,))
            user = cur.fetchone()

        if not user or not check_password_hash(user["password"], password):
            throttle.register_failure(key)
            audit("login_gagal", "users", user["id_user"] if user else None,
                  f"Login gagal untuk {email}", user_id=user["id_user"] if user else None)
            flash("Email atau password tidak valid.", "danger")
            return render_template("login.html"), 401

        if user["status"] != "aktif":
            flash("Akun Anda dinonaktifkan. Hubungi admin.", "danger")
            return render_template("login.html"), 403

        throttle.reset(key)
        login_user(user)
        audit("login", "users", user["id_user"], f"Login sebagai {user['role']}", user_id=user["id_user"])
        flash(f"Selamat datang kembali, {user['nama_lengkap']}!", "success")
        return redirect(url_for(f"{user['role']}.dashboard"))

    return render_template("login.html")


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    audit("logout", "users", g.user["id_user"], "Logout")
    logout_user()
    flash("Anda telah keluar dari sistem.", "info")
    return redirect(url_for("auth.login"))
