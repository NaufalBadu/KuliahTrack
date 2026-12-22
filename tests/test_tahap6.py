"""Tahap 6: pengumuman, materi, notifikasi, ekspor."""
from tests.conftest import login, make_user, post


def _siapkan_kelas(db):
    """Satu dosen, satu mahasiswa peserta, satu kelas."""
    ud = make_user(db, "dosen", "d@uji.test")
    um = make_user(db, "mahasiswa", "m@uji.test")
    db.execute("SELECT id_dosen FROM dosen WHERE id_user = %s", (ud,))
    idd = db.fetchone()["id_dosen"]
    db.execute("SELECT id_mahasiswa FROM mahasiswa WHERE id_user = %s", (um,))
    idm = db.fetchone()["id_mahasiswa"]
    db.execute("INSERT INTO tahun_akademik (nama, semester, is_aktif) VALUES ('2026/2027', 'Ganjil', 1)")
    idt = db.lastrowid
    db.execute("INSERT INTO mata_kuliah (kode_matkul, nama_matkul, sks) VALUES ('IF101', 'Algoritma', 3)")
    idmk = db.lastrowid
    db.execute("INSERT INTO kelas_kuliah (id_matkul, id_tahun, id_dosen, kode_kelas) VALUES (%s, %s, %s, 'A')",
               (idmk, idt, idd))
    idk = db.lastrowid
    db.execute("INSERT INTO peserta_kelas (id_kelas, id_mahasiswa) VALUES (%s, %s)", (idk, idm))
    return idk, um


def test_materi_tautan_mengirim_notifikasi(client, db):
    idk, um = _siapkan_kelas(db)
    login(client, "d@uji.test")
    r = post(client, f"/kelas/{idk}/materi", {"judul": "Slide 1", "tautan": "https://contoh.test"}, token_path="/pengumuman")
    assert r.status_code == 302
    db.execute("SELECT COUNT(*) AS n FROM notifikasi WHERE id_user = %s", (um,))
    assert db.fetchone()["n"] == 1


def test_materi_menolak_tautan_berbahaya(client, db):
    idk, _ = _siapkan_kelas(db)
    login(client, "d@uji.test")
    r = post(client, f"/kelas/{idk}/materi", {"judul": "X", "tautan": "javascript:alert(1)"}, token_path="/pengumuman")
    assert r.status_code == 400


def test_mahasiswa_bukan_peserta_tidak_bisa_melihat_materi(client, db):
    idk, _ = _siapkan_kelas(db)
    make_user(db, "mahasiswa", "lain@uji.test")
    login(client, "lain@uji.test")
    assert client.get(f"/kelas/{idk}/materi").status_code == 404


def test_pengumuman_admin_tampil_dan_mahasiswa_tidak_bisa_membuat(app, client, db):
    _siapkan_kelas(db)
    make_user(db, "admin", "a@uji.test")
    login(client, "a@uji.test")
    post(client, "/pengumuman", {"judul": "Libur", "isi": "Kampus libur."}, token_path="/pengumuman")
    client = app.test_client()
    login(client, "m@uji.test")
    assert "Libur" in client.get("/pengumuman").get_data(as_text=True)
    r = post(client, "/pengumuman", {"judul": "x", "isi": "y"}, token_path="/pengumuman")
    assert r.status_code == 403


def test_ekspor_pengguna_hanya_admin(app, client, db):
    make_user(db, "admin", "a@uji.test")
    make_user(db, "mahasiswa", "m@uji.test")
    login(client, "m@uji.test")
    assert client.get("/ekspor/pengguna.csv").status_code == 403
    client = app.test_client()
    login(client, "a@uji.test")
    r = client.get("/ekspor/pengguna.csv")
    assert r.status_code == 200 and "m@uji.test" in r.get_data(as_text=True)
