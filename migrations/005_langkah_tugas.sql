-- Tahap 10: langkah kecil (Pecah Tugas) milik mahasiswa. Hanya MENAMBAH tabel.
-- Satu baris menempel ke tugas dosen (id_tugas) atau ke catatan pribadi (id_tugas_pribadi).

CREATE TABLE IF NOT EXISTS langkah_tugas (
    id_langkah       INT AUTO_INCREMENT PRIMARY KEY,
    id_mahasiswa     INT NOT NULL,
    id_tugas         INT NULL,
    id_tugas_pribadi INT NULL,
    judul            VARCHAR(150) NOT NULL,
    estimasi_jam     DECIMAL(4,1) NOT NULL DEFAULT 1,
    selesai          BOOLEAN NOT NULL DEFAULT FALSE,
    FOREIGN KEY (id_mahasiswa)     REFERENCES mahasiswa (id_mahasiswa) ON DELETE CASCADE,
    FOREIGN KEY (id_tugas)         REFERENCES tugas (id_tugas) ON DELETE CASCADE,
    FOREIGN KEY (id_tugas_pribadi) REFERENCES tugas_pribadi (id_tugas_pribadi) ON DELETE CASCADE
) ENGINE=InnoDB;
