"""Mahasiswa: Matriks Eisenhower, prioritas dan pengingat pribadi, serta catatan tugas pribadi."""
from datetime import datetime

from flask import abort, flash, redirect, render_template, request, url_for

from db import get_db_cursor
from eisenhower import (
    KUADRAN, PRIORITAS, STATUS_PRIBADI, ambil_item, ambil_pengingat, kelompokkan, prioritas_otomatis,
)
from security import audit, role_required
from utils import clean, parse_datetime, parse_int

from . import bp
from .common import get_mahasiswa, get_tahun_aktif
from .langkah import ambil_langkah
from .tugas import _get_tugas


def _kembali(default_endpoint, **kw):
    """Tujuan setelah aksi cepat; hanya dua tujuan yang diizinkan (bukan alamat bebas)."""
    if request.form.get("dari") == "matriks":
        return redirect(url_for("mahasiswa.prioritas"))
    return redirect(url_for(default_endpoint, **kw))


# ---------------------------------------------------------------- matriks
@bp.route("/prioritas")
@role_required("mahasiswa")
def prioritas():
    with get_db_cursor() as (_, cur):
        mhs, tahun = get_mahasiswa(cur), get_tahun_aktif(cur)
        items = ambil_item(cur, mhs["id_mahasiswa"], tahun["id_tahun"] if tahun else None)
    sekarang = datetime.now()
    return render_template("mahasiswa/prioritas.html", tahun=tahun, kelompok=kelompokkan(items), kuadran=KUADRAN,
                           pengingat=ambil_pengingat(items, sekarang), jumlah=len(items), semua_prioritas=PRIORITAS)


@bp.route("/tugas/<int:id_tugas>/prioritas", methods=["POST"])
@role_required("mahasiswa")
def prioritas_set(id_tugas):
    """Atur prioritas pribadi dan/atau waktu pengingat untuk tugas dari dosen."""
    pilihan = request.form.get("prioritas", "").strip()
    teks_pengingat = request.form.get("waktu_pengingat", "").strip()
    pengingat = parse_datetime(teks_pengingat) if teks_pengingat else None
    galat = None
    with get_db_cursor() as (_, cur):
        mhs = get_mahasiswa(cur)
        t = _get_tugas(cur, id_tugas, mhs["id_mahasiswa"])
        if t["id_pengumpulan"]:
            galat = "Tugas yang sudah dikumpulkan tidak memerlukan prioritas atau pengingat."
        elif pilihan and pilihan not in PRIORITAS:
            galat = "Pilihan prioritas tidak valid."
        elif teks_pengingat and pengingat is None:
            galat = "Format waktu pengingat tidak valid."
        elif pengingat and pengingat > t["tenggat_waktu"]:
            galat = "Waktu pengingat tidak boleh melewati tenggat tugas."
        if not galat:
            if not pilihan and not pengingat:  # kembali ke pengaturan otomatis
                cur.execute("DELETE FROM prioritas_tugas_mahasiswa WHERE id_tugas = %s AND id_mahasiswa = %s",
                            (id_tugas, mhs["id_mahasiswa"]))
            else:
                pilihan = pilihan or prioritas_otomatis(t["kepentingan"], t["tenggat_waktu"], datetime.now())
                cur.execute(
                    "INSERT INTO prioritas_tugas_mahasiswa (id_tugas, id_mahasiswa, prioritas, waktu_pengingat) "
                    "VALUES (%s, %s, %s, %s) ON DUPLICATE KEY UPDATE prioritas = VALUES(prioritas), "
                    "waktu_pengingat = VALUES(waktu_pengingat)", (id_tugas, mhs["id_mahasiswa"], pilihan, pengingat))
    if galat:
        flash(galat, "danger")
    else:
        flash("Prioritas dan pengingat disimpan.", "success")
    return _kembali("mahasiswa.tugas_detail", id_tugas=id_tugas)


# -------------------------------------------------------- catatan pribadi
def _kelas_saya(cur, id_mahasiswa, id_tahun):
    if not id_tahun:
        return []
    cur.execute(
        "SELECT k.id_kelas, k.kode_kelas, mk.kode_matkul, mk.nama_matkul FROM peserta_kelas pk "
        "JOIN kelas_kuliah k ON k.id_kelas = pk.id_kelas AND k.id_tahun = %s "
        "JOIN mata_kuliah mk ON mk.id_matkul = k.id_matkul WHERE pk.id_mahasiswa = %s AND pk.status = 'aktif' "
        "ORDER BY mk.kode_matkul", (id_tahun, id_mahasiswa))
    return cur.fetchall()


def _get_pribadi(cur, id_pribadi, id_mahasiswa):
    cur.execute("SELECT * FROM tugas_pribadi WHERE id_tugas_pribadi = %s AND id_mahasiswa = %s", (id_pribadi, id_mahasiswa))
    row = cur.fetchone()
    if not row:
        abort(404)
    return row


def _baca_pribadi():
    return {
        "judul_tugas": clean(request.form.get("judul_tugas", "")),
        "deskripsi": request.form.get("deskripsi", "").strip(),
        "tenggat_waktu": request.form.get("tenggat_waktu", "").strip(),
        "tingkat_prioritas": request.form.get("tingkat_prioritas", "Penting"),
        "status_pengerjaan": request.form.get("status_pengerjaan", "Belum Dikerjakan"),
        "waktu_pengingat": request.form.get("waktu_pengingat", "").strip(),
        "id_kelas": request.form.get("id_kelas", "").strip(),
    }


def _validasi_pribadi(form, kelas_ids):
    errors = []
    tenggat = parse_datetime(form["tenggat_waktu"])
    pengingat = parse_datetime(form["waktu_pengingat"]) if form["waktu_pengingat"] else None
    if not form["judul_tugas"] or len(form["judul_tugas"]) > 150:
        errors.append("Judul wajib diisi (maksimal 150 karakter).")
    if len(form["deskripsi"]) > 2000:
        errors.append("Deskripsi maksimal 2000 karakter.")
    if tenggat is None:
        errors.append("Tenggat wajib diisi dengan format tanggal dan jam yang benar.")
    if form["tingkat_prioritas"] not in PRIORITAS:
        errors.append("Pilihan prioritas tidak valid.")
    if form["status_pengerjaan"] not in STATUS_PRIBADI:
        errors.append("Pilihan status tidak valid.")
    if form["waktu_pengingat"] and pengingat is None:
        errors.append("Format waktu pengingat tidak valid.")
    elif pengingat and tenggat and pengingat > tenggat:
        errors.append("Waktu pengingat tidak boleh melewati tenggat.")
    id_kelas = None
    if form["id_kelas"]:
        if parse_int(form["id_kelas"]) not in kelas_ids:
            errors.append("Kelas yang dipilih tidak ada dalam KRS Anda.")
        else:
            id_kelas = int(form["id_kelas"])
    return tenggat, pengingat, id_kelas, errors


@bp.route("/pribadi")
@role_required("mahasiswa")
def pribadi_list():
    filter_ = request.args.get("status", "aktif")
    with get_db_cursor() as (_, cur):
        mhs = get_mahasiswa(cur)
        kondisi = {"aktif": " AND tp.status_pengerjaan <> 'Selesai'", "selesai": " AND tp.status_pengerjaan = 'Selesai'"}.get(filter_, "")
        cur.execute(
            "SELECT tp.*, mk.kode_matkul FROM tugas_pribadi tp LEFT JOIN kelas_kuliah k ON k.id_kelas = tp.id_kelas "
            "LEFT JOIN mata_kuliah mk ON mk.id_matkul = k.id_matkul WHERE tp.id_mahasiswa = %s" + kondisi +
            " ORDER BY tp.tenggat_waktu", (mhs["id_mahasiswa"],))
        daftar = cur.fetchall()
    return render_template("mahasiswa/pribadi_list.html", daftar=daftar, filter_=filter_, sekarang=datetime.now(),
                           status_list=STATUS_PRIBADI, prioritas_list=PRIORITAS)


@bp.route("/pribadi/baru", methods=["GET", "POST"])
@role_required("mahasiswa")
def pribadi_new():
    with get_db_cursor() as (_, cur):
        mhs, tahun = get_mahasiswa(cur), get_tahun_aktif(cur)
        kelas = _kelas_saya(cur, mhs["id_mahasiswa"], tahun["id_tahun"] if tahun else None)
    form = {"tingkat_prioritas": "Penting", "status_pengerjaan": "Belum Dikerjakan"}
    if request.method == "POST":
        form = _baca_pribadi()
        kelas_boleh = {k["id_kelas"] for k in kelas}
        if p["id_kelas"] is not None:
            kelas_boleh.add(p["id_kelas"])
        tenggat, pengingat, id_kelas, errors = _validasi_pribadi(form, kelas_boleh)
        if not errors:
            with get_db_cursor() as (_, cur):
                cur.execute(
                    "INSERT INTO tugas_pribadi (id_mahasiswa, id_kelas, judul_tugas, deskripsi, tenggat_waktu, tingkat_prioritas, "
                    "status_pengerjaan, waktu_pengingat) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                    (mhs["id_mahasiswa"], id_kelas, form["judul_tugas"], form["deskripsi"] or None, tenggat,
                     form["tingkat_prioritas"], form["status_pengerjaan"], pengingat))
                id_baru = cur.lastrowid
            audit("pribadi_dibuat", "tugas_pribadi", id_baru, form["judul_tugas"])
            flash("Catatan tugas pribadi ditambahkan.", "success")
            return redirect(url_for("mahasiswa.pribadi_list"))
        for e in errors:
            flash(e, "danger")
        return render_template("mahasiswa/pribadi_form.html", form=form, mode="baru", kelas=kelas,
                               status_list=STATUS_PRIBADI, prioritas_list=PRIORITAS), 400
    return render_template("mahasiswa/pribadi_form.html", form=form, mode="baru", kelas=kelas,
                           status_list=STATUS_PRIBADI, prioritas_list=PRIORITAS)


@bp.route("/pribadi/<int:id_pribadi>/ubah", methods=["GET", "POST"])
@role_required("mahasiswa")
def pribadi_edit(id_pribadi):
    with get_db_cursor() as (_, cur):
        mhs, tahun = get_mahasiswa(cur), get_tahun_aktif(cur)
        p = _get_pribadi(cur, id_pribadi, mhs["id_mahasiswa"])
        langkah = ambil_langkah(cur, mhs["id_mahasiswa"], "pribadi", id_pribadi)
        kelas = _kelas_saya(cur, mhs["id_mahasiswa"], tahun["id_tahun"] if tahun else None)
    form = {
        "judul_tugas": p["judul_tugas"], "deskripsi": p["deskripsi"] or "",
        "tenggat_waktu": p["tenggat_waktu"].strftime("%Y-%m-%dT%H:%M"),
        "tingkat_prioritas": p["tingkat_prioritas"], "status_pengerjaan": p["status_pengerjaan"],
        "waktu_pengingat": p["waktu_pengingat"].strftime("%Y-%m-%dT%H:%M") if p["waktu_pengingat"] else "",
        "id_kelas": str(p["id_kelas"] or ""),
    }
    if request.method == "POST":
        form = _baca_pribadi()
        tenggat, pengingat, id_kelas, errors = _validasi_pribadi(form, {k["id_kelas"] for k in kelas})
        if not errors:
            with get_db_cursor() as (_, cur):
                cur.execute(
                    "UPDATE tugas_pribadi SET id_kelas = %s, judul_tugas = %s, deskripsi = %s, tenggat_waktu = %s, "
                    "tingkat_prioritas = %s, status_pengerjaan = %s, waktu_pengingat = %s "
                    "WHERE id_tugas_pribadi = %s AND id_mahasiswa = %s",
                    (id_kelas, form["judul_tugas"], form["deskripsi"] or None, tenggat, form["tingkat_prioritas"],
                     form["status_pengerjaan"], pengingat, id_pribadi, mhs["id_mahasiswa"]))
            audit("pribadi_diubah", "tugas_pribadi", id_pribadi, form["judul_tugas"])
            flash("Catatan tugas pribadi diperbarui.", "success")
            return redirect(url_for("mahasiswa.pribadi_list"))
        for e in errors:
            flash(e, "danger")
        return render_template("mahasiswa/pribadi_form.html", form=form, mode="ubah", pribadi=p, kelas=kelas, langkah=langkah,
                               status_list=STATUS_PRIBADI, prioritas_list=PRIORITAS), 400
    return render_template("mahasiswa/pribadi_form.html", form=form, mode="ubah", pribadi=p, kelas=kelas, langkah=langkah,
                           status_list=STATUS_PRIBADI, prioritas_list=PRIORITAS)


@bp.route("/pribadi/<int:id_pribadi>/hapus", methods=["POST"])
@role_required("mahasiswa")
def pribadi_delete(id_pribadi):
    with get_db_cursor() as (_, cur):
        mhs = get_mahasiswa(cur)
        p = _get_pribadi(cur, id_pribadi, mhs["id_mahasiswa"])
        cur.execute("DELETE FROM tugas_pribadi WHERE id_tugas_pribadi = %s AND id_mahasiswa = %s", (id_pribadi, mhs["id_mahasiswa"]))
    audit("pribadi_dihapus", "tugas_pribadi", id_pribadi, p["judul_tugas"])
    flash("Catatan tugas pribadi dihapus.", "success")
    return redirect(url_for("mahasiswa.pribadi_list"))


@bp.route("/pribadi/<int:id_pribadi>/status", methods=["POST"])
@role_required("mahasiswa")
def pribadi_status(id_pribadi):
    status = request.form.get("status_pengerjaan", "")
    with get_db_cursor() as (_, cur):
        mhs = get_mahasiswa(cur)
        _get_pribadi(cur, id_pribadi, mhs["id_mahasiswa"])
        if status not in STATUS_PRIBADI:
            flash("Pilihan status tidak valid.", "danger")
        else:
            cur.execute("UPDATE tugas_pribadi SET status_pengerjaan = %s WHERE id_tugas_pribadi = %s AND id_mahasiswa = %s",
                        (status, id_pribadi, mhs["id_mahasiswa"]))
            flash(f"Status diubah menjadi {status}.", "success")
    return _kembali("mahasiswa.pribadi_list")


@bp.route("/pribadi/<int:id_pribadi>/prioritas", methods=["POST"])
@role_required("mahasiswa")
def pribadi_prioritas(id_pribadi):
    pilihan = request.form.get("prioritas", "")
    with get_db_cursor() as (_, cur):
        mhs = get_mahasiswa(cur)
        _get_pribadi(cur, id_pribadi, mhs["id_mahasiswa"])
        if pilihan not in PRIORITAS:
            flash("Pilihan prioritas tidak valid.", "danger")
        else:
            cur.execute("UPDATE tugas_pribadi SET tingkat_prioritas = %s WHERE id_tugas_pribadi = %s AND id_mahasiswa = %s",
                        (pilihan, id_pribadi, mhs["id_mahasiswa"]))
            flash("Prioritas diperbarui.", "success")
    return _kembali("mahasiswa.pribadi_list")
