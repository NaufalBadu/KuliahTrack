from flask import render_template

from db import get_db_cursor
from security import role_required

from . import bp


@bp.route("/")
@role_required("admin")
def dashboard():
    with get_db_cursor() as (_, cur):
        cur.execute(
            """
            SELECT
              (SELECT COUNT(*) FROM users WHERE role = 'mahasiswa' AND status = 'aktif') AS mahasiswa,
              (SELECT COUNT(*) FROM users WHERE role = 'dosen' AND status = 'aktif') AS dosen,
              (SELECT COUNT(*) FROM mata_kuliah) AS matkul,
              (SELECT COUNT(*) FROM kelas_kuliah) AS kelas
            """
        )
        stat = cur.fetchone()
        cur.execute("SELECT nama, semester FROM tahun_akademik WHERE is_aktif = 1 LIMIT 1")
        tahun_aktif = cur.fetchone()
        cur.execute(
            """
            SELECT a.waktu, a.aksi, a.ringkasan, u.nama_lengkap
            FROM audit_log a LEFT JOIN users u ON u.id_user = a.id_user
            ORDER BY a.id_log DESC LIMIT 8
            """
        )
        log_terbaru = cur.fetchall()
    return render_template("admin/dashboard.html", stat=stat, tahun_aktif=tahun_aktif, log_terbaru=log_terbaru)
