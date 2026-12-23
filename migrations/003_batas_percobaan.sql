-- Batas percobaan login dan registrasi disimpan di database agar bertahan saat server dimulai ulang.
-- Hanya MENAMBAH tabel. Jalankan: flask --app app upgrade-db

CREATE TABLE IF NOT EXISTS percobaan (
    id_percobaan INT AUTO_INCREMENT PRIMARY KEY,
    kunci        CHAR(64) NOT NULL,
    waktu        DOUBLE NOT NULL,
    INDEX idx_percobaan (kunci, waktu),
    INDEX idx_percobaan_waktu (waktu)
) ENGINE=InnoDB;
