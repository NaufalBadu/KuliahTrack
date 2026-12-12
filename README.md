# KuliahTrack

Sistem manajemen akademik berbasis web dengan tiga peran: **admin**, **dosen**, dan **mahasiswa**.
Dibangun dengan Flask, MySQL/MariaDB, dan Bootstrap 5.

## Status pengerjaan

| Tahap | Isi | Status |
|---|---|---|
| 1 | Skema database v2, login 3 role, RBAC, audit log, CLI admin, tes otomatis | selesai |
| 2 | Admin: akun, tahun akademik, katalog mata kuliah, kelas, jadwal | rencana |
| 3 | Mahasiswa: KRS mandiri dan jadwal resmi | rencana |
| 4 | Dosen: tugas, pengumpulan, penilaian | rencana |
| 5 | Matriks Eisenhower dan pengingat dari tugas dosen | rencana |
| 6 | Notifikasi, pengumuman, materi, grafik, ekspor | rencana |
| 7 | Tes tambahan, perbaikan keamanan, laporan | rencana |

## Fitur tahap 1

- Registrasi publik hanya untuk mahasiswa. Akun dosen dan admin dibuat admin.
- Kontrol akses berbasis role (`@role_required`), diperiksa dari database di setiap request.
- Hash password, token CSRF, cookie `HttpOnly` + `SameSite`, logout lewat POST.
- Pembatasan percobaan login (5 kali gagal, terkunci 15 menit) dan audit log.
- Dashboard terpisah untuk setiap role.
- 30 tes otomatis (pytest).

## Menjalankan di komputer lokal

Kebutuhan: Python 3.10+, MySQL atau MariaDB (misalnya dari XAMPP), dan Git.

```bash
# 1. Pasang dependensi
pip install -r requirements-dev.txt

# 2. Salin konfigurasi lalu isi (DB_USER, DB_PASSWORD, FLASK_SECRET_KEY)
copy .env.example .env          # Linux/Mac: cp .env.example .env

# 3. Buat database lalu impor skema
mysql -u root -e "CREATE DATABASE db_manajemen_kuliah CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
mysql -u root db_manajemen_kuliah < migrations/001_schema.sql
```

Di PowerShell tanda `<` tidak berfungsi. Buat database dan impor `migrations/001_schema.sql`
lewat tab **Import** di phpMyAdmin.

> `001_schema.sql` menghapus lalu membuat ulang semua tabel. Jangan dijalankan pada database yang datanya masih dipakai.

```bash
# 4. Buat akun
flask --app app create-admin    # admin sungguhan (diminta nama, email, password)
flask --app app seed-demo       # atau tiga akun demo (khusus pengembangan)

# 5. Jalankan
python app.py                   # buka http://127.0.0.1:5000
```

Akun demo (password `Demo12345`): `admin@kampus.test`, `dosen@kampus.test`, `mahasiswa@kampus.test`.

## Menjalankan tes

```bash
pytest
```

Tes memakai database terpisah (`db_kuliahtrack_test`, bisa diganti lewat `TEST_DB_NAME`) yang dibuat
otomatis, sehingga user database harus boleh menjalankan `CREATE DATABASE`.

## Struktur proyek

```
app.py              # pabrik aplikasi Flask, penanganan error
db.py               # koneksi dan transaksi database
security.py         # CSRF, RBAC, batas login, audit log
accounts.py         # pembuatan akun (dipakai registrasi, CLI, admin)
cli.py              # perintah create-admin dan seed-demo
blueprints/         # auth, admin, dosen, mahasiswa
migrations/         # skema SQL
templates/          # tampilan (base, auth, dashboard per role)
static/             # CSS dan JavaScript
tests/              # tes otomatis pytest
```

## Keamanan

- Isi `FLASK_SECRET_KEY` dengan nilai acak yang kuat di production:
  `python -c "import secrets; print(secrets.token_hex(32))"`
- Aktifkan `FLASK_COOKIE_SECURE=True` bila memakai HTTPS dan jangan menjalankan dengan `FLASK_DEBUG=True`.
- Jangan pernah meng-commit berkas `.env`.
