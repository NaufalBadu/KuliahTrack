# Laporan Pengujian dan Keamanan KuliahTrack (Tahap 7 dan 8)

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
| Sesudah tahap 8 | 244 | 244 |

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

## 4. Penyelesaian keterbatasan (tahap 8)

| Keterbatasan tahap 7 | Status | Penyelesaian |
|---|---|---|
| Batas percobaan login hilang saat server dimulai ulang | Selesai | Disimpan di tabel `percobaan` |
| Registrasi belum dibatasi lajunya | Selesai | Maksimal 10 pengiriman per jam per alamat IP |
| Registrasi memberi tahu bila email sudah terdaftar | Belum | Lihat bagian 5 |
| Berkas CDN belum memakai Subresource Integrity | Selesai | Hash SHA-384 pada 4 berkas CDN |
| CSP belum membatasi sumber skrip | Selesai | Skrip sebaris dipindah ke berkas; `script-src` hanya situs sendiri dan 2 berkas CDN |
| Penilaian bersamaan dengan pembaruan jawaban | Selesai | Kunci baris; nilai ditolak bila jawaban berubah sejak halaman dibuka |
| Tampilan belum diuji di browser | Selesai (otomatis) | Chromium pada lebar 1280 px dan 375 px untuk ketiga peran |

Uji tampilan menemukan dua cacat yang juga diperbaiki: ikon menu di HP nyaris tak terlihat pada
tema gelap, serta susunan formulir Pengumuman dan Materi yang berantakan.

## 5. Keterbatasan yang masih ada
- Registrasi masih memberi tahu bila email atau NIM sudah terdaftar. Menutupnya memerlukan verifikasi
  lewat email (server SMTP), yang belum ada. Pembatasan laju hanya memperlambat penebakan.
- Batas per alamat IP berlaku bersama untuk satu jaringan (misalnya Wi-Fi kampus). Di belakang reverse
  proxy, alamat IP asli perlu dikonfigurasi (`ProxyFix`).
- Permintaan yang benar-benar serentak masih bisa sedikit melampaui batas percobaan.
- CSP belum membatasi sumber gaya (`style-src`).
- Uji browser memakai salinan berkas CDN dari paket npm versi yang sama, karena CDN tidak dapat diakses
  dari lingkungan uji. Setelah dipasang, pastikan tampilan dan grafik termuat normal.
- Belum diuji di HP asli maupun browser selain Chromium.

## 6. Cara memperbarui instalasi lama
Jalankan `flask --app app upgrade-db` sebelum menjalankan aplikasi. Perintah ini hanya menambah tabel.
Tanpa tabel `percobaan`, login dan registrasi akan gagal.
