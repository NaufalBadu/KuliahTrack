"""Area mahasiswa: dashboard, KRS (ambil/batal kelas), dan jadwal kuliah resmi."""
from flask import Blueprint

bp = Blueprint("mahasiswa", __name__, url_prefix="/mahasiswa")

from . import dashboard, krs, tugas, prioritas, langkah, pengingat, rencana, simulasi  # noqa: E402,F401


@bp.app_context_processor
def jumlah_pengingat_navbar():
    """Jumlah pengingat aktif untuk lencana di menu Prioritas (hanya halaman mahasiswa)."""
    from datetime import datetime

    from flask import g, request

    try:
        if not g.get("user") or g.user["role"] != "mahasiswa" or not (request.endpoint or "").startswith("mahasiswa."):
            return {}
        from db import get_db_cursor
        from eisenhower import ambil_item, ambil_pengingat
        from .common import get_tahun_aktif

        with get_db_cursor() as (_, cur):
            cur.execute("SELECT id_mahasiswa FROM mahasiswa WHERE id_user = %s", (g.user["id_user"],))
            mhs = cur.fetchone()
            tahun = get_tahun_aktif(cur)
            if not mhs:
                return {}
            items = ambil_item(cur, mhs["id_mahasiswa"], tahun["id_tahun"] if tahun else None)
        return {"jumlah_pengingat": len(ambil_pengingat(items, datetime.now(), batas=99))}
    except Exception:  # lencana tidak boleh merusak halaman
        return {}
