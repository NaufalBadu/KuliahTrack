"""Admin: kelas kuliah dan jadwal per kelas, dengan deteksi bentrok ruangan dan dosen."""
import re

import mysql.connector
from flask import flash, redirect, render_template, request, url_for

from db import get_db_cursor
from scheduling import find_conflicts
from security import audit, role_required
from utils import clean, current_page, paginate, parse_int, parse_time

from . import bp

HARI = ("Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu")
JENIS = ("Teori", "Praktikum")
KODE_KELAS_REGEX = re.compile(r"^[A-Z0-9]{1,10}$")

KELAS_SQL = """
    SELECT k.id_kelas, k.id_matkul, k.id_tahun, k.id_dosen, k.kode_kelas, k.kapasitas,
           mk.kode_matkul, mk.nama_matkul, mk.sks, t.nama AS tahun, t.semester, t.is_aktif,
           u.nama_lengkap AS dosen,
           (SELECT COUNT(*) FROM peserta_kelas pk WHERE pk.id_kelas = k.id_kelas AND pk.status = 'aktif') AS peserta,
           (SELECT COUNT(*) FROM jadwal_kuliah j WHERE j.id_kelas = k.id_kelas) AS sesi,
           (SELECT COUNT(*) FROM tugas tg WHERE tg.id_kelas = k.id_kelas) AS jumlah_tugas
    FROM kelas_kuliah k
    JOIN mata_kuliah mk ON mk.id_matkul = k.id_matkul
    JOIN tahun_akademik t ON t.id_tahun = k.id_tahun
    JOIN dosen d ON d.id_dosen = k.id_dosen
    JOIN users u ON u.id_user = d.id_user
"""


def _opsi(cur, id_dosen_saat_ini=None):
    cur.execute("SELECT id_matkul, kode_matkul, nama_matkul FROM mata_kuliah ORDER BY kode_matkul")
    matkul = cur.fetchall()
    cur.execute("SELECT id_tahun, nama, semester, is_aktif FROM tahun_akademik ORDER BY nama DESC, semester DESC")
    tahun = cur.fetchall()
    cur.execute(
        "SELECT d.id_dosen, u.nama_lengkap FROM dosen d JOIN users u ON u.id_user = d.id_user "
        "WHERE u.status = 'aktif' OR d.id_dosen = %s ORDER BY u.nama_lengkap", (id_dosen_saat_ini,))
    dosen = cur.fetchall()
    return matkul, tahun, dosen


def _get_kelas(cur, id_kelas):
    cur.execute(KELAS_SQL + " WHERE k.id_kelas = %s", (id_kelas,))
    return cur.fetchone()


# ---------------------------------------------------------------- daftar kelas
@bp.route("/kelas")
@role_required("admin")
def kelas_list():
    q = request.args.get("q", "").strip()
    with get_db_cursor() as (_, cur):
        cur.execute("SELECT id_tahun, nama, semester, is_aktif FROM tahun_akademik ORDER BY nama DESC, semester DESC")
        semua_tahun = cur.fetchall()
        tahun = request.args.get("tahun")
        if tahun is None:  # bawaan: tahun akademik aktif
            aktif = next((t for t in semua_tahun if t["is_aktif"]), None)
            tahun = str(aktif["id_tahun"]) if aktif else "semua"
        where, params = ["1 = 1"], []
        if tahun != "semua" and parse_int(tahun) is not None:
            where.append("k.id_tahun = %s")
            params.append(int(tahun))
        if q:
            q_esc = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            where.append("(mk.kode_matkul LIKE %s OR mk.nama_matkul LIKE %s OR u.nama_lengkap LIKE %s)")
            params += [f"%{q_esc}%"] * 3
        kondisi = " WHERE " + " AND ".join(where)
        cur.execute(
            "SELECT COUNT(*) AS n FROM kelas_kuliah k JOIN mata_kuliah mk ON mk.id_matkul = k.id_matkul "
            "JOIN dosen d ON d.id_dosen = k.id_dosen JOIN users u ON u.id_user = d.id_user" + kondisi, params)
        p = paginate(cur.fetchone()["n"], current_page())
        cur.execute(KELAS_SQL + kondisi + " ORDER BY t.nama DESC, t.semester DESC, mk.kode_matkul, k.kode_kelas "
                    "LIMIT %s OFFSET %s", params + [p["per_page"], p["offset"]])
        daftar = cur.fetchall()
    return render_template("admin/kelas.html", daftar=daftar, p=p, q=q, tahun=tahun, semua_tahun=semua_tahun)


# ----------------------------------------------------------- tambah/ubah kelas
def _validasi_kelas(cur, form, kelas_lama=None):
    errors = []
    id_matkul, id_tahun, id_dosen = (parse_int(form[k]) for k in ("id_matkul", "id_tahun", "id_dosen"))
    kode = form["kode_kelas"].upper()
    kapasitas = parse_int(form["kapasitas"])

    cur.execute("SELECT 1 FROM mata_kuliah WHERE id_matkul = %s", (id_matkul,))
    if not cur.fetchone():
        errors.append("Pilih mata kuliah yang tersedia.")
    cur.execute("SELECT 1 FROM tahun_akademik WHERE id_tahun = %s", (id_tahun,))
    if not cur.fetchone():
        errors.append("Pilih tahun akademik yang tersedia.")
    cur.execute(
        "SELECT u.status FROM dosen d JOIN users u ON u.id_user = d.id_user WHERE d.id_dosen = %s", (id_dosen,))
    d = cur.fetchone()
    if not d:
        errors.append("Pilih dosen pengampu yang tersedia.")
    elif d["status"] != "aktif" and not (kelas_lama and kelas_lama["id_dosen"] == id_dosen):
        errors.append("Dosen yang dipilih berstatus nonaktif.")
    if not KODE_KELAS_REGEX.match(kode):
        errors.append("Kode kelas harus 1-10 karakter huruf atau angka (contoh: A).")
    if kapasitas is None or not 1 <= kapasitas <= 500:
        errors.append("Kapasitas harus berupa angka 1-500.")
    elif kelas_lama and kapasitas < kelas_lama["peserta"]:
        errors.append(f"Kapasitas tidak boleh kurang dari jumlah peserta saat ini ({kelas_lama['peserta']}).")
    return dict(id_matkul=id_matkul, id_tahun=id_tahun, id_dosen=id_dosen, kode_kelas=kode, kapasitas=kapasitas), errors


def _form_kelas():
    return {k: request.form.get(k, "").strip() for k in ("id_matkul", "id_tahun", "id_dosen", "kode_kelas", "kapasitas")}


class BentrokError(Exception):
    def __init__(self, pesan):
        super().__init__(pesan)
        self.pesan = pesan


@bp.route("/kelas/baru", methods=["GET", "POST"])
@role_required("admin")
def kelas_new():
    form = {"kapasitas": "40", "kode_kelas": "A"}
    with get_db_cursor() as (_, cur):
        matkul, tahun, dosen = _opsi(cur)
        aktif = next((t for t in tahun if t["is_aktif"]), None)
        if aktif:
            form["id_tahun"] = str(aktif["id_tahun"])
    if request.method == "POST":
        form = _form_kelas()
        with get_db_cursor() as (_, cur):
            v, errors = _validasi_kelas(cur, form)
        if not errors:
            try:
                with get_db_cursor() as (_, cur):
                    cur.execute(
                        "INSERT INTO kelas_kuliah (id_matkul, id_tahun, id_dosen, kode_kelas, kapasitas) "
                        "VALUES (%s, %s, %s, %s, %s)",
                        (v["id_matkul"], v["id_tahun"], v["id_dosen"], v["kode_kelas"], v["kapasitas"]))
                    id_kelas = cur.lastrowid
            except mysql.connector.IntegrityError:
                errors.append("Kelas dengan mata kuliah, tahun akademik, dan kode yang sama sudah ada.")
        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template("admin/kelas_form.html", form=form, mode="baru", matkul=matkul, tahun=tahun, dosen=dosen), 400
        audit("kelas_dibuat", "kelas_kuliah", id_kelas, f"Kelas {v['kode_kelas']} (matkul {v['id_matkul']})")
        flash("Kelas berhasil dibuat. Tambahkan jadwal pertemuan di halaman ini.", "success")
        return redirect(url_for("admin.kelas_detail", id_kelas=id_kelas))
    return render_template("admin/kelas_form.html", form=form, mode="baru", matkul=matkul, tahun=tahun, dosen=dosen)


@bp.route("/kelas/<int:id_kelas>/ubah", methods=["GET", "POST"])
@role_required("admin")
def kelas_edit(id_kelas):
    with get_db_cursor() as (_, cur):
        kelas = _get_kelas(cur, id_kelas)
        if not kelas:
            flash("Kelas tidak ditemukan.", "danger")
            return redirect(url_for("admin.kelas_list"))
        matkul, tahun, dosen = _opsi(cur, kelas["id_dosen"])
    form = {k: str(kelas[k]) for k in ("id_matkul", "id_tahun", "id_dosen", "kode_kelas", "kapasitas")}

    if request.method == "POST":
        form = _form_kelas()
        with get_db_cursor() as (_, cur):
            v, errors = _validasi_kelas(cur, form, kelas)
        if not errors:
            try:
                with get_db_cursor() as (_, cur):
                    cur.execute(
                        "UPDATE kelas_kuliah SET id_matkul = %s, id_tahun = %s, id_dosen = %s, kode_kelas = %s, "
                        "kapasitas = %s WHERE id_kelas = %s",
                        (v["id_matkul"], v["id_tahun"], v["id_dosen"], v["kode_kelas"], v["kapasitas"], id_kelas))
                    # Dosen atau tahun berubah: semua jadwal kelas ini harus tetap bebas bentrok.
                    cur.execute("SELECT id_jadwal, hari, jam_mulai, jam_selesai, ruangan FROM jadwal_kuliah "
                                "WHERE id_kelas = %s", (id_kelas,))
                    for j in cur.fetchall():
                        pesan = find_conflicts(
                            cur, id_tahun=v["id_tahun"], hari=j["hari"], jam_mulai=str(j["jam_mulai"]),
                            jam_selesai=str(j["jam_selesai"]), ruangan=j["ruangan"], id_dosen=v["id_dosen"],
                            exclude_jadwal=j["id_jadwal"])
                        if pesan:
                            raise BentrokError("Perubahan dibatalkan karena jadwal kelas akan bentrok. " + " ".join(pesan))
            except BentrokError as err:
                errors.append(err.pesan)
            except mysql.connector.IntegrityError:
                errors.append("Kelas dengan mata kuliah, tahun akademik, dan kode yang sama sudah ada.")
        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template("admin/kelas_form.html", form=form, mode="ubah", kelas=kelas,
                                   matkul=matkul, tahun=tahun, dosen=dosen), 400
        audit("kelas_diubah", "kelas_kuliah", id_kelas, f"Kelas {v['kode_kelas']} diperbarui")
        flash("Kelas berhasil diperbarui.", "success")
        return redirect(url_for("admin.kelas_detail", id_kelas=id_kelas))
    return render_template("admin/kelas_form.html", form=form, mode="ubah", kelas=kelas,
                           matkul=matkul, tahun=tahun, dosen=dosen)


@bp.route("/kelas/<int:id_kelas>/hapus", methods=["POST"])
@role_required("admin")
def kelas_delete(id_kelas):
    with get_db_cursor() as (_, cur):
        kelas = _get_kelas(cur, id_kelas)
        if not kelas:
            flash("Kelas tidak ditemukan.", "danger")
        elif kelas["peserta"] > 0:
            flash(f"Kelas ini sudah memiliki {kelas['peserta']} peserta sehingga tidak dapat dihapus.", "danger")
        elif kelas["jumlah_tugas"] > 0:
            flash(f"Kelas ini sudah memiliki {kelas['jumlah_tugas']} tugas sehingga tidak dapat dihapus.", "danger")
        else:
            cur.execute("SELECT COUNT(*) AS n FROM materi WHERE id_kelas = %s FOR UPDATE", (id_kelas,))
            jumlah_materi = cur.fetchone()["n"]
            if jumlah_materi > 0:
                flash(f"Kelas ini sudah memiliki {jumlah_materi} materi sehingga tidak dapat dihapus.", "danger")
            else:
                cur.execute("DELETE FROM kelas_kuliah WHERE id_kelas = %s", (id_kelas,))
                audit("kelas_dihapus", "kelas_kuliah", id_kelas, f"{kelas['kode_matkul']} kelas {kelas['kode_kelas']}")
                flash(f"Kelas {kelas['kode_matkul']} {kelas['kode_kelas']} dihapus.", "success")
    return redirect(url_for("admin.kelas_list"))


# ------------------------------------------------------------ detail + jadwal
def _render_detail(id_kelas, form=None, status=200):
    with get_db_cursor() as (_, cur):
        kelas = _get_kelas(cur, id_kelas)
        if not kelas:
            return None
        cur.execute(
            "SELECT * FROM jadwal_kuliah WHERE id_kelas = %s "
            "ORDER BY FIELD(hari, 'Senin','Selasa','Rabu','Kamis','Jumat','Sabtu'), jam_mulai", (id_kelas,))
        jadwal = cur.fetchall()
        cur.execute(
            "SELECT m.nim, u.nama_lengkap FROM peserta_kelas pk JOIN mahasiswa m ON m.id_mahasiswa = pk.id_mahasiswa "
            "JOIN users u ON u.id_user = m.id_user WHERE pk.id_kelas = %s AND pk.status = 'aktif' ORDER BY u.nama_lengkap",
            (id_kelas,))
        peserta = cur.fetchall()
    return render_template("admin/kelas_detail.html", kelas=kelas, jadwal=jadwal, peserta=peserta,
                           form=form or {"jenis_pertemuan": "Teori"},
                           hari_list=HARI, jenis_list=JENIS), status


@bp.route("/kelas/<int:id_kelas>")
@role_required("admin")
def kelas_detail(id_kelas):
    hasil = _render_detail(id_kelas)
    if hasil is None:
        flash("Kelas tidak ditemukan.", "danger")
        return redirect(url_for("admin.kelas_list"))
    return hasil


def _form_jadwal():
    form = {k: request.form.get(k, "").strip() for k in ("hari", "jam_mulai", "jam_selesai", "ruangan", "jenis_pertemuan")}
    form["ruangan"] = clean(form["ruangan"])
    return form


def _validasi_jadwal(form):
    errors = []
    mulai, selesai = parse_time(form["jam_mulai"]), parse_time(form["jam_selesai"])
    if form["hari"] not in HARI:
        errors.append("Hari harus Senin sampai Sabtu.")
    if not mulai or not selesai:
        errors.append("Jam mulai dan jam selesai wajib diisi dengan format jam yang benar.")
    elif selesai <= mulai:
        errors.append("Jam selesai harus lebih akhir dari jam mulai.")
    if not form["ruangan"] or len(form["ruangan"]) > 50:
        errors.append("Ruangan wajib diisi (maksimal 50 karakter).")
    if form["jenis_pertemuan"] not in JENIS:
        errors.append("Jenis pertemuan harus Teori atau Praktikum.")
    return mulai, selesai, errors


@bp.route("/kelas/<int:id_kelas>/jadwal/baru", methods=["POST"])
@role_required("admin")
def jadwal_new(id_kelas):
    form = _form_jadwal()
    mulai, selesai, errors = _validasi_jadwal(form)
    with get_db_cursor() as (_, cur):
        kelas = _get_kelas(cur, id_kelas)
        if not kelas:
            flash("Kelas tidak ditemukan.", "danger")
            return redirect(url_for("admin.kelas_list"))
        if not errors:
            cur.execute("SELECT id_tahun FROM tahun_akademik WHERE id_tahun = %s FOR UPDATE", (kelas["id_tahun"],))
            errors += find_conflicts(
                cur, id_tahun=kelas["id_tahun"], hari=form["hari"], jam_mulai=mulai.strftime("%H:%M:%S"),
                jam_selesai=selesai.strftime("%H:%M:%S"), ruangan=form["ruangan"], id_dosen=kelas["id_dosen"])
        if not errors:
            cur.execute(
                "INSERT INTO jadwal_kuliah (id_kelas, hari, jam_mulai, jam_selesai, ruangan, jenis_pertemuan) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (id_kelas, form["hari"], mulai.strftime("%H:%M:%S"), selesai.strftime("%H:%M:%S"),
                 form["ruangan"], form["jenis_pertemuan"]))
            id_jadwal = cur.lastrowid
    if errors:
        for e in errors:
            flash(e, "danger")
        return _render_detail(id_kelas, form, 400)
    audit("jadwal_dibuat", "jadwal_kuliah", id_jadwal,
          f"{kelas['kode_matkul']} {kelas['kode_kelas']}: {form['hari']} {form['jam_mulai']}-{form['jam_selesai']} {form['ruangan']}")
    flash("Jadwal pertemuan berhasil ditambahkan.", "success")
    return redirect(url_for("admin.kelas_detail", id_kelas=id_kelas))


def _get_jadwal(cur, id_jadwal):
    cur.execute("SELECT * FROM jadwal_kuliah WHERE id_jadwal = %s", (id_jadwal,))
    return cur.fetchone()


@bp.route("/jadwal/<int:id_jadwal>/ubah", methods=["GET", "POST"])
@role_required("admin")
def jadwal_edit(id_jadwal):
    with get_db_cursor() as (_, cur):
        j = _get_jadwal(cur, id_jadwal)
        if not j:
            flash("Jadwal tidak ditemukan.", "danger")
            return redirect(url_for("admin.kelas_list"))
        kelas = _get_kelas(cur, j["id_kelas"])
    form = {"hari": j["hari"], "jam_mulai": j["jam_mulai"], "jam_selesai": j["jam_selesai"],
            "ruangan": j["ruangan"], "jenis_pertemuan": j["jenis_pertemuan"]}

    if request.method == "POST":
        form = _form_jadwal()
        mulai, selesai, errors = _validasi_jadwal(form)
        if not errors:
            with get_db_cursor() as (_, cur):
                cur.execute("SELECT id_tahun FROM tahun_akademik WHERE id_tahun = %s FOR UPDATE", (kelas["id_tahun"],))
                errors += find_conflicts(
                    cur, id_tahun=kelas["id_tahun"], hari=form["hari"], jam_mulai=mulai.strftime("%H:%M:%S"),
                    jam_selesai=selesai.strftime("%H:%M:%S"), ruangan=form["ruangan"],
                    id_dosen=kelas["id_dosen"], exclude_jadwal=id_jadwal)
                if not errors:
                    cur.execute(
                        "UPDATE jadwal_kuliah SET hari = %s, jam_mulai = %s, jam_selesai = %s, ruangan = %s, "
                        "jenis_pertemuan = %s WHERE id_jadwal = %s",
                        (form["hari"], mulai.strftime("%H:%M:%S"), selesai.strftime("%H:%M:%S"),
                         form["ruangan"], form["jenis_pertemuan"], id_jadwal))
        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template("admin/jadwal_form.html", form=form, kelas=kelas, jadwal=j,
                                   hari_list=HARI, jenis_list=JENIS), 400
        audit("jadwal_diubah", "jadwal_kuliah", id_jadwal,
              f"{kelas['kode_matkul']} {kelas['kode_kelas']}: {form['hari']} {form['jam_mulai']}-{form['jam_selesai']}")
        flash("Jadwal pertemuan berhasil diperbarui.", "success")
        return redirect(url_for("admin.kelas_detail", id_kelas=kelas["id_kelas"]))
    return render_template("admin/jadwal_form.html", form=form, kelas=kelas, jadwal=j,
                           hari_list=HARI, jenis_list=JENIS)


@bp.route("/jadwal/<int:id_jadwal>/hapus", methods=["POST"])
@role_required("admin")
def jadwal_delete(id_jadwal):
    with get_db_cursor() as (_, cur):
        j = _get_jadwal(cur, id_jadwal)
        if not j:
            flash("Jadwal tidak ditemukan.", "danger")
            return redirect(url_for("admin.kelas_list"))
        cur.execute("DELETE FROM jadwal_kuliah WHERE id_jadwal = %s", (id_jadwal,))
    audit("jadwal_dihapus", "jadwal_kuliah", id_jadwal, f"{j['hari']} {j['ruangan']}")
    flash("Jadwal pertemuan dihapus.", "success")
    return redirect(url_for("admin.kelas_detail", id_kelas=j["id_kelas"]))
