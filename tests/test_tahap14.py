"""Tahap 14: Simulasi Nilai dan Mode Fokus."""
from decimal import Decimal as D

from simulasi import simulasi
from tests.conftest import post
from tests.test_admin import teks
from tests.test_dosen_tugas import dunia, id_mhs, ikut_kelas, mk_tugas
from tests.test_mahasiswa_krs import masuk_sebagai_mahasiswa

t = lambda bobot, nilai=None: {"bobot": bobot, "nilai": None if nilai is None else D(nilai)}


def test_hitungan_simulasi_cocok_dengan_hitung_manual():
    # (90*1 + x*3) / 4 = 80  ->  x = 76,66.. dibulatkan ke atas
    h = simulasi([t(1, 90), t(3)], D(80))
    assert h["status"] == "perlu" and h["perlu"] == D("76.7")
    assert h["sekarang"] == 90 and h["maksimal"] == D("97.5")
    assert simulasi([t(1, 40), t(1)], D(80))["status"] == "mustahil"
    assert simulasi([t(3, 100), t(1)], D(70))["status"] == "aman"
    assert simulasi([t(1, 70)], D(75))["status"] == "selesai_gagal"
    assert simulasi([t(1, 80)], D(75))["status"] == "selesai_tercapai"
    assert simulasi([], D(75))["status"] == "belum"
    assert simulasi([t(2)], D(100))["perlu"] == 100


def siapkan(app, db):
    d = dunia(db)
    d["c"] = masuk_sebagai_mahasiswa(app, db, "a@kampus.test", "Andi")
    ikut_kelas(db, "a@kampus.test", d["kelas"])
    d["tugas"] = mk_tugas(db, d["kelas"], d["id_dosen"], "Proyek", jam=100)
    return d


def test_halaman_simulasi(app, db):
    d = siapkan(app, db)
    lama = mk_tugas(db, d["kelas"], d["id_dosen"], "Kuis", jam=-5)
    db.execute("INSERT INTO pengumpulan_tugas (id_tugas, id_mahasiswa, waktu_kumpul, nilai) VALUES (%s, %s, NOW(), 60)",
               (lama, id_mhs(db, "a@kampus.test")))
    html = teks(d["c"].get(f"/mahasiswa/simulasi?target_{d['kelas']}=80"))
    assert "minimal <strong>" not in html and "<strong>minimal 100.0</strong>" in html
    assert "tidak bisa dicapai" in teks(d["c"].get(f"/mahasiswa/simulasi?target_{d['kelas']}=90"))
    assert "Target harus angka" in teks(d["c"].get(f"/mahasiswa/simulasi?target_{d['kelas']}=abc"))
    lain = masuk_sebagai_mahasiswa(app, db, "b@kampus.test", "Budi")
    assert "Proyek" not in teks(lain.get("/mahasiswa/simulasi"))


def tambah(d, judul):
    post(d["c"], f"/mahasiswa/langkah/tugas/{d['tugas']}", {"judul": judul, "estimasi_jam": "1"}, token_path="/mahasiswa/")


def aksi(c, id_langkah, apa):
    return post(c, f"/mahasiswa/langkah/{id_langkah}/fokus", {"aksi": apa}, token_path="/mahasiswa/")


def langkah(db):
    db.execute("SELECT * FROM langkah_tugas ORDER BY id_langkah")
    return db.fetchall()


def mundurkan(db, id_langkah, menit):
    db.execute("UPDATE langkah_tugas SET mulai_fokus = mulai_fokus - INTERVAL %s MINUTE WHERE id_langkah = %s",
               (menit, id_langkah))


def test_timer_tersimpan_dan_hanya_satu_yang_jalan(app, db):
    d = siapkan(app, db)
    tambah(d, "Riset")
    tambah(d, "Tulis")
    a, b = (l["id_langkah"] for l in langkah(db))

    aksi(d["c"], a, "mulai")
    mundurkan(db, a, 10)
    html = teks(d["c"].get(f"/mahasiswa/tugas/{d['tugas']}"))  # muat ulang: hitungan tetap dari server
    assert 'id="waktuFokus"' in html and "fokus.js" in html

    aksi(d["c"], b, "mulai")  # memulai yang lain menghentikan yang pertama
    l1, l2 = langkah(db)
    assert l1["mulai_fokus"] is None and 600 <= l1["detik_fokus"] <= 620 and l2["mulai_fokus"]

    mundurkan(db, b, 60 * 10)  # lupa dihentikan 10 jam
    post(d["c"], f"/mahasiswa/langkah/{b}/centang", token_path="/mahasiswa/")
    l2 = langkah(db)[1]
    assert l2["selesai"] and l2["mulai_fokus"] is None and l2["detik_fokus"] == 3 * 3600
    aksi(d["c"], b, "mulai")  # langkah selesai tidak bisa dimulai lagi
    assert langkah(db)[1]["mulai_fokus"] is None

    html = teks(d["c"].get(f"/mahasiswa/tugas/{d['tugas']}"))
    assert "Total waktu fokus" in html and 'id="waktuFokus"' not in html


def test_timer_orang_lain_tidak_bisa_diubah(app, db):
    d = siapkan(app, db)
    tambah(d, "Riset")
    a = langkah(db)[0]["id_langkah"]
    lain = masuk_sebagai_mahasiswa(app, db, "b@kampus.test", "Budi")
    assert aksi(lain, a, "mulai").status_code == 404
    assert langkah(db)[0]["mulai_fokus"] is None
