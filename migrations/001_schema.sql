-- KuliahTrack v2: skema inti untuk 3 role (admin, dosen, mahasiswa)
--
-- CARA PAKAI (database harus dibuat dulu):
--   CREATE DATABASE db_manajemen_kuliah CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
--   mysql -u root -p db_manajemen_kuliah < migrations/001_schema.sql
--
-- PERINGATAN: file ini MENGHAPUS tabel lama (v1) dan tabel v2 jika sudah ada,
-- lalu membuatnya ulang. Jangan dijalankan di database yang datanya masih dipakai.

SET FOREIGN_KEY_CHECKS = 0;
DROP TABLE IF EXISTS permintaan_reset, percobaan, jam_belajar, langkah_tugas, notifikasi, materi, pengumuman, audit_log, tugas_pribadi, prioritas_tugas_mahasiswa, pengumpulan_tugas,
    tugas, jadwal_kuliah, peserta_kelas, kelas_kuliah, mata_kuliah, tahun_akademik,
    dosen, mahasiswa, users, pengguna;
SET FOREIGN_KEY_CHECKS = 1;

-- 1. Akun login untuk semua role
CREATE TABLE users (
    id_user      INT AUTO_INCREMENT PRIMARY KEY,
    nama_lengkap VARCHAR(100) NOT NULL,
    email        VARCHAR(120) NOT NULL UNIQUE,
    password     VARCHAR(255) NOT NULL,
    role         ENUM('admin', 'dosen', 'mahasiswa') NOT NULL,
    status       ENUM('aktif', 'nonaktif') NOT NULL DEFAULT 'aktif',
    created_at   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_users_role (role)
) ENGINE=InnoDB;

-- 2. Profil mahasiswa dan dosen (1 akun = 1 profil)
CREATE TABLE mahasiswa (
    id_mahasiswa INT AUTO_INCREMENT PRIMARY KEY,
    id_user      INT NOT NULL UNIQUE,
    nim          VARCHAR(20) NOT NULL UNIQUE,
    prodi        VARCHAR(100) NULL,
    angkatan     SMALLINT NULL,
    FOREIGN KEY (id_user) REFERENCES users (id_user) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE dosen (
    id_dosen INT AUTO_INCREMENT PRIMARY KEY,
    id_user  INT NOT NULL UNIQUE,
    nidn     VARCHAR(20) NULL UNIQUE,
    prodi    VARCHAR(100) NULL,
    FOREIGN KEY (id_user) REFERENCES users (id_user) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 3. Data akademik pusat (dikelola admin)
CREATE TABLE tahun_akademik (
    id_tahun INT AUTO_INCREMENT PRIMARY KEY,
    nama     VARCHAR(20) NOT NULL,
    semester ENUM('Ganjil', 'Genap') NOT NULL,
    is_aktif TINYINT(1) NOT NULL DEFAULT 0,
    UNIQUE KEY uq_tahun_semester (nama, semester)
) ENGINE=InnoDB;

CREATE TABLE mata_kuliah (
    id_matkul   INT AUTO_INCREMENT PRIMARY KEY,
    kode_matkul VARCHAR(20) NOT NULL UNIQUE,
    nama_matkul VARCHAR(120) NOT NULL,
    sks         TINYINT NOT NULL,
    deskripsi   TEXT NULL,
    CONSTRAINT chk_sks CHECK (sks BETWEEN 1 AND 12)
) ENGINE=InnoDB;

-- Kelas = pelaksanaan sebuah mata kuliah pada semester tertentu oleh satu dosen
CREATE TABLE kelas_kuliah (
    id_kelas   INT AUTO_INCREMENT PRIMARY KEY,
    id_matkul  INT NOT NULL,
    id_tahun   INT NOT NULL,
    id_dosen   INT NOT NULL,
    kode_kelas VARCHAR(10) NOT NULL,
    kapasitas  SMALLINT NOT NULL DEFAULT 40,
    UNIQUE KEY uq_kelas (id_matkul, id_tahun, kode_kelas),
    FOREIGN KEY (id_matkul) REFERENCES mata_kuliah (id_matkul) ON DELETE RESTRICT,
    FOREIGN KEY (id_tahun)  REFERENCES tahun_akademik (id_tahun) ON DELETE RESTRICT,
    FOREIGN KEY (id_dosen)  REFERENCES dosen (id_dosen) ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE peserta_kelas (
    id_peserta   INT AUTO_INCREMENT PRIMARY KEY,
    id_kelas     INT NOT NULL,
    id_mahasiswa INT NOT NULL,
    status       ENUM('aktif', 'keluar') NOT NULL DEFAULT 'aktif',
    created_at   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_peserta (id_kelas, id_mahasiswa),
    FOREIGN KEY (id_kelas)     REFERENCES kelas_kuliah (id_kelas) ON DELETE CASCADE,
    FOREIGN KEY (id_mahasiswa) REFERENCES mahasiswa (id_mahasiswa) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE jadwal_kuliah (
    id_jadwal       INT AUTO_INCREMENT PRIMARY KEY,
    id_kelas        INT NOT NULL,
    hari            ENUM('Senin', 'Selasa', 'Rabu', 'Kamis', 'Jumat', 'Sabtu') NOT NULL,
    jam_mulai       TIME NOT NULL,
    jam_selesai     TIME NOT NULL,
    ruangan         VARCHAR(50) NOT NULL,
    jenis_pertemuan ENUM('Teori', 'Praktikum') NOT NULL DEFAULT 'Teori',
    INDEX idx_jadwal_hari (hari, jam_mulai),
    FOREIGN KEY (id_kelas) REFERENCES kelas_kuliah (id_kelas) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 4. Tugas dari dosen, pengumpulan, dan penilaian
CREATE TABLE tugas (
    id_tugas      INT AUTO_INCREMENT PRIMARY KEY,
    id_kelas      INT NOT NULL,
    id_dosen      INT NOT NULL,
    judul         VARCHAR(150) NOT NULL,
    deskripsi     TEXT NULL,
    tenggat_waktu DATETIME NOT NULL,
    kepentingan   ENUM('Penting', 'Biasa') NOT NULL DEFAULT 'Penting',
    lampiran      VARCHAR(255) NULL,
    created_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_tugas_tenggat (tenggat_waktu),
    FOREIGN KEY (id_kelas) REFERENCES kelas_kuliah (id_kelas) ON DELETE CASCADE,
    FOREIGN KEY (id_dosen) REFERENCES dosen (id_dosen) ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE pengumpulan_tugas (
    id_pengumpulan INT AUTO_INCREMENT PRIMARY KEY,
    id_tugas       INT NOT NULL,
    id_mahasiswa   INT NOT NULL,
    isi_jawaban    TEXT NULL,
    file_path      VARCHAR(255) NULL,
    file_asli      VARCHAR(255) NULL,
    waktu_kumpul   DATETIME NOT NULL,
    status         ENUM('terkumpul', 'terlambat') NOT NULL DEFAULT 'terkumpul',
    nilai          DECIMAL(5, 2) NULL,
    feedback       TEXT NULL,
    dinilai_oleh   INT NULL,
    dinilai_pada   DATETIME NULL,
    UNIQUE KEY uq_pengumpulan (id_tugas, id_mahasiswa),
    CONSTRAINT chk_nilai CHECK (nilai IS NULL OR nilai BETWEEN 0 AND 100),
    FOREIGN KEY (id_tugas)     REFERENCES tugas (id_tugas) ON DELETE CASCADE,
    FOREIGN KEY (id_mahasiswa) REFERENCES mahasiswa (id_mahasiswa) ON DELETE CASCADE,
    FOREIGN KEY (dinilai_oleh) REFERENCES dosen (id_dosen) ON DELETE SET NULL
) ENGINE=InnoDB;

-- 5. Fitur pribadi mahasiswa (Matriks Eisenhower dan pengingat)
-- Prioritas dan pengingat pribadi atas tugas dari dosen (tenggat resmi tidak berubah)
CREATE TABLE prioritas_tugas_mahasiswa (
    id_tugas        INT NOT NULL,
    id_mahasiswa    INT NOT NULL,
    prioritas       ENUM('Mendesak dan Penting', 'Penting', 'Mendesak', 'Tidak Mendesak') NOT NULL,
    waktu_pengingat DATETIME NULL,
    PRIMARY KEY (id_tugas, id_mahasiswa),
    FOREIGN KEY (id_tugas)     REFERENCES tugas (id_tugas) ON DELETE CASCADE,
    FOREIGN KEY (id_mahasiswa) REFERENCES mahasiswa (id_mahasiswa) ON DELETE CASCADE
) ENGINE=InnoDB;

-- Catatan tugas pribadi (kelanjutan fitur v1), boleh dikaitkan ke kelas
CREATE TABLE tugas_pribadi (
    id_tugas_pribadi INT AUTO_INCREMENT PRIMARY KEY,
    id_mahasiswa     INT NOT NULL,
    id_kelas         INT NULL,
    judul_tugas      VARCHAR(150) NOT NULL,
    deskripsi        TEXT NULL,
    tenggat_waktu    DATETIME NOT NULL,
    tingkat_prioritas ENUM('Mendesak dan Penting', 'Penting', 'Mendesak', 'Tidak Mendesak') NOT NULL DEFAULT 'Penting',
    status_pengerjaan ENUM('Belum Dikerjakan', 'Sedang Dikerjakan', 'Selesai') NOT NULL DEFAULT 'Belum Dikerjakan',
    waktu_pengingat  DATETIME NULL,
    FOREIGN KEY (id_mahasiswa) REFERENCES mahasiswa (id_mahasiswa) ON DELETE CASCADE,
    FOREIGN KEY (id_kelas)     REFERENCES kelas_kuliah (id_kelas) ON DELETE SET NULL
) ENGINE=InnoDB;

-- 6. Jejak aktivitas (login, perubahan akun, jadwal, nilai, dan seterusnya)
CREATE TABLE audit_log (
    id_log    INT AUTO_INCREMENT PRIMARY KEY,
    id_user   INT NULL,
    aksi      VARCHAR(60) NOT NULL,
    objek     VARCHAR(60) NULL,
    id_objek  INT NULL,
    ringkasan VARCHAR(255) NULL,
    ip        VARCHAR(45) NULL,
    waktu     TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_audit_waktu (waktu),
    FOREIGN KEY (id_user) REFERENCES users (id_user) ON DELETE SET NULL
) ENGINE=InnoDB;
