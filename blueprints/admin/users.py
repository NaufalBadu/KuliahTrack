"""Admin: pengelolaan akun (admin, dosen, mahasiswa). Akun tidak dihapus, hanya dinonaktifkan,
agar riwayat kelas, tugas, dan nilai tetap utuh. Role tidak dapat diubah setelah akun dibuat."""
import secrets

from flask import abort, flash, g, redirect, render_template, request, url_for
from werkzeug.security import generate_password_hash

from accounts import AccountError, create_user
from db import get_db_cursor
from security import EMAIL_REGEX, NIDN_REGEX, NIM_REGEX, ROLES, audit, referrer_aman, role_required
from uploads import UploadError, delete_upload, ganti_foto, has_file
from utils import clean, current_page, paginate, parse_int

from . import bp

PROFIL_SQL = """
    SELECT u.id_user, u.nama_lengkap, u.email, u.role, u.status, u.foto, u.created_at,
           m.nim, m.angkatan, d.nidn, COALESCE(m.prodi, d.prodi) AS prodi
    FROM users u
    LEFT JOIN mahasiswa m ON m.id_user = u.id_user
    LEFT JOIN dosen d ON d.id_user = u.id_user
"""


def _get_user(cur, id_user):
    cur.execute(PROFIL_SQL + " WHERE u.id_user = %s", (id_user,))
    return cur.fetchone()


@bp.route("/pengguna")
@role_required("admin")
def users_list():
    q = request.args.get("q", "").strip()
    role = request.args.get("role", "")
    status = request.args.get("status", "")
    where, params = ["1 = 1"], []
    if q:
        q_esc = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        where.append("(u.nama_lengkap LIKE %s OR u.email LIKE %s OR m.nim LIKE %s OR d.nidn LIKE %s)")
        params += [f"%{q_esc}%"] * 4
    if role in ROLES:
        where.append("u.role = %s")
        params.append(role)
    if status in ("aktif", "nonaktif"):
        where.append("u.status = %s")
        params.append(status)
    kondisi = " WHERE " + " AND ".join(where)

    with get_db_cursor() as (_, cur):
        cur.execute(
            "SELECT COUNT(*) AS n FROM users u LEFT JOIN mahasiswa m ON m.id_user = u.id_user "
            "LEFT JOIN dosen d ON d.id_user = u.id_user" + kondisi, params)
        p = paginate(cur.fetchone()["n"], current_page())
        cur.execute(PROFIL_SQL + kondisi + " ORDER BY u.id_user DESC LIMIT %s OFFSET %s",
                    params + [p["per_page"], p["offset"]])
        daftar = cur.fetchall()
    with get_db_cursor() as (_, cur):
        cur.execute("SELECT u.id_user, u.nama_lengkap, u.email, r.waktu FROM permintaan_reset r "
                    "JOIN users u ON u.id_user = r.id_user ORDER BY r.waktu")
        permintaan = cur.fetchall()
    return render_template("admin/users.html", permintaan=permintaan, daftar=daftar, p=p, q=q, role=role, status=status, roles=ROLES)


@bp.route("/pengguna/baru", methods=["GET", "POST"])
@role_required("admin")
def user_new():
    form = {"role": request.args.get("role") if request.args.get("role") in ROLES else "dosen"}
    if request.method == "POST":
        form = {k: request.form.get(k, "").strip() for k in
                ("role", "nama_lengkap", "email", "password", "nim", "nidn", "prodi", "angkatan")}
        form["nama_lengkap"] = clean(form["nama_lengkap"])
        angkatan = parse_int(form["angkatan"]) if form["angkatan"] else None
        try:
            if form["angkatan"] and angkatan is None:
                raise AccountError("Angkatan harus berupa angka (tahun).")
            with get_db_cursor() as (_, cur):
                uid = create_user(
                    cur, role=form["role"], nama_lengkap=form["nama_lengkap"], email=form["email"],
                    password=form["password"], nim=form["nim"], nidn=form["nidn"],
                    prodi=form["prodi"], angkatan=angkatan)
        except AccountError as err:
            flash(str(err), "danger")
            form["password"] = ""
            return render_template("admin/user_form.html", form=form, mode="baru", roles=ROLES), 400
        audit("akun_dibuat", "users", uid, f"Membuat akun {form['role']} {form['email'].lower()}")
        flash(f"Akun {form['role']} untuk {form['nama_lengkap']} berhasil dibuat.", "success")
        return redirect(url_for("admin.users_list"))
    return render_template("admin/user_form.html", form=form, mode="baru", roles=ROLES)


@bp.route("/pengguna/<int:id_user>/ubah", methods=["GET", "POST"])
@role_required("admin")
def user_edit(id_user):
    with get_db_cursor() as (_, cur):
        user = _get_user(cur, id_user)
    if not user:
        flash("Pengguna tidak ditemukan.", "danger")
        return redirect(url_for("admin.users_list"))

    form = {"nama_lengkap": user["nama_lengkap"], "email": user["email"], "nim": user["nim"] or "",
            "nidn": user["nidn"] or "", "prodi": user["prodi"] or "",
            "angkatan": user["angkatan"] or "", "role": user["role"]}

    if request.method == "POST":
        for k in ("nama_lengkap", "email", "nim", "nidn", "prodi", "angkatan"):
            form[k] = request.form.get(k, "").strip()
        form["nama_lengkap"] = clean(form["nama_lengkap"])
        form["email"] = form["email"].lower()
        errors = []
        angkatan = parse_int(form["angkatan"]) if form["angkatan"] else None

        if not form["nama_lengkap"] or not form["email"]:
            errors.append("Nama dan email wajib diisi.")
        if len(form["nama_lengkap"]) > 100:
            errors.append("Nama lengkap maksimal 100 karakter.")
        if form["email"] and (not EMAIL_REGEX.match(form["email"]) or len(form["email"]) > 120):
            errors.append("Format alamat email tidak valid.")
        if len(form["prodi"]) > 100:
            errors.append("Program studi maksimal 100 karakter.")
        if form["angkatan"] and (angkatan is None or not 2000 <= angkatan <= 2100):
            errors.append("Angkatan harus berupa tahun antara 2000 dan 2100.")
        if user["role"] == "mahasiswa" and not NIM_REGEX.match(form["nim"]):
            errors.append("NIM harus berupa angka (5-20 digit).")
        if user["role"] == "dosen" and form["nidn"] and not NIDN_REGEX.match(form["nidn"]):
            errors.append("NIDN harus berupa angka (5-20 digit).")

        if not errors:
            with get_db_cursor() as (_, cur):
                cur.execute("SELECT 1 FROM users WHERE email = %s AND id_user <> %s", (form["email"], id_user))
                if cur.fetchone():
                    errors.append("Email sudah dipakai akun lain.")
                if user["role"] == "mahasiswa":
                    cur.execute("SELECT 1 FROM mahasiswa WHERE nim = %s AND id_user <> %s", (form["nim"], id_user))
                    if cur.fetchone():
                        errors.append("NIM sudah dipakai mahasiswa lain.")
                if user["role"] == "dosen" and form["nidn"]:
                    cur.execute("SELECT 1 FROM dosen WHERE nidn = %s AND id_user <> %s", (form["nidn"], id_user))
                    if cur.fetchone():
                        errors.append("NIDN sudah dipakai dosen lain.")
                if not errors:
                    try:
                        cur.execute("UPDATE users SET nama_lengkap = %s, email = %s WHERE id_user = %s",
                                    (form["nama_lengkap"], form["email"], id_user))
                        if user["role"] == "mahasiswa":
                            cur.execute("UPDATE mahasiswa SET nim = %s, prodi = %s, angkatan = %s WHERE id_user = %s",
                                        (form["nim"], form["prodi"] or None, angkatan, id_user))
                        elif user["role"] == "dosen":
                            cur.execute("UPDATE dosen SET nidn = %s, prodi = %s WHERE id_user = %s",
                                        (form["nidn"] or None, form["prodi"] or None, id_user))
                    except mysql.connector.IntegrityError:
                        errors.append("Email, NIM, atau NIDN sudah dipakai oleh akun lain.")
        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template("admin/user_form.html", form=form, mode="ubah", user=user, roles=ROLES), 400
        audit("akun_diubah", "users", id_user, f"Mengubah data akun {form['email']}")
        flash("Data pengguna berhasil diperbarui.", "success")
        return redirect(url_for("admin.users_list"))

    return render_template("admin/user_form.html", form=form, mode="ubah", user=user, roles=ROLES)


@bp.route("/pengguna/<int:id_user>/status", methods=["POST"])
@role_required("admin")
def user_toggle(id_user):
    if id_user == g.user["id_user"]:
        flash("Anda tidak dapat menonaktifkan akun Anda sendiri.", "danger")
        return redirect(url_for("admin.users_list"))
    with get_db_cursor() as (_, cur):
        user = _get_user(cur, id_user)
        if not user:
            flash("Pengguna tidak ditemukan.", "danger")
            return redirect(url_for("admin.users_list"))
        baru = "nonaktif" if user["status"] == "aktif" else "aktif"
        cur.execute("UPDATE users SET status = %s WHERE id_user = %s", (baru, id_user))
    audit("akun_status", "users", id_user, f"Akun {user['email']} menjadi {baru}")
    flash(f"Akun {user['nama_lengkap']} sekarang {baru}.", "success")
    return redirect(referrer_aman(url_for("admin.users_list")))


@bp.route("/pengguna/<int:id_user>/tolak-reset", methods=["POST"])
@role_required("admin")
def user_tolak_reset(id_user):
    with get_db_cursor() as (_, cur):
        cur.execute("DELETE FROM permintaan_reset WHERE id_user = %s", (id_user,))
        ada = cur.rowcount
    if ada:
        audit("reset_ditolak", "users", id_user, "Permintaan reset password diabaikan")
        flash("Permintaan reset diabaikan.", "info")
    return redirect(url_for("admin.users_list"))


@bp.route("/pengguna/<int:id_user>/reset-password", methods=["POST"])
@role_required("admin")
def user_reset(id_user):
    if id_user == g.user["id_user"]:
        flash("Reset password tidak dapat dilakukan untuk akun Anda sendiri.", "danger")
        return redirect(url_for("admin.users_list"))
    with get_db_cursor() as (_, cur):
        user = _get_user(cur, id_user)
        if not user:
            flash("Pengguna tidak ditemukan.", "danger")
            return redirect(url_for("admin.users_list"))
        sementara = secrets.token_urlsafe(9)
        cur.execute("UPDATE users SET password = %s WHERE id_user = %s",
                    (generate_password_hash(sementara), id_user))
        cur.execute("DELETE FROM permintaan_reset WHERE id_user = %s", (id_user,))
    audit("password_direset", "users", id_user, f"Reset password akun {user['email']}")
    # Ditampilkan langsung (tanpa redirect) agar tidak tersimpan di cookie sesi.
    return render_template("admin/password_baru.html", user=user, password=sementara)


@bp.route("/pengguna/<int:id_user>/foto", methods=["POST"])
@role_required("admin")
def user_foto(id_user):
    berkas = request.files.get("foto")
    hapus = bool(request.form.get("hapus"))
    tujuan = redirect(url_for("admin.user_edit", id_user=id_user))
    if not hapus and not has_file(berkas):
        flash("Pilih berkas foto terlebih dahulu.", "danger")
        return tujuan
    try:
        with get_db_cursor() as (_, cur):
            if not _get_user(cur, id_user):
                abort(404)
            lama = ganti_foto(cur, id_user, None if hapus else berkas)
    except UploadError as err:
        flash(str(err), "danger")
        return tujuan
    delete_upload("foto", lama)
    audit("foto_diubah", "users", id_user, "Menghapus foto" if hapus else "Mengganti foto")
    flash("Foto dihapus." if hapus else "Foto berhasil disimpan.", "success")
    return tujuan
