"""Tahap 12: Rencana Belajar Otomatis."""
from datetime import datetime, timedelta

import pytest

from rencana import JAM_BAWAAN, susun_rencana
from tests.conftest import post
from tests.test_admin import teks
from tests.test_dosen_tugas import dunia, ikut_kelas, mk_tugas
from tests.test_mahasiswa_krs import masuk_sebagai_mahasiswa

SEKARANG = datetime(2026, 12, 23, 12, 0)  # Rabu
J = lambda h, m=0: timedelta(hours=h, minutes=m)


def tugas(judul, hari, *jam, prioritas="Penting"):
    return {"judul": judul, "url": "/x", "tenggat": SEKARANG + timedelta(days=hari), "prioritas": prioritas,
            "langkah": [{"judul": f"{judul}-{n}", "estimasi_jam": j} for n, j in enumerate(jam)]}


def rentang(sesi):
    return [(s["judul"], s["mulai"].strftime("%d %H:%M"), s["selesai"].strftime("%H:%M")) for s in sesi]


def test_tenggat_terdekat_dulu_dipecah_dan_diberi_jeda():
    sesi, warn = susun_rencana([tugas("jauh", 9, 1), tugas("dekat", 3, 3)], JAM_BAWAAN, [], SEKARANG)
    assert rentang(sesi) == [("dekat", "23 19:00", "21:00"), ("dekat", "23 21:15", "22:00"),
                             ("dekat", "24 19:00", "19:15"), ("jauh", "24 19:30", "20:30")]
    assert warn == []


def test_menghindari_kuliah_libur_dan_waktu_lewat():
    kuliah = [{"hari": "Rabu", "jam_mulai": J(19, 30), "jam_selesai": J(21)}]
    sesi, _ = susun_rencana([tugas("a", 9, 2)], JAM_BAWAAN, kuliah, SEKARANG)
    assert rentang(sesi) == [("a", "23 19:00", "19:30"), ("a", "23 21:00", "22:00"), ("a", "24 19:00", "19:30")]
    libur = dict(JAM_BAWAAN, libur={2})  # Rabu libur
    assert susun_rencana([tugas("a", 9, 1)], libur, [], SEKARANG)[0][0]["mulai"].day == 24
    malam = SEKARANG.replace(hour=20, minute=2)
    assert susun_rencana([tugas("a", 9, 1)], JAM_BAWAAN, [], malam)[0][0]["mulai"].strftime("%H:%M") == "20:05"


def test_tidak_ada_sesi_sesudah_tenggat_dan_ada_peringatan():
    t = tugas("mepet", 1, 8)  # tenggat besok pukul 12.00: hanya tersisa malam ini
    sesi, warn = susun_rencana([t], JAM_BAWAAN, [], SEKARANG)
    assert all(s["selesai"] <= t["tenggat"] for s in sesi)
    assert warn[0]["judul"] == "mepet" and warn[0]["kurang_jam"] == 5.2  # 8 jam - (2 jam + 45 menit)


def test_yang_lewat_tenggat_dijadwalkan_terakhir():
    sesi, warn = susun_rencana([tugas("lewat", -1, 1), tugas("aktif", 5, 1)], JAM_BAWAAN, [], SEKARANG)
    assert [s["judul"] for s in sesi] == ["aktif", "lewat"] and sesi[1]["lewat"] and warn == []


def siapkan(app, db):
    d = dunia(db)
    d["c"] = masuk_sebagai_mahasiswa(app, db, "a@kampus.test", "Andi")
    ikut_kelas(db, "a@kampus.test", d["kelas"])
    return d


def test_halaman_rencana_dan_centang(app, db):
    d = siapkan(app, db)
    t = mk_tugas(db, d["kelas"], d["id_dosen"], "Proyek", jam=24 * 10)
    mk_tugas(db, d["kelas"], d["id_dosen"], "Belum Dipecah", jam=24 * 10)
    post(d["c"], f"/mahasiswa/langkah/tugas/{t}", {"judul": "Riset awal", "estimasi_jam": "1"}, token_path="/mahasiswa/")
    html = teks(d["c"].get("/mahasiswa/rencana"))
    assert "Riset awal" in html and "Belum masuk rencana" in html and "Belum Dipecah" in html

    db.execute("UPDATE langkah_tugas SET selesai = 1")
    html = teks(d["c"].get("/mahasiswa/rencana"))
    assert "Riset awal" not in html
    lain = masuk_sebagai_mahasiswa(app, db, "b@kampus.test", "Budi")
    assert "Proyek" not in teks(lain.get("/mahasiswa/rencana"))


@pytest.mark.parametrize("data,sah", [
    ({"mulai": "08:00", "selesai": "11:30", "libur": ["6", "5"]}, True),
    ({"mulai": "20:00", "selesai": "19:00"}, False),
    ({"mulai": "20:00", "selesai": "20:10"}, False),
    ({"mulai": "99:00", "selesai": "20:00"}, False),
    ({"mulai": "08:00", "selesai": "10:00", "libur": list("0123456")}, False),
])
def test_atur_jam_belajar(app, db, data, sah):
    d = siapkan(app, db)
    assert post(d["c"], "/mahasiswa/rencana/jam", data, token_path="/mahasiswa/").status_code == 302
    db.execute("SELECT * FROM jam_belajar")
    rows = db.fetchall()
    assert len(rows) == (1 if sah else 0)
    if sah:
        assert rows[0]["hari_libur"] == "56" and 'value="11:30"' in teks(d["c"].get("/mahasiswa/rencana"))
