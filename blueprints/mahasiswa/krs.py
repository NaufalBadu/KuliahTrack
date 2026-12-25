"""KRS mahasiswa: melihat kelas tersedia, mengambil, membatalkan, dan jadwal kuliah mingguan."""
import mysql.connector
from flask import flash, redirect, render_template, request, url_for

from db import get_db_cursor
from scheduling import get_class_sessions, get_student_sessions, student_conflicts
from security import audit, role_required
from utils import fmt_time, hari_ini

from . import bp
from .common import MAX_SKS, get_mahasiswa, get_tahun_aktif

HARI = ("Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu")

KELAS_SQL = """
    SELECT k.id_kelas, k.id_matkul, k.kode_kelas, k.kapasitas,
           mk.kode_matkul, mk.nama_matkul, mk.sks, u.nama_lengkap AS dosen,
           (SELECT COUNT(*) FROM peserta_kelas pk WHERE pk.id_kelas = k.id_kelas AND pk.status = 'aktif') AS terisi
    FROM kelas_kuliah k
    JOIN mata_kuliah mk ON mk.id_matkul = k.id_matkul
    JOIN dosen d ON d.id_dosen = k.id_dosen
    JOIN users u ON u.id_user = d.id_user
"""


def _ringkas(sesi_list):
    """'Senin 08:00-10:00 (R1); Rabu 13:00-15:00 (R2)'"""
    return "; ".join(f"{s['hari']} {fmt_time(s['jam_mulai'])}-{fmt_time(s['jam_selesai'])} ({s['ruangan']})" for s in sesi_list) or "Belum ada jadwal"


@bp.route("/krs")
@role_required("mahasiswa")
def krs():
    q = request.args.get("q", "").strip()
    with get_db_cursor() as (_, cur):
        mhs, tahun = get_mahasiswa(cur), get_tahun_aktif(cur)
        if not tahun:
            return render_template("mahasiswa/krs.html", tahun=None, diambil=[], tersedia=[], total_sks=0, max_sks=MAX_SKS, q=q)

        cur.execute(
            KELAS_SQL + " JOIN peserta_kelas me ON me.id_kelas = k.id_kelas AND me.id_mahasiswa = %s AND me.status = 'aktif' "
            "WHERE k.id_tahun = %s ORDER BY mk.kode_matkul", (mhs["id_mahasiswa"], tahun["id_tahun"]))
        diambil = cur.fetchall()
        taken_sessions = get_student_sessions(cur, mhs["id_mahasiswa"], tahun["id_tahun"])
        total_sks = sum(k["sks"] for k in diambil)
        matkul_diambil = {k["id_matkul"]: k for k in diambil}

        where, params = ["k.id_tahun = %s",
                         "k.id_kelas NOT IN (SELECT id_kelas FROM peserta_kelas WHERE id_mahasiswa = %s AND status = 'aktif')"], \
                        [tahun["id_tahun"], mhs["id_mahasiswa"]]
        if q:
            where.append("(mk.kode_matkul LIKE %s OR mk.nama_matkul LIKE %s OR u.nama_lengkap LIKE %s)")
            params += [f"%{q}%"] * 3
        cur.execute(KELAS_SQL + " WHERE " + " AND ".join(where) + " ORDER BY mk.kode_matkul, k.kode_kelas", params)
        tersedia = cur.fetchall()
        sesi_kelas = get_class_sessions(cur, [k["id_kelas"] for k in tersedia + diambil])

    for k in diambil:
        k["jadwal"] = _ringkas(sesi_kelas.get(k["id_kelas"], []))
    for k in tersedia:
        sesi = sesi_kelas.get(k["id_kelas"], [])
        k["jadwal"] = _ringkas(sesi)
        alasan = []
        if k["id_matkul"] in matkul_diambil:
            alasan.append(f"Mata kuliah ini sudah diambil di kelas {matkul_diambil[k['id_matkul']]['kode_kelas']}.")
        if k["terisi"] >= k["kapasitas"]:
            alasan.append("Kelas penuh.")
        if total_sks + k["sks"] > MAX_SKS:
            alasan.append(f"Melebihi batas {MAX_SKS} SKS.")
        alasan += student_conflicts(taken_sessions, sesi)
        k["alasan"] = alasan
    return render_template("mahasiswa/krs.html", tahun=tahun, diambil=diambil, tersedia=tersedia,
                           total_sks=total_sks, max_sks=MAX_SKS, q=q)


@bp.route("/krs/ambil/<int:id_kelas>", methods=["POST"])
@role_required("mahasiswa")
def krs_ambil(id_kelas):
    galat = None
    with get_db_cursor() as (_, cur):
        # Harus PERTAMA di transaksi: READ COMMITTED membuat setiap pembacaan melihat data terbaru,
        # sehingga hitungan kursi tidak basi saat banyak mahasiswa mengambil kelas bersamaan.
        cur.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
        mhs, tahun = get_mahasiswa(cur), get_tahun_aktif(cur)
        if not tahun:
            galat = "Belum ada tahun akademik aktif. Hubungi admin."
        else:
            # Kunci baris kelas agar dua mahasiswa tidak merebut kursi terakhir secara bersamaan.
            cur.execute("SELECT id_kelas, id_matkul, id_tahun, kode_kelas, kapasitas FROM kelas_kuliah "
                        "WHERE id_kelas = %s FOR UPDATE", (id_kelas,))
            kelas = cur.fetchone()
            if not kelas or kelas["id_tahun"] != tahun["id_tahun"]:
                galat = "Kelas tidak tersedia pada semester aktif."
        if not galat:
            cur.execute("SELECT kode_matkul, sks FROM mata_kuliah WHERE id_matkul = %s", (kelas["id_matkul"],))
            mk = cur.fetchone()
            cur.execute("SELECT id_peserta, status FROM peserta_kelas WHERE id_kelas = %s AND id_mahasiswa = %s",
                        (id_kelas, mhs["id_mahasiswa"]))
            lama = cur.fetchone()
            cur.execute(
                "SELECT k.kode_kelas FROM peserta_kelas pk JOIN kelas_kuliah k ON k.id_kelas = pk.id_kelas "
                "WHERE pk.id_mahasiswa = %s AND pk.status = 'aktif' AND k.id_tahun = %s AND k.id_matkul = %s AND k.id_kelas <> %s",
                (mhs["id_mahasiswa"], tahun["id_tahun"], kelas["id_matkul"], id_kelas))
            matkul_sama = cur.fetchone()
            cur.execute("SELECT COUNT(*) AS n FROM peserta_kelas WHERE id_kelas = %s AND status = 'aktif'", (id_kelas,))
            terisi = cur.fetchone()["n"]
            cur.execute(
                "SELECT COALESCE(SUM(mk.sks), 0) AS total FROM peserta_kelas pk "
                "JOIN kelas_kuliah k ON k.id_kelas = pk.id_kelas AND k.id_tahun = %s "
                "JOIN mata_kuliah mk ON mk.id_matkul = k.id_matkul "
                "WHERE pk.id_mahasiswa = %s AND pk.status = 'aktif'", (tahun["id_tahun"], mhs["id_mahasiswa"]))
            total_sks = int(cur.fetchone()["total"])

            if lama and lama["status"] == "aktif":
                galat = "Anda sudah mengambil kelas ini."
            elif matkul_sama:
                galat = f"Anda sudah mengambil {mk['kode_matkul']} di kelas {matkul_sama['kode_kelas']}."
            elif terisi >= kelas["kapasitas"]:
                galat = "Kelas sudah penuh."
            elif total_sks + mk["sks"] > MAX_SKS:
                galat = f"SKS melebihi batas {MAX_SKS} per semester (saat ini {total_sks} SKS)."
            else:
                konflik = student_conflicts(get_student_sessions(cur, mhs["id_mahasiswa"], tahun["id_tahun"]),
                                            get_class_sessions(cur, [id_kelas]).get(id_kelas, []))
                if konflik:
                    galat = "Kelas tidak dapat diambil. " + " ".join(konflik)
        if not galat:
            try:
                if lama:  # pernah membatalkan, aktifkan lagi
                    cur.execute("UPDATE peserta_kelas SET status = 'aktif' WHERE id_peserta = %s", (lama["id_peserta"],))
                else:
                    cur.execute("INSERT INTO peserta_kelas (id_kelas, id_mahasiswa) VALUES (%s, %s)", (id_kelas, mhs["id_mahasiswa"]))
            except mysql.connector.IntegrityError:  # klik ganda dari mahasiswa yang sama
                galat = "Anda sudah mengambil kelas ini."
    if galat:
        flash(galat, "danger")
    else:
        audit("krs_ambil", "kelas_kuliah", id_kelas, f"{mk['kode_matkul']} kelas {kelas['kode_kelas']}")
        flash(f"Kelas {mk['kode_matkul']} {kelas['kode_kelas']} berhasil diambil.", "success")
    return redirect(url_for("mahasiswa.krs"))


@bp.route("/krs/batal/<int:id_kelas>", methods=["POST"])
@role_required("mahasiswa")
def krs_batal(id_kelas):
    with get_db_cursor() as (_, cur):
        mhs, tahun = get_mahasiswa(cur), get_tahun_aktif(cur)
        cur.execute(
            "SELECT pk.id_peserta, k.kode_kelas, mk.kode_matkul FROM peserta_kelas pk "
            "JOIN kelas_kuliah k ON k.id_kelas = pk.id_kelas JOIN mata_kuliah mk ON mk.id_matkul = k.id_matkul "
            "WHERE pk.id_kelas = %s AND pk.id_mahasiswa = %s AND pk.status = 'aktif' AND k.id_tahun = %s FOR UPDATE",
            (id_kelas, mhs["id_mahasiswa"], tahun["id_tahun"] if tahun else None))
        peserta = cur.fetchone()
        if not peserta:
            flash("Kelas tersebut tidak ada dalam KRS Anda pada semester aktif.", "danger")
            return redirect(url_for("mahasiswa.krs"))
        cur.execute(
            "SELECT COUNT(*) AS n FROM pengumpulan_tugas p JOIN tugas t ON t.id_tugas = p.id_tugas "
            "WHERE t.id_kelas = %s AND p.id_mahasiswa = %s", (id_kelas, mhs["id_mahasiswa"]))
        if cur.fetchone()["n"] > 0:
            flash("Kelas tidak dapat dibatalkan karena Anda sudah mengumpulkan tugas di kelas ini.", "danger")
            return redirect(url_for("mahasiswa.krs"))
        cur.execute("UPDATE peserta_kelas SET status = 'keluar' WHERE id_peserta = %s", (peserta["id_peserta"],))
    audit("krs_batal", "kelas_kuliah", id_kelas, f"{peserta['kode_matkul']} kelas {peserta['kode_kelas']}")
    flash(f"Kelas {peserta['kode_matkul']} {peserta['kode_kelas']} dibatalkan dari KRS.", "success")
    return redirect(url_for("mahasiswa.krs"))


@bp.route("/jadwal")
@role_required("mahasiswa")
def jadwal():
    with get_db_cursor() as (_, cur):
        mhs, tahun = get_mahasiswa(cur), get_tahun_aktif(cur)
        sesi = get_student_sessions(cur, mhs["id_mahasiswa"], tahun["id_tahun"]) if tahun else []
    per_hari = {h: [s for s in sesi if s["hari"] == h] for h in HARI}
    return render_template("mahasiswa/jadwal.html", tahun=tahun, per_hari=per_hari, hari=hari_ini(), jumlah=len(sesi))
