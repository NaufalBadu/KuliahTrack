"""Tahap 9: bobot tugas, Kerjakan Sekarang, dan Radar Beban."""
from datetime import datetime, timedelta

import pytest

from eisenhower import kerjakan_sekarang, radar_beban
from tests.test_admin import teks
from tests.test_dosen_tugas import depan, dosen_login, dpost, dunia, ikut_kelas, kumpul_langsung, mk_tugas
from tests.test_mahasiswa_krs import masuk_sebagai_mahasiswa

SEKARANG = datetime(2026, 12, 23, 12, 0)  # Rabu


def item(judul, jam, prioritas="Penting", bobot=1):
    return {"judul": judul, "tenggat": SEKARANG + timedelta(hours=jam), "prioritas": prioritas, "bobot": bobot}


def test_kerjakan_sekarang_urutan():
    assert kerjakan_sekarang([], SEKARANG) is None
    pilih = lambda *i: kerjakan_sekarang(list(i), SEKARANG)["judul"]
    assert pilih(item("jauh", 500), item("genting", 90, "Mendesak dan Penting")) == "genting"
    assert pilih(item("penting", 5), item("mendesak", 50, "Mendesak")) == "mendesak"
    assert pilih(item("lewat", -500, "Mendesak"), item("masih sempat", 20, "Mendesak")) == "masih sempat"
    assert pilih(item("ringan", 20, bobot=5), item("berat", 20, bobot=40)) == "berat"
    assert kerjakan_sekarang([item("x", 20, bobot=30)], SEKARANG)["alasan"] == "Penting · tenggat 20 jam lagi · bobot 30"


def test_radar_beban_per_minggu():
    items = [item("lewat", -1), item("a", 1), item("b", 24), item("c", 24 * 4 + 11),  # Minggu 23:00
             item("d", 24 * 4 + 13), item("jauh", 24 * 40)]  # d = Senin depan
    r = radar_beban(items, SEKARANG)
    assert [m["jumlah"] for m in r] == [3, 1, 0, 0]
    assert r[0]["padat"] and not r[1]["padat"] and r[0]["rentang"] == "21 Des - 27 Des"


def siapkan(app, db):
    d = dunia(db)
    d["c"] = masuk_sebagai_mahasiswa(app, db, "a@kampus.test", "Andi")
    ikut_kelas(db, "a@kampus.test", d["kelas"])
    return d


def test_rata_rata_memakai_bobot(app, db):
    d = siapkan(app, db)
    for judul, bobot, nilai in (("Kuis", 1, 100), ("Proyek", 3, 60)):
        t = mk_tugas(db, d["kelas"], d["id_dosen"], judul)
        db.execute("UPDATE tugas SET bobot = %s WHERE id_tugas = %s", (bobot, t))
        db.execute("UPDATE pengumpulan_tugas SET nilai = %s WHERE id_pengumpulan = %s",
                   (nilai, kumpul_langsung(db, t, "a@kampus.test")))
    dosen = dosen_login(app)
    assert "70.00" in teks(dosen.get(f"/dosen/kelas/{d['kelas']}/nilai"))
    assert "70.00" in teks(dosen.get(f"/dosen/kelas/{d['kelas']}/nilai.csv"))
    assert "70.0" in teks(d["c"].get("/mahasiswa/"))


@pytest.mark.parametrize("bobot,sah", [("1", True), ("100", True), ("0", False), ("101", False), ("2.5", False), ("", False), ("²", False)])
def test_validasi_bobot(app, db, bobot, sah):
    d = dunia(db)
    r = dpost(dosen_login(app), f"/dosen/kelas/{d['kelas']}/tugas/baru",
              {"judul": "T", "tenggat_waktu": depan(), "kepentingan": "Penting", "bobot": bobot})
    assert r.status_code == (302 if sah else 400)
    db.execute("SELECT bobot FROM tugas")
    assert [x["bobot"] for x in db.fetchall()] == ([int(bobot)] if sah else [])


def test_dashboard_menampilkan_saran_dan_radar(app, db):
    d = siapkan(app, db)
    mk_tugas(db, d["kelas"], d["id_dosen"], "Laporan Praktikum", jam=10)
    html = teks(d["c"].get("/mahasiswa/"))
    assert "Kerjakan Sekarang" in html and "Laporan Praktikum" in html and "Radar Beban 4 Minggu" in html


def test_upgrade_db_aman_diulang(app):
    for _ in range(2):
        r = app.test_cli_runner().invoke(args=["upgrade-db"])
        assert r.exit_code == 0, r.output
