"""Area mahasiswa. Tahap 1: dashboard. Tahap 3-5 menambah KRS, jadwal resmi,
tugas dari dosen, pengumpulan, nilai, dan Matriks Eisenhower."""
from flask import Blueprint, g, render_template

from db import get_db_cursor
from security import role_required

bp = Blueprint("mahasiswa", __name__, url_prefix="/mahasiswa")


@bp.route("/")
@role_required("mahasiswa")
def dashboard():
    uid = g.user["id_user"]
    with get_db_cursor() as (_, cur):
        cur.execute(
            """
            SELECT
              (SELECT COUNT(*) FROM peserta_kelas pk
                 JOIN mahasiswa m ON m.id_mahasiswa = pk.id_mahasiswa
                 WHERE m.id_user = %s AND pk.status = 'aktif') AS kelas,
              (SELECT COUNT(*) FROM tugas t
                 JOIN peserta_kelas pk ON pk.id_kelas = t.id_kelas AND pk.status = 'aktif'
                 JOIN mahasiswa m ON m.id_mahasiswa = pk.id_mahasiswa
                 LEFT JOIN pengumpulan_tugas p
                        ON p.id_tugas = t.id_tugas AND p.id_mahasiswa = m.id_mahasiswa
                 WHERE m.id_user = %s AND p.id_pengumpulan IS NULL
                   AND t.tenggat_waktu >= NOW()) AS belum_dikumpul,
              (SELECT ROUND(AVG(p.nilai), 1) FROM pengumpulan_tugas p
                 JOIN mahasiswa m ON m.id_mahasiswa = p.id_mahasiswa
                 WHERE m.id_user = %s AND p.nilai IS NOT NULL) AS rata_nilai
            """,
            (uid, uid, uid),
        )
        stat = cur.fetchone()
    return render_template("mahasiswa/dashboard.html", stat=stat)
