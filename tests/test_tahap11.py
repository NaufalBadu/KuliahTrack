"""Tahap 11: pengingat di laptop."""
from datetime import datetime, timedelta

from pengingat import buat_ics, jatuh_tempo, sisa_waktu
from tests.test_admin import teks
from tests.test_dosen_tugas import dosen_login, dunia, ikut_kelas, kumpul_langsung, mk_tugas
from tests.test_mahasiswa_krs import masuk_sebagai_mahasiswa

SEKARANG = datetime(2026, 12, 23, 12, 0)


def item(jam, pengingat=None, judul="T", i=1):
    return {"tipe": "dosen", "id": i, "judul": judul, "matkul": "IF101 A", "tenggat": SEKARANG + timedelta(hours=jam),
            "pengingat": None if pengingat is None else SEKARANG + timedelta(hours=pengingat)}


def jenis(*a, **kw):
    return [p["kunci"].split("-")[2] for p in jatuh_tempo([item(*a, **kw)], SEKARANG)]


def test_jadwal_pengingat():
    assert jenis(25) == [] and jenis(24) == ["h1"] and jenis(3.5) == ["h1"]
    assert jenis(3) == ["3jam"] and jenis(0.5) == ["3jam"] and jenis(-1) == []
    assert jenis(100, pengingat=-1) == ["atur"] and jenis(100, pengingat=1) == [] and jenis(100, pengingat=-25) == []
    assert jenis(2, pengingat=-1) == ["3jam"]  # satu notifikasi per tugas
    assert jatuh_tempo([item(2)], SEKARANG)[0]["kunci"] != jatuh_tempo([item(1)], SEKARANG)[0]["kunci"]
    assert sisa_waktu(timedelta(hours=2, minutes=15)) == "2 jam 15 menit lagi"


def test_ics_alarm_escape_dan_lipatan():
    judul = "Laporan, bab 1; revisi \\ akhir\nBEGIN:VEVENT " + "é" * 80
    ics = buat_ics([item(48, pengingat=40, judul=judul), item(-1, judul="lewat", i=2)], SEKARANG, SEKARANG)
    assert ics.startswith("BEGIN:VCALENDAR\r\n") and ics.endswith("END:VCALENDAR\r\n")
    assert all(len(b.encode()) <= 75 for b in ics.split("\r\n"))
    utuh = ics.replace("\r\n ", "")
    assert utuh.split("\r\n").count("BEGIN:VEVENT") == 1 and "lewat" not in utuh
    assert "Laporan\\, bab 1\\; revisi \\\\ akhir\\nBEGIN:VEVENT" in utuh
    assert "DTSTART:20261225T120000\r\n" in utuh
    for menit in (1440, 480, 180):
        assert f"TRIGGER:-PT{menit}M" in utuh


def siapkan(app, db):
    d = dunia(db)
    d["c"] = masuk_sebagai_mahasiswa(app, db, "a@kampus.test", "Andi")
    ikut_kelas(db, "a@kampus.test", d["kelas"])
    return d


def test_endpoint_pengingat_dan_kalender(app, db):
    d = siapkan(app, db)
    t = mk_tugas(db, d["kelas"], d["id_dosen"], "Kuis Kilat", jam=2)
    r = d["c"].get("/mahasiswa/pengingat.json").get_json()["pengingat"]
    assert [p["judul"] for p in r] == ["Kuis Kilat"] and r[0]["url"] == f"/mahasiswa/tugas/{t}"
    ics = d["c"].get("/mahasiswa/pengingat.ics")
    assert ics.mimetype == "text/calendar" and "Kuis Kilat" in teks(ics)

    kumpul_langsung(db, t, "a@kampus.test")
    assert d["c"].get("/mahasiswa/pengingat.json").get_json()["pengingat"] == []
    assert "Kuis Kilat" not in teks(d["c"].get("/mahasiswa/pengingat.ics"))


def test_pengingat_tidak_bocor_ke_mahasiswa_lain_atau_dosen(app, db):
    d = siapkan(app, db)
    mk_tugas(db, d["kelas"], d["id_dosen"], "Rahasia Kelas", jam=2)
    lain = masuk_sebagai_mahasiswa(app, db, "b@kampus.test", "Budi")
    assert lain.get("/mahasiswa/pengingat.json").get_json()["pengingat"] == []
    assert "Rahasia" not in teks(lain.get("/mahasiswa/pengingat.ics"))
    dosen = dosen_login(app)
    assert dosen.get("/mahasiswa/pengingat.json").status_code == 403
    assert "pengingat.js" not in teks(dosen.get("/dosen/"))
    assert "pengingat.js" in teks(d["c"].get("/mahasiswa/krs"))
