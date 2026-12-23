"""Pecah Tugas: langkah kecil pribadi dengan estimasi jam dan progres."""
from decimal import Decimal, InvalidOperation

from flask import abort, flash, redirect, request, url_for

from db import get_db_cursor
from security import role_required
from utils import clean

from . import bp
from .common import get_mahasiswa
from .tugas import _get_tugas

MAKS_LANGKAH = 20
KOLOM = {"tugas": "id_tugas", "pribadi": "id_tugas_pribadi"}


def ambil_langkah(cur, id_mahasiswa, jenis, id_induk):
    cur.execute(f"SELECT id_langkah, judul, estimasi_jam, selesai FROM langkah_tugas "
                f"WHERE id_mahasiswa = %s AND {KOLOM[jenis]} = %s ORDER BY id_langkah", (id_mahasiswa, id_induk))
    daftar = cur.fetchall()
    selesai = sum(1 for l in daftar if l["selesai"])
    return {
        "jenis": jenis, "id": id_induk, "daftar": daftar, "selesai": selesai,
        "persen": round(100 * selesai / len(daftar)) if daftar else 0,
        "sisa_jam": sum((l["estimasi_jam"] for l in daftar if not l["selesai"]), Decimal(0)),
    }


def _baca_jam(teks):
    try:
        jam = Decimal(teks.strip().replace(",", "."))
    except InvalidOperation:
        return None
    return jam if jam.is_finite() and Decimal("0.5") <= jam <= 100 else None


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
            cur.execute("SELECT 1 FROM tugas_pribadi WHERE id_tugas_pribadi = %s AND id_mahasiswa = %s", (id_induk, idm))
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


def _ubah_langkah(id_langkah, sql):
    with get_db_cursor() as (_, cur):
        idm = get_mahasiswa(cur)["id_mahasiswa"]
        cur.execute("SELECT id_tugas, id_tugas_pribadi FROM langkah_tugas WHERE id_langkah = %s AND id_mahasiswa = %s",
                    (id_langkah, idm))
        l = cur.fetchone()
        if not l:
            abort(404)
        cur.execute(sql, (id_langkah,))
    if l["id_tugas"]:
        return _ke_induk("tugas", l["id_tugas"])
    return _ke_induk("pribadi", l["id_tugas_pribadi"])


@bp.route("/langkah/<int:id_langkah>/centang", methods=["POST"])
@role_required("mahasiswa")
def langkah_centang(id_langkah):
    return _ubah_langkah(id_langkah, "UPDATE langkah_tugas SET selesai = NOT selesai WHERE id_langkah = %s")


@bp.route("/langkah/<int:id_langkah>/hapus", methods=["POST"])
@role_required("mahasiswa")
def langkah_hapus(id_langkah):
    return _ubah_langkah(id_langkah, "DELETE FROM langkah_tugas WHERE id_langkah = %s")
