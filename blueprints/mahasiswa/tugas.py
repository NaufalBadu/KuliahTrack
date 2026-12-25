"""Mahasiswa: melihat tugas dari dosen, mengumpulkan jawaban (teks dan/atau berkas), dan melihat nilai."""
from datetime import datetime

import mysql.connector
from flask import abort, flash, redirect, render_template, request, url_for

from db import get_db_cursor
from eisenhower import PRIORITAS, prioritas_otomatis
from security import audit, role_required
from uploads import UploadError, daftar_ekstensi, delete_upload, has_file, nama_tampil, save_upload, send_upload

from . import bp
from .common import get_mahasiswa, get_tahun_aktif

MAKS_JAWABAN = 10000

TUGAS_SQL = """
    SELECT t.id_tugas, t.id_kelas, t.judul, t.deskripsi, t.tenggat_waktu, t.kepentingan, t.bobot, t.lampiran,
           mk.kode_matkul, mk.nama_matkul, k.kode_kelas, u.nama_lengkap AS dosen,
           p.id_pengumpulan, p.status AS status_kumpul, p.waktu_kumpul, p.nilai, p.feedback,
           p.isi_jawaban, p.file_path, p.file_asli
    FROM tugas t
    JOIN kelas_kuliah k ON k.id_kelas = t.id_kelas
    JOIN peserta_kelas pk ON pk.id_kelas = k.id_kelas AND pk.id_mahasiswa = %s AND pk.status = 'aktif'
    JOIN mata_kuliah mk ON mk.id_matkul = k.id_matkul
    JOIN dosen d ON d.id_dosen = k.id_dosen
    JOIN users u ON u.id_user = d.id_user
    LEFT JOIN pengumpulan_tugas p ON p.id_tugas = t.id_tugas AND p.id_mahasiswa = %s
"""


def label_status(t, sekarang):
    """(teks, kelas CSS badge, kunci filter) untuk satu baris tugas."""
    if t["id_pengumpulan"] is None:
        if t["tenggat_waktu"] < sekarang:
            return "Terlewat", "text-bg-danger", "belum"
        return "Belum dikumpul", "text-bg-warning", "belum"
    if t["nilai"] is not None:
        return "Dinilai", "text-bg-success", "dinilai"
    if t["status_kumpul"] == "terlambat":
        return "Terkumpul (terlambat)", "text-bg-info", "terkumpul"
    return "Terkumpul", "text-bg-primary", "terkumpul"


def _get_tugas(cur, id_tugas, id_mahasiswa):
    cur.execute(TUGAS_SQL + " WHERE t.id_tugas = %s", (id_mahasiswa, id_mahasiswa, id_tugas))
    t = cur.fetchone()
    if not t:
        abort(404)  # bukan peserta kelas ini, atau tugas tidak ada
    return t


@bp.route("/tugas")
@role_required("mahasiswa")
def tugas_list():
    filter_ = request.args.get("status", "semua")
    with get_db_cursor() as (_, cur):
        mhs, tahun = get_mahasiswa(cur), get_tahun_aktif(cur)
        daftar = []
        if tahun:
            cur.execute(TUGAS_SQL + " WHERE k.id_tahun = %s ORDER BY t.tenggat_waktu", (mhs["id_mahasiswa"], mhs["id_mahasiswa"], tahun["id_tahun"]))
            daftar = cur.fetchall()
    sekarang = datetime.now()
    for t in daftar:
        t["label"], t["badge"], t["kunci"] = label_status(t, sekarang)
    hitung = {k: sum(1 for t in daftar if k == "semua" or t["kunci"] == k) for k in ("semua", "belum", "terkumpul", "dinilai")}
    if filter_ in ("belum", "terkumpul", "dinilai"):
        daftar = [t for t in daftar if t["kunci"] == filter_]
    return render_template("mahasiswa/tugas_list.html", daftar=daftar, tahun=tahun, filter_=filter_, hitung=hitung)


@bp.route("/tugas/<int:id_tugas>")
@role_required("mahasiswa")
def tugas_detail(id_tugas):
    with get_db_cursor() as (_, cur):
        mhs = get_mahasiswa(cur)
        t = _get_tugas(cur, id_tugas, mhs["id_mahasiswa"])
        cur.execute("SELECT prioritas, waktu_pengingat FROM prioritas_tugas_mahasiswa WHERE id_tugas = %s AND id_mahasiswa = %s",
                    (id_tugas, mhs["id_mahasiswa"]))
        pp = cur.fetchone()
        from .langkah import ambil_langkah  # impor di sini: langkah.py memakai _get_tugas dari modul ini
        langkah = ambil_langkah(cur, mhs["id_mahasiswa"], "tugas", id_tugas)
    sekarang = datetime.now()
    t["label"], t["badge"], t["kunci"] = label_status(t, sekarang)
    return render_template("mahasiswa/tugas_detail.html", t=t, nama_lampiran=nama_tampil(t["lampiran"]),
                           ekstensi=daftar_ekstensi(), terkunci=t["nilai"] is not None, form={}, pp=pp, langkah=langkah,
                           otomatis=prioritas_otomatis(t["kepentingan"], t["tenggat_waktu"], sekarang), prioritas_list=PRIORITAS)


@bp.route("/tugas/<int:id_tugas>/kumpul", methods=["POST"])
@role_required("mahasiswa")
def tugas_kumpul(id_tugas):
    isi = request.form.get("isi_jawaban", "").strip()
    baru = asli = None
    galat = None
    with get_db_cursor() as (_, cur):
        mhs = get_mahasiswa(cur)
        t = _get_tugas(cur, id_tugas, mhs["id_mahasiswa"])
        if t["nilai"] is not None:
            galat = "Tugas sudah dinilai sehingga jawaban tidak dapat diubah."
        elif len(isi) > MAKS_JAWABAN:
            galat = f"Jawaban teks maksimal {MAKS_JAWABAN} karakter."
        elif has_file(request.files.get("berkas")):
            try:
                baru, asli = save_upload(request.files["berkas"], "jawaban")
            except UploadError as err:
                galat = str(err)
        if not galat and t["id_pengumpulan"]:
            # Kunci baris dan baca ulang: nilai bisa saja baru disimpan dosen.
            cur.execute("SELECT nilai, file_path, file_asli FROM pengumpulan_tugas WHERE id_pengumpulan = %s FOR UPDATE",
                        (t["id_pengumpulan"],))
            t.update(cur.fetchone())
            if t["nilai"] is not None:
                galat = "Tugas sudah dinilai sehingga jawaban tidak dapat diubah."
        file_path, file_asli = (baru, asli) if baru else (t["file_path"], t["file_asli"])
        if request.form.get("hapus_berkas") and not baru:
            file_path = file_asli = None
        if not galat and not isi and not file_path:
            galat = "Isi jawaban teks atau unggah berkas terlebih dahulu."
        if not galat:
            sekarang = datetime.now()
            status = "terlambat" if sekarang > t["tenggat_waktu"] else "terkumpul"
            try:
                if t["id_pengumpulan"]:
                    cur.execute(
                        "UPDATE pengumpulan_tugas SET isi_jawaban = %s, file_path = %s, file_asli = %s, waktu_kumpul = %s, status = %s "
                        "WHERE id_pengumpulan = %s", (isi or None, file_path, file_asli, sekarang, status, t["id_pengumpulan"]))
                else:
                    cur.execute(
                        "INSERT INTO pengumpulan_tugas (id_tugas, id_mahasiswa, isi_jawaban, file_path, file_asli, waktu_kumpul, status) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s)", (id_tugas, mhs["id_mahasiswa"], isi or None, file_path, file_asli, sekarang, status))
            except mysql.connector.IntegrityError:  # klik ganda saat pengumpulan pertama
                galat = "Pengumpulan Anda sudah tercatat. Muat ulang halaman untuk melihatnya."
            except Exception:
                delete_upload("jawaban", baru)
                raise
        if galat:
            delete_upload("jawaban", baru)
    if galat:
        flash(galat, "danger")
        return redirect(url_for("mahasiswa.tugas_detail", id_tugas=id_tugas))
    if baru or request.form.get("hapus_berkas"):
        delete_upload("jawaban", t["file_path"] if t["file_path"] != file_path else None)
    audit("tugas_dikumpulkan", "tugas", id_tugas, f"{t['kode_matkul']} {t['kode_kelas']}: {t['judul']} ({status})")
    flash("Tugas berhasil dikumpulkan." if status == "terkumpul" else "Tugas dikumpulkan, tetapi melewati tenggat (terlambat).", "success")
    return redirect(url_for("mahasiswa.tugas_detail", id_tugas=id_tugas))


@bp.route("/tugas/<int:id_tugas>/lampiran")
@role_required("mahasiswa")
def tugas_lampiran(id_tugas):
    with get_db_cursor() as (_, cur):
        t = _get_tugas(cur, id_tugas, get_mahasiswa(cur)["id_mahasiswa"])
    return send_upload("tugas", t["lampiran"], nama_tampil(t["lampiran"]))


@bp.route("/tugas/<int:id_tugas>/berkas")
@role_required("mahasiswa")
def tugas_berkas(id_tugas):
    with get_db_cursor() as (_, cur):
        t = _get_tugas(cur, id_tugas, get_mahasiswa(cur)["id_mahasiswa"])
    return send_upload("jawaban", t["file_path"], t["file_asli"])
