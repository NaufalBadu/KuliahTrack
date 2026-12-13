from flask import render_template

from db import get_db_cursor
from scheduling import get_student_sessions
from security import role_required
from utils import hari_ini

from . import bp
from .common import get_mahasiswa, get_tahun_aktif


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
                 JOIN peserta_kelas pk ON pk.id_kelas = t.id_kelas AND pk.status = 'aktif'
                 LEFT JOIN pengumpulan_tugas p
                        ON p.id_tugas = t.id_tugas AND p.id_mahasiswa = pk.id_mahasiswa
                 WHERE pk.id_mahasiswa = %s AND p.id_pengumpulan IS NULL
                   AND t.tenggat_waktu >= NOW()) AS belum_dikumpul,
              (SELECT ROUND(AVG(p.nilai), 1) FROM pengumpulan_tugas p
                 WHERE p.id_mahasiswa = %s AND p.nilai IS NOT NULL) AS rata_nilai
            """,
            (id_tahun, mhs["id_mahasiswa"], id_tahun, mhs["id_mahasiswa"], mhs["id_mahasiswa"], mhs["id_mahasiswa"]),
        )
        stat = cur.fetchone()
        hari = hari_ini()
        sesi_hari_ini = []
        if tahun:
            sesi_hari_ini = [s for s in get_student_sessions(cur, mhs["id_mahasiswa"], id_tahun) if s["hari"] == hari]
    return render_template("mahasiswa/dashboard.html", stat=stat, tahun=tahun, hari=hari, sesi_hari_ini=sesi_hari_ini)
