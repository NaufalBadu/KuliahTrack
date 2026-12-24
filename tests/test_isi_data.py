"""Perintah isi-data: data contoh."""
from tests.conftest import login, make_user
from tests.test_admin import teks


def jumlah(db, tabel):
    db.execute(f"SELECT COUNT(*) AS n FROM {tabel}")
    return db.fetchone()["n"]


def test_isi_data_lengkap_aman_diulang_dan_tanpa_kata_demo(app, db):
    make_user(db, "dosen", "dosen@kampus.test", nama="Dosen Demo", password="Demo12345")
    make_user(db, "admin", "admin@kampus.test", nama="Nama Saya Sendiri")
    runner = app.test_cli_runner()
    r = runner.invoke(args=["isi-data"])
    assert r.exit_code == 0, r.output
    hitung = {t: jumlah(db, t) for t in ("users", "mata_kuliah", "kelas_kuliah", "jadwal_kuliah", "peserta_kelas",
                                        "tugas", "pengumpulan_tugas", "materi", "langkah_tugas", "tugas_pribadi", "pengumuman")}
    assert hitung["mata_kuliah"] == hitung["kelas_kuliah"] == hitung["jadwal_kuliah"] == 8
    assert hitung["peserta_kelas"] == 32 and hitung["tugas"] == 11 and hitung["pengumpulan_tugas"] == 11
    assert runner.invoke(args=["isi-data"]).exit_code == 0
    assert {t: jumlah(db, t) for t in hitung} == hitung

    db.execute("SELECT nama_lengkap FROM users")
    nama = [u["nama_lengkap"] for u in db.fetchall()]
    assert not any("Demo" in n for n in nama) and "Nama Saya Sendiri" in nama

    c = app.test_client()
    login(c, "mahasiswa@kampus.test", "Demo12345")
    for alamat in ("/mahasiswa/", "/mahasiswa/krs", "/mahasiswa/jadwal", "/mahasiswa/rencana", "/mahasiswa/simulasi"):
        assert c.get(alamat).status_code == 200
    assert "Metodologi Penelitian" in teks(c.get("/mahasiswa/jadwal"))
