"""Autentikasi: halaman awal, registrasi (khusus mahasiswa), login, dan logout."""
import mysql.connector
from flask import (
    Blueprint, abort, current_app, flash, g, redirect, render_template, request, send_from_directory, url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from accounts import AccountError, create_user
from db import get_db_cursor
from notifikasi import kirim_ke_admin
from security import MIN_PASSWORD, audit, dashboard_url, login_required, login_user, logout_user
from uploads import UploadError, delete_upload, ganti_foto, has_file, upload_root

bp = Blueprint("auth", __name__)

# Dipakai saat email tidak terdaftar agar lama respons login tidak membocorkan keberadaan akun.
HASH_UMPAN = generate_password_hash("umpan-tidak-dipakai")


@bp.route("/")
def home():
    return redirect(dashboard_url())


@bp.route("/register", methods=["GET", "POST"])
def register():
    if g.user:
        return redirect(dashboard_url())

    if request.method == "POST":
        batas = current_app.extensions["batas_registrasi"]
        key = f"daftar|{request.remote_addr}"
        if batas.remaining_lock(key):
            flash("Terlalu banyak percobaan registrasi dari jaringan ini. Coba lagi nanti.", "danger")
            return render_template("register.html"), 429
        batas.register_failure(key)  # setiap pengiriman dihitung, berhasil atau tidak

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

        cocok = check_password_hash(user["password"] if user else HASH_UMPAN, password)
        if not user or not cocok:
            throttle.register_failure(key)
            audit("login_gagal", "users", user["id_user"] if user else None,
                  f"Login gagal untuk {email}", user_id=user["id_user"] if user else None)
            flash("Email atau password tidak valid.", "danger")
            return render_template("login.html"), 401

        if user["status"] != "aktif":
            throttle.reset(key)
            audit("login_nonaktif", "users", user["id_user"], f"Percobaan login akun nonaktif: {email}", user_id=user["id_user"])
            flash("Akun Anda dinonaktifkan. Hubungi admin.", "danger")
            return render_template("login.html"), 403

        throttle.reset(key)
        login_user(user)
        audit("login", "users", user["id_user"], f"Login sebagai {user['role']}", user_id=user["id_user"])
        flash(f"Selamat datang kembali, {user['nama_lengkap']}!", "success")
        return redirect(url_for(f"{user['role']}.dashboard"))

    return render_template("login.html")


@bp.route("/lupa-password", methods=["GET", "POST"])
def lupa_password():
    if g.user:
        return redirect(dashboard_url())
    if request.method == "GET":
        return render_template("lupa_password.html")

    batas = current_app.extensions["batas_lupa"]
    key = f"lupa|{request.remote_addr}"
    if batas.remaining_lock(key):
        flash("Terlalu banyak permintaan dari jaringan ini. Coba lagi nanti.", "danger")
        return render_template("lupa_password.html"), 429
    email = request.form.get("email", "").strip().lower()
    if not email or len(email) > 120:
        flash("Masukkan email akunmu.", "danger")
        return render_template("lupa_password.html"), 400
    batas.register_failure(key)

    baru = False
    with get_db_cursor() as (_, cur):
        cur.execute("SELECT id_user FROM users WHERE email = %s AND status = 'aktif'", (email,))
        user = cur.fetchone()
        if user:
            cur.execute("INSERT IGNORE INTO permintaan_reset (id_user) VALUES (%s)", (user["id_user"],))
            baru = cur.rowcount == 1
    if baru:  # satu notifikasi per permintaan yang belum diproses
        audit("reset_diminta", "users", user["id_user"], f"Permintaan reset password {email}", user_id=user["id_user"])
        kirim_ke_admin(f"Permintaan reset password dari {email}", url_for("admin.users_list"))
    # Pesan sama untuk email terdaftar maupun tidak.
    flash("Jika email itu terdaftar, permintaanmu sudah diteruskan ke admin. Hubungi admin untuk menerima password sementara.", "info")
    return redirect(url_for("auth.login"))


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    audit("logout", "users", g.user["id_user"], "Logout")
    logout_user()
    flash("Anda telah keluar dari sistem.", "info")
    return redirect(url_for("auth.login"))


@bp.route("/ganti-password", methods=["GET", "POST"])
@login_required
def ganti_password():
    if request.method == "GET":
        return render_template("ganti_password.html")

    throttle = current_app.extensions["login_throttle"]
    key = f"ganti|{g.user['id_user']}"
    if throttle.remaining_lock(key):
        flash("Terlalu banyak percobaan. Coba lagi dalam beberapa menit.", "danger")
        return render_template("ganti_password.html"), 429

    lama = request.form.get("password_lama", "")
    baru = request.form.get("password_baru", "")
    with get_db_cursor() as (_, cur):
        cur.execute("SELECT password FROM users WHERE id_user = %s", (g.user["id_user"],))
        hash_lama = cur.fetchone()["password"]

    galat = None
    if not check_password_hash(hash_lama, lama):
        throttle.register_failure(key)
        galat = "Password saat ini salah."
    elif len(baru) < MIN_PASSWORD:
        galat = f"Password baru minimal {MIN_PASSWORD} karakter."
    elif baru != request.form.get("password_ulang", ""):
        galat = "Ulangi password baru dengan sama persis."
    elif baru == lama:
        galat = "Password baru harus berbeda dari password lama."
    if galat:
        flash(galat, "danger")
        return render_template("ganti_password.html"), 400

    hash_baru = generate_password_hash(baru)
    with get_db_cursor() as (_, cur):
        cur.execute("UPDATE users SET password = %s WHERE id_user = %s", (hash_baru, g.user["id_user"]))
    throttle.reset(key)
    login_user({"id_user": g.user["id_user"], "password": hash_baru})  # sesi lain gugur, sesi ini tetap
    audit("password_diganti", "users", g.user["id_user"], "Ganti password sendiri")
    flash("Password berhasil diganti.", "success")
    return redirect(dashboard_url())


@bp.route("/foto/<int:id_user>")
@login_required
def foto(id_user):
    """Foto hanya untuk pemiliknya dan admin."""
    if g.user["id_user"] != id_user and g.user["role"] != "admin":
        abort(403)
    with get_db_cursor() as (_, cur):
        cur.execute("SELECT foto FROM users WHERE id_user = %s", (id_user,))
        u = cur.fetchone()
    if not u or not u["foto"]:
        abort(404)
    return send_from_directory(upload_root() / "foto", u["foto"])


@bp.route("/foto", methods=["POST"])
@login_required
def foto_ubah():
    berkas = request.files.get("foto")
    hapus = bool(request.form.get("hapus"))
    if not hapus and not has_file(berkas):
        flash("Pilih berkas foto terlebih dahulu.", "danger")
        return redirect(url_for("auth.ganti_password"))
    try:
        with get_db_cursor() as (_, cur):
            lama = ganti_foto(cur, g.user["id_user"], None if hapus else berkas)
    except UploadError as err:
        flash(str(err), "danger")
    else:
        delete_upload("foto", lama)
        audit("foto_diubah", "users", g.user["id_user"], "Menghapus foto" if hapus else "Mengganti foto")
        flash("Foto dihapus." if hapus else "Foto berhasil disimpan.", "success")
    return redirect(url_for("auth.ganti_password"))
