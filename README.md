# KuliahTrack

Sistem manajemen akademik berbasis web dengan tiga peran: **admin**, **dosen**, dan **mahasiswa**.
Dibangun dengan Flask, MySQL/MariaDB, dan Bootstrap 5.

## Status pengerjaan

| Tahap | Isi | Status |
|---|---|---|
| 1 | Skema database v2, login 3 role, RBAC, audit log, CLI admin, tes otomatis | selesai |
| 2 | Admin: akun, tahun akademik, katalog mata kuliah, kelas, jadwal + deteksi bentrok | selesai |
| 3 | Mahasiswa: KRS mandiri dan jadwal resmi | selesai |
| 4 | Dosen: tugas, pengumpulan, penilaian, rekap nilai | selesai |
| 5 | Matriks Eisenhower, prioritas pribadi, catatan pribadi, dan pengingat | selesai |
| 6 | Notifikasi, pengumuman, materi, grafik, ekspor | selesai |
| 7 | Tes tambahan, perbaikan keamanan, laporan ([LAPORAN.md](LAPORAN.md)) | selesai |
| 8 | Penyelesaian keterbatasan tahap 7 dan perbaikan tampilan | selesai |
| 9 | Kerjakan Sekarang, Radar Beban 4 minggu, bobot tugas | selesai |
| 10 | Cek Tabrakan untuk dosen, Pecah Tugas | selesai |
| 11 | Pengingat di laptop: notifikasi browser dan ekspor kalender | selesai |
| 12 | Rencana Belajar Otomatis | selesai |
| 13 | Tugas terlewat di rekap, rata-rata per semester, lupa password | selesai |
| 14 | Simulasi Nilai dan Mode Fokus | selesai |

## Fitur tahap 1

- Registrasi publik hanya untuk mahasiswa. Akun dosen dan admin dibuat admin.
- Kontrol akses berbasis role (`@role_required`), diperiksa dari database di setiap request.
- Hash password, token CSRF, cookie `HttpOnly` + `SameSite`, logout lewat POST.
- Pembatasan percobaan login (5 kali gagal, terkunci 15 menit) dan audit log.
- Dashboard terpisah untuk setiap role.
- 30 tes otomatis untuk autentikasi dan RBAC.

## Fitur tahap 2 (admin)

- **Pengguna**: tambah admin/dosen/mahasiswa, ubah data, aktif/nonaktifkan, reset password (password sementara ditampilkan sekali). Akun tidak dihapus dan role tidak dapat diubah.
- **Tahun akademik**: hanya satu yang aktif pada satu waktu.
- **Katalog mata kuliah**: kode unik, SKS 1-12, pencarian dan halaman bernomor.
- **Kelas**: satu mata kuliah pada satu semester oleh satu dosen, dengan kapasitas dan kode kelas.
- **Jadwal kelas**: deteksi bentrok **ruangan** dan **dosen** pada tahun akademik yang sama. Jadwal berurutan (selesai 10:00, mulai 10:00) tidak dianggap bentrok.
- Aturan penghapusan: mata kuliah, tahun akademik, dan kelas yang sudah dipakai tidak dapat dihapus.
- Semua aksi admin tercatat di audit log.

## Fitur tahap 3 (mahasiswa)

- **KRS mandiri**: mahasiswa mengambil dan membatalkan kelas pada tahun akademik aktif.
- Aturan yang diperiksa saat mengambil kelas: kapasitas, batas 24 SKS per semester, satu mata kuliah hanya satu kelas, dan **bentrok jadwal** dengan kelas yang sudah diambil. Kelas yang tidak bisa diambil ditandai beserta alasannya sebelum diklik.
- Rebutan kursi aman: pengambilan kelas memakai kunci baris dan `READ COMMITTED`, diuji dengan 10 permintaan serentak.
- Kelas yang sudah ada tugas terkumpul tidak dapat dibatalkan.
- **Jadwal mingguan** per hari dan **dashboard** berisi total SKS serta jadwal hari ini.
- Admin melihat daftar peserta di halaman detail kelas.
- Perintah `flask --app app init-db` membuat seluruh tabel (menggantikan impor manual).
- Halaman galat database menampilkan kode galat MySQL agar mudah dilacak.

## Fitur tahap 4 (dosen dan tugas)

- **Dosen**: melihat kelas yang diampu beserta peserta, jadwal, dan daftar tugas.
- **Tugas**: dosen membuat, mengubah, dan menghapus tugas (judul, instruksi, tenggat, kepentingan, lampiran). Tugas yang sudah memiliki pengumpulan tidak dapat dihapus.
- **Mahasiswa mengumpulkan** jawaban berupa teks dan/atau berkas. Pengumpulan setelah tenggat diterima dan ditandai terlambat. Jawaban dapat diperbarui sampai dinilai, setelah itu terkunci.
- **Penilaian**: nilai 0-100 (maksimal 2 desimal, koma atau titik) dan feedback. Dosen melihat status setiap mahasiswa (belum, terkumpul, terlambat, dinilai).
- **Rekap nilai** per kelas dalam bentuk tabel dan unduhan CSV (aman dari formula injection di Excel).
- **Dashboard** dosen (antrean yang perlu dinilai) dan mahasiswa (tugas mendekati tenggat).
- **Keamanan berkas**: disimpan di luar `static/` dengan nama acak, hanya ekstensi tertentu (`.pdf .docx .zip .png .jpg` dan sejenisnya) dan isinya dicocokkan dengan ekstensi, batas 10 MB, pengunduhan lewat route yang memeriksa hak akses. Folder dapat diubah lewat `KT_UPLOAD_DIR`.
- Total 208 tes otomatis, termasuk uji akses antar-dosen, antar-mahasiswa, dan berkas berbahaya.

## Fitur tahap 5 (prioritas dan pengingat mahasiswa)

- **Matriks Prioritas (Eisenhower)** menggabungkan tugas dosen yang belum dikumpulkan dan catatan pribadi ke empat kuadran: Mendesak dan Penting, Penting, Mendesak, Tidak Mendesak.
- Tugas dosen masuk kuadran **otomatis** (penting = ditandai Penting oleh dosen, mendesak = tenggat dalam 72 jam), dan dapat diganti sendiri tanpa mengubah tenggat resmi.
- **Pengingat pribadi** per tugas dosen (tidak boleh melewati tenggat), serta pengingat otomatis untuk tenggat 3 hari ke depan atau yang sudah terlewat.
- **Catatan tugas pribadi**: tambah, ubah, hapus, ubah status, dan prioritas. Hanya terlihat oleh pemiliknya.
- Kartu **Pengingat** di dashboard dan lencana jumlah pengingat di menu Prioritas.
- Modul tahap 5 diuji di `tests/test_tahap7.py`.

## Fitur tahap 9

- **Kerjakan Sekarang**: satu tugas yang disarankan beserta alasannya. Urutannya: kuadran (mendesak didahulukan),
  yang masih bisa tepat waktu, tenggat terdekat, lalu bobot terbesar.
- **Radar Beban 4 Minggu**: jumlah tugas belum selesai per minggu; 3 atau lebih ditandai padat.
- **Bobot tugas** (1-100, bawaan 1): rata-rata nilai dihitung berbobot dari tugas yang sudah dinilai.

## Fitur tahap 10

- **Cek Tabrakan** (dosen): saat memilih tenggat, muncul jumlah mahasiswa kelas itu yang sudah punya tugas lain di hari
  tersebut atau akan mengalami minggu padat, beserta saran tanggal yang lebih ringan (maksimal geser 3 hari).
  Hanya angka gabungan dari tugas dosen yang belum dikumpulkan; catatan pribadi mahasiswa tidak dibaca.
- **Pecah Tugas** (mahasiswa): maksimal 20 langkah per tugas atau catatan, dengan estimasi jam dan progres.

## Fitur tahap 11: pengingat di laptop

- **Notifikasi browser** (dashboard mahasiswa, tombol Aktifkan Pengingat): H-1, 3 jam sebelum tenggat, dan pada waktu
  pengingat buatan sendiri. Perlu satu tab KuliahTrack terbuka dan server berjalan. Buka lewat `127.0.0.1` atau
  `localhost`; lewat alamat IP biasa browser menolak notifikasi.
- **Tambahkan ke Kalender**: berkas `.ics` berisi tenggat yang belum lewat. Sebagian aplikasi (termasuk Google Calendar)
  dapat mengabaikan alarm di dalam berkas. Buat kalender terpisah bernama "KuliahTrack", atur notifikasi bawaannya
  (1 hari dan 3 jam), lalu impor berkas ke kalender itu.

## Fitur tahap 12: Rencana Belajar Otomatis

Menu **Rencana** menaruh langkah Pecah Tugas yang belum selesai ke jam belajarmu (bawaan 19.00-22.00) di luar jadwal
kuliah. Tenggat terdekat didahulukan, satu sesi 30 menit sampai 2 jam dengan jeda 15 menit (sisa langkah yang lebih
pendek boleh kurang dari 30 menit), dan tidak ada sesi sesudah tenggat. Tugas yang waktunya tidak cukup diberi
peringatan. Tugas tanpa langkah tidak dijadwalkan.

## Fitur tahap 13

- **Rekap nilai**: pilihan menghitung tugas yang tidak dikumpulkan dan sudah lewat tenggat sebagai 0 (hanya tampilan dan CSV).
- **Rata-rata nilai** mahasiswa dihitung per semester.
- **Lupa password**: permintaan dikirim dari halaman masuk, admin memprosesnya di menu Pengguna. Tanpa email.
  Bila satu-satunya admin lupa password, buat admin baru dengan `flask --app app create-admin`.

## Fitur tahap 14

- **Simulasi Nilai** (menu Tugas atau Dashboard mahasiswa): isi target rata-rata per mata kuliah untuk melihat nilai
  minimal yang dibutuhkan pada tugas yang belum dinilai, atau keterangan bila target tidak mungkin. Hanya menghitung
  tugas yang sudah dibuat dosen.
- **Mode Fokus**: timer per langkah Pecah Tugas. Waktu disimpan di server sehingga tidak hilang saat halaman dimuat
  ulang, hanya satu timer yang berjalan, dan satu sesi dihitung paling lama 3 jam.

## Menjalankan di komputer lokal

Kebutuhan: Python 3.10+, MySQL atau MariaDB (misalnya dari XAMPP), dan Git.

```bash
# 1. Pasang dependensi
pip install -r requirements-dev.txt

# 2. Salin konfigurasi lalu isi (DB_USER, DB_PASSWORD, FLASK_SECRET_KEY)
copy .env.example .env          # Linux/Mac: cp .env.example .env

# 3. Buat database kosong (lewat HeidiSQL/phpMyAdmin atau perintah ini), lalu buat semua tabel
mysql -u root -e "CREATE DATABASE db_manajemen_kuliah CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
flask --app app init-db
```

Di Windows gunakan `py -m flask --app app init-db`. Perintah ini membaca `seluruh file migrations/*.sql (001–009)`
dan tidak memerlukan tanda `<`.

> `001_schema.sql` menghapus lalu membuat ulang semua tabel. Jangan dijalankan pada database yang datanya masih dipakai.

```bash
# 4. Buat akun
flask --app app create-admin    # admin sungguhan (diminta nama, email, password)
flask --app app seed-demo       # atau tiga akun demo (khusus pengembangan)

# 5. Jalankan
python app.py                   # buka http://127.0.0.1:5000
```

Akun demo (password `Demo12345`): `admin@kampus.test`, `dosen@kampus.test`, `mahasiswa@kampus.test`.

## Mengisi data contoh

```bash
flask --app app isi-data
```

Mengisi 8 mata kuliah (20 SKS, 8 dosen, 20 mahasiswa) beserta jadwal, materi, tugas, dan nilai seakan satu semester sudah berjalan, serta mengganti nama akun bawaan lama.
Tidak menghapus data dan aman dijalankan berulang. Password akun baru: `Demo12345`.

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
utils.py            # paginasi, pembersihan input, format jam
scheduling.py       # deteksi bentrok jadwal (ruangan, dosen, mahasiswa)
uploads.py          # penyimpanan dan pengunduhan berkas yang aman
security.py         # CSRF, RBAC, batas login, audit log
accounts.py         # pembuatan akun (dipakai registrasi, CLI, admin)
cli.py              # perintah create-admin dan seed-demo
blueprints/         # auth, serta paket admin/, dosen/, dan mahasiswa/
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

## Upgrade database lama

Database yang sudah berisi data cukup dijalankan `flask --app app upgrade-db` (hanya menambah tabel dan kolom).
Wajib dijalankan setelah mengambil tahap 8, 9, 10, 12, 13, 14, atau pembaruan menu samping dan foto.
