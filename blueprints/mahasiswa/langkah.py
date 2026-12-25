"""Pecah Tugas: langkah kecil pribadi dengan estimasi jam dan progres."""
from datetime import datetime
from decimal import Decimal, InvalidOperation

from flask import abort, flash, redirect, request, url_for

from db import get_db_cursor
from security import role_required
from utils import clean

from . import bp
from .common import get_mahasiswa
from .tugas import _get_tugas

MAKS_LANGKAH = 20
BATAS_SESI = 3 * 3600  # detik; mencegah timer yang lupa dihentikan membengkak
KOLOM = {"tugas": "id_tugas", "pribadi": "id_tugas_pribadi"}


def _lama_sesi(mulai, sekarang):
    if not mulai:
        return 0
    return max(0, min(int((sekarang - mulai).total_seconds()), BATAS_SESI))


def _hentikan_fokus(cur, id_mahasiswa, id_langkah=None):
    """Simpan waktu timer yang sedang berjalan (satu langkah, atau semua milik mahasiswa ini)."""
    sql = "SELECT id_langkah, mulai_fokus FROM langkah_tugas WHERE id_mahasiswa = %s AND mulai_fokus IS NOT NULL"
    nilai = [id_mahasiswa]
    if id_langkah:
        sql += " AND id_langkah = %s"
        nilai.append(id_langkah)
    cur.execute(sql + " FOR UPDATE", nilai)
    sekarang = datetime.now()
    for l in cur.fetchall():
        cur.execute("UPDATE langkah_tugas SET detik_fokus = detik_fokus + %s, mulai_fokus = NULL WHERE id_langkah = %s",
                    (_lama_sesi(l["mulai_fokus"], sekarang), l["id_langkah"]))


def ambil_langkah(cur, id_mahasiswa, jenis, id_induk):
    cur.execute(f"SELECT id_langkah, judul, estimasi_jam, selesai, detik_fokus, mulai_fokus FROM langkah_tugas "
                f"WHERE id_mahasiswa = %s AND {KOLOM[jenis]} = %s ORDER BY id_langkah", (id_mahasiswa, id_induk))
    daftar = cur.fetchall()
    selesai = sum(1 for l in daftar if l["selesai"])
    sekarang, berjalan = datetime.now(), None
    for l in daftar:
        sesi = _lama_sesi(l["mulai_fokus"], sekarang)
        l["total_detik"] = l["detik_fokus"] + sesi
        if l["mulai_fokus"]:
            berjalan = {**l, "sesi_detik": sesi}
    return {
        "jenis": jenis, "id": id_induk, "berjalan": berjalan, "batas": BATAS_SESI,
        "fokus_detik": sum(l["total_detik"] for l in daftar), "daftar": daftar, "selesai": selesai,
        "persen": round(100 * selesai / len(daftar)) if daftar else 0,
        "sisa_jam": sum((l["estimasi_jam"] for l in daftar if not l["selesai"]), Decimal(0)),
    }


def _baca_jam(teks):
    try:
        jam = Decimal(teks.strip().replace(",", "."))
    except InvalidOperation:
        return None
    if not jam.is_finite() or not (Decimal("0.5") <= jam <= 100):
        return None
    if jam.as_tuple().exponent < -1:
        return None
    return jam


def _ke_induk(jenis, id_induk):
    if jenis == "tugas":
        return redirect(url_for("mahasiswa.tugas_detail", id_tugas=id_induk) + "#langkah")
    return redirect(url_for("mahasiswa.pribadi_edit", id_pribadi=id_induk) + "#langkah")


@bp.route("/langkah/<any(tugas, pribadi):jenis>/<int:id_induk>", methods=["POST"])
@role_required("mahasiswa")
def langkah_tambah(jenis, id_induk):
    judul = clean(request.form.get("judul", ""))
    jam = _baca_jam(request.form.get("estimasi_jam", "1"))
    with get_db_cursor() as (_, cur):
        idm = get_mahasiswa(cur)["id_mahasiswa"]
        if jenis == "tugas":
            _get_tugas(cur, id_induk, idm)  # 404 bila bukan peserta kelasnya
        else:
            cur.execute("SELECT 1 FROM tugas_pribadi WHERE id_tugas_pribadi = %s AND id_mahasiswa = %s FOR UPDATE", (id_induk, idm))
            if not cur.fetchone():
                abort(404)
        if not judul or len(judul) > 150:
            flash("Nama langkah wajib diisi (maksimal 150 karakter).", "danger")
        elif jam is None:
            flash("Estimasi harus antara 0,5 dan 100 jam.", "danger")
        elif len(ambil_langkah(cur, idm, jenis, id_induk)["daftar"]) >= MAKS_LANGKAH:
            flash(f"Maksimal {MAKS_LANGKAH} langkah per tugas.", "danger")
        else:
            cur.execute(f"INSERT INTO langkah_tugas (id_mahasiswa, {KOLOM[jenis]}, judul, estimasi_jam) VALUES (%s, %s, %s, %s)",
                        (idm, id_induk, judul, jam))
    return _ke_induk(jenis, id_induk)


def _ubah_langkah(id_langkah, aksi):
    with get_db_cursor() as (_, cur):
        idm = get_mahasiswa(cur)["id_mahasiswa"]
        cur.execute("SELECT id_tugas, id_tugas_pribadi FROM langkah_tugas WHERE id_langkah = %s AND id_mahasiswa = %s",
                    (id_langkah, idm))
        l = cur.fetchone()
        if not l:
            abort(404)
        aksi(cur, idm)
    if l["id_tugas"]:
        return _ke_induk("tugas", l["id_tugas"])
    return _ke_induk("pribadi", l["id_tugas_pribadi"])


@bp.route("/langkah/<int:id_langkah>/centang", methods=["POST"])
@role_required("mahasiswa")
def langkah_centang(id_langkah):
    def aksi(cur, idm):
        _hentikan_fokus(cur, idm, id_langkah)
        cur.execute("UPDATE langkah_tugas SET selesai = NOT selesai WHERE id_langkah = %s", (id_langkah,))
    return _ubah_langkah(id_langkah, aksi)


@bp.route("/langkah/<int:id_langkah>/fokus", methods=["POST"])
@role_required("mahasiswa")
def langkah_fokus(id_langkah):
    def aksi(cur, idm):
        if request.form.get("aksi") == "berhenti":
            _hentikan_fokus(cur, idm, id_langkah)
            return
        cur.execute("SELECT selesai, mulai_fokus FROM langkah_tugas WHERE id_langkah = %s FOR UPDATE", (id_langkah,))
        l = cur.fetchone()
        if l["selesai"] or l["mulai_fokus"]:
            return
        _hentikan_fokus(cur, idm)  # hanya satu timer yang boleh berjalan
        cur.execute("UPDATE langkah_tugas SET mulai_fokus = %s WHERE id_langkah = %s",
                    (datetime.now().replace(microsecond=0), id_langkah))
    return _ubah_langkah(id_langkah, aksi)


@bp.route("/langkah/<int:id_langkah>/hapus", methods=["POST"])
@role_required("mahasiswa")
def langkah_hapus(id_langkah):
    return _ubah_langkah(id_langkah, lambda cur, idm: cur.execute("DELETE FROM langkah_tugas WHERE id_langkah = %s", (id_langkah,)))
