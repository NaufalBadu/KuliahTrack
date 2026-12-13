"""Pembuatan akun. Dipakai oleh registrasi, perintah CLI, dan (nanti) modul admin."""
from werkzeug.security import generate_password_hash

from security import EMAIL_REGEX, MIN_PASSWORD, NIDN_REGEX, NIM_REGEX, ROLES


class AccountError(ValueError):
    """Data akun tidak valid atau sudah dipakai."""


def email_exists(cursor, email):
    cursor.execute("SELECT 1 FROM users WHERE email = %s", (email,))
    return cursor.fetchone() is not None


def nim_exists(cursor, nim):
    cursor.execute("SELECT 1 FROM mahasiswa WHERE nim = %s", (nim,))
    return cursor.fetchone() is not None


def nidn_exists(cursor, nidn):
    cursor.execute("SELECT 1 FROM dosen WHERE nidn = %s", (nidn,))
    return cursor.fetchone() is not None


def create_user(cursor, *, role, nama_lengkap, email, password,
                nim=None, nidn=None, prodi=None, angkatan=None):
    """Membuat akun beserta profilnya. Dipanggil di dalam transaksi milik pemanggil.
    Mengembalikan id_user. Melempar AccountError bila data tidak valid."""
    nama_lengkap = (nama_lengkap or "").strip()
    email = (email or "").strip().lower()

    prodi = (prodi or "").strip() or None

    if role not in ROLES:
        raise AccountError("Role tidak valid.")
    if not nama_lengkap or not email or not password:
        raise AccountError("Nama, email, dan password wajib diisi.")
    if len(nama_lengkap) > 100:
        raise AccountError("Nama lengkap maksimal 100 karakter.")
    if len(email) > 120:
        raise AccountError("Email maksimal 120 karakter.")
    if prodi and len(prodi) > 100:
        raise AccountError("Program studi maksimal 100 karakter.")
    if angkatan is not None and not 2000 <= angkatan <= 2100:
        raise AccountError("Angkatan harus berupa tahun antara 2000 dan 2100.")
    if not EMAIL_REGEX.match(email):
        raise AccountError("Format alamat email tidak valid.")
    if len(password) < MIN_PASSWORD:
        raise AccountError(f"Password minimal harus terdiri dari {MIN_PASSWORD} karakter.")
    if email_exists(cursor, email):
        raise AccountError("Email sudah terdaftar. Gunakan email lain.")

    if role == "mahasiswa":
        nim = (nim or "").strip()
        if not nim:
            raise AccountError("NIM wajib diisi untuk mahasiswa.")
        if not NIM_REGEX.match(nim):
            raise AccountError("NIM harus berupa angka (5-20 digit).")
        if nim_exists(cursor, nim):
            raise AccountError("NIM sudah terdaftar.")
    if role == "dosen":
        nidn = (nidn or "").strip() or None
        if nidn and not NIDN_REGEX.match(nidn):
            raise AccountError("NIDN harus berupa angka (5-20 digit).")
        if nidn and nidn_exists(cursor, nidn):
            raise AccountError("NIDN sudah terdaftar.")

    cursor.execute(
        "INSERT INTO users (nama_lengkap, email, password, role) VALUES (%s, %s, %s, %s)",
        (nama_lengkap, email, generate_password_hash(password), role),
    )
    id_user = cursor.lastrowid

    if role == "mahasiswa":
        cursor.execute(
            "INSERT INTO mahasiswa (id_user, nim, prodi, angkatan) VALUES (%s, %s, %s, %s)",
            (id_user, nim, prodi, angkatan),
        )
    elif role == "dosen":
        cursor.execute(
            "INSERT INTO dosen (id_user, nidn, prodi) VALUES (%s, %s, %s)",
            (id_user, nidn, prodi),
        )
    return id_user
