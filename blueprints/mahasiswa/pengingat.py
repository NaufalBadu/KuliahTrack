"""Endpoint pengingat: dibaca skrip notifikasi, dan unduhan kalender."""
from datetime import datetime, timezone

from flask import Response, url_for

from db import get_db_cursor
from eisenhower import ambil_item
from pengingat import buat_ics, jatuh_tempo
from security import role_required

from . import bp
from .common import get_mahasiswa, get_tahun_aktif
from .langkah import ambil_langkah


def _items(cur):
    mhs, tahun = get_mahasiswa(cur), get_tahun_aktif(cur)
    return mhs["id_mahasiswa"], ambil_item(cur, mhs["id_mahasiswa"], tahun["id_tahun"] if tahun else None)


@bp.route("/pengingat.json")
@role_required("mahasiswa")
def pengingat_data():
    hasil = []
    with get_db_cursor() as (_, cur):
        idm, items = _items(cur)
        for p in jatuh_tempo(items):
            it = p.pop("item")
            jenis = "tugas" if it["tipe"] == "dosen" else "pribadi"
            langkah = next((l for l in ambil_langkah(cur, idm, jenis, it["id"])["daftar"] if not l["selesai"]), None)
            if langkah:
                p["isi"] += f"\nLangkah berikutnya: {langkah['judul']}"
            hasil.append({**p, "url": it["url"]})
    return {"pengingat": hasil}


@bp.route("/pengingat.ics")
@role_required("mahasiswa")
def pengingat_ics():
    with get_db_cursor() as (_, cur):
        _, items = _items(cur)
    isi = buat_ics(items, datetime.now(timezone.utc))
    return Response(isi, mimetype="text/calendar",
                    headers={"Content-Disposition": "attachment; filename=kuliahtrack.ics"})
