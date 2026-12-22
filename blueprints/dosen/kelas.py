from flask import render_template, request

from db import get_db_cursor
from scheduling import get_class_sessions
from security import role_required
from utils import fmt_time, parse_int

from . import bp
from .common import get_dosen, get_kelas_milik


def _ringkas(sesi):
    return "; ".join(f"{s['hari']} {fmt_time(s['jam_mulai'])}-{fmt_time(s['jam_selesai'])} ({s['ruangan']})" for s in sesi) or "Belum ada jadwal"


@bp.route("/kelas")
@role_required("dosen")
def kelas_list():
    with get_db_cursor() as (_, cur):
        idd = get_dosen(cur)["id_dosen"]
        cur.execute(
            "SELECT DISTINCT t.id_tahun, t.nama, t.semester, t.is_aktif FROM tahun_akademik t "
            "JOIN kelas_kuliah k ON k.id_tahun = t.id_tahun WHERE k.id_dosen = %s ORDER BY t.nama DESC, t.semester DESC", (idd,))
        semua_tahun = cur.fetchall()
        tahun = request.args.get("tahun")
        if tahun is None:
            aktif = next((t for t in semua_tahun if t["is_aktif"]), None)
            tahun = str(aktif["id_tahun"]) if aktif else "semua"
        where, params = ["k.id_dosen = %s"], [idd]
        if tahun != "semua" and parse_int(tahun) is not None:
            where.append("k.id_tahun = %s")
            params.append(int(tahun))
        cur.execute(
            """
            SELECT k.id_kelas, k.kode_kelas, k.kapasitas, mk.kode_matkul, mk.nama_matkul, mk.sks,
                   t.nama AS tahun, t.semester,
                   (SELECT COUNT(*) FROM peserta_kelas pk WHERE pk.id_kelas = k.id_kelas AND pk.status = 'aktif') AS peserta,
                   (SELECT COUNT(*) FROM tugas tg WHERE tg.id_kelas = k.id_kelas) AS jumlah_tugas
            FROM kelas_kuliah k JOIN mata_kuliah mk ON mk.id_matkul = k.id_matkul
            JOIN tahun_akademik t ON t.id_tahun = k.id_tahun
            WHERE """ + " AND ".join(where) + " ORDER BY t.nama DESC, mk.kode_matkul, k.kode_kelas", params)
        daftar = cur.fetchall()
        sesi = get_class_sessions(cur, [k["id_kelas"] for k in daftar])
    for k in daftar:
        k["jadwal"] = _ringkas(sesi.get(k["id_kelas"], []))
    return render_template("dosen/kelas_list.html", daftar=daftar, semua_tahun=semua_tahun, tahun=tahun)


@bp.route("/kelas/<int:id_kelas>")
@role_required("dosen")
def kelas_detail(id_kelas):
    with get_db_cursor() as (_, cur):
        idd = get_dosen(cur)["id_dosen"]
        kelas = get_kelas_milik(cur, id_kelas, idd)
        sesi = get_class_sessions(cur, [id_kelas]).get(id_kelas, [])
        cur.execute(
            "SELECT m.nim, u.nama_lengkap FROM peserta_kelas pk JOIN mahasiswa m ON m.id_mahasiswa = pk.id_mahasiswa "
            "JOIN users u ON u.id_user = m.id_user WHERE pk.id_kelas = %s AND pk.status = 'aktif' ORDER BY u.nama_lengkap", (id_kelas,))
        peserta = cur.fetchall()
        cur.execute(
            """
            SELECT t.id_tugas, t.judul, t.tenggat_waktu, t.kepentingan,
                   (SELECT COUNT(*) FROM pengumpulan_tugas p WHERE p.id_tugas = t.id_tugas) AS terkumpul,
                   (SELECT COUNT(*) FROM pengumpulan_tugas p WHERE p.id_tugas = t.id_tugas AND p.nilai IS NULL) AS belum_dinilai
            FROM tugas t WHERE t.id_kelas = %s ORDER BY t.tenggat_waktu DESC
            """, (id_kelas,))
        daftar_tugas = cur.fetchall()
    return render_template("dosen/kelas_detail.html", kelas=kelas, jadwal=_ringkas(sesi), peserta=peserta, daftar_tugas=daftar_tugas)
