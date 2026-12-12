"""Area dosen. Tahap 1: dashboard. Tahap 4 menambah kelas, tugas, dan penilaian."""
from flask import Blueprint, g, render_template

from db import get_db_cursor
from security import role_required

bp = Blueprint("dosen", __name__, url_prefix="/dosen")


@bp.route("/")
@role_required("dosen")
def dashboard():
    uid = g.user["id_user"]
    with get_db_cursor() as (_, cur):
        cur.execute(
            """
            SELECT
              (SELECT COUNT(*) FROM kelas_kuliah k
                 JOIN dosen d ON d.id_dosen = k.id_dosen WHERE d.id_user = %s) AS kelas,
              (SELECT COUNT(*) FROM tugas t
                 JOIN dosen d ON d.id_dosen = t.id_dosen
                 WHERE d.id_user = %s AND t.tenggat_waktu >= NOW()) AS tugas_aktif,
              (SELECT COUNT(*) FROM pengumpulan_tugas p
                 JOIN tugas t ON t.id_tugas = p.id_tugas
                 JOIN dosen d ON d.id_dosen = t.id_dosen
                 WHERE d.id_user = %s AND p.nilai IS NULL) AS perlu_dinilai
            """,
            (uid, uid, uid),
        )
        stat = cur.fetchone()
    return render_template("dosen/dashboard.html", stat=stat)
