"""Koneksi database dengan connection pooling. Konfigurasi dibaca dari environment setiap kali dipakai,
sehingga mudah diganti saat pengujian (DB_NAME=db_kuliahtrack_test)."""
import os
import threading
from contextlib import contextmanager

import mysql.connector
from mysql.connector import pooling

_POOL_LOCK = threading.Lock()
_POOLS = {}


def db_config():
    return {
        "host": os.environ.get("DB_HOST", "localhost"),
        "port": int(os.environ.get("DB_PORT", 3306)),
        "user": os.environ.get("DB_USER", "root"),
        "password": os.environ.get("DB_PASSWORD", ""),
        "database": os.environ.get("DB_NAME", "db_manajemen_kuliah"),
        "charset": "utf8mb4",
    }


def _get_pool(cfg):
    key = tuple(sorted(cfg.items()))
    pool = _POOLS.get(key)
    if pool is None:
        with _POOL_LOCK:
            pool = _POOLS.get(key)
            if pool is None:
                pool_size = max(1, min(32, int(os.environ.get("DB_POOL_SIZE", 5))))
                pool = pooling.MySQLConnectionPool(pool_name=f"kt_pool_{len(_POOLS) + 1}", pool_size=pool_size, **cfg)
                _POOLS[key] = pool
    return pool


def get_db_connection():
    cfg = db_config()
    if os.environ.get("DB_DISABLE_POOL", "").lower() == "true":
        return mysql.connector.connect(**cfg)
    return _get_pool(cfg).get_connection()


@contextmanager
def get_db_cursor(dictionary=True):
    """Commit otomatis bila sukses, rollback bila ada error, koneksi selalu dikembalikan/ditutup."""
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
