import pytest

from tests.conftest import csrf_token, login, make_user, post

ROLE_DASH = {"admin": "/admin/", "dosen": "/dosen/", "mahasiswa": "/mahasiswa/"}


# ------------------------------------------------------------ registrasi
def test_registrasi_membuat_mahasiswa(client, db):
    r = post(client, "/register", dict(nama_lengkap="Budi", nim="5240411999", email="budi@kampus.test",
                                       password="Rahasia123"), token_path="/register")
    assert r.status_code == 302 and r.headers["Location"].endswith("/login")
    db.execute("SELECT u.role, u.password, m.nim FROM users u JOIN mahasiswa m ON m.id_user = u.id_user "
               "WHERE u.email = 'budi@kampus.test'")
    row = db.fetchone()
    assert row["role"] == "mahasiswa" and row["nim"] == "5240411999"
    assert row["password"] != "Rahasia123" and row["password"].startswith(("scrypt:", "pbkdf2:"))


def test_registrasi_tidak_bisa_memilih_role(client, db):
    post(client, "/register", dict(nama_lengkap="Nakal", nim="5240411888", email="nakal@kampus.test",
                                   password="Rahasia123", role="admin"), token_path="/register")
    db.execute("SELECT role FROM users WHERE email = 'nakal@kampus.test'")
    assert db.fetchone()["role"] == "mahasiswa"


@pytest.mark.parametrize("data,pesan", [
    (dict(nama_lengkap="", nim="", email="", password=""), "wajib diisi"),
    (dict(nama_lengkap="A", nim="5240411001", email="bukan-email", password="Rahasia123"), "email tidak valid"),
    (dict(nama_lengkap="A", nim="5240411001", email="a@kampus.test", password="pendek"), "minimal"),
    (dict(nama_lengkap="A", nim="abc", email="a@kampus.test", password="Rahasia123"), "NIM harus berupa angka"),
])
def test_registrasi_validasi(client, data, pesan):
    r = post(client, "/register", data, token_path="/register")
    assert r.status_code == 400 and pesan in r.get_data(as_text=True)


def test_registrasi_email_dan_nim_ganda(client, db):
    make_user(db, "mahasiswa", "ada@kampus.test", nim="5240411777")
    r = post(client, "/register", dict(nama_lengkap="X", nim="5240411666", email="ada@kampus.test",
                                       password="Rahasia123"), token_path="/register")
    assert "Email sudah terdaftar" in r.get_data(as_text=True)
    r = post(client, "/register", dict(nama_lengkap="X", nim="5240411777", email="baru@kampus.test",
                                       password="Rahasia123"), token_path="/register")
    assert "NIM sudah terdaftar" in r.get_data(as_text=True)


# ----------------------------------------------------------------- login
@pytest.mark.parametrize("role", ["admin", "dosen", "mahasiswa"])
def test_login_mengarah_ke_dashboard_sesuai_role(client, db, role):
    make_user(db, role, f"{role}@kampus.test")
    r = login(client, f"{role}@kampus.test")
    assert r.status_code == 302 and r.headers["Location"].endswith(ROLE_DASH[role])
    assert client.get(ROLE_DASH[role]).status_code == 200


def test_login_salah_password_dan_email_tak_dikenal_pesannya_sama(client, db):
    make_user(db, "mahasiswa", "m@kampus.test")
    r1 = login(client, "m@kampus.test", "salah-banget")
    r2 = login(client, "tidak-ada@kampus.test", "apa-saja")
    assert r1.status_code == r2.status_code == 401
    assert "Email atau password tidak valid" in r1.get_data(as_text=True)
    assert "Email atau password tidak valid" in r2.get_data(as_text=True)


def test_akun_nonaktif_tidak_bisa_login(client, db):
    make_user(db, "dosen", "off@kampus.test", status="nonaktif")
    r = login(client, "off@kampus.test")
    assert r.status_code == 403 and "dinonaktifkan" in r.get_data(as_text=True)


def test_login_dibatasi_setelah_5_kali_gagal(client, db):
    make_user(db, "mahasiswa", "kunci@kampus.test")
    for _ in range(5):
        assert login(client, "kunci@kampus.test", "salah-terus").status_code == 401
    r = login(client, "kunci@kampus.test")  # password benar, tetap dikunci
    assert r.status_code == 429 and "Terlalu banyak percobaan" in r.get_data(as_text=True)


# ------------------------------------------------------------------ RBAC
@pytest.mark.parametrize("role", ["admin", "dosen", "mahasiswa"])
def test_matriks_akses_dashboard(client, db, role):
    make_user(db, role, f"{role}@kampus.test")
    login(client, f"{role}@kampus.test")
    for target, path in ROLE_DASH.items():
        assert client.get(path).status_code == (200 if target == role else 403), f"{role} -> {path}"


@pytest.mark.parametrize("path", list(ROLE_DASH.values()))
def test_tanpa_login_dialihkan_ke_login(client, path):
    r = client.get(path)
    assert r.status_code == 302 and r.headers["Location"].endswith("/login")


def test_halaman_awal_mengikuti_role(client, db):
    assert client.get("/").headers["Location"].endswith("/login")
    make_user(db, "dosen", "d@kampus.test")
    login(client, "d@kampus.test")
    assert client.get("/").headers["Location"].endswith("/dosen/")


def test_akun_dinonaktifkan_saat_sesi_berjalan_langsung_ditendang(client, db):
    uid = make_user(db, "mahasiswa", "m@kampus.test")
    login(client, "m@kampus.test")
    assert client.get("/mahasiswa/").status_code == 200
    db.execute("UPDATE users SET status = 'nonaktif' WHERE id_user = %s", (uid,))
    r = client.get("/mahasiswa/")
    assert r.status_code == 302 and r.headers["Location"].endswith("/login")


def test_perubahan_role_langsung_berlaku(client, db):
    uid = make_user(db, "mahasiswa", "m@kampus.test")
    login(client, "m@kampus.test")
    db.execute("UPDATE users SET role = 'dosen' WHERE id_user = %s", (uid,))
    db.execute("INSERT INTO dosen (id_user) VALUES (%s)", (uid,))  # profil dosen dilengkapi
    assert client.get("/mahasiswa/").status_code == 403
    assert client.get("/dosen/").status_code == 200


def test_role_tanpa_profil_ditolak_dengan_pesan_jelas_bukan_error(client, db):
    uid = make_user(db, "mahasiswa", "m@kampus.test")
    login(client, "m@kampus.test")
    db.execute("UPDATE users SET role = 'dosen' WHERE id_user = %s", (uid,))  # profil dosen tidak dibuat
    r = client.get("/dosen/")
    assert r.status_code == 403 and "Profil dosen untuk akun ini belum lengkap" in r.get_data(as_text=True)
    db.execute("UPDATE users SET role = 'mahasiswa' WHERE id_user = %s", (uid,))
    db.execute("DELETE FROM mahasiswa WHERE id_user = %s", (uid,))
    r = client.get("/mahasiswa/krs")
    assert r.status_code == 403 and "Profil mahasiswa untuk akun ini belum lengkap" in r.get_data(as_text=True)


# -------------------------------------------------------- CSRF dan logout
def test_post_tanpa_csrf_ditolak(client, db):
    make_user(db, "mahasiswa", "m@kampus.test")
    r = client.post("/login", data={"email": "m@kampus.test", "password": "Rahasia123"})
    assert r.status_code == 302 and r.headers["Location"].endswith("/login")
    assert client.get("/mahasiswa/").status_code == 302  # tidak berhasil login


def test_post_ajax_tanpa_csrf_mendapat_403_json(client):
    r = client.post("/logout", headers={"X-Requested-With": "XMLHttpRequest"})
    assert r.status_code == 403 and r.get_json()["success"] is False


def test_logout_harus_post(client, db):
    make_user(db, "mahasiswa", "m@kampus.test")
    login(client, "m@kampus.test")
    assert client.get("/logout").status_code == 405
    r = post(client, "/logout", token_path="/mahasiswa/")
    assert r.status_code == 302 and r.headers["Location"].endswith("/login")
    assert client.get("/mahasiswa/").status_code == 302


# ------------------------------------------------------------- audit log
def test_audit_log_mencatat_login_gagal_login_dan_akses_ditolak(client, db):
    make_user(db, "mahasiswa", "m@kampus.test")
    login(client, "m@kampus.test", "salah-banget")
    login(client, "m@kampus.test")
    client.get("/admin/")
    db.execute("SELECT aksi FROM audit_log ORDER BY id_log")
    aksi = [r["aksi"] for r in db.fetchall()]
    assert aksi == ["login_gagal", "login", "akses_ditolak"]


# ------------------------------------------------------------- dashboard
def test_dashboard_admin_menghitung_data(client, db):
    make_user(db, "admin", "a@kampus.test")
    make_user(db, "dosen", "d@kampus.test")
    make_user(db, "mahasiswa", "m1@kampus.test")
    make_user(db, "mahasiswa", "m2@kampus.test")
    login(client, "a@kampus.test")
    html = client.get("/admin/").get_data(as_text=True)
    assert "Dashboard Admin" in html and "belum diatur" in html
    assert 'class="kt-stat-value ">2</div>' in html  # 2 mahasiswa aktif


def test_dashboard_mahasiswa_dan_dosen_tampil_tanpa_error(client, db):
    make_user(db, "dosen", "d@kampus.test")
    make_user(db, "mahasiswa", "m@kampus.test")
    login(client, "d@kampus.test")
    assert "Dashboard Dosen" in client.get("/dosen/").get_data(as_text=True)
    client.post("/logout", data={"csrf_token": csrf_token(client, "/dosen/")})
    login(client, "m@kampus.test")
    html = client.get("/mahasiswa/").get_data(as_text=True)
    assert "Dashboard Mahasiswa" in html


# ------------------------------------------------------------------- CLI
def test_cli_create_admin_dan_tolak_duplikat(app, db):
    runner = app.test_cli_runner()
    r = runner.invoke(args=["create-admin", "--nama", "Root", "--email", "root@kampus.test",
                            "--password", "KataSandiKuat1"], input="KataSandiKuat1\n")
    assert r.exit_code == 0, r.output
    db.execute("SELECT role FROM users WHERE email = 'root@kampus.test'")
    assert db.fetchone()["role"] == "admin"
    r = runner.invoke(args=["create-admin", "--nama", "Root", "--email", "root@kampus.test",
                            "--password", "KataSandiKuat1"])
    assert r.exit_code != 0 and "sudah terdaftar" in r.output


def test_cli_seed_demo_membuat_tiga_role(app, db):
    r = app.test_cli_runner().invoke(args=["seed-demo"])
    assert r.exit_code == 0, r.output
    db.execute("SELECT role FROM users ORDER BY role")
    assert [x["role"] for x in db.fetchall()] == ["admin", "dosen", "mahasiswa"]
