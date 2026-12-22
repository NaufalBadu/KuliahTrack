from flask import render_template

from db import get_db_cursor
from security import role_required

from . import bp
from .common import get_dosen


@bp.route("/")
@role_required("dosen")
def dashboard():
    with get_db_cursor() as (_, cur):
        dosen = get_dosen(cur)
        idd = dosen["id_dosen"]
        cur.execute(
            """
            SELECT
              (SELECT COUNT(*) FROM kelas_kuliah k WHERE k.id_dosen = %s) AS kelas,
              (SELECT COUNT(*) FROM tugas t JOIN kelas_kuliah k ON k.id_kelas = t.id_kelas
                 WHERE k.id_dosen = %s AND t.tenggat_waktu >= NOW()) AS tugas_aktif,
              (SELECT COUNT(*) FROM pengumpulan_tugas p JOIN tugas t ON t.id_tugas = p.id_tugas
                 JOIN kelas_kuliah k ON k.id_kelas = t.id_kelas
                 WHERE k.id_dosen = %s AND p.nilai IS NULL) AS perlu_dinilai
            """, (idd, idd, idd))
        stat = cur.fetchone()
        cur.execute(
            """
            SELECT k.id_kelas, k.kode_kelas, mk.kode_matkul, mk.nama_matkul, t.nama AS tahun, t.semester,
                   (SELECT COUNT(*) FROM peserta_kelas pk WHERE pk.id_kelas = k.id_kelas AND pk.status = 'aktif') AS peserta
            FROM kelas_kuliah k JOIN mata_kuliah mk ON mk.id_matkul = k.id_matkul
            JOIN tahun_akademik t ON t.id_tahun = k.id_tahun
            WHERE k.id_dosen = %s AND t.is_aktif = 1 ORDER BY mk.kode_matkul, k.kode_kelas
            """, (idd,))
        kelas_aktif = cur.fetchall()
        cur.execute(
            """
            SELECT p.id_pengumpulan, p.waktu_kumpul, p.status, u.nama_lengkap, tg.judul, mk.kode_matkul, k.kode_kelas
            FROM pengumpulan_tugas p
            JOIN tugas tg ON tg.id_tugas = p.id_tugas
            JOIN kelas_kuliah k ON k.id_kelas = tg.id_kelas AND k.id_dosen = %s
            JOIN mata_kuliah mk ON mk.id_matkul = k.id_matkul
            JOIN mahasiswa m ON m.id_mahasiswa = p.id_mahasiswa
            JOIN users u ON u.id_user = m.id_user
            WHERE p.nilai IS NULL ORDER BY p.waktu_kumpul DESC LIMIT 5
            """, (idd,))
        perlu_dinilai = cur.fetchall()
    return render_template("dosen/dashboard.html", stat=stat, kelas_aktif=kelas_aktif, perlu_dinilai=perlu_dinilai)
