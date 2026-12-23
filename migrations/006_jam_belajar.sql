-- Tahap 12: jam belajar mahasiswa untuk Rencana Belajar Otomatis. Hanya MENAMBAH tabel.
-- hari_libur berisi angka hari tanpa jeda (0 = Senin ... 6 = Minggu).

CREATE TABLE IF NOT EXISTS jam_belajar (
    id_mahasiswa INT PRIMARY KEY,
    mulai        TIME NOT NULL,
    selesai      TIME NOT NULL,
    hari_libur   VARCHAR(7) NOT NULL DEFAULT '',
    FOREIGN KEY (id_mahasiswa) REFERENCES mahasiswa (id_mahasiswa) ON DELETE CASCADE
) ENGINE=InnoDB;
