-- Tahap 13: permintaan reset password yang diproses admin. Hanya MENAMBAH tabel.

CREATE TABLE IF NOT EXISTS permintaan_reset (
    id_user INT PRIMARY KEY,
    waktu   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (id_user) REFERENCES users (id_user) ON DELETE CASCADE
) ENGINE=InnoDB;
