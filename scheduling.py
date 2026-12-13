"""Deteksi bentrok jadwal kelas (ruangan dan dosen).

Dua rentang jam dianggap bentrok bila  mulai_baru < selesai_lama  DAN  selesai_baru > mulai_lama.
Karena itu jadwal yang berurutan (selesai 10:00, berikutnya mulai 10:00) tidak dianggap bentrok.
Modul ini juga akan dipakai pada KRS mahasiswa (tahap 3).
"""
from utils import fmt_time


def find_conflicts(cur, *, id_tahun, hari, jam_mulai, jam_selesai, ruangan, id_dosen, exclude_jadwal=None):
    """Cari jadwal lain pada tahun akademik yang sama yang memakai ruangan yang sama
    atau dosen yang sama pada jam beririsan. Mengembalikan daftar pesan bentrok."""
    cur.execute(
        """
        SELECT j.hari, j.jam_mulai, j.jam_selesai, j.ruangan,
               k.kode_kelas, k.id_dosen, mk.kode_matkul, u.nama_lengkap AS nama_dosen
        FROM jadwal_kuliah j
        JOIN kelas_kuliah k ON k.id_kelas = j.id_kelas
        JOIN mata_kuliah mk ON mk.id_matkul = k.id_matkul
        JOIN dosen d ON d.id_dosen = k.id_dosen
        JOIN users u ON u.id_user = d.id_user
        WHERE k.id_tahun = %s AND j.hari = %s
          AND j.jam_mulai < %s AND j.jam_selesai > %s
          AND (j.ruangan = %s OR k.id_dosen = %s)
          AND (%s IS NULL OR j.id_jadwal <> %s)
        ORDER BY j.jam_mulai
        """,
        (id_tahun, hari, jam_selesai, jam_mulai, ruangan, id_dosen, exclude_jadwal, exclude_jadwal),
    )
    pesan = []
    for r in cur.fetchall():
        waktu = f"{r['hari']} {fmt_time(r['jam_mulai'])}-{fmt_time(r['jam_selesai'])}"
        kelas = f"{r['kode_matkul']} kelas {r['kode_kelas']}"
        if r["ruangan"].lower() == ruangan.lower():
            pesan.append(f"Ruangan {r['ruangan']} sudah dipakai {kelas} pada {waktu}.")
        if r["id_dosen"] == id_dosen:
            pesan.append(f"Dosen {r['nama_dosen']} sudah mengajar {kelas} pada {waktu}.")
    return pesan


# ----------------------------------------------------------- jadwal mahasiswa
def get_student_sessions(cur, id_mahasiswa, id_tahun):
    """Seluruh sesi kuliah dari kelas yang sedang diambil mahasiswa pada tahun akademik tertentu."""
    cur.execute(
        """
        SELECT j.id_kelas, j.hari, j.jam_mulai, j.jam_selesai, j.ruangan, j.jenis_pertemuan,
               mk.kode_matkul, mk.nama_matkul, k.kode_kelas, u.nama_lengkap AS dosen
        FROM peserta_kelas pk
        JOIN kelas_kuliah k ON k.id_kelas = pk.id_kelas AND k.id_tahun = %s
        JOIN jadwal_kuliah j ON j.id_kelas = k.id_kelas
        JOIN mata_kuliah mk ON mk.id_matkul = k.id_matkul
        JOIN dosen d ON d.id_dosen = k.id_dosen
        JOIN users u ON u.id_user = d.id_user
        WHERE pk.id_mahasiswa = %s AND pk.status = 'aktif'
        ORDER BY FIELD(j.hari, 'Senin','Selasa','Rabu','Kamis','Jumat','Sabtu'), j.jam_mulai
        """,
        (id_tahun, id_mahasiswa),
    )
    return cur.fetchall()


def get_class_sessions(cur, id_kelas_list):
    """Sesi kuliah per kelas: {id_kelas: [sesi, ...]}."""
    if not id_kelas_list:
        return {}
    marks = ", ".join(["%s"] * len(id_kelas_list))
    cur.execute(
        f"SELECT id_kelas, hari, jam_mulai, jam_selesai, ruangan FROM jadwal_kuliah "
        f"WHERE id_kelas IN ({marks}) ORDER BY jam_mulai", list(id_kelas_list))
    hasil = {}
    for r in cur.fetchall():
        hasil.setdefault(r["id_kelas"], []).append(r)
    return hasil


def student_conflicts(taken_sessions, target_sessions):
    """Bandingkan sesi kelas target dengan sesi kelas yang sudah diambil.
    Aturan irisan sama dengan find_conflicts (jadwal berurutan tidak bentrok).
    Mengembalikan daftar pesan bentrok tanpa duplikat."""
    pesan = []
    for t in target_sessions:
        for o in taken_sessions:
            if o["hari"] == t["hari"] and o["jam_mulai"] < t["jam_selesai"] and o["jam_selesai"] > t["jam_mulai"]:
                teks = (f"Bentrok dengan {o['kode_matkul']} kelas {o['kode_kelas']} "
                        f"pada {o['hari']} {fmt_time(o['jam_mulai'])}-{fmt_time(o['jam_selesai'])}.")
                if teks not in pesan:
                    pesan.append(teks)
    return pesan
