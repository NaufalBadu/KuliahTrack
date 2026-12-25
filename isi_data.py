"""Data contoh untuk mencoba dan mempresentasikan KuliahTrack: flask --app app isi-data

Aman dijalankan berulang: yang sudah ada dilewati, tidak ada data yang dihapus.
Tenggat dihitung dari hari perintah dijalankan.
"""
from datetime import datetime, timedelta

from accounts import create_user
from semester_contoh import isi_semester

# Nama akun bawaan lama diganti; nama yang sudah kamu ubah sendiri tidak disentuh.
NAMA_LAMA = ("Admin Demo", "Dosen Demo", "Mahasiswa Demo")

AKUN_UTAMA = [
    dict(role="admin", nama_lengkap="Admin Akademik", email="admin@kampus.test"),
    dict(role="dosen", nama_lengkap="Budi Santoso, M.Kom.", email="dosen@kampus.test", nidn="0012345678", prodi="Informatika"),
    dict(role="mahasiswa", nama_lengkap="Rizky Pratama", email="mahasiswa@kampus.test", nim="5240000001", prodi="Informatika", angkatan=2024),
]

_DOSEN = [
    ("Siti Rahmawati, M.T.", "siti"), ("Andi Wijaya, M.Cs.", "andi"), ("Ahmad Fauzi, M.Ag.", "ahmad"),
    ("Maya Anggraini, M.Kom.", "maya"), ("Hendra Gunawan, M.T.", "hendra"), ("Rina Kartika, M.Cs.", "rina"),
    ("Yusuf Hidayat, M.Kom.", "yusuf"),
]
# Bersama akun utama "mahasiswa@kampus.test" menjadi 20 mahasiswa.
_MAHASISWA = [
    "Dewi Lestari", "Fajar Nugroho", "Nadia Putri", "Bagas Saputra", "Citra Maharani", "Dimas Prasetyo",
    "Eka Wulandari", "Gilang Ramadhan", "Hana Safitri", "Irfan Maulana", "Intan Permata", "Joko Susilo",
    "Kartika Sari", "Lukman Hakim", "Mega Puspita", "Oki Firmansyah", "Putri Ayu", "Reza Kurniawan", "Salsabila Zahra",
]
AKUN_TAMBAHAN = [
    dict(role="dosen", nama_lengkap=nama, email=f"{alias}@kampus.test", nidn=str(12345679 + i).zfill(10), prodi="Informatika")
    for i, (nama, alias) in enumerate(_DOSEN)
] + [
    dict(role="mahasiswa", nama_lengkap=nama, email=f"{nama.split()[0].lower()}@kampus.test", nim=str(5240000002 + i),
         prodi="Informatika", angkatan=2024)
    for i, nama in enumerate(_MAHASISWA)
]

# kode, nama, sks, email dosen, hari, mulai, selesai, ruang, jenis
MATKUL = [
    ("DFE301", "Desain Front End", 3, "dosen@kampus.test", "Senin", "08:00", "10:30", "Lab 1", "Teori"),
    ("BD302", "Bisnis Digital", 3, "andi@kampus.test", "Senin", "13:00", "15:30", "R201", "Teori"),
    ("PAM303", "Pengembangan Aplikasi Mobile", 3, "siti@kampus.test", "Selasa", "08:00", "10:30", "Lab 2", "Teori"),
    ("PBD304", "Pengantar Big Data", 3, "maya@kampus.test", "Selasa", "13:00", "15:30", "R202", "Teori"),
    ("AG305", "Agama", 2, "ahmad@kampus.test", "Rabu", "08:00", "09:40", "R101", "Teori"),
    ("MWS306", "Mobile Web Service Teori", 2, "hendra@kampus.test", "Rabu", "10:00", "11:40", "R203", "Teori"),
    ("MWS307", "Mobile Web Service Praktik", 1, "rina@kampus.test", "Kamis", "08:00", "10:30", "Lab 1", "Praktikum"),
    ("MP308", "Metodologi Penelitian", 3, "yusuf@kampus.test", "Jumat", "08:00", "10:30", "R204", "Teori"),
]

# kode, judul, tenggat (hari dari sekarang), bobot, kepentingan, deskripsi
TUGAS = [
    ("DFE301", "Wireframe Halaman Beranda", -7, 1, "Biasa", "Buat wireframe halaman beranda untuk tampilan desktop dan HP."),
    ("DFE301", "Landing Page Responsif", 3, 3, "Penting", "Bangun landing page responsif memakai HTML dan CSS."),
    ("BD302", "Analisis Model Bisnis Marketplace", 5, 2, "Penting", "Pilih satu marketplace, lalu uraikan model bisnisnya."),
    ("PAM303", "Rancangan Antarmuka Aplikasi", -5, 1, "Penting", "Rancang minimal lima layar aplikasi."),
    ("PAM303", "Aplikasi Catatan Sederhana", 9, 3, "Penting", "Aplikasi catatan dengan tambah, ubah, dan hapus."),
    ("PBD304", "Rangkuman Konsep 5V", 2, 1, "Biasa", "Rangkum Volume, Velocity, Variety, Veracity, dan Value."),
    ("AG305", "Makalah Etika Profesi", 12, 2, "Biasa", "Makalah 5 halaman tentang etika di dunia kerja."),
    ("MWS306", "Kuis REST API", -3, 1, "Penting", "Jawab pertanyaan tentang metode HTTP dan kode status."),
    ("MWS306", "Dokumentasi Endpoint", 6, 2, "Penting", "Tulis dokumentasi endpoint layanan yang kamu rancang."),
    ("MWS307", "Praktikum CRUD REST API", 4, 3, "Penting", "Buat REST API CRUD dan uji dengan Postman."),
    ("MP308", "Draf Latar Belakang Penelitian", 8, 2, "Penting", "Tulis latar belakang dan rumusan masalah."),
]

# Tugas yang sudah lewat: nilai empat mahasiswa pertama (Rizky, Dewi, Fajar, Nadia); sisanya dihitung.
NILAI = {
    "Wireframe Halaman Beranda": (88, 92, 75, 85),
    "Rancangan Antarmuka Aplikasi": (82, 90, 78, None),
    "Kuis REST API": (90, 85, 70, 80),
}

LANGKAH = ("Landing Page Responsif", [("Susun struktur HTML", 1.5), ("Atur tata letak responsif", 3), ("Uji di HP dan laptop", 1)])


def _satu(cur, sql, *nilai):
    cur.execute(sql, nilai)
    baris = cur.fetchall()
    return baris[0] if baris else None


def _akun(cur, data, password):
    ada = _satu(cur, "SELECT id_user, nama_lengkap FROM users WHERE email = %s", data["email"])
    if not ada:
        return create_user(cur, password=password, **data)
    if ada["nama_lengkap"] in NAMA_LAMA:
        cur.execute("UPDATE users SET nama_lengkap = %s WHERE id_user = %s", (data["nama_lengkap"], ada["id_user"]))
    return ada["id_user"]


def _semester_aktif(cur):
    t = _satu(cur, "SELECT id_tahun FROM tahun_akademik WHERE is_aktif = 1 LIMIT 1")
    if t:
        return t["id_tahun"]
    t = _satu(cur, "SELECT id_tahun FROM tahun_akademik WHERE nama = '2026/2027' AND semester = 'Ganjil'")
    if t:
        cur.execute("UPDATE tahun_akademik SET is_aktif = 1 WHERE id_tahun = %s", (t["id_tahun"],))
        return t["id_tahun"]
    cur.execute("INSERT INTO tahun_akademik (nama, semester, is_aktif) VALUES ('2026/2027', 'Ganjil', 1)")
    return cur.lastrowid


def isi_data(cur, password, sekarang=None):
    """Dipanggil di dalam satu transaksi. Mengembalikan jumlah mata kuliah yang disiapkan."""
    sekarang = sekarang or datetime.now()
    user = {d["email"]: _akun(cur, d, password) for d in AKUN_UTAMA + AKUN_TAMBAHAN}
    dosen, mahasiswa = {}, []
    for d in AKUN_UTAMA + AKUN_TAMBAHAN:
        if d["role"] == "dosen":
            dosen[d["email"]] = _satu(cur, "SELECT id_dosen FROM dosen WHERE id_user = %s", user[d["email"]])["id_dosen"]
        elif d["role"] == "mahasiswa":
            mahasiswa.append(_satu(cur, "SELECT id_mahasiswa FROM mahasiswa WHERE id_user = %s", user[d["email"]])["id_mahasiswa"])

    tahun = _semester_aktif(cur)
    kelas = {}
    for kode, nama, sks, email, hari, mulai, selesai, ruang, jenis in MATKUL:
        mk = _satu(cur, "SELECT id_matkul FROM mata_kuliah WHERE kode_matkul = %s", kode)
        if mk:
            id_matkul = mk["id_matkul"]
            if kode == "BD302":  # versi lama data contoh: 2 SKS (total 19)
                cur.execute("UPDATE mata_kuliah SET sks = 3 WHERE id_matkul = %s AND sks = 2", (id_matkul,))
        else:
            cur.execute("INSERT INTO mata_kuliah (kode_matkul, nama_matkul, sks) VALUES (%s, %s, %s)", (kode, nama, sks))
            id_matkul = cur.lastrowid
        k = _satu(cur, "SELECT id_kelas, id_dosen FROM kelas_kuliah WHERE id_matkul = %s AND id_tahun = %s AND kode_kelas = 'A'",
                  id_matkul, tahun)
        if k:
            id_dosen = k["id_dosen"]
            # Satu dosen satu mata kuliah. Hanya dipindah bila pengampunya masih dosen contoh.
            if id_dosen != dosen[email] and id_dosen in dosen.values():
                id_dosen = dosen[email]
                cur.execute("UPDATE kelas_kuliah SET id_dosen = %s WHERE id_kelas = %s", (id_dosen, k["id_kelas"]))
                cur.execute("UPDATE tugas SET id_dosen = %s WHERE id_kelas = %s", (id_dosen, k["id_kelas"]))
                cur.execute("UPDATE pengumpulan_tugas p JOIN tugas t ON t.id_tugas = p.id_tugas SET p.dinilai_oleh = %s "
                            "WHERE t.id_kelas = %s AND p.dinilai_oleh IS NOT NULL", (id_dosen, k["id_kelas"]))
            if kode == "BD302":
                cur.execute("UPDATE jadwal_kuliah SET jam_selesai = %s WHERE id_kelas = %s AND jam_selesai = '14:40'",
                            (selesai, k["id_kelas"]))
            kelas[kode] = (k["id_kelas"], id_dosen)
        else:
            cur.execute("INSERT INTO kelas_kuliah (id_matkul, id_tahun, id_dosen, kode_kelas, kapasitas) VALUES (%s, %s, %s, 'A', 40)",
                        (id_matkul, tahun, dosen[email]))
            kelas[kode] = (cur.lastrowid, dosen[email])
            cur.execute("INSERT INTO jadwal_kuliah (id_kelas, hari, jam_mulai, jam_selesai, ruangan, jenis_pertemuan) "
                        "VALUES (%s, %s, %s, %s, %s, %s)", (kelas[kode][0], hari, mulai, selesai, ruang, jenis))
        for idm in mahasiswa:
            cur.execute("INSERT INTO peserta_kelas (id_kelas, id_mahasiswa) VALUES (%s, %s) "
                        "ON DUPLICATE KEY UPDATE status = 'aktif'", (kelas[kode][0], idm))
        judul = f"Pertemuan 1: Pengantar {nama}"
        if not _satu(cur, "SELECT 1 FROM materi WHERE id_kelas = %s AND judul = %s", kelas[kode][0], judul):
            cur.execute("INSERT INTO materi (id_kelas, judul, deskripsi) VALUES (%s, %s, %s)",
                        (kelas[kode][0], judul, f"Kontrak kuliah, capaian pembelajaran, dan gambaran umum {nama}."))

    for kode, judul, hari, bobot, kepentingan, deskripsi in TUGAS:
        id_kelas, id_dosen = kelas[kode]
        ada = _satu(cur, "SELECT id_tugas, tenggat_waktu FROM tugas WHERE id_kelas = %s AND judul = %s", id_kelas, judul)
        if ada:
            id_tugas, tenggat = ada["id_tugas"], ada["tenggat_waktu"]
        else:
            tenggat = (sekarang + timedelta(days=hari)).replace(hour=23, minute=59, second=0, microsecond=0)
            cur.execute("INSERT INTO tugas (id_kelas, id_dosen, judul, deskripsi, tenggat_waktu, kepentingan, bobot) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s)", (id_kelas, id_dosen, judul, deskripsi, tenggat, kepentingan, bobot))
            id_tugas = cur.lastrowid
            if judul == LANGKAH[0]:
                for nama_langkah, jam in LANGKAH[1]:
                    cur.execute("INSERT INTO langkah_tugas (id_mahasiswa, id_tugas, judul, estimasi_jam) VALUES (%s, %s, %s, %s)",
                                (mahasiswa[0], id_tugas, nama_langkah, jam))
        if judul not in NILAI or tenggat >= sekarang:
            continue
        for i, idm in enumerate(mahasiswa):
            nilai = NILAI[judul][i] if i < len(NILAI[judul]) else 65 + (i * 7 + len(judul)) % 31
            if nilai is None:
                continue
            # IGNORE: jawaban atau nilai yang sudah ada tidak ditimpa.
            cur.execute("INSERT IGNORE INTO pengumpulan_tugas (id_tugas, id_mahasiswa, isi_jawaban, waktu_kumpul, status, nilai, "
                        "feedback, dinilai_oleh, dinilai_pada) VALUES (%s, %s, %s, %s, 'terkumpul', %s, %s, %s, %s)",
                        (id_tugas, idm, "Jawaban tugas terlampir.", tenggat - timedelta(days=1), nilai,
                         "Sudah baik, rapikan lagi penjelasannya.", id_dosen, min(sekarang, tenggat + timedelta(days=1))))

    for judul, hari, prioritas in (("Belajar untuk UAS", 10, "Penting"), ("Perpanjang kartu perpustakaan", 2, "Mendesak")):
        if not _satu(cur, "SELECT 1 FROM tugas_pribadi WHERE id_mahasiswa = %s AND judul_tugas = %s", mahasiswa[0], judul):
            cur.execute("INSERT INTO tugas_pribadi (id_mahasiswa, judul_tugas, tenggat_waktu, tingkat_prioritas) VALUES (%s, %s, %s, %s)",
                        (mahasiswa[0], judul, (sekarang + timedelta(days=hari)).replace(second=0, microsecond=0), prioritas))

    judul = "Jadwal UAS Semester Ganjil"
    if not _satu(cur, "SELECT 1 FROM pengumuman WHERE judul = %s", judul):
        cur.execute("INSERT INTO pengumuman (id_user, judul, isi) VALUES (%s, %s, %s)",
                    (user["admin@kampus.test"], judul, "Ujian Akhir Semester dilaksanakan bulan Januari. Periksa jadwal tiap mata kuliah."))
    isi_semester(cur, kelas, mahasiswa, user, sekarang)
    return len(kelas)
