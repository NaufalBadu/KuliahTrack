-- Tahap 6: pengumuman, materi, notifikasi.
-- Hanya MENAMBAH tabel, data lama tidak terhapus. Jalankan: flask --app app upgrade-db

CREATE TABLE IF NOT EXISTS pengumuman (
    id_pengumuman INT AUTO_INCREMENT PRIMARY KEY,
    id_kelas      INT NULL,
    id_user       INT NOT NULL,
    judul         VARCHAR(150) NOT NULL,
    isi           TEXT NOT NULL,
    created_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (id_kelas) REFERENCES kelas_kuliah (id_kelas) ON DELETE CASCADE,
    FOREIGN KEY (id_user)  REFERENCES users (id_user) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS materi (
    id_materi  INT AUTO_INCREMENT PRIMARY KEY,
    id_kelas   INT NOT NULL,
    judul      VARCHAR(150) NOT NULL,
    deskripsi  TEXT NULL,
    berkas     VARCHAR(255) NULL,
    tautan     VARCHAR(500) NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (id_kelas) REFERENCES kelas_kuliah (id_kelas) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS notifikasi (
    id_notifikasi INT AUTO_INCREMENT PRIMARY KEY,
    id_user       INT NOT NULL,
    pesan         VARCHAR(255) NOT NULL,
    url           VARCHAR(255) NOT NULL,
    dibaca        TINYINT(1) NOT NULL DEFAULT 0,
    created_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_notif (id_user, dibaca),
    FOREIGN KEY (id_user) REFERENCES users (id_user) ON DELETE CASCADE
) ENGINE=InnoDB;
