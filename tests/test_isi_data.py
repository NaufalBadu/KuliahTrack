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
    assert hitung["users"] == 29 and hitung["peserta_kelas"] == 160 and hitung["tugas"] == 43
    assert hitung["materi"] == 8 * 14 and hitung["pengumuman"] == 6 and hitung["pengumpulan_tugas"] > 550
    db.execute("SELECT COUNT(*) AS n FROM pengumpulan_tugas WHERE nilai IS NULL")
    assert db.fetchone()["n"] > 10  # ada yang menunggu dinilai
    db.execute("SELECT SUM(sks) AS n FROM mata_kuliah")
    assert db.fetchone()["n"] == 20
    db.execute("SELECT COUNT(DISTINCT id_dosen) AS n FROM kelas_kuliah")
    assert db.fetchone()["n"] == 8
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


def test_data_contoh_lama_disesuaikan(app, db):
    """Database yang sudah diisi versi lama: dosen dibagi ulang, SKS jadi 20, KRS yang dibatalkan diambil lagi."""
    runner = app.test_cli_runner()
    assert runner.invoke(args=["isi-data"]).exit_code == 0
    db.execute("SELECT id_dosen FROM dosen ORDER BY id_dosen LIMIT 1")
    satu = db.fetchone()["id_dosen"]
    db.execute("UPDATE kelas_kuliah SET id_dosen = %s", (satu,))
    db.execute("UPDATE tugas SET id_dosen = %s", (satu,))
    db.execute("UPDATE mata_kuliah SET sks = 2 WHERE kode_matkul = 'BD302'")
    db.execute("UPDATE peserta_kelas SET status = 'keluar'")
    assert runner.invoke(args=["isi-data"]).exit_code == 0
    db.execute("SELECT COUNT(DISTINCT id_dosen) AS n FROM kelas_kuliah")
    assert db.fetchone()["n"] == 8
    db.execute("SELECT COUNT(*) AS n FROM tugas t JOIN kelas_kuliah k ON k.id_kelas = t.id_kelas AND k.id_dosen <> t.id_dosen")
    assert db.fetchone()["n"] == 0
    db.execute("SELECT SUM(sks) AS n FROM mata_kuliah")
    assert db.fetchone()["n"] == 20
    db.execute("SELECT COUNT(*) AS n FROM peserta_kelas WHERE status = 'aktif'")
    assert db.fetchone()["n"] == 160


def test_setengah_semester_terlihat_wajar(app, db):
    assert app.test_cli_runner().invoke(args=["isi-data"]).exit_code == 0
    db.execute("SELECT COUNT(*) AS n FROM tugas t JOIN mahasiswa m ON m.nim = '5240000001' "
               "LEFT JOIN pengumpulan_tugas p ON p.id_tugas = t.id_tugas AND p.id_mahasiswa = m.id_mahasiswa "
               "WHERE t.tenggat_waktu < NOW() AND p.id_pengumpulan IS NULL")
    assert db.fetchone()["n"] == 0  # akun utama tidak punya tugas terlewat
    c = app.test_client()
    login(c, "mahasiswa@kampus.test", "Demo12345")
    db.execute("SELECT id_kelas FROM kelas_kuliah k JOIN mata_kuliah m ON m.id_matkul = k.id_matkul WHERE kode_matkul = 'DFE301'")
    kelas = db.fetchone()["id_kelas"]
    assert "minimal 88.4" in teks(c.get(f"/mahasiswa/simulasi?target_{kelas}=85"))
