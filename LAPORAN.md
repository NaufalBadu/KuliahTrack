# Laporan Tahap 7: Pengujian dan Keamanan KuliahTrack

## 1. Ringkasan sistem
KuliahTrack adalah sistem manajemen akademik berbasis web (Flask, MySQL/MariaDB, Bootstrap 5)
dengan tiga peran: admin, dosen, dan mahasiswa. Fiturnya meliputi pengelolaan akun dan kelas,
KRS dan jadwal, tugas dan penilaian, matriks prioritas Eisenhower, pengumuman, materi,
notifikasi, grafik, dan ekspor CSV.

## 2. Pengujian
Pengujian otomatis memakai pytest pada database MariaDB 10.11 terpisah.

| Kondisi | Jumlah tes | Lolos |
|---|---|---|
| Sebelum tahap 7 | 213 | 212 |
| Sesudah tahap 7 | 239 | 239 |

Satu kegagalan awal terjadi karena tes masih mengharapkan 13 tabel, padahal sejak tahap 6
ada 16 tabel. Tes baru (`tests/test_tahap7.py`) mencakup aturan prioritas dan pengingat,
catatan pribadi (termasuk akses antar-mahasiswa), dan perbaikan keamanan di bawah.

## 3. Temuan keamanan yang diperbaiki

| No | Temuan | Tingkat (penilaian penulis) | Perbaikan |
|---|---|---|---|
| 1 | Stored XSS: nama pengguna disisipkan ke JavaScript dialog konfirmasi. Pendaftar publik dapat menjalankan skrip di browser admin. | Tinggi | Teks dikodekan dengan filter `tojson` |
| 2 | Sesi lama tetap berlaku setelah password direset | Sedang | Sesi menyimpan sidik hash password |
| 3 | Pengguna tidak bisa mengganti password sementara dari admin | Sedang | Halaman Ganti Password (klik nama di navbar) |
| 4 | Pengalihan ke situs lain lewat header `Referer` | Rendah | Hanya alamat pada situs yang sama |
| 5 | Halaman dapat dibingkai situs lain (clickjacking) | Sedang | `X-Frame-Options`, CSP `frame-ancestors`, `Referrer-Policy`, `no-store` |
| 6 | Lama respons login membedakan email terdaftar dan tidak | Rendah | Hash tetap diperiksa untuk email tidak terdaftar |
| 7 | Token CSRF atau ID kelas berisi karakter non-ASCII memicu galat 500 | Rendah | Validasi diperbaiki |

Juga dirapikan: `blueprints/dosen.py` (tidak terpakai karena tertutup folder `blueprints/dosen/`)
dihapus, dan fungsi pengaman CSV yang dobel disatukan.

## 4. Keterbatasan yang diketahui
- Pembatasan percobaan login disimpan di memori: hilang saat server dimulai ulang.
- Registrasi belum dibatasi lajunya dan memberi tahu bila email sudah terdaftar.
- Berkas dari CDN (Bootstrap, Chart.js) belum memakai Subresource Integrity.
- CSP belum membatasi sumber skrip karena masih ada skrip sebaris.
- Dosen yang menilai bersamaan dengan mahasiswa memperbarui jawaban belum ditangani dengan kunci baris.
- Tampilan di browser belum diuji secara manual pada tahap ini.

## 5. Saran pengembangan
Pasang SRI, pindahkan skrip sebaris ke berkas terpisah lalu perketat CSP, dan simpan
pembatasan login di database.
