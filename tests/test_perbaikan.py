"""Perbaikan atas keterbatasan tahap 7: batas percobaan, SRI/CSP, dan penilaian serentak."""
import re

from app import create_app
from tests.conftest import login, make_user, post
from tests.test_admin import teks
from tests.test_dosen_tugas import dosen_login, dunia, ikut_kelas, kumpul_langsung, mk_tugas
from tests.test_mahasiswa_krs import masuk_sebagai_mahasiswa


def test_kunci_login_bertahan_setelah_server_dimulai_ulang(app, db):
    make_user(db, "mahasiswa", "a@kampus.test")
    c = app.test_client()
    for _ in range(5):
        assert login(c, "a@kampus.test", "salah-salah").status_code == 401
    baru = create_app({"TESTING": True, "UPLOAD_DIR": app.config["UPLOAD_DIR"]}).test_client()
    assert login(baru, "a@kampus.test").status_code == 429


def test_registrasi_dibatasi(client, db):
    data = dict(nama_lengkap="X", nim="abc", email="x@kampus.test", password="Rahasia123")
    for _ in range(10):
        assert post(client, "/register", data, token_path="/register").status_code == 400
    assert post(client, "/register", data, token_path="/register").status_code == 429


def test_cdn_memakai_sri_dan_tidak_ada_skrip_sebaris(client):
    r = client.get("/login")
    html = r.get_data(as_text=True)
    cdn = re.findall(r"<(?:script|link)\b[^>]*cdn\.jsdelivr\.net[^>]*>", html)
    assert len(cdn) == 4 and all('integrity="sha384-' in t and 'crossorigin="anonymous"' in t for t in cdn)
    csp = r.headers["Content-Security-Policy"]
    assert "script-src 'self' " in csp and "unsafe-inline" not in csp
    assert not re.search(r"<script(?![^>]*\bsrc=)|\son\w+=", html)


def test_nilai_ditolak_bila_jawaban_berubah_saat_dinilai(app, db):
    d = dunia(db)
    masuk_sebagai_mahasiswa(app, db, "a@kampus.test")
    ikut_kelas(db, "a@kampus.test", d["kelas"])
    p = kumpul_langsung(db, mk_tugas(db, d["kelas"], d["id_dosen"]), "a@kampus.test")
    c = dosen_login(app)
    url = f"/dosen/pengumpulan/{p}/nilai"
    versi = re.search(r'name="versi" value="([0-9a-f]+)"', c.get(url).get_data(as_text=True)).group(1)
    db.execute("UPDATE pengumpulan_tugas SET isi_jawaban = 'Jawaban revisi' WHERE id_pengumpulan = %s", (p,))

    r = post(c, url, {"nilai": "90", "versi": versi}, token_path="/dosen/")
    assert r.status_code == 409 and "Jawaban revisi" in teks(r)
    db.execute("SELECT nilai FROM pengumpulan_tugas WHERE id_pengumpulan = %s", (p,))
    assert db.fetchone()["nilai"] is None

    baru = re.search(r'name="versi" value="([0-9a-f]+)"', teks(r)).group(1)
    assert post(c, url, {"nilai": "90", "versi": baru}, token_path="/dosen/").status_code == 302


def test_jawaban_tidak_tertimpa_bila_dinilai_di_tengah_pengumpulan(app, db, monkeypatch):
    from blueprints.mahasiswa import tugas as modul
    d = dunia(db)
    c = masuk_sebagai_mahasiswa(app, db, "a@kampus.test")
    ikut_kelas(db, "a@kampus.test", d["kelas"])
    t = mk_tugas(db, d["kelas"], d["id_dosen"])
    p = kumpul_langsung(db, t, "a@kampus.test")
    asli = modul._get_tugas

    def lalu_dinilai(*a):  # dosen menyimpan nilai tepat setelah mahasiswa membaca tugas
        hasil = asli(*a)
        db.execute("UPDATE pengumpulan_tugas SET nilai = 80 WHERE id_pengumpulan = %s", (p,))
        return hasil

    monkeypatch.setattr(modul, "_get_tugas", lalu_dinilai)
    post(c, f"/mahasiswa/tugas/{t}/kumpul", {"isi_jawaban": "Susulan"}, token_path="/mahasiswa/")
    db.execute("SELECT isi_jawaban FROM pengumpulan_tugas WHERE id_pengumpulan = %s", (p,))
    assert db.fetchone()["isi_jawaban"] != "Susulan"
