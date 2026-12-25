"""Admin: tahun akademik dan katalog mata kuliah."""
import re

import mysql.connector
from flask import flash, redirect, render_template, request, url_for

from db import get_db_cursor
from security import audit, role_required
from utils import clean, current_page, paginate, parse_int

from . import bp

TAHUN_REGEX = re.compile(r"^(\d{4})/(\d{4})$")
KODE_REGEX = re.compile(r"^[A-Z0-9\-]{2,20}$")


# ------------------------------------------------------------ tahun akademik
@bp.route("/tahun-akademik")
@role_required("admin")
def tahun_list():
    with get_db_cursor() as (_, cur):
        cur.execute(
            """
            SELECT t.id_tahun, t.nama, t.semester, t.is_aktif,
                   (SELECT COUNT(*) FROM kelas_kuliah k WHERE k.id_tahun = t.id_tahun) AS jumlah_kelas
            FROM tahun_akademik t ORDER BY t.nama DESC, t.semester DESC
            """
        )
        daftar = cur.fetchall()
    return render_template("admin/tahun.html", daftar=daftar, form={})


@bp.route("/tahun-akademik/baru", methods=["POST"])
@role_required("admin")
def tahun_new():
    nama = request.form.get("nama", "").strip()
    semester = request.form.get("semester", "")
    cocok = TAHUN_REGEX.match(nama)
    if not cocok or int(cocok.group(2)) != int(cocok.group(1)) + 1:
        flash("Tahun akademik harus berformat 2026/2027 (tahun kedua = tahun pertama + 1).", "danger")
        return redirect(url_for("admin.tahun_list"))
    if semester not in ("Ganjil", "Genap"):
        flash("Semester harus Ganjil atau Genap.", "danger")
        return redirect(url_for("admin.tahun_list"))
    try:
        with get_db_cursor() as (_, cur):
            cur.execute("INSERT INTO tahun_akademik (nama, semester) VALUES (%s, %s)", (nama, semester))
            id_tahun = cur.lastrowid
    except mysql.connector.IntegrityError:
        flash(f"Tahun akademik {nama} {semester} sudah ada.", "danger")
        return redirect(url_for("admin.tahun_list"))
    audit("tahun_dibuat", "tahun_akademik", id_tahun, f"{nama} {semester}")
    flash(f"Tahun akademik {nama} {semester} berhasil ditambahkan.", "success")
    return redirect(url_for("admin.tahun_list"))


@bp.route("/tahun-akademik/<int:id_tahun>/aktifkan", methods=["POST"])
@role_required("admin")
def tahun_activate(id_tahun):
    with get_db_cursor() as (_, cur):
        cur.execute("SELECT nama, semester FROM tahun_akademik WHERE id_tahun = %s", (id_tahun,))
        t = cur.fetchone()
        if not t:
            flash("Tahun akademik tidak ditemukan.", "danger")
            return redirect(url_for("admin.tahun_list"))
        cur.execute("UPDATE tahun_akademik SET is_aktif = 0")  # hanya satu yang boleh aktif
        cur.execute("UPDATE tahun_akademik SET is_aktif = 1 WHERE id_tahun = %s", (id_tahun,))
    audit("tahun_diaktifkan", "tahun_akademik", id_tahun, f"{t['nama']} {t['semester']}")
    flash(f"Tahun akademik {t['nama']} {t['semester']} sekarang aktif.", "success")
    return redirect(url_for("admin.tahun_list"))


@bp.route("/tahun-akademik/<int:id_tahun>/hapus", methods=["POST"])
@role_required("admin")
def tahun_delete(id_tahun):
    with get_db_cursor() as (_, cur):
        cur.execute(
            "SELECT t.nama, t.semester, t.is_aktif, "
            "(SELECT COUNT(*) FROM kelas_kuliah k WHERE k.id_tahun = t.id_tahun) AS n "
            "FROM tahun_akademik t WHERE t.id_tahun = %s", (id_tahun,))
        t = cur.fetchone()
        if not t:
            flash("Tahun akademik tidak ditemukan.", "danger")
        elif t["is_aktif"]:
            flash("Tahun akademik yang sedang aktif tidak dapat dihapus.", "danger")
        elif t["n"] > 0:
            flash(f"Tahun akademik ini sudah memiliki {t['n']} kelas sehingga tidak dapat dihapus.", "danger")
        else:
            cur.execute("DELETE FROM tahun_akademik WHERE id_tahun = %s", (id_tahun,))
            audit("tahun_dihapus", "tahun_akademik", id_tahun, f"{t['nama']} {t['semester']}")
            flash(f"Tahun akademik {t['nama']} {t['semester']} dihapus.", "success")
    return redirect(url_for("admin.tahun_list"))


# ----------------------------------------------------------- katalog mata kuliah
def _validasi_matkul(form, id_matkul=None):
    errors = []
    kode = form["kode_matkul"].upper()
    sks = parse_int(form["sks"])
    if not KODE_REGEX.match(kode):
        errors.append("Kode mata kuliah harus 2-20 karakter (huruf, angka, atau tanda hubung).")
    if not form["nama_matkul"] or len(form["nama_matkul"]) > 120:
        errors.append("Nama mata kuliah wajib diisi (maksimal 120 karakter).")
    if sks is None or not 1 <= sks <= 12:
        errors.append("SKS harus berupa angka 1-12.")
    if len(form["deskripsi"]) > 2000:
        errors.append("Deskripsi maksimal 2000 karakter.")
    return kode, sks, errors


def _form_matkul():
    form = {k: request.form.get(k, "").strip() for k in ("kode_matkul", "nama_matkul", "sks", "deskripsi")}
    form["nama_matkul"] = clean(form["nama_matkul"])
    return form


@bp.route("/mata-kuliah")
@role_required("admin")
def matkul_list():
    q = request.args.get("q", "").strip()
    kondisi, params = "", []
    if q:
        q_esc = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        kondisi = " WHERE m.kode_matkul LIKE %s OR m.nama_matkul LIKE %s"
        params = [f"%{q_esc}%"] * 2
    with get_db_cursor() as (_, cur):
        cur.execute("SELECT COUNT(*) AS n FROM mata_kuliah m" + kondisi, params)
        p = paginate(cur.fetchone()["n"], current_page())
        cur.execute(
            "SELECT m.*, (SELECT COUNT(*) FROM kelas_kuliah k WHERE k.id_matkul = m.id_matkul) AS jumlah_kelas "
            "FROM mata_kuliah m" + kondisi + " ORDER BY m.kode_matkul LIMIT %s OFFSET %s",
            params + [p["per_page"], p["offset"]])
        daftar = cur.fetchall()
    return render_template("admin/matkul.html", daftar=daftar, p=p, q=q)


@bp.route("/mata-kuliah/baru", methods=["GET", "POST"])
@role_required("admin")
def matkul_new():
    form = {"sks": "3"}
    if request.method == "POST":
        form = _form_matkul()
        kode, sks, errors = _validasi_matkul(form)
        if not errors:
            try:
                with get_db_cursor() as (_, cur):
                    cur.execute(
                        "INSERT INTO mata_kuliah (kode_matkul, nama_matkul, sks, deskripsi) VALUES (%s, %s, %s, %s)",
                        (kode, form["nama_matkul"], sks, form["deskripsi"] or None))
                    id_matkul = cur.lastrowid
            except mysql.connector.IntegrityError:
                errors.append(f"Kode mata kuliah {kode} sudah terdaftar.")
        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template("admin/matkul_form.html", form=form, mode="baru"), 400
        audit("matkul_dibuat", "mata_kuliah", id_matkul, f"{kode} {form['nama_matkul']}")
        flash(f"Mata kuliah {kode} berhasil ditambahkan.", "success")
        return redirect(url_for("admin.matkul_list"))
    return render_template("admin/matkul_form.html", form=form, mode="baru")


@bp.route("/mata-kuliah/<int:id_matkul>/ubah", methods=["GET", "POST"])
@role_required("admin")
def matkul_edit(id_matkul):
    with get_db_cursor() as (_, cur):
        cur.execute("SELECT * FROM mata_kuliah WHERE id_matkul = %s", (id_matkul,))
        m = cur.fetchone()
    if not m:
        flash("Mata kuliah tidak ditemukan.", "danger")
        return redirect(url_for("admin.matkul_list"))
    form = {"kode_matkul": m["kode_matkul"], "nama_matkul": m["nama_matkul"], "sks": str(m["sks"]),
            "deskripsi": m["deskripsi"] or ""}
    if request.method == "POST":
        form = _form_matkul()
        kode, sks, errors = _validasi_matkul(form, id_matkul)
        if not errors:
            try:
                with get_db_cursor() as (_, cur):
                    cur.execute(
                        "UPDATE mata_kuliah SET kode_matkul = %s, nama_matkul = %s, sks = %s, deskripsi = %s "
                        "WHERE id_matkul = %s", (kode, form["nama_matkul"], sks, form["deskripsi"] or None, id_matkul))
            except mysql.connector.IntegrityError:
                errors.append(f"Kode mata kuliah {kode} sudah dipakai mata kuliah lain.")
        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template("admin/matkul_form.html", form=form, mode="ubah", matkul=m), 400
        audit("matkul_diubah", "mata_kuliah", id_matkul, f"{kode} {form['nama_matkul']}")
        flash("Mata kuliah berhasil diperbarui.", "success")
        return redirect(url_for("admin.matkul_list"))
    return render_template("admin/matkul_form.html", form=form, mode="ubah", matkul=m)


@bp.route("/mata-kuliah/<int:id_matkul>/hapus", methods=["POST"])
@role_required("admin")
def matkul_delete(id_matkul):
    with get_db_cursor() as (_, cur):
        cur.execute(
            "SELECT m.kode_matkul, m.nama_matkul, "
            "(SELECT COUNT(*) FROM kelas_kuliah k WHERE k.id_matkul = m.id_matkul) AS n "
            "FROM mata_kuliah m WHERE m.id_matkul = %s", (id_matkul,))
        m = cur.fetchone()
        if not m:
            flash("Mata kuliah tidak ditemukan.", "danger")
        elif m["n"] > 0:
            flash(f"Mata kuliah {m['kode_matkul']} sudah memiliki {m['n']} kelas sehingga tidak dapat dihapus.", "danger")
        else:
            cur.execute("DELETE FROM mata_kuliah WHERE id_matkul = %s", (id_matkul,))
            audit("matkul_dihapus", "mata_kuliah", id_matkul, f"{m['kode_matkul']} {m['nama_matkul']}")
            flash(f"Mata kuliah {m['kode_matkul']} dihapus.", "success")
    return redirect(url_for("admin.matkul_list"))
