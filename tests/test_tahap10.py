"""Tahap 10: Cek Tabrakan untuk dosen dan Pecah Tugas."""
from datetime import datetime, timedelta

import pytest

from tests.conftest import post
from tests.test_admin import teks
from tests.test_dosen_tugas import dosen_login, dunia, ikut_kelas, kumpul_langsung, mk_tugas
from tests.test_mahasiswa_krs import masuk_sebagai_mahasiswa

# Rabu pada minggu setelah minggu depan, agar semua tanggal alternatif berada di masa depan.
RABU = (datetime.now() + timedelta(days=14 - datetime.now().weekday() + 2)).replace(hour=12, minute=0, second=0, microsecond=0)


def siapkan(app, db):
    d = dunia(db)
    d["c"] = masuk_sebagai_mahasiswa(app, db, "a@kampus.test", "Andi")
    ikut_kelas(db, "a@kampus.test", d["kelas"])
    return d


def tugas_pada(db, d, judul, waktu):
    t = mk_tugas(db, d["kelas"], d["id_dosen"], judul)
    db.execute("UPDATE tugas SET tenggat_waktu = %s WHERE id_tugas = %s", (waktu, t))
    return t


def cek(c, d, hari, **kw):
    q = "".join(f"&{k}={v}" for k, v in kw.items())
    return c.get(f"/dosen/kelas/{d['kelas']}/cek-tenggat?tanggal={hari:%Y-%m-%d}{q}")


def test_cek_tenggat_menghitung_dan_menyarankan(app, db):
    d = siapkan(app, db)
    t1 = tugas_pada(db, d, "Satu", RABU)
    tugas_pada(db, d, "Dua", RABU + timedelta(days=1))
    c = dosen_login(app)

    r = cek(c, d, RABU).get_json()
    assert (r["peserta"], r["hari"], r["padat"]) == (1, 1, 1)
    assert r["saran"] and all(s["hari"] == 0 for s in r["saran"])
    # tugas yang sedang diubah tidak dihitung
    r = cek(c, d, RABU, kecuali=t1).get_json()
    assert (r["hari"], r["padat"], r["saran"]) == (0, 0, [])
    # tugas yang sudah dikumpulkan bukan beban lagi
    kumpul_langsung(db, t1, "a@kampus.test")
    r = cek(c, d, RABU).get_json()
    assert (r["hari"], r["padat"]) == (0, 0)


def test_cek_tenggat_akses_dan_masukan(app, db):
    d = siapkan(app, db)
    c = dosen_login(app)
    assert c.get(f"/dosen/kelas/{d['kelas']}/cek-tenggat?tanggal=kemarin").status_code == 400
    assert c.get(f"/dosen/kelas/{d['kelas']}/cek-tenggat?tanggal=0001-01-01").status_code == 400
    assert c.get("/dosen/kelas/999999/cek-tenggat?tanggal=2027-01-01").status_code == 404
    assert d["c"].get(f"/dosen/kelas/{d['kelas']}/cek-tenggat?tanggal=2027-01-01").status_code == 403
    assert "cek_tenggat.js" in teks(c.get(f"/dosen/kelas/{d['kelas']}/tugas/baru"))


def tambah(c, t, judul="Cari referensi", jam="2", jenis="tugas"):
    return post(c, f"/mahasiswa/langkah/{jenis}/{t}", {"judul": judul, "estimasi_jam": jam}, token_path="/mahasiswa/")


def semua(db):
    db.execute("SELECT * FROM langkah_tugas ORDER BY id_langkah")
    return db.fetchall()


def test_pecah_tugas_dan_kartu_dashboard(app, db):
    d = siapkan(app, db)
    t = mk_tugas(db, d["kelas"], d["id_dosen"], "Proyek")
    tambah(d["c"], t, "Cari referensi", "2")
    tambah(d["c"], t, "Tulis laporan", "3,5")
    assert "Langkah berikutnya: <strong>Cari referensi</strong> (2 jam)" in teks(d["c"].get("/mahasiswa/"))

    post(d["c"], f"/mahasiswa/langkah/{semua(db)[0]['id_langkah']}/centang", {}, token_path="/mahasiswa/")
    html = teks(d["c"].get(f"/mahasiswa/tugas/{t}"))
    assert "1/2 selesai" in html and "sisa 3.5 jam" in html
    assert "Langkah berikutnya: <strong>Tulis laporan</strong>" in teks(d["c"].get("/mahasiswa/"))

    post(d["c"], f"/mahasiswa/langkah/{semua(db)[0]['id_langkah']}/hapus", {}, token_path="/mahasiswa/")
    assert [l["judul"] for l in semua(db)] == ["Tulis laporan"]


@pytest.mark.parametrize("judul,jam", [("", "1"), ("x" * 151, "1"), ("a", "0"), ("a", "101"), ("a", "NaN"), ("a", "Infinity"), ("a", "dua")])
def test_langkah_tidak_valid_ditolak(app, db, judul, jam):
    d = siapkan(app, db)
    assert tambah(d["c"], mk_tugas(db, d["kelas"], d["id_dosen"]), judul, jam).status_code == 302
    assert semua(db) == []


def test_batas_jumlah_dan_milik_orang_lain(app, db):
    d = siapkan(app, db)
    t = mk_tugas(db, d["kelas"], d["id_dosen"])
    for n in range(21):
        tambah(d["c"], t, f"L{n}")
    assert len(semua(db)) == 20

    lain = masuk_sebagai_mahasiswa(app, db, "b@kampus.test", "Budi")
    assert tambah(lain, t).status_code == 404  # bukan peserta kelas
    idl = semua(db)[0]["id_langkah"]
    for aksi in ("centang", "hapus"):
        assert post(lain, f"/mahasiswa/langkah/{idl}/{aksi}", {}, token_path="/mahasiswa/").status_code == 404
    assert len(semua(db)) == 20 and not semua(db)[0]["selesai"]


def test_langkah_pada_catatan_pribadi(app, db):
    d = siapkan(app, db)
    db.execute("INSERT INTO tugas_pribadi (id_mahasiswa, judul_tugas, tenggat_waktu) "
               "SELECT id_mahasiswa, 'Belajar UAS', %s FROM mahasiswa LIMIT 1", (RABU,))
    idp = db.lastrowid
    assert tambah(d["c"], idp, "Rangkum bab 1", jenis="pribadi").status_code == 302
    assert "Rangkum bab 1" in teks(d["c"].get(f"/mahasiswa/pribadi/{idp}/ubah"))
    lain = masuk_sebagai_mahasiswa(app, db, "b@kampus.test", "Budi")
    assert tambah(lain, idp, jenis="pribadi").status_code == 404
