"""Riwayat satu semester untuk data contoh: pertemuan mingguan, tugas dan UTS yang sudah dinilai,
pengumuman bertanggal mundur, dan jawaban yang menunggu dinilai. Dipanggil dari isi_data().

Semua angka diturunkan dari judul dan urutan mahasiswa, jadi hasilnya sama setiap kali.
"""
import zlib
from datetime import timedelta

# Topik pertemuan 2 sampai 14 (pertemuan 1 adalah pengantar).
TOPIK = {
    "DFE301": "HTML Semantik;Dasar CSS;Box Model;Flexbox;CSS Grid;Desain Responsif;Review UTS;Tipografi dan Warna;Dasar JavaScript;Manipulasi DOM;Framework CSS;Aksesibilitas Web;Persiapan Proyek Akhir",
    "BD302": "Model Bisnis Digital;Value Proposition;Segmentasi Pasar;Business Model Canvas;Pemasaran Digital;Media Sosial untuk Bisnis;Review UTS;E-Commerce;Sistem Pembayaran Digital;Analitik Pelanggan;Startup dan Pendanaan;Etika dan Regulasi;Presentasi Ide Bisnis",
    "PAM303": "Lingkungan Pengembangan;Layout Antarmuka;Komponen Input;Navigasi Antar Layar;Daftar dan Adapter;Penyimpanan Lokal;Review UTS;Basis Data SQLite;Akses REST API;Notifikasi;Kamera dan Sensor;Pengujian Aplikasi;Publikasi Aplikasi",
    "PBD304": "Karakteristik Big Data;Sumber Data;Arsitektur Big Data;Hadoop;MapReduce;Basis Data NoSQL;Review UTS;Apache Spark;Pembersihan Data;Visualisasi Data;Analisis Prediktif;Keamanan dan Privasi Data;Studi Kasus",
    "AG305": "Akhlak dan Etika;Ilmu dalam Pandangan Agama;Kerukunan Umat Beragama;Tanggung Jawab Sosial;Etika Bekerja;Keluarga dan Masyarakat;Review UTS;Teknologi dan Moral;Kejujuran Akademik;Lingkungan Hidup;Toleransi;Kepemimpinan;Refleksi Akhir",
    "MWS306": "Protokol HTTP;Konsep Web Service;Format JSON;Arsitektur REST;Metode dan Kode Status;Desain Endpoint;Review UTS;Autentikasi;Token JWT;Penanganan Galat;Dokumentasi API;Versi API;Keamanan API",
    "MWS307": "Menyiapkan Server;Routing Dasar;Respons JSON;Koneksi Database;Endpoint Baca Data;Endpoint Tambah Data;Review UTS;Endpoint Ubah dan Hapus;Validasi Masukan;Login API;Uji dengan Postman;Konsumsi API di Mobile;Persiapan Proyek",
    "MP308": "Jenis Penelitian;Merumuskan Masalah;Studi Pustaka;Kerangka Pemikiran;Hipotesis;Metode Pengumpulan Data;Review UTS;Populasi dan Sampel;Instrumen Penelitian;Analisis Data;Penulisan Ilmiah;Sitasi dan Plagiarisme;Penyusunan Proposal",
}

# Judul tugas 1, tugas 2, dan tugas 3 tiap mata kuliah.
RIWAYAT = {
    "DFE301": ("Halaman Profil dengan HTML", "Tata Letak Flexbox dan Grid", "Formulir Interaktif"),
    "BD302": ("Profil Usaha Digital", "Business Model Canvas", "Rencana Pemasaran Digital"),
    "PAM303": ("Aplikasi Halo Dunia", "Layar Login", "Daftar Kontak"),
    "PBD304": ("Contoh Penerapan Big Data", "Latihan NoSQL", "Visualisasi Dataset"),
    "AG305": ("Refleksi Etika Mahasiswa", "Resume Kerukunan Beragama", "Diskusi Teknologi dan Moral"),
    "MWS306": ("Ringkasan Protokol HTTP", "Contoh Struktur JSON", "Rancangan Autentikasi"),
    "MWS307": ("Praktikum Routing", "Praktikum Database", "Praktikum Login API"),
    "MP308": ("Daftar Topik Penelitian", "Rumusan Masalah", "Tinjauan Pustaka"),
}

# (tenggat berapa hari yang lalu, bobot) untuk tugas 1, tugas 2, UTS, tugas 3
JADWAL_TUGAS = ((84, 1), (63, 1), (49, 3), (24, 1))

# Nilai mahasiswa utama (urut sama dengan JADWAL_TUGAS) untuk Desain Front End, agar contoh simulasi tetap.
NILAI_UTAMA_DFE = (84, 86, 80, 87)

PENGUMUMAN = (  # hari yang lalu, judul, isi
    (105, "Selamat Datang di Semester Ganjil", "Perkuliahan Semester Ganjil 2026/2027 dimulai minggu depan. Periksa jadwalmu."),
    (96, "Batas Akhir Pengisian KRS", "Pastikan seluruh mata kuliah sudah terdaftar pada KRS."),
    (58, "Jadwal Ujian Tengah Semester", "UTS dilaksanakan sesuai jadwal kelas masing-masing."),
    (38, "Nilai UTS Sudah Keluar", "Nilai UTS dapat dilihat pada menu Tugas."),
    (4, "Libur Natal dan Tahun Baru", "Perkuliahan diliburkan pada tanggal merah. Tenggat tugas tetap berlaku."),
)

# Tugas yang belum lewat tenggat tetapi sudah dikumpulkan sebagian mahasiswa (menunggu dinilai).
MENUNGGU_DINILAI = ("Landing Page Responsif", "Praktikum CRUD REST API", "Rangkuman Konsep 5V")


def _angka(*bagian):
    return zlib.crc32("|".join(map(str, bagian)).encode())


def _ada(cur, sql, *nilai):
    cur.execute(sql, nilai)
    baris = cur.fetchall()
    return baris[0] if baris else None


def _kumpul(cur, id_tugas, idm, waktu, status, nilai=None, id_dosen=None, dinilai_pada=None):
    feedback = None
    if nilai is not None:
        feedback = ("Sangat baik, pertahankan." if nilai >= 85 else
                    "Sudah baik, rapikan lagi penjelasannya." if nilai >= 72 else
                    "Masih perlu diperbaiki. Pelajari lagi materinya.")
    cur.execute("INSERT IGNORE INTO pengumpulan_tugas (id_tugas, id_mahasiswa, isi_jawaban, waktu_kumpul, status, nilai, feedback, "
                "dinilai_oleh, dinilai_pada) VALUES (%s, %s, 'Jawaban tugas terlampir.', %s, %s, %s, %s, %s, %s)",
                (id_tugas, idm, waktu, status, nilai, feedback, id_dosen if nilai is not None else None, dinilai_pada))


def _materi(cur, kode, id_kelas, sekarang):
    awal = (sekarang - timedelta(days=98)).replace(hour=8, minute=0, second=0, microsecond=0)
    cur.execute("UPDATE materi SET created_at = %s WHERE id_kelas = %s AND judul LIKE 'Pertemuan 1:%' AND created_at > %s",
                (awal, id_kelas, awal))
    for n, topik in enumerate(TOPIK[kode].split(";"), start=2):
        judul = f"Pertemuan {n}: {topik}"
        if not _ada(cur, "SELECT 1 FROM materi WHERE id_kelas = %s AND judul = %s", id_kelas, judul):
            cur.execute("INSERT INTO materi (id_kelas, judul, deskripsi, created_at) VALUES (%s, %s, %s, %s)",
                        (id_kelas, judul, f"Materi dan contoh pembahasan {topik}.", awal + timedelta(weeks=n - 1)))


def _tugas_lama(cur, kode, id_kelas, id_dosen, mahasiswa, sekarang):
    judul_tugas = RIWAYAT[kode]
    daftar = (f"Tugas 1: {judul_tugas[0]}", f"Tugas 2: {judul_tugas[1]}", "Ujian Tengah Semester", f"Tugas 3: {judul_tugas[2]}")
    for urutan, (judul, (lalu, bobot)) in enumerate(zip(daftar, JADWAL_TUGAS)):
        ada = _ada(cur, "SELECT id_tugas, tenggat_waktu FROM tugas WHERE id_kelas = %s AND judul = %s", id_kelas, judul)
        if ada:
            id_tugas, tenggat = ada["id_tugas"], ada["tenggat_waktu"]
        else:
            tenggat = (sekarang - timedelta(days=lalu)).replace(hour=23, minute=59, second=0, microsecond=0)
            cur.execute("INSERT INTO tugas (id_kelas, id_dosen, judul, deskripsi, tenggat_waktu, kepentingan, bobot, created_at) "
                        "VALUES (%s, %s, %s, %s, %s, 'Penting', %s, %s)",
                        (id_kelas, id_dosen, judul, f"Kerjakan {judul} sesuai arahan di kelas.", tenggat, bobot,
                         tenggat - timedelta(days=10)))
            id_tugas = cur.lastrowid
        for i, idm in enumerate(mahasiswa):
            acak = _angka(kode, urutan, i)
            if i and acak % 19 == 0:  # sesekali ada yang tidak mengumpulkan
                continue
            terlambat = bool(i) and acak % 11 == 0
            nilai = 66 + (i * 5) % 22 + acak % 12
            if i == 0:
                nilai = NILAI_UTAMA_DFE[urutan] if kode == "DFE301" else 78 + acak % 15
            _kumpul(cur, id_tugas, idm, tenggat + timedelta(hours=5) if terlambat else tenggat - timedelta(hours=4 + acak % 60),
                    "terlambat" if terlambat else "terkumpul", min(nilai, 100), id_dosen, tenggat + timedelta(days=3))


def isi_semester(cur, kelas, mahasiswa, user, sekarang):
    """kelas: {kode: (id_kelas, id_dosen)}; mahasiswa: daftar id_mahasiswa (yang pertama = akun utama)."""
    for kode, (id_kelas, id_dosen) in kelas.items():
        _materi(cur, kode, id_kelas, sekarang)
        _tugas_lama(cur, kode, id_kelas, id_dosen, mahasiswa, sekarang)

    for judul in MENUNGGU_DINILAI:
        t = _ada(cur, "SELECT t.id_tugas, t.tenggat_waktu FROM tugas t JOIN kelas_kuliah k ON k.id_kelas = t.id_kelas "
                      "WHERE t.judul = %s AND k.id_tahun = (SELECT id_tahun FROM tahun_akademik WHERE is_aktif = 1 LIMIT 1)", judul)
        if t and t["tenggat_waktu"] > sekarang:
            for i, idm in enumerate(mahasiswa[1:], start=1):  # akun utama dibiarkan agar bisa diperagakan
                if _angka(judul, i) % 2 == 0:
                    _kumpul(cur, t["id_tugas"], idm, sekarang - timedelta(hours=2 + i), "terkumpul")

    for lalu, judul, isi in PENGUMUMAN:
        if not _ada(cur, "SELECT 1 FROM pengumuman WHERE judul = %s", judul):
            cur.execute("INSERT INTO pengumuman (id_user, judul, isi, created_at) VALUES (%s, %s, %s, %s)",
                        (user["admin@kampus.test"], judul, isi, sekarang - timedelta(days=lalu)))

    id_user = user["mahasiswa@kampus.test"]
    if not _ada(cur, "SELECT 1 FROM notifikasi WHERE id_user = %s LIMIT 1", id_user):
        cur.execute("SELECT t.id_tugas, t.judul, p.dinilai_pada FROM pengumpulan_tugas p JOIN tugas t ON t.id_tugas = p.id_tugas "
                    "WHERE p.id_mahasiswa = %s AND p.nilai IS NOT NULL ORDER BY p.dinilai_pada DESC LIMIT 5", (mahasiswa[0],))
        for n, t in enumerate(cur.fetchall()):
            cur.execute("INSERT INTO notifikasi (id_user, pesan, url, dibaca, created_at) VALUES (%s, %s, %s, %s, %s)",
                        (id_user, f"Nilai tugas \"{t['judul']}\" sudah keluar.", f"/mahasiswa/tugas/{t['id_tugas']}",
                         int(n >= 2), t["dinilai_pada"]))
