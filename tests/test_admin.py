import re

import pytest

from tests.conftest import csrf_token, login, make_user, post

ADMIN_GET = ["/admin/pengguna", "/admin/pengguna/baru", "/admin/tahun-akademik", "/admin/mata-kuliah",
             "/admin/mata-kuliah/baru", "/admin/kelas", "/admin/kelas/baru"]


# ----------------------------------------------------------------- bantu
@pytest.fixture
def adm(client, db):
    """Client yang sudah login sebagai admin."""
    make_user(db, "admin", "admin@kampus.test", nama="Admin Uji")
    login(client, "admin@kampus.test")
    return client


def apost(client, path, data=None, token_path="/admin/", **kw):
    return post(client, path, data, token_path=token_path, **kw)


def teks(resp):
    return resp.get_data(as_text=True)


def mk_tahun(db, nama="2026/2027", semester="Ganjil", aktif=0):
    db.execute("INSERT INTO tahun_akademik (nama, semester, is_aktif) VALUES (%s, %s, %s)", (nama, semester, aktif))
    return db.lastrowid


def mk_matkul(db, kode="IF101", nama="Pemrograman Web", sks=3):
    db.execute("INSERT INTO mata_kuliah (kode_matkul, nama_matkul, sks) VALUES (%s, %s, %s)", (kode, nama, sks))
    return db.lastrowid


def mk_dosen(db, email, nama="Dosen Uji"):
    uid = make_user(db, "dosen", email, nama=nama)
    db.execute("SELECT id_dosen FROM dosen WHERE id_user = %s", (uid,))
    return db.fetchone()["id_dosen"]


def mk_kelas(db, id_matkul, id_tahun, id_dosen, kode="A", kapasitas=40):
    db.execute("INSERT INTO kelas_kuliah (id_matkul, id_tahun, id_dosen, kode_kelas, kapasitas) "
               "VALUES (%s, %s, %s, %s, %s)", (id_matkul, id_tahun, id_dosen, kode, kapasitas))
    return db.lastrowid


def mk_jadwal(db, id_kelas, hari="Senin", mulai="08:00", selesai="10:00", ruangan="R1"):
    db.execute("INSERT INTO jadwal_kuliah (id_kelas, hari, jam_mulai, jam_selesai, ruangan) VALUES (%s, %s, %s, %s, %s)",
               (id_kelas, hari, mulai, selesai, ruangan))
    return db.lastrowid


def jadwal_data(**kw):
    d = dict(hari="Senin", jam_mulai="08:00", jam_selesai="10:00", ruangan="R1", jenis_pertemuan="Teori")
    d.update(kw)
    return d


# ------------------------------------------------------------------ RBAC
@pytest.mark.parametrize("path", ADMIN_GET)
@pytest.mark.parametrize("role", ["dosen", "mahasiswa"])
def test_halaman_admin_menolak_role_lain(client, db, role, path):
    make_user(db, role, "x@kampus.test")
    login(client, "x@kampus.test")
    assert client.get(path).status_code == 403


@pytest.mark.parametrize("path", ADMIN_GET)
def test_halaman_admin_tanpa_login_ke_login(client, path):
    r = client.get(path)
    assert r.status_code == 302 and r.headers["Location"].endswith("/login")


def test_post_admin_oleh_mahasiswa_ditolak_dan_tidak_mengubah_data(client, db):
    make_user(db, "mahasiswa", "m@kampus.test")
    login(client, "m@kampus.test")
    r = post(client, "/admin/pengguna/baru", dict(role="admin", nama_lengkap="Palsu", email="palsu@kampus.test",
                                                  password="Rahasia123"), token_path="/mahasiswa/")
    assert r.status_code == 403
    db.execute("SELECT COUNT(*) AS n FROM users WHERE email = 'palsu@kampus.test'")
    assert db.fetchone()["n"] == 0


def test_semua_halaman_admin_terbuka_untuk_admin(adm):
    for path in ["/admin/"] + ADMIN_GET:
        assert adm.get(path).status_code == 200, path


# --------------------------------------------------------------- pengguna
def test_buat_dosen_dan_dosen_bisa_login(adm, db):
    r = apost(adm, "/admin/pengguna/baru", dict(role="dosen", nama_lengkap="Bu Dina", email="dina@kampus.test",
              password="Rahasia123", nidn="0012345678", prodi="Informatika"), token_path="/admin/pengguna/baru", follow_redirects=True)
    assert "berhasil dibuat" in teks(r)
    db.execute("SELECT d.nidn, d.prodi, u.role FROM dosen d JOIN users u ON u.id_user = d.id_user WHERE u.email = 'dina@kampus.test'")
    row = db.fetchone()
    assert row["nidn"] == "0012345678" and row["role"] == "dosen"
    c2 = adm.application.test_client()
    assert login(c2, "dina@kampus.test").headers["Location"].endswith("/dosen/")


def test_buat_mahasiswa_dan_admin(adm, db):
    apost(adm, "/admin/pengguna/baru", dict(role="mahasiswa", nama_lengkap="Budi", email="budi@kampus.test",
          password="Rahasia123", nim="5240411001", prodi="Informatika", angkatan="2024"), token_path="/admin/pengguna/baru")
    db.execute("SELECT m.nim, m.angkatan FROM mahasiswa m JOIN users u ON u.id_user = m.id_user WHERE u.email = 'budi@kampus.test'")
    assert db.fetchone() == {"nim": "5240411001", "angkatan": 2024}
    apost(adm, "/admin/pengguna/baru", dict(role="admin", nama_lengkap="Admin Dua", email="admin2@kampus.test",
          password="Rahasia123"), token_path="/admin/pengguna/baru")
    db.execute("SELECT role FROM users WHERE email = 'admin2@kampus.test'")
    assert db.fetchone()["role"] == "admin"


@pytest.mark.parametrize("data,pesan", [
    (dict(role="dosen", nama_lengkap="A", email="bukan-email", password="Rahasia123"), "email tidak valid"),
    (dict(role="dosen", nama_lengkap="A", email="a@kampus.test", password="pendek"), "minimal"),
    (dict(role="mahasiswa", nama_lengkap="A", email="a@kampus.test", password="Rahasia123", nim="abc"), "NIM harus berupa angka"),
    (dict(role="mahasiswa", nama_lengkap="A", email="a@kampus.test", password="Rahasia123", nim="5240411001", angkatan="1990"), "Angkatan"),
    (dict(role="mahasiswa", nama_lengkap="A", email="a@kampus.test", password="Rahasia123", nim="5240411001", angkatan="dua"), "Angkatan"),
    (dict(role="dosen", nama_lengkap="A", email="a@kampus.test", password="Rahasia123", nidn="12ab"), "NIDN harus berupa angka"),
    (dict(role="superadmin", nama_lengkap="A", email="a@kampus.test", password="Rahasia123"), "Role tidak valid"),
])
def test_buat_pengguna_validasi(adm, data, pesan):
    r = apost(adm, "/admin/pengguna/baru", data, token_path="/admin/pengguna/baru")
    assert r.status_code == 400 and pesan in teks(r)


def test_buat_pengguna_email_dan_nim_ganda(adm, db):
    make_user(db, "mahasiswa", "ada@kampus.test", nim="5240411777")
    r = apost(adm, "/admin/pengguna/baru", dict(role="dosen", nama_lengkap="X", email="ADA@kampus.test", password="Rahasia123"),
              token_path="/admin/pengguna/baru")
    assert "Email sudah terdaftar" in teks(r)
    r = apost(adm, "/admin/pengguna/baru", dict(role="mahasiswa", nama_lengkap="X", email="baru@kampus.test",
              password="Rahasia123", nim="5240411777"), token_path="/admin/pengguna/baru")
    assert "NIM sudah terdaftar" in teks(r)


def test_daftar_pengguna_cari_filter_dan_halaman(adm, db):
    for i in range(12):
        make_user(db, "mahasiswa", f"m{i}@kampus.test", nama=f"Mahasiswa Nomor{i}")
    make_user(db, "dosen", "pak.budi@kampus.test", nama="Pak Budi Dosen")
    h1 = teks(adm.get("/admin/pengguna?role=mahasiswa"))
    assert "Halaman 1 dari 2" in h1
    assert "Mahasiswa Nomor11" in h1 and "Mahasiswa Nomor0<" not in h1  # urut terbaru, 10 per halaman
    assert "Mahasiswa Nomor0<" in teks(adm.get("/admin/pengguna?role=mahasiswa&page=2"))
    cari = teks(adm.get("/admin/pengguna?q=Budi"))
    assert "Pak Budi Dosen" in cari and "Mahasiswa Nomor1<" not in cari
    assert "Pak Budi Dosen" not in teks(adm.get("/admin/pengguna?role=mahasiswa"))


def test_ubah_pengguna_dan_role_tidak_bisa_diganti(adm, db):
    uid = make_user(db, "mahasiswa", "lama@kampus.test", nama="Nama Lama", nim="5240411100")
    r = apost(adm, f"/admin/pengguna/{uid}/ubah", dict(nama_lengkap="Nama Baru", email="baru@kampus.test", nim="5240411200",
              prodi="Sistem Informasi", angkatan="2023", role="admin"), token_path="/admin/pengguna/baru", follow_redirects=True)
    assert "berhasil diperbarui" in teks(r)
    db.execute("SELECT u.nama_lengkap, u.email, u.role, m.nim, m.prodi FROM users u JOIN mahasiswa m ON m.id_user = u.id_user "
               "WHERE u.id_user = %s", (uid,))
    assert db.fetchone() == {"nama_lengkap": "Nama Baru", "email": "baru@kampus.test", "role": "mahasiswa",
                             "nim": "5240411200", "prodi": "Sistem Informasi"}


def test_ubah_pengguna_email_atau_nim_bentrok(adm, db):
    make_user(db, "mahasiswa", "satu@kampus.test", nim="5240411001")
    uid = make_user(db, "mahasiswa", "dua@kampus.test", nim="5240411002")
    r = apost(adm, f"/admin/pengguna/{uid}/ubah", dict(nama_lengkap="Dua", email="satu@kampus.test", nim="5240411002"),
              token_path="/admin/pengguna/baru")
    assert r.status_code == 400 and "Email sudah dipakai" in teks(r)
    r = apost(adm, f"/admin/pengguna/{uid}/ubah", dict(nama_lengkap="Dua", email="dua@kampus.test", nim="5240411001"),
              token_path="/admin/pengguna/baru")
    assert "NIM sudah dipakai" in teks(r)


def test_nonaktifkan_dan_aktifkan_akun(adm, db):
    uid = make_user(db, "dosen", "d@kampus.test")
    apost(adm, f"/admin/pengguna/{uid}/status")
    db.execute("SELECT status FROM users WHERE id_user = %s", (uid,))
    assert db.fetchone()["status"] == "nonaktif"
    assert login(adm.application.test_client(), "d@kampus.test").status_code == 403
    apost(adm, f"/admin/pengguna/{uid}/status")
    db.execute("SELECT status FROM users WHERE id_user = %s", (uid,))
    assert db.fetchone()["status"] == "aktif"


def test_admin_tidak_bisa_menonaktifkan_atau_reset_diri_sendiri(adm, db):
    db.execute("SELECT id_user FROM users WHERE email = 'admin@kampus.test'")
    me = db.fetchone()["id_user"]
    r = apost(adm, f"/admin/pengguna/{me}/status", follow_redirects=True)
    assert "tidak dapat menonaktifkan akun Anda sendiri" in teks(r)
    r = apost(adm, f"/admin/pengguna/{me}/reset-password", follow_redirects=True)
    assert "tidak dapat dilakukan untuk akun Anda sendiri" in teks(r)
    db.execute("SELECT status FROM users WHERE id_user = %s", (me,))
    assert db.fetchone()["status"] == "aktif"


def test_reset_password(adm, db):
    uid = make_user(db, "mahasiswa", "lupa@kampus.test", password="PasswordLama1")
    r = apost(adm, f"/admin/pengguna/{uid}/reset-password")
    sementara = re.search(r'user-select: all;">([^<]+)</div>', teks(r)).group(1)
    assert len(sementara) >= 10 and "tidak akan ditampilkan lagi" in teks(r)
    c2 = adm.application.test_client()
    assert login(c2, "lupa@kampus.test", "PasswordLama1").status_code == 401
    assert login(c2, "lupa@kampus.test", sementara).status_code == 302


def test_id_tidak_ada_tidak_error_500(adm):
    for path in ["/admin/pengguna/9999/ubah", "/admin/mata-kuliah/9999/ubah", "/admin/kelas/9999", "/admin/kelas/9999/ubah", "/admin/jadwal/9999/ubah"]:
        r = adm.get(path)
        assert r.status_code == 302, path
    r = apost(adm, "/admin/pengguna/9999/status", follow_redirects=True)
    assert "tidak ditemukan" in teks(r)


# ---------------------------------------------------------- tahun akademik
def test_tahun_akademik_tambah_dan_validasi(adm, db):
    r = apost(adm, "/admin/tahun-akademik/baru", dict(nama="2026/2027", semester="Ganjil"), follow_redirects=True)
    assert "berhasil ditambahkan" in teks(r)
    assert "sudah ada" in teks(apost(adm, "/admin/tahun-akademik/baru", dict(nama="2026/2027", semester="Ganjil"), follow_redirects=True))
    assert "berformat 2026/2027" in teks(apost(adm, "/admin/tahun-akademik/baru", dict(nama="2026/2028", semester="Genap"), follow_redirects=True))
    assert "berformat 2026/2027" in teks(apost(adm, "/admin/tahun-akademik/baru", dict(nama="2026", semester="Genap"), follow_redirects=True))
    assert "Semester harus" in teks(apost(adm, "/admin/tahun-akademik/baru", dict(nama="2027/2028", semester="Pendek"), follow_redirects=True))
    db.execute("SELECT COUNT(*) AS n FROM tahun_akademik")
    assert db.fetchone()["n"] == 1


def test_hanya_satu_tahun_akademik_aktif(adm, db):
    a, b = mk_tahun(db, "2025/2026", "Genap", 1), mk_tahun(db, "2026/2027", "Ganjil", 0)
    apost(adm, f"/admin/tahun-akademik/{b}/aktifkan")
    db.execute("SELECT id_tahun FROM tahun_akademik WHERE is_aktif = 1")
    assert [r["id_tahun"] for r in db.fetchall()] == [b]


def test_hapus_tahun_akademik_aturan(adm, db):
    aktif = mk_tahun(db, "2026/2027", "Ganjil", 1)
    punya_kelas = mk_tahun(db, "2025/2026", "Genap", 0)
    kosong = mk_tahun(db, "2024/2025", "Genap", 0)
    mk_kelas(db, mk_matkul(db), punya_kelas, mk_dosen(db, "d@kampus.test"))
    assert "sedang aktif" in teks(apost(adm, f"/admin/tahun-akademik/{aktif}/hapus", follow_redirects=True))
    assert "sudah memiliki 1 kelas" in teks(apost(adm, f"/admin/tahun-akademik/{punya_kelas}/hapus", follow_redirects=True))
    assert "dihapus" in teks(apost(adm, f"/admin/tahun-akademik/{kosong}/hapus", follow_redirects=True))
    db.execute("SELECT COUNT(*) AS n FROM tahun_akademik")
    assert db.fetchone()["n"] == 2


# ------------------------------------------------------------- mata kuliah
def test_matkul_tambah_ubah_hapus(adm, db):
    r = apost(adm, "/admin/mata-kuliah/baru", dict(kode_matkul="if101", nama_matkul="  Basis   Data ", sks="3", deskripsi="Dasar SQL"),
              token_path="/admin/mata-kuliah/baru", follow_redirects=True)
    assert "berhasil ditambahkan" in teks(r)
    db.execute("SELECT id_matkul, kode_matkul, nama_matkul FROM mata_kuliah")
    row = db.fetchone()
    assert row["kode_matkul"] == "IF101" and row["nama_matkul"] == "Basis Data"
    apost(adm, f"/admin/mata-kuliah/{row['id_matkul']}/ubah", dict(kode_matkul="IF102", nama_matkul="Basis Data Lanjut", sks="4"),
          token_path="/admin/mata-kuliah/baru")
    db.execute("SELECT kode_matkul, sks FROM mata_kuliah")
    assert db.fetchone() == {"kode_matkul": "IF102", "sks": 4}
    assert "dihapus" in teks(apost(adm, f"/admin/mata-kuliah/{row['id_matkul']}/hapus", follow_redirects=True))
    db.execute("SELECT COUNT(*) AS n FROM mata_kuliah")
    assert db.fetchone()["n"] == 0


@pytest.mark.parametrize("data,pesan", [
    (dict(kode_matkul="", nama_matkul="X", sks="3"), "Kode mata kuliah harus"),
    (dict(kode_matkul="IF 1", nama_matkul="X", sks="3"), "Kode mata kuliah harus"),
    (dict(kode_matkul="IF101", nama_matkul="", sks="3"), "Nama mata kuliah wajib"),
    (dict(kode_matkul="IF101", nama_matkul="X", sks="13"), "SKS harus"),
    (dict(kode_matkul="IF101", nama_matkul="X", sks="abc"), "SKS harus"),
])
def test_matkul_validasi(adm, data, pesan):
    r = apost(adm, "/admin/mata-kuliah/baru", data, token_path="/admin/mata-kuliah/baru")
    assert r.status_code == 400 and pesan in teks(r)


def test_matkul_kode_ganda_dan_hapus_diblokir_bila_punya_kelas(adm, db):
    m = mk_matkul(db, "IF101")
    r = apost(adm, "/admin/mata-kuliah/baru", dict(kode_matkul="if101", nama_matkul="Lain", sks="2"), token_path="/admin/mata-kuliah/baru")
    assert r.status_code == 400 and "sudah terdaftar" in teks(r)
    mk_kelas(db, m, mk_tahun(db), mk_dosen(db, "d@kampus.test"))
    assert "sudah memiliki 1 kelas" in teks(apost(adm, f"/admin/mata-kuliah/{m}/hapus", follow_redirects=True))
    db.execute("SELECT COUNT(*) AS n FROM mata_kuliah")
    assert db.fetchone()["n"] == 1


def test_matkul_cari_dan_halaman(adm, db):
    for i in range(11):
        mk_matkul(db, f"KD{i:02d}", f"Matkul Nomor {i}")
    assert "Halaman 1 dari 2" in teks(adm.get("/admin/mata-kuliah"))
    hasil = teks(adm.get("/admin/mata-kuliah?q=KD07"))
    assert "Matkul Nomor 7" in hasil and "Matkul Nomor 3" not in hasil


# ------------------------------------------------------------------- kelas
def siapkan(db, aktif=1):
    return dict(matkul=mk_matkul(db), tahun=mk_tahun(db, aktif=aktif), dosen=mk_dosen(db, "dosen@kampus.test", "Bu Dina"))


def test_buat_kelas(adm, db):
    s = siapkan(db)
    r = apost(adm, "/admin/kelas/baru", dict(id_matkul=s["matkul"], id_tahun=s["tahun"], id_dosen=s["dosen"], kode_kelas="a", kapasitas="35"),
              token_path="/admin/kelas/baru", follow_redirects=True)
    assert "Kelas berhasil dibuat" in teks(r)
    db.execute("SELECT kode_kelas, kapasitas FROM kelas_kuliah")
    assert db.fetchone() == {"kode_kelas": "A", "kapasitas": 35}


def test_kelas_ganda_dan_validasi(adm, db):
    s = siapkan(db)
    mk_kelas(db, s["matkul"], s["tahun"], s["dosen"], "A")
    base = dict(id_matkul=s["matkul"], id_tahun=s["tahun"], id_dosen=s["dosen"], kode_kelas="A", kapasitas="40")
    assert "sudah ada" in teks(apost(adm, "/admin/kelas/baru", base, token_path="/admin/kelas/baru"))
    assert "Kapasitas harus" in teks(apost(adm, "/admin/kelas/baru", {**base, "kode_kelas": "B", "kapasitas": "0"}, token_path="/admin/kelas/baru"))
    assert "Kode kelas harus" in teks(apost(adm, "/admin/kelas/baru", {**base, "kode_kelas": "A B"}, token_path="/admin/kelas/baru"))
    assert "mata kuliah yang tersedia" in teks(apost(adm, "/admin/kelas/baru", {**base, "id_matkul": 9999, "kode_kelas": "C"}, token_path="/admin/kelas/baru"))


def test_kelas_tidak_boleh_dosen_nonaktif(adm, db):
    s = siapkan(db)
    uid = make_user(db, "dosen", "off@kampus.test", nama="Dosen Off")
    db.execute("UPDATE users SET status = 'nonaktif' WHERE id_user = %s", (uid,))
    db.execute("SELECT id_dosen FROM dosen WHERE id_user = %s", (uid,))
    off = db.fetchone()["id_dosen"]
    r = apost(adm, "/admin/kelas/baru", dict(id_matkul=s["matkul"], id_tahun=s["tahun"], id_dosen=off, kode_kelas="A", kapasitas="40"),
              token_path="/admin/kelas/baru")
    assert r.status_code == 400 and "nonaktif" in teks(r)


def test_ubah_kapasitas_tidak_boleh_di_bawah_peserta(adm, db):
    s = siapkan(db)
    k = mk_kelas(db, s["matkul"], s["tahun"], s["dosen"], "A", 40)
    for i in range(3):
        make_user(db, "mahasiswa", f"m{i}@kampus.test")
    db.execute("SELECT id_mahasiswa FROM mahasiswa")
    for m in db.fetchall():
        db.execute("INSERT INTO peserta_kelas (id_kelas, id_mahasiswa) VALUES (%s, %s)", (k, m["id_mahasiswa"]))
    data = dict(id_matkul=s["matkul"], id_tahun=s["tahun"], id_dosen=s["dosen"], kode_kelas="A", kapasitas="2")
    r = apost(adm, f"/admin/kelas/{k}/ubah", data, token_path="/admin/kelas/baru")
    assert r.status_code == 400 and "kurang dari jumlah peserta" in teks(r)
    apost(adm, f"/admin/kelas/{k}/ubah", {**data, "kapasitas": "3"}, token_path="/admin/kelas/baru")
    db.execute("SELECT kapasitas FROM kelas_kuliah WHERE id_kelas = %s", (k,))
    assert db.fetchone()["kapasitas"] == 3


def test_hapus_kelas_aturan(adm, db):
    s = siapkan(db)
    kosong = mk_kelas(db, s["matkul"], s["tahun"], s["dosen"], "A")
    punya_peserta = mk_kelas(db, s["matkul"], s["tahun"], s["dosen"], "B")
    make_user(db, "mahasiswa", "m@kampus.test")
    db.execute("SELECT id_mahasiswa FROM mahasiswa")
    db.execute("INSERT INTO peserta_kelas (id_kelas, id_mahasiswa) VALUES (%s, %s)", (punya_peserta, db.fetchone()["id_mahasiswa"]))
    mk_jadwal(db, kosong)
    assert "sudah memiliki 1 peserta" in teks(apost(adm, f"/admin/kelas/{punya_peserta}/hapus", follow_redirects=True))
    assert "dihapus" in teks(apost(adm, f"/admin/kelas/{kosong}/hapus", follow_redirects=True))
    db.execute("SELECT COUNT(*) AS n FROM jadwal_kuliah")
    assert db.fetchone()["n"] == 0  # jadwal ikut terhapus


def test_daftar_kelas_bawaan_tahun_aktif(adm, db):
    aktif, lama = mk_tahun(db, "2026/2027", "Ganjil", 1), mk_tahun(db, "2025/2026", "Genap", 0)
    d = mk_dosen(db, "d@kampus.test")
    mk_kelas(db, mk_matkul(db, "IF101", "Matkul Aktif"), aktif, d)
    mk_kelas(db, mk_matkul(db, "IF102", "Matkul Lama"), lama, d)
    bawaan = teks(adm.get("/admin/kelas"))
    assert "Matkul Aktif" in bawaan and "Matkul Lama" not in bawaan
    semua = teks(adm.get("/admin/kelas?tahun=semua"))
    assert "Matkul Aktif" in semua and "Matkul Lama" in semua


# ------------------------------------------------------------------ jadwal
def jadwal_url(k):
    return f"/admin/kelas/{k}/jadwal/baru"


def test_tambah_jadwal_dan_tampil(adm, db):
    s = siapkan(db)
    k = mk_kelas(db, s["matkul"], s["tahun"], s["dosen"])
    r = apost(adm, jadwal_url(k), jadwal_data(), token_path=f"/admin/kelas/{k}", follow_redirects=True)
    assert "berhasil ditambahkan" in teks(r) and "08:00 - 10:00" in teks(r)


def test_jadwal_validasi(adm, db):
    s = siapkan(db)
    k = mk_kelas(db, s["matkul"], s["tahun"], s["dosen"])
    for data, pesan in [(jadwal_data(jam_mulai="10:00", jam_selesai="09:00"), "lebih akhir"),
                        (jadwal_data(jam_mulai="10:00", jam_selesai="10:00"), "lebih akhir"),
                        (jadwal_data(hari="Minggu"), "Senin sampai Sabtu"),
                        (jadwal_data(jam_mulai="abc"), "format jam"),
                        (jadwal_data(ruangan=""), "Ruangan wajib"),
                        (jadwal_data(jenis_pertemuan="Seminar"), "Teori atau Praktikum")]:
        r = apost(adm, jadwal_url(k), data, token_path=f"/admin/kelas/{k}")
        assert r.status_code == 400 and pesan in teks(r), (data, pesan)


def test_bentrok_ruangan_antar_kelas(adm, db):
    s = siapkan(db)
    d2 = mk_dosen(db, "d2@kampus.test", "Pak Raka")
    k1 = mk_kelas(db, s["matkul"], s["tahun"], s["dosen"], "A")
    k2 = mk_kelas(db, mk_matkul(db, "IF102", "Basis Data"), s["tahun"], d2, "A")
    mk_jadwal(db, k1, "Senin", "08:00", "10:00", "R 2.1")
    r = apost(adm, jadwal_url(k2), jadwal_data(jam_mulai="09:00", jam_selesai="11:00", ruangan="r 2.1"), token_path=f"/admin/kelas/{k2}")
    assert r.status_code == 400
    assert "Ruangan R 2.1 sudah dipakai IF101 kelas A pada Senin 08:00-10:00" in teks(r)


def test_bentrok_dosen_meski_ruangan_berbeda(adm, db):
    s = siapkan(db)
    k1 = mk_kelas(db, s["matkul"], s["tahun"], s["dosen"], "A")
    k2 = mk_kelas(db, mk_matkul(db, "IF102", "Basis Data"), s["tahun"], s["dosen"], "A")
    mk_jadwal(db, k1, "Selasa", "13:00", "15:00", "R1")
    r = apost(adm, jadwal_url(k2), jadwal_data(hari="Selasa", jam_mulai="14:00", jam_selesai="16:00", ruangan="R9"), token_path=f"/admin/kelas/{k2}")
    assert r.status_code == 400 and "Dosen Bu Dina sudah mengajar IF101 kelas A pada Selasa 13:00-15:00" in teks(r)


def test_bentrok_dalam_kelas_yang_sama(adm, db):
    s = siapkan(db)
    k = mk_kelas(db, s["matkul"], s["tahun"], s["dosen"])
    mk_jadwal(db, k, "Rabu", "08:00", "10:00", "R1")
    r = apost(adm, jadwal_url(k), jadwal_data(hari="Rabu", jam_mulai="09:00", jam_selesai="11:00", ruangan="R5"), token_path=f"/admin/kelas/{k}")
    assert r.status_code == 400 and "Dosen Bu Dina sudah mengajar" in teks(r)


def test_jadwal_berurutan_hari_lain_dan_tahun_lain_tidak_bentrok(adm, db):
    s = siapkan(db)
    d2 = mk_dosen(db, "d2@kampus.test", "Pak Raka")
    k1 = mk_kelas(db, s["matkul"], s["tahun"], s["dosen"], "A")
    k2 = mk_kelas(db, mk_matkul(db, "IF102", "Basis Data"), s["tahun"], d2, "A")
    tahun_lain = mk_tahun(db, "2025/2026", "Genap", 0)
    k3 = mk_kelas(db, mk_matkul(db, "IF103", "Jaringan"), tahun_lain, d2, "A")
    mk_jadwal(db, k1, "Senin", "08:00", "10:00", "R1")
    assert apost(adm, jadwal_url(k2), jadwal_data(jam_mulai="10:00", jam_selesai="12:00"), token_path=f"/admin/kelas/{k2}").status_code == 302  # berurutan
    assert apost(adm, jadwal_url(k2), jadwal_data(hari="Selasa", jam_mulai="08:00", jam_selesai="10:00"), token_path=f"/admin/kelas/{k2}").status_code == 302  # hari lain
    assert apost(adm, jadwal_url(k3), jadwal_data(jam_mulai="08:00", jam_selesai="10:00"), token_path=f"/admin/kelas/{k3}").status_code == 302  # tahun lain


def test_ubah_jadwal_tidak_bentrok_dengan_dirinya_sendiri(adm, db):
    s = siapkan(db)
    k = mk_kelas(db, s["matkul"], s["tahun"], s["dosen"])
    j = mk_jadwal(db, k, "Senin", "08:00", "10:00", "R1")
    r = apost(adm, f"/admin/jadwal/{j}/ubah", jadwal_data(jam_mulai="08:30", jam_selesai="10:30", ruangan="R2"),
              token_path=f"/admin/kelas/{k}", follow_redirects=True)
    assert "berhasil diperbarui" in teks(r) and "08:30 - 10:30" in teks(r)


def test_ubah_jadwal_ke_waktu_bentrok_ditolak(adm, db):
    s = siapkan(db)
    d2 = mk_dosen(db, "d2@kampus.test", "Pak Raka")
    k1 = mk_kelas(db, s["matkul"], s["tahun"], s["dosen"], "A")
    k2 = mk_kelas(db, mk_matkul(db, "IF102", "Basis Data"), s["tahun"], d2, "A")
    mk_jadwal(db, k1, "Senin", "08:00", "10:00", "R1")
    j2 = mk_jadwal(db, k2, "Senin", "13:00", "15:00", "R2")
    r = apost(adm, f"/admin/jadwal/{j2}/ubah", jadwal_data(jam_mulai="09:00", jam_selesai="11:00", ruangan="R1"), token_path=f"/admin/kelas/{k2}")
    assert r.status_code == 400 and "Ruangan R1 sudah dipakai" in teks(r)
    db.execute("SELECT jam_mulai FROM jadwal_kuliah WHERE id_jadwal = %s", (j2,))
    assert str(db.fetchone()["jam_mulai"]) == "13:00:00"  # tidak berubah


def test_hapus_jadwal(adm, db):
    s = siapkan(db)
    k = mk_kelas(db, s["matkul"], s["tahun"], s["dosen"])
    j = mk_jadwal(db, k)
    assert "dihapus" in teks(apost(adm, f"/admin/jadwal/{j}/hapus", follow_redirects=True))
    db.execute("SELECT COUNT(*) AS n FROM jadwal_kuliah")
    assert db.fetchone()["n"] == 0


def test_ganti_dosen_kelas_dibatalkan_bila_membuat_bentrok(adm, db):
    s = siapkan(db)
    d2 = mk_dosen(db, "d2@kampus.test", "Pak Raka")
    k1 = mk_kelas(db, s["matkul"], s["tahun"], s["dosen"], "A")
    k2 = mk_kelas(db, mk_matkul(db, "IF102", "Basis Data"), s["tahun"], d2, "A")
    mk_jadwal(db, k1, "Senin", "08:00", "10:00", "R1")
    mk_jadwal(db, k2, "Senin", "09:00", "11:00", "R2")  # d2 mengajar jam beririsan
    data = dict(id_matkul=s["matkul"], id_tahun=s["tahun"], id_dosen=d2, kode_kelas="A", kapasitas="40")
    r = apost(adm, f"/admin/kelas/{k1}/ubah", data, token_path="/admin/kelas/baru")
    assert r.status_code == 400 and "Perubahan dibatalkan" in teks(r)
    db.execute("SELECT id_dosen FROM kelas_kuliah WHERE id_kelas = %s", (k1,))
    assert db.fetchone()["id_dosen"] == s["dosen"]  # di-rollback


def test_ganti_dosen_kelas_berhasil_bila_bebas_bentrok(adm, db):
    s = siapkan(db)
    d2 = mk_dosen(db, "d2@kampus.test", "Pak Raka")
    k1 = mk_kelas(db, s["matkul"], s["tahun"], s["dosen"], "A")
    mk_jadwal(db, k1, "Senin", "08:00", "10:00", "R1")
    data = dict(id_matkul=s["matkul"], id_tahun=s["tahun"], id_dosen=d2, kode_kelas="A", kapasitas="40")
    apost(adm, f"/admin/kelas/{k1}/ubah", data, token_path="/admin/kelas/baru")
    db.execute("SELECT id_dosen FROM kelas_kuliah WHERE id_kelas = %s", (k1,))
    assert db.fetchone()["id_dosen"] == d2


# ----------------------------------------------------------------- audit
def test_aksi_admin_tercatat_di_audit_log(adm, db):
    apost(adm, "/admin/mata-kuliah/baru", dict(kode_matkul="IF101", nama_matkul="Basis Data", sks="3"), token_path="/admin/mata-kuliah/baru")
    apost(adm, "/admin/tahun-akademik/baru", dict(nama="2026/2027", semester="Ganjil"))
    db.execute("SELECT aksi FROM audit_log WHERE aksi IN ('matkul_dibuat', 'tahun_dibuat') ORDER BY id_log")
    assert [r["aksi"] for r in db.fetchall()] == ["matkul_dibuat", "tahun_dibuat"]


def test_menu_admin_tampil_di_navbar(adm):
    html = teks(adm.get("/admin/"))
    for label in ("Pengguna", "Tahun Akademik", "Mata Kuliah", "Kelas"):
        assert f">{label}</a>" in html
