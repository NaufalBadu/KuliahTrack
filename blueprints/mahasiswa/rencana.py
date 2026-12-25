"""Halaman Rencana Belajar dan pengaturan jam belajar."""
from datetime import datetime, timedelta

from flask import flash, redirect, render_template, request, url_for

from db import get_db_cursor
from eisenhower import ambil_item
from rencana import HARI, JAM_BAWAAN, MIN_SESI, susun_rencana
from scheduling import get_student_sessions
from security import role_required

from . import bp
from .common import get_mahasiswa, get_tahun_aktif
from .langkah import ambil_langkah

HARI_TAMPIL = 7


def ambil_jam(cur, id_mahasiswa):
    cur.execute("SELECT mulai, selesai, hari_libur FROM jam_belajar WHERE id_mahasiswa = %s", (id_mahasiswa,))
    r = cur.fetchone()
    if not r:
        return dict(JAM_BAWAAN)
    return {"mulai": r["mulai"], "selesai": r["selesai"], "libur": {int(h) for h in r["hari_libur"]}}


def buat_rencana(cur, id_mahasiswa, id_tahun, items, sekarang):
    """Mengembalikan (jam, sesi, peringatan, tugas yang belum dipecah)."""
    id_tugas = [it["id"] for it in items if it["tipe"] == "dosen"]
    id_pribadi = [it["id"] for it in items if it["tipe"] != "dosen"]
    peta_tugas, peta_pribadi = {}, {}
    if id_tugas:
        ph = ", ".join(["%s"] * len(id_tugas))
        cur.execute(f"SELECT id_tugas, id_langkah, judul, estimasi_jam, selesai FROM langkah_tugas "
                    f"WHERE id_mahasiswa = %s AND id_tugas IN ({ph}) ORDER BY id_langkah",
                    [id_mahasiswa] + id_tugas)
        for r in cur.fetchall():
            peta_tugas.setdefault(r["id_tugas"], []).append(r)
    if id_pribadi:
        ph = ", ".join(["%s"] * len(id_pribadi))
        cur.execute(f"SELECT id_tugas_pribadi, id_langkah, judul, estimasi_jam, selesai FROM langkah_tugas "
                    f"WHERE id_mahasiswa = %s AND id_tugas_pribadi IN ({ph}) ORDER BY id_langkah",
                    [id_mahasiswa] + id_pribadi)
        for r in cur.fetchall():
            peta_pribadi.setdefault(r["id_tugas_pribadi"], []).append(r)
    tugas, belum_dipecah = [], []
    for it in items:
        langkah = peta_tugas.get(it["id"], []) if it["tipe"] == "dosen" else peta_pribadi.get(it["id"], [])
        if not langkah:
            belum_dipecah.append(it)
        else:  # semua langkah selesai: tidak perlu dijadwalkan
            tugas.append({**it, "langkah": [l for l in langkah if not l["selesai"]]})
    jam = ambil_jam(cur, id_mahasiswa)
    kuliah = get_student_sessions(cur, id_mahasiswa, id_tahun) if id_tahun else []
    sesi, peringatan = susun_rencana(tugas, jam, kuliah, sekarang)
    return jam, sesi, peringatan, belum_dipecah


@bp.route("/rencana")
@role_required("mahasiswa")
def rencana():
    sekarang = datetime.now()
    with get_db_cursor() as (_, cur):
        mhs, tahun = get_mahasiswa(cur), get_tahun_aktif(cur)
        id_tahun = tahun["id_tahun"] if tahun else None
        items = ambil_item(cur, mhs["id_mahasiswa"], id_tahun, sekarang)
        jam, sesi, peringatan, belum = buat_rencana(cur, mhs["id_mahasiswa"], id_tahun, items, sekarang)
    hari = []
    for n in range(HARI_TAMPIL):
        tanggal = sekarang.date() + timedelta(days=n)
        hari.append({"nama": HARI[tanggal.weekday()], "tanggal": tanggal, "libur": tanggal.weekday() in jam["libur"],
                     "sesi": [s for s in sesi if s["mulai"].date() == tanggal]})
    return render_template("mahasiswa/rencana.html", hari=hari, jam=jam, peringatan=peringatan, belum=belum,
                           nama_hari=HARI)


@bp.route("/rencana/jam", methods=["POST"])
@role_required("mahasiswa")
def rencana_jam():
    def baca(nama):
        try:
            t = datetime.strptime(request.form.get(nama, ""), "%H:%M")
        except ValueError:
            return None
        return timedelta(hours=t.hour, minutes=t.minute)

    mulai, selesai = baca("mulai"), baca("selesai")
    libur = "".join(str(n) for n in range(7) if str(n) in request.form.getlist("libur"))
    if mulai is None or selesai is None or selesai - mulai < MIN_SESI:
        flash("Jam selesai harus minimal 30 menit setelah jam mulai.", "danger")
    elif len(libur) == 7:
        flash("Sisakan minimal satu hari untuk belajar.", "danger")
    else:
        with get_db_cursor() as (_, cur):
            idm = get_mahasiswa(cur)["id_mahasiswa"]
            cur.execute("INSERT INTO jam_belajar (id_mahasiswa, mulai, selesai, hari_libur) VALUES (%s, %s, %s, %s) "
                        "ON DUPLICATE KEY UPDATE mulai = VALUES(mulai), selesai = VALUES(selesai), "
                        "hari_libur = VALUES(hari_libur)", (idm, mulai, selesai, libur))
        flash("Jam belajar disimpan.", "success")
    return redirect(url_for("mahasiswa.rencana"))
