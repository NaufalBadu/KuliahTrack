"""Halaman Simulasi Nilai. Target tidak disimpan; dikirim lewat alamat halaman."""
import re
from decimal import Decimal, InvalidOperation

_TARGET_RE = re.compile(r"^\d+(?:[.,]\d+)?$")

from flask import render_template, request

from db import get_db_cursor
from security import role_required
from simulasi import simulasi

from . import bp
from .common import get_mahasiswa, get_tahun_aktif


def _baca_target(teks):
    bersih = teks.strip()
    if not _TARGET_RE.match(bersih):
        return None
    try:
        nilai = Decimal(bersih.replace(",", "."))
    except InvalidOperation:
        return None
    return nilai if nilai.is_finite() and 0 <= nilai <= 100 else None


@bp.route("/simulasi")
@role_required("mahasiswa")
def simulasi_nilai():
    with get_db_cursor() as (_, cur):
        mhs, tahun = get_mahasiswa(cur), get_tahun_aktif(cur)
        baris = []
        if tahun:
            cur.execute(
                """
                SELECT k.id_kelas, k.kode_kelas, mk.kode_matkul, mk.nama_matkul,
                       t.id_tugas, t.judul, t.bobot, t.tenggat_waktu, p.nilai, p.id_pengumpulan
                FROM peserta_kelas pk
                JOIN kelas_kuliah k ON k.id_kelas = pk.id_kelas AND k.id_tahun = %s
                JOIN mata_kuliah mk ON mk.id_matkul = k.id_matkul
                LEFT JOIN tugas t ON t.id_kelas = k.id_kelas
                LEFT JOIN pengumpulan_tugas p ON p.id_tugas = t.id_tugas AND p.id_mahasiswa = pk.id_mahasiswa
                WHERE pk.id_mahasiswa = %s AND pk.status = 'aktif'
                ORDER BY mk.kode_matkul, k.id_kelas, t.tenggat_waktu
                """, (tahun["id_tahun"], mhs["id_mahasiswa"]))
            baris = cur.fetchall()
    kelas = {}
    for r in baris:
        k = kelas.setdefault(r["id_kelas"], {**r, "tugas": []})
        if r["id_tugas"]:
            k["tugas"].append(r)
    for id_kelas, k in kelas.items():
        teks = request.args.get(f"target_{id_kelas}", "").strip()
        target = _baca_target(teks) if teks else None
        k["target"], k["salah"] = teks, bool(teks) and target is None
        k["hasil"] = simulasi(k["tugas"], target)
    return render_template("mahasiswa/simulasi.html", kelas=list(kelas.values()), tahun=tahun)
