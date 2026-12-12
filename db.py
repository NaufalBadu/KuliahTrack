"""Koneksi database. Konfigurasi dibaca dari environment setiap kali dipakai,
sehingga mudah diganti saat pengujian (DB_NAME=db_kuliahtrack_test)."""
import os
from contextlib import contextmanager

import mysql.connector


def db_config():
    return {
        "host": os.environ.get("DB_HOST", "localhost"),
        "port": int(os.environ.get("DB_PORT", 3306)),
        "user": os.environ.get("DB_USER", "root"),
        "password": os.environ.get("DB_PASSWORD", ""),
        "database": os.environ.get("DB_NAME", "db_manajemen_kuliah"),
        "charset": "utf8mb4",
    }


def get_db_connection():
    return mysql.connector.connect(**db_config())


@contextmanager
def get_db_cursor(dictionary=True):
    """Commit otomatis bila sukses, rollback bila ada error, koneksi selalu ditutup."""
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=dictionary)
    try:
        yield conn, cursor
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()
