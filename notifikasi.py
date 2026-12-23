"""Notifikasi di dalam aplikasi. Kegagalan mengirim tidak boleh merusak aksi utama."""
import logging

from db import get_db_cursor

log = logging.getLogger(__name__)


def _simpan(cur, id_users, pesan, url):
    if id_users:
        cur.executemany("INSERT INTO notifikasi (id_user, pesan, url) VALUES (%s, %s, %s)",
                        [(u, pesan[:255], url) for u in id_users])


def kirim_ke_kelas(id_kelas, pesan, url):
    """Kirim ke semua mahasiswa aktif di satu kelas."""
    try:
        with get_db_cursor() as (_, cur):
            cur.execute(
                "SELECT m.id_user FROM peserta_kelas pk JOIN mahasiswa m ON m.id_mahasiswa = pk.id_mahasiswa "
                "WHERE pk.id_kelas = %s AND pk.status = 'aktif'", (id_kelas,))
            _simpan(cur, [r["id_user"] for r in cur.fetchall()], pesan, url)
    except Exception:  # noqa: BLE001
        log.exception("Gagal mengirim notifikasi kelas")


def kirim_ke_admin(pesan, url):
    try:
        with get_db_cursor() as (_, cur):
            cur.execute("SELECT id_user FROM users WHERE role = 'admin' AND status = 'aktif'")
            _simpan(cur, [r["id_user"] for r in cur.fetchall()], pesan, url)
    except Exception:  # noqa: BLE001
        log.exception("Gagal mengirim notifikasi admin")


def kirim_ke_mahasiswa(id_mahasiswa, pesan, url):
    try:
        with get_db_cursor() as (_, cur):
            cur.execute("SELECT id_user FROM mahasiswa WHERE id_mahasiswa = %s", (id_mahasiswa,))
            _simpan(cur, [r["id_user"] for r in cur.fetchall()], pesan, url)
    except Exception:  # noqa: BLE001
        log.exception("Gagal mengirim notifikasi")


def kirim_ke_semua(pesan, url, kecuali):
    """Pengumuman umum: semua akun aktif selain pembuatnya."""
    try:
        with get_db_cursor() as (_, cur):
            cur.execute("SELECT id_user FROM users WHERE status = 'aktif' AND id_user <> %s", (kecuali,))
            _simpan(cur, [r["id_user"] for r in cur.fetchall()], pesan, url)
    except Exception:  # noqa: BLE001
        log.exception("Gagal mengirim notifikasi umum")
