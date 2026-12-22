"""Fungsi bantu yang dipakai beberapa halaman mahasiswa."""
from flask import abort, g

MAX_SKS = 24  # batas SKS yang boleh diambil dalam satu semester


def get_mahasiswa(cur):
    """Profil mahasiswa milik pengguna yang sedang login."""
    cur.execute("SELECT id_mahasiswa, nim FROM mahasiswa WHERE id_user = %s", (g.user["id_user"],))
    mhs = cur.fetchone()
    if not mhs:  # role mahasiswa tetapi profil belum ada (data tidak lengkap): tolak, jangan crash
        abort(403, description="Profil mahasiswa untuk akun ini belum lengkap. Hubungi admin.")
    return mhs


def get_tahun_aktif(cur):
    cur.execute("SELECT id_tahun, nama, semester FROM tahun_akademik WHERE is_aktif = 1 LIMIT 1")
    return cur.fetchone()
