-- Tahap 9: bobot tugas untuk rata-rata berbobot. Tugas lama otomatis berbobot 1 (rata-rata tidak berubah).
-- Jalankan: flask --app app upgrade-db

ALTER TABLE tugas ADD COLUMN bobot TINYINT UNSIGNED NOT NULL DEFAULT 1;
