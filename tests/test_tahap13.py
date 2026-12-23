"""Tahap 13: tugas terlewat di rekap, rata-rata per semester, lupa password."""
import re
from datetime import datetime, timedelta

from tests.conftest import login, make_user, post
from tests.test_admin import mk_kelas, mk_matkul, mk_tahun, teks
from tests.test_dosen_tugas import dosen_login, dunia, ikut_kelas, kumpul_langsung, mk_tugas
from tests.test_mahasiswa_krs import masuk_sebagai_mahasiswa


def nilai(db, p, n):
    db.execute("UPDATE pengumpulan_tugas SET nilai = %s WHERE id_pengumpulan = %s", (n, p))


def lewatkan(db, t):
    db.execute("UPDATE tugas SET tenggat_waktu = %s WHERE id_tugas = %s", (datetime.now() - timedelta(days=1), t))


def siapkan(app, db):
    d = dunia(db)
    d["c"] = masuk_sebagai_mahasiswa(app, db, "a@kampus.test", "Andi")
    ikut_kelas(db, "a@kampus.test", d["kelas"])
    return d


def test_tugas_terlewat_dihitung_nol(app, db):
    d = siapkan(app, db)
    nilai(db, kumpul_langsung(db, mk_tugas(db, d["kelas"], d["id_dosen"], "Dikumpul"), "a@kampus.test"), 90)
    lewatkan(db, mk_tugas(db, d["kelas"], d["id_dosen"], "Bolos"))
    mk_tugas(db, d["kelas"], d["id_dosen"], "Masih jalan")
    menunggu = mk_tugas(db, d["kelas"], d["id_dosen"], "Belum dinilai")
    kumpul_langsung(db, menunggu, "a@kampus.test")
    lewatkan(db, menunggu)
    c = dosen_login(app)
    url = f"/dosen/kelas/{d['kelas']}/nilai"
    biasa = teks(c.get(url))
    assert "90.00" in biasa and "(terlewat)" not in biasa
    html = teks(c.get(url + "?terlewat=1"))
    assert "45.00" in html and html.count("0 (terlewat)") == 1 and "nilai.csv?terlewat=1" in html
    assert "45.00" in teks(c.get(url + ".csv?terlewat=1")) and "90.00" in teks(c.get(url + ".csv"))


def test_rata_rata_hanya_semester_aktif(app, db):
    d = siapkan(app, db)
    nilai(db, kumpul_langsung(db, mk_tugas(db, d["kelas"], d["id_dosen"]), "a@kampus.test"), 80)
    lama = mk_tahun(db, nama="2020/2021", aktif=0)
    kelas = mk_kelas(db, mk_matkul(db, "LM101", "Lama"), lama, d["id_dosen"], "A")
    ikut_kelas(db, "a@kampus.test", kelas)
    nilai(db, kumpul_langsung(db, mk_tugas(db, kelas, d["id_dosen"]), "a@kampus.test"), 40)
    html = teks(d["c"].get("/mahasiswa/"))
    assert re.search(r">\s*80\.0\s*<", html) and "2020/2021" in html and "40.0" in html and "LM101" not in html
    assert "2020/2021" in teks(d["c"].get("/ekspor/nilai.csv"))


def minta(c, email):
    return post(c, "/lupa-password", {"email": email}, token_path="/lupa-password")


def permintaan(db):
    db.execute("SELECT COUNT(*) AS n FROM permintaan_reset")
    return db.fetchone()["n"]


def test_lupa_password_sampai_diproses_admin(app, db):
    make_user(db, "admin", "admin@kampus.test")
    make_user(db, "mahasiswa", "a@kampus.test")
    c = app.test_client()
    ada = teks(minta(c, "a@kampus.test").headers and c.get("/login"))
    tidak = teks(minta(c, "tidakada@kampus.test").headers and c.get("/login"))
    assert "Jika email itu terdaftar" in ada and "Jika email itu terdaftar" in tidak
    minta(c, "A@kampus.test")  # berulang: tetap satu permintaan dan satu notifikasi
    assert permintaan(db) == 1
    db.execute("SELECT COUNT(*) AS n FROM notifikasi")
    assert db.fetchone()["n"] == 1

    admin = app.test_client()
    login(admin, "admin@kampus.test")
    assert "Permintaan Reset Password (1)" in teks(admin.get("/admin/pengguna"))
    db.execute("SELECT id_user FROM users WHERE email = 'a@kampus.test'")
    idu = db.fetchone()["id_user"]
    assert post(admin, f"/admin/pengguna/{idu}/reset-password", {}, token_path="/admin/pengguna").status_code == 200
    assert permintaan(db) == 0

    minta(c, "a@kampus.test")
    post(admin, f"/admin/pengguna/{idu}/tolak-reset", {}, token_path="/admin/pengguna")
    assert permintaan(db) == 0


def test_lupa_password_dibatasi(app, db):
    c = app.test_client()
    for _ in range(5):
        assert minta(c, "x@kampus.test").status_code == 302
    assert minta(c, "x@kampus.test").status_code == 429


def test_bukan_admin_tidak_bisa_mengabaikan(app, db):
    d = siapkan(app, db)
    assert post(d["c"], "/admin/pengguna/1/tolak-reset", {}, token_path="/mahasiswa/").status_code == 403
