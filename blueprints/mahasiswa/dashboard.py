from datetime import datetime

from flask import render_template

from db import get_db_cursor
from eisenhower import ambil_item, ambil_pengingat, kerjakan_sekarang, radar_beban
from scheduling import get_student_sessions
from security import role_required
from utils import hari_ini

from . import bp
from .common import get_mahasiswa, get_tahun_aktif
from .langkah import ambil_langkah
from .rencana import buat_rencana


@bp.route("/")
@role_required("mahasiswa")
def dashboard():
    with get_db_cursor() as (_, cur):
        mhs = get_mahasiswa(cur)
        tahun = get_tahun_aktif(cur)
        id_tahun = tahun["id_tahun"] if tahun else None
        cur.execute(
            """
            SELECT
              (SELECT COUNT(*) FROM peserta_kelas pk
                 JOIN kelas_kuliah k ON k.id_kelas = pk.id_kelas AND k.id_tahun = %s
                 WHERE pk.id_mahasiswa = %s AND pk.status = 'aktif') AS kelas,
              (SELECT COALESCE(SUM(mk.sks), 0) FROM peserta_kelas pk
                 JOIN kelas_kuliah k ON k.id_kelas = pk.id_kelas AND k.id_tahun = %s
                 JOIN mata_kuliah mk ON mk.id_matkul = k.id_matkul
                 WHERE pk.id_mahasiswa = %s AND pk.status = 'aktif') AS sks,
              (SELECT COUNT(*) FROM tugas t
                 JOIN kelas_kuliah k ON k.id_kelas = t.id_kelas AND k.id_tahun = %s
                 JOIN peserta_kelas pk ON pk.id_kelas = t.id_kelas AND pk.status = 'aktif'
                 LEFT JOIN pengumpulan_tugas p
                        ON p.id_tugas = t.id_tugas AND p.id_mahasiswa = pk.id_mahasiswa
                 WHERE pk.id_mahasiswa = %s AND p.id_pengumpulan IS NULL
                   AND t.tenggat_waktu >= %s) AS belum_dikumpul,
              (SELECT ROUND(SUM(p.nilai * t.bobot) / SUM(t.bobot), 1) FROM pengumpulan_tugas p
                 JOIN tugas t ON t.id_tugas = p.id_tugas
                 JOIN kelas_kuliah k ON k.id_kelas = t.id_kelas AND k.id_tahun = %s
                 WHERE p.id_mahasiswa = %s AND p.nilai IS NOT NULL) AS rata_nilai
            """,
            (id_tahun, mhs["id_mahasiswa"], id_tahun, mhs["id_mahasiswa"], id_tahun, mhs["id_mahasiswa"], datetime.now(), id_tahun, mhs["id_mahasiswa"]),
        )
        stat = cur.fetchone()
        hari = hari_ini()
        sesi_hari_ini, tugas_dekat = [], []
        items = ambil_item(cur, mhs["id_mahasiswa"], id_tahun)
        pengingat = ambil_pengingat(items)
        saran = kerjakan_sekarang(items)
        if saran:
            jenis = "tugas" if saran["tipe"] == "dosen" else "pribadi"
            daftar = ambil_langkah(cur, mhs["id_mahasiswa"], jenis, saran["id"])["daftar"]
            saran["langkah"] = next((l for l in daftar if not l["selesai"]), None)
        _, sesi, peringatan, _ = buat_rencana(cur, mhs["id_mahasiswa"], id_tahun, items, datetime.now())
        sesi_belajar = [s for s in sesi if s["mulai"].date() == datetime.now().date()]
        if tahun:
            sesi_hari_ini = [s for s in get_student_sessions(cur, mhs["id_mahasiswa"], id_tahun) if s["hari"] == hari]
            cur.execute(
                """
                SELECT t.id_tugas, t.judul, t.tenggat_waktu, mk.kode_matkul, k.kode_kelas
                FROM tugas t
                JOIN kelas_kuliah k ON k.id_kelas = t.id_kelas AND k.id_tahun = %s
                JOIN peserta_kelas pk ON pk.id_kelas = k.id_kelas AND pk.id_mahasiswa = %s AND pk.status = 'aktif'
                JOIN mata_kuliah mk ON mk.id_matkul = k.id_matkul
                LEFT JOIN pengumpulan_tugas p ON p.id_tugas = t.id_tugas AND p.id_mahasiswa = %s
                WHERE p.id_pengumpulan IS NULL AND t.tenggat_waktu >= %s
                ORDER BY t.tenggat_waktu LIMIT 5
                """, (id_tahun, mhs["id_mahasiswa"], mhs["id_mahasiswa"], datetime.now()))
            tugas_dekat = cur.fetchall()
    with get_db_cursor() as (_, cur):
        cur.execute(
            """
            SELECT mk.kode_matkul, ROUND(SUM(p.nilai * t.bobot) / SUM(t.bobot), 2) AS rata
            FROM pengumpulan_tugas p JOIN tugas t ON t.id_tugas = p.id_tugas
            JOIN kelas_kuliah k ON k.id_kelas = t.id_kelas JOIN mata_kuliah mk ON mk.id_matkul = k.id_matkul
            WHERE p.id_mahasiswa = %s AND p.nilai IS NOT NULL AND k.id_tahun = %s
            GROUP BY mk.kode_matkul ORDER BY mk.kode_matkul
            """, (mhs["id_mahasiswa"], id_tahun))
        data_grafik = [[r["kode_matkul"], float(r["rata"])] for r in cur.fetchall()]
        cur.execute(
            """
            SELECT th.nama, th.semester, ROUND(SUM(p.nilai * t.bobot) / SUM(t.bobot), 1) AS rata, COUNT(*) AS jumlah
            FROM pengumpulan_tugas p JOIN tugas t ON t.id_tugas = p.id_tugas
            JOIN kelas_kuliah k ON k.id_kelas = t.id_kelas JOIN tahun_akademik th ON th.id_tahun = k.id_tahun
            WHERE p.id_mahasiswa = %s AND p.nilai IS NOT NULL
            GROUP BY th.id_tahun, th.nama, th.semester ORDER BY th.nama DESC, th.semester DESC
            """, (mhs["id_mahasiswa"],))
        per_semester = cur.fetchall()
    return render_template("mahasiswa/dashboard.html", data_grafik=data_grafik, per_semester=per_semester, stat=stat, tahun=tahun, hari=hari,
                           sesi_hari_ini=sesi_hari_ini, tugas_dekat=tugas_dekat, pengingat=pengingat,
                           sekarang_kerjakan=saran, sesi_belajar=sesi_belajar, kurang_waktu=len(peringatan), radar=radar_beban(items))
