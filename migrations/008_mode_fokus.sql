-- Tahap 14: Mode Fokus, waktu pengerjaan tiap langkah. Hanya MENAMBAH kolom.

ALTER TABLE langkah_tugas
    ADD COLUMN detik_fokus INT NOT NULL DEFAULT 0,
    ADD COLUMN mulai_fokus DATETIME NULL;
