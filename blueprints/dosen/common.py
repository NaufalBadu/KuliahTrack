"""Pengambilan data milik dosen yang sedang login. Data kelas dosen lain dijawab 404."""
from flask import abort, g


def get_dosen(cur):
    cur.execute("SELECT id_dosen FROM dosen WHERE id_user = %s", (g.user["id_user"],))
    dosen = cur.fetchone()
    if not dosen:  # role dosen tetapi profil belum ada (data tidak lengkap): tolak, jangan crash
        abort(403, description="Profil dosen untuk akun ini belum lengkap. Hubungi admin.")
    return dosen


def get_kelas_milik(cur, id_kelas, id_dosen):
    cur.execute(
        """
        SELECT k.id_kelas, k.id_tahun, k.kode_kelas, k.kapasitas, mk.kode_matkul, mk.nama_matkul, mk.sks,
               t.nama AS tahun, t.semester, t.is_aktif,
               (SELECT COUNT(*) FROM peserta_kelas pk WHERE pk.id_kelas = k.id_kelas AND pk.status = 'aktif') AS peserta
        FROM kelas_kuliah k
        JOIN mata_kuliah mk ON mk.id_matkul = k.id_matkul
        JOIN tahun_akademik t ON t.id_tahun = k.id_tahun
        WHERE k.id_kelas = %s AND k.id_dosen = %s
        """, (id_kelas, id_dosen))
    kelas = cur.fetchone()
    if not kelas:
        abort(404)
    return kelas


def get_tugas_milik(cur, id_tugas, id_dosen):
    cur.execute(
        """
        SELECT t.id_tugas, t.id_kelas, t.judul, t.deskripsi, t.tenggat_waktu, t.kepentingan, t.bobot, t.lampiran, t.created_at,
               k.kode_kelas, mk.kode_matkul, mk.nama_matkul
        FROM tugas t
        JOIN kelas_kuliah k ON k.id_kelas = t.id_kelas
        JOIN mata_kuliah mk ON mk.id_matkul = k.id_matkul
        WHERE t.id_tugas = %s AND k.id_dosen = %s
        """, (id_tugas, id_dosen))
    tugas = cur.fetchone()
    if not tugas:
        abort(404)
    return tugas
