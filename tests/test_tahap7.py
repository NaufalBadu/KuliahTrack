"""Tahap 7: matriks prioritas dan catatan pribadi (tahap 5), serta perbaikan keamanan."""
from datetime import datetime, timedelta

import pytest

from eisenhower import ambil_pengingat, kelompokkan, prioritas_otomatis
from tests.conftest import csrf_token, login, make_user, post
from tests.test_admin import teks
from tests.test_dosen_tugas import dunia, ikut_kelas, kumpul_langsung, mk_tugas
from tests.test_mahasiswa_krs import id_mhs, masuk_sebagai_mahasiswa

SEKARANG = datetime(2026, 12, 1, 12, 0)


def mp(c, path, data=None, **kw):
    return post(c, path, data, token_path="/mahasiswa/", **kw)


def isian(**ubah):
    besok = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M")
    return {"judul_tugas": "Belajar UAS", "deskripsi": "", "tenggat_waktu": besok, "tingkat_prioritas": "Penting",
            "status_pengerjaan": "Belum Dikerjakan", "waktu_pengingat": "", "id_kelas": "", **ubah}


@pytest.fixture
def s(app, db):
    d = dunia(db)
    d["c"] = masuk_sebagai_mahasiswa(app, db, "a@kampus.test", "Andi Wijaya")
    ikut_kelas(db, "a@kampus.test", d["kelas"])
    return d


# ---------------------------------------------------------------- logika prioritas
@pytest.mark.parametrize("kepentingan,jam,harapan", [
    ("Penting", 72, "Mendesak dan Penting"),
    ("Penting", 73, "Penting"),
    ("Biasa", -1, "Mendesak"),
    ("Biasa", 100, "Tidak Mendesak"),
])
def test_prioritas_otomatis(kepentingan, jam, harapan):
    assert prioritas_otomatis(kepentingan, SEKARANG + timedelta(hours=jam), SEKARANG) == harapan


def test_pengingat_dan_kelompok():
    def item(judul, jam, pengingat=None):
        return {"judul": judul, "tenggat": SEKARANG + timedelta(hours=jam), "pengingat": pengingat, "prioritas": "Penting"}

    items = [item("lewat", -2), item("dekat", 5), item("jauh", 500), item("diingatkan", 500, SEKARANG - timedelta(hours=1))]
    hasil = {i["judul"]: i["alasan"] for i in ambil_pengingat(items, SEKARANG)}
    assert hasil == {"lewat": "Terlewat", "dekat": "5 jam lagi", "diingatkan": "Pengingat Anda"}
    assert len(kelompokkan(items)["Penting"]) == 4


# ---------------------------------------------------------------- catatan pribadi
def test_catatan_pribadi_tambah_ubah_status_hapus(s, db):
    c = s["c"]
    mp(c, "/mahasiswa/pribadi/baru", isian())
    db.execute("SELECT * FROM tugas_pribadi")
    pid = db.fetchone()["id_tugas_pribadi"]
    assert "Belajar UAS" in teks(c.get("/mahasiswa/prioritas"))

    mp(c, f"/mahasiswa/pribadi/{pid}/ubah", isian(judul_tugas="Belajar Ulang"))
    mp(c, f"/mahasiswa/pribadi/{pid}/status", {"status_pengerjaan": "Selesai"})
    db.execute("SELECT judul_tugas, status_pengerjaan FROM tugas_pribadi")
    assert db.fetchone() == {"judul_tugas": "Belajar Ulang", "status_pengerjaan": "Selesai"}
    assert "Belajar Ulang" not in teks(c.get("/mahasiswa/prioritas"))

    mp(c, f"/mahasiswa/pribadi/{pid}/hapus")
    db.execute("SELECT COUNT(*) AS n FROM tugas_pribadi")
    assert db.fetchone()["n"] == 0


@pytest.mark.parametrize("ubah", [
    {"judul_tugas": ""}, {"tenggat_waktu": "besok"}, {"tingkat_prioritas": "Santai"},
    {"waktu_pengingat": "2099-01-01T00:00"}, {"id_kelas": "99999"}, {"id_kelas": "²"},
])
def test_catatan_pribadi_validasi(s, db, ubah):
    assert mp(s["c"], "/mahasiswa/pribadi/baru", isian(**ubah)).status_code == 400
    db.execute("SELECT COUNT(*) AS n FROM tugas_pribadi")
    assert db.fetchone()["n"] == 0


def test_catatan_pribadi_tidak_bisa_diakses_orang_lain(app, s, db):
    mp(s["c"], "/mahasiswa/pribadi/baru", isian(judul_tugas="Rahasia Andi"))
    db.execute("SELECT id_tugas_pribadi AS id FROM tugas_pribadi")
    pid = db.fetchone()["id"]
    b = masuk_sebagai_mahasiswa(app, db, "b@kampus.test", "Budi")
    assert b.get(f"/mahasiswa/pribadi/{pid}/ubah").status_code == 404
    for aksi, data in (("hapus", {}), ("status", {"status_pengerjaan": "Selesai"}), ("prioritas", {"prioritas": "Mendesak"})):
        assert mp(b, f"/mahasiswa/pribadi/{pid}/{aksi}", data).status_code == 404
    assert "Rahasia Andi" not in teks(b.get("/mahasiswa/prioritas"))
    db.execute("SELECT status_pengerjaan, tingkat_prioritas FROM tugas_pribadi")
    assert db.fetchone() == {"status_pengerjaan": "Belum Dikerjakan", "tingkat_prioritas": "Penting"}


def test_prioritas_pribadi_untuk_tugas_dosen(s, db):
    t = mk_tugas(db, s["kelas"], s["id_dosen"], "Tugas Dosen", 24)
    url = f"/mahasiswa/tugas/{t}/prioritas"
    mp(s["c"], url, {"prioritas": "Tidak Mendesak", "waktu_pengingat": ""})
    db.execute("SELECT prioritas FROM prioritas_tugas_mahasiswa WHERE id_mahasiswa = %s", (id_mhs(db, "a@kampus.test"),))
    assert db.fetchone()["prioritas"] == "Tidak Mendesak"
    mp(s["c"], url, {"prioritas": "", "waktu_pengingat": "2099-01-01T00:00"})  # melewati tenggat: ditolak
    db.execute("SELECT waktu_pengingat FROM prioritas_tugas_mahasiswa")
    assert db.fetchone()["waktu_pengingat"] is None
    mp(s["c"], url, {"prioritas": "", "waktu_pengingat": ""})
    db.execute("SELECT COUNT(*) AS n FROM prioritas_tugas_mahasiswa")
    assert db.fetchone()["n"] == 0


def test_tugas_terkumpul_hilang_dari_matriks(s, db):
    t = mk_tugas(db, s["kelas"], s["id_dosen"], "Sudah Beres", 24)
    assert "Sudah Beres" in teks(s["c"].get("/mahasiswa/prioritas"))
    kumpul_langsung(db, t, "a@kampus.test")
    assert "Sudah Beres" not in teks(s["c"].get("/mahasiswa/prioritas"))


# ---------------------------------------------------------------- keamanan
def test_nama_tidak_bisa_menyuntik_javascript(app, db):
    jahat = "x'); alert(1); ('"
    make_user(db, "admin", "admin@kampus.test")
    make_user(db, "mahasiswa", "j@kampus.test", nama=jahat)
    c = app.test_client()
    login(c, "admin@kampus.test")
    html = c.get("/admin/pengguna").get_data(as_text=True)
    # Nama hanya boleh muncul sebagai teks atribut yang di-escape, tidak di dalam JavaScript.
    assert 'data-confirm="Buat password sementara baru untuk x&#39;); alert(1); (&#39;?' in html
    assert "onsubmit=" not in html and "return confirm(" not in html


def test_ganti_password_menggugurkan_sesi_lain(app, db):
    make_user(db, "mahasiswa", "p@kampus.test")
    a, b = app.test_client(), app.test_client()
    login(a, "p@kampus.test")
    login(b, "p@kampus.test")
    r = mp(a, "/ganti-password", {"password_lama": "Rahasia123", "password_baru": "Baru12345!", "password_ulang": "Baru12345!"})
    assert r.status_code == 302
    assert a.get("/mahasiswa/").status_code == 200
    assert b.get("/mahasiswa/").status_code == 302
    assert login(app.test_client(), "p@kampus.test", "Baru12345!").status_code == 302


@pytest.mark.parametrize("data", [
    {"password_lama": "salah", "password_baru": "Baru12345!", "password_ulang": "Baru12345!"},
    {"password_lama": "Rahasia123", "password_baru": "pendek", "password_ulang": "pendek"},
    {"password_lama": "Rahasia123", "password_baru": "Baru12345!", "password_ulang": "beda12345"},
])
def test_ganti_password_ditolak(app, db, data):
    make_user(db, "mahasiswa", "p@kampus.test")
    c = app.test_client()
    login(c, "p@kampus.test")
    assert mp(c, "/ganti-password", data).status_code == 400
    assert login(app.test_client(), "p@kampus.test").status_code == 302


def test_reset_password_admin_menggugurkan_sesi(app, db):
    make_user(db, "admin", "admin@kampus.test")
    uid = make_user(db, "mahasiswa", "p@kampus.test")
    korban, admin = app.test_client(), app.test_client()
    login(korban, "p@kampus.test")
    login(admin, "admin@kampus.test")
    post(admin, f"/admin/pengguna/{uid}/reset-password", token_path="/admin/")
    assert korban.get("/mahasiswa/").status_code == 302


@pytest.mark.parametrize("asal", ["https://jahat.example/x", "//jahat.example", "javascript:alert(1)"])
def test_tidak_mengalihkan_ke_situs_lain(client, asal):
    r = client.post("/login", data={"csrf_token": "salah"}, headers={"Referer": asal})
    assert r.status_code == 302 and r.headers["Location"] == "/login"


def test_csrf_non_ascii_tidak_membuat_galat(client):
    csrf_token(client)
    assert client.post("/login", data={"csrf_token": "é"}).status_code == 302


def test_header_keamanan(client):
    h = client.get("/login").headers
    assert h["X-Frame-Options"] == "DENY" and "frame-ancestors 'none'" in h["Content-Security-Policy"]
    assert h["X-Content-Type-Options"] == "nosniff"
