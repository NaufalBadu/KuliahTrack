import itertools
import os
import re
from pathlib import Path

import mysql.connector
import pytest
from dotenv import load_dotenv

load_dotenv()

# Pengujian memakai database terpisah agar data asli tidak tersentuh.
TEST_DB = os.environ.get("TEST_DB_NAME", "db_kuliahtrack_test")
os.environ["DB_NAME"] = TEST_DB
os.environ.setdefault("FLASK_SECRET_KEY", "kunci-rahasia-khusus-pengujian-1234567890")

_nim_counter = itertools.count(1)
MIGRATIONS = Path(__file__).resolve().parent.parent / "migrations"
TABLES = ["permintaan_reset", "jam_belajar", "langkah_tugas", "percobaan", "notifikasi", "materi", "pengumuman", "audit_log", "tugas_pribadi", "prioritas_tugas_mahasiswa", "pengumpulan_tugas", "tugas",
          "jadwal_kuliah", "peserta_kelas", "kelas_kuliah", "mata_kuliah", "tahun_akademik",
          "dosen", "mahasiswa", "users"]


def _conn(database=None):
    return mysql.connector.connect(
        host=os.environ.get("DB_HOST", "localhost"),
        port=int(os.environ.get("DB_PORT", 3306)),
        user=os.environ.get("DB_USER", "root"),
        password=os.environ.get("DB_PASSWORD", ""),
        database=database,
        charset="utf8mb4",
    )


@pytest.fixture(scope="session", autouse=True)
def setup_database():
    conn = _conn()
    cur = conn.cursor()
    cur.execute(f"CREATE DATABASE IF NOT EXISTS `{TEST_DB}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
    cur.close()
    conn.close()

    conn = _conn(TEST_DB)
    cur = conn.cursor()
    from cli import jalankan_sql
    for berkas in sorted(MIGRATIONS.glob("*.sql")):
        jalankan_sql(cur, berkas)
    conn.commit()
    cur.close()
    conn.close()


@pytest.fixture(autouse=True)
def clean_tables(setup_database):
    conn = _conn(TEST_DB)
    cur = conn.cursor()
    cur.execute("SET FOREIGN_KEY_CHECKS = 0")
    for t in TABLES:
        cur.execute(f"TRUNCATE TABLE {t}")
    cur.execute("SET FOREIGN_KEY_CHECKS = 1")
    conn.commit()
    cur.close()
    conn.close()


@pytest.fixture
def app(tmp_path):
    from app import create_app
    # Berkas unggahan selama tes disimpan di folder sementara dan otomatis dibuang.
    return create_app({"TESTING": True, "UPLOAD_DIR": str(tmp_path / "uploads")})


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def db():
    """Koneksi langsung untuk menyiapkan atau memeriksa data."""
    conn = _conn(TEST_DB)
    conn.autocommit = True  # perubahan langsung terlihat oleh aplikasi
    cur = conn.cursor(dictionary=True)
    yield cur
    cur.close()
    conn.close()


def csrf_token(client, path="/login"):
    html = client.get(path).get_data(as_text=True)
    return re.search(r'name="csrf-token" content="([0-9a-f]+)"', html).group(1)


def post(client, path, data=None, token_path="/login", **kw):
    data = dict(data or {})
    data["csrf_token"] = csrf_token(client, token_path)
    return client.post(path, data=data, **kw)


def make_user(db, role, email, password="Rahasia123", nama=None, status="aktif", **extra):
    """Buat akun langsung lewat modul accounts."""
    from accounts import create_user
    from db import get_db_cursor
    with get_db_cursor() as (_, cur):
        uid = create_user(cur, role=role, nama_lengkap=nama or f"{role.title()} Uji", email=email,
                          password=password, nim=extra.get("nim", "5240" + str(next(_nim_counter)).zfill(6)),
                          nidn=extra.get("nidn"))
        if status != "aktif":
            cur.execute("UPDATE users SET status = %s WHERE id_user = %s", (status, uid))
    return uid


def login(client, email, password="Rahasia123"):
    return post(client, "/login", {"email": email, "password": password})
