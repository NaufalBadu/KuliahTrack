import threading
from datetime import datetime, timedelta

import pytest

from tests.conftest import csrf_token, login, make_user, post
from tests.test_admin import mk_dosen, mk_kelas, mk_matkul, mk_tahun, teks
from tests.test_dosen_tugas import PDF, ZIPB, berkas, dosen_login, dpost, dunia, ikut_kelas, isi_folder, kumpul_langsung, mk_tugas
from tests.test_mahasiswa_krs import id_mhs, masuk_sebagai_mahasiswa


def mp(c, path, data=None, **kw):
    return post(c, path, data, token_path="/mahasiswa/", **kw)


def kumpul(c, id_tugas, data=None, follow=True):
    return mp(c, f"/mahasiswa/tugas/{id_tugas}/kumpul", data or {}, content_type="multipart/form-data", follow_redirects=follow)


@pytest.fixture
def skenario(app, db):
    d = dunia(db)
    c = masuk_sebagai_mahasiswa(app, db, "a@kampus.test", "Andi Wijaya")
    ikut_kelas(db, "a@kampus.test", d["kelas"])
    d["c"] = c
    return d


def baris_pengumpulan(db, id_tugas, email="a@kampus.test"):
    db.execute("SELECT * FROM pengumpulan_tugas WHERE id_tugas = %s AND id_mahasiswa = %s", (id_tugas, id_mhs(db, email)))
    return db.fetchone()


# ------------------------------------------------------------------ RBAC
@pytest.mark.parametrize("role", ["admin", "dosen"])
def test_halaman_tugas_mahasiswa_menolak_role_lain(app, db, role):
    make_user(db, role, "x@kampus.test")
    c = app.test_client()
    login(c, "x@kampus.test")
    assert c.get("/mahasiswa/tugas").status_code == 403
    assert post(c, "/mahasiswa/tugas/1/kumpul", {}, token_path="/dosen/" if role == "dosen" else "/admin/").status_code == 403


# ---------------------------------------------------------------- daftar
def test_daftar_tugas_status_dan_filter(skenario, db):
    s = skenario
    mk_tugas(db, s["kelas"], s["id_dosen"], "Tugas Belum", 24)
    mk_tugas(db, s["kelas"], s["id_dosen"], "Tugas Terlewat", -24)
    t_kumpul = mk_tugas(db, s["kelas"], s["id_dosen"], "Tugas Terkumpul", 24)
    t_nilai = mk_tugas(db, s["kelas"], s["id_dosen"], "Tugas Dinilai", 24)
    kumpul_langsung(db, t_kumpul, "a@kampus.test")
    p = kumpul_langsung(db, t_nilai, "a@kampus.test")
    db.execute("UPDATE pengumpulan_tugas SET nilai = 88 WHERE id_pengumpulan = %s", (p,))
    html = teks(s["c"].get("/mahasiswa/tugas"))
    assert "Belum dikumpul" in html and "Terlewat" in html and "Terkumpul" in html and "Dinilai" in html and "88.00" in html
    assert "Semua (4)" in html and "Belum dikumpul (2)" in html
    only = teks(s["c"].get("/mahasiswa/tugas?status=belum"))
    assert "Tugas Belum" in only and "Tugas Terlewat" in only and "Tugas Terkumpul" not in only
    assert "Tugas Dinilai" in teks(s["c"].get("/mahasiswa/tugas?status=dinilai"))


def test_daftar_tugas_hanya_kelas_yang_diikuti_dan_tahun_aktif(skenario, db):
    s = skenario
    lain = mk_dosen(db, "lain@kampus.test", "Pak Lain")
    k_lain = mk_kelas(db, mk_matkul(db, "IF555", "Kelas Tidak Diikuti"), s["tahun"], lain, "A")
    mk_tugas(db, k_lain, lain, "Tugas Kelas Lain")
    lama = mk_tahun(db, "2025/2026", "Genap", 0)
    k_lama = mk_kelas(db, mk_matkul(db, "IF556", "Tahun Lama"), lama, lain, "A")
    ikut_kelas(db, "a@kampus.test", k_lama)
    mk_tugas(db, k_lama, lain, "Tugas Tahun Lama")
    mk_tugas(db, s["kelas"], s["id_dosen"], "Tugas Saya")
    html = teks(s["c"].get("/mahasiswa/tugas"))
    assert "Tugas Saya" in html and "Tugas Kelas Lain" not in html and "Tugas Tahun Lama" not in html


def test_detail_tugas_kelas_lain_404(skenario, db):
    s = skenario
    lain = mk_dosen(db, "lain@kampus.test", "Pak Lain")
    k_lain = mk_kelas(db, mk_matkul(db, "IF555", "Bukan Kelasku"), s["tahun"], lain, "A")
    t = mk_tugas(db, k_lain, lain, "Rahasia")
    assert s["c"].get(f"/mahasiswa/tugas/{t}").status_code == 404
    assert kumpul(s["c"], t, {"isi_jawaban": "x"}).status_code == 404
    assert baris_pengumpulan(db, t) is None


def test_keluar_dari_kelas_menutup_akses_tugas(skenario, db):
    t = mk_tugas(db, skenario["kelas"], skenario["id_dosen"])
    assert skenario["c"].get(f"/mahasiswa/tugas/{t}").status_code == 200
    db.execute("UPDATE peserta_kelas SET status = 'keluar'")
    assert skenario["c"].get(f"/mahasiswa/tugas/{t}").status_code == 404


# ----------------------------------------------------------------- kumpul
def test_kumpul_jawaban_teks(skenario, db):
    t = mk_tugas(db, skenario["kelas"], skenario["id_dosen"])
    r = kumpul(skenario["c"], t, {"isi_jawaban": "Ini jawabanku"})
    assert "Tugas berhasil dikumpulkan" in teks(r) and "Ini jawabanku" in teks(r)
    row = baris_pengumpulan(db, t)
    assert row["status"] == "terkumpul" and row["isi_jawaban"] == "Ini jawabanku" and row["file_path"] is None
    db.execute("SELECT 1 FROM audit_log WHERE aksi = 'tugas_dikumpulkan'")
    assert db.fetchone()


def test_kumpul_dengan_berkas_disimpan_aman(app, skenario, db):
    t = mk_tugas(db, skenario["kelas"], skenario["id_dosen"])
    kumpul(skenario["c"], t, {"berkas": berkas(PDF, "Laporan Andi.pdf")})
    row = baris_pengumpulan(db, t)
    assert row["file_asli"] == "Laporan_Andi.pdf"
    assert row["file_path"] != row["file_asli"] and row["file_path"].endswith(".pdf") and "Andi" not in row["file_path"]
    assert isi_folder(app, "jawaban") == [row["file_path"]]
    r = skenario["c"].get(f"/mahasiswa/tugas/{t}/berkas")
    assert r.status_code == 200 and r.data == PDF and "Laporan_Andi.pdf" in r.headers["Content-Disposition"]


def test_kumpul_kosong_ditolak(skenario, db):
    t = mk_tugas(db, skenario["kelas"], skenario["id_dosen"])
    assert "Isi jawaban teks atau unggah berkas" in teks(kumpul(skenario["c"], t, {"isi_jawaban": "   "}))
    assert baris_pengumpulan(db, t) is None


def test_kumpul_setelah_tenggat_ditandai_terlambat(skenario, db):
    t = mk_tugas(db, skenario["kelas"], skenario["id_dosen"], "Sudah Lewat", -2)
    r = kumpul(skenario["c"], t, {"isi_jawaban": "telat"})
    assert "melewati tenggat" in teks(r)
    assert baris_pengumpulan(db, t)["status"] == "terlambat"
    assert "Terkumpul (terlambat)" in teks(skenario["c"].get("/mahasiswa/tugas"))


@pytest.mark.parametrize("isi,nama", [(b"<html>", "x.html"), (b"MZ", "x.exe"), (b"bukan pdf", "palsu.pdf"), (b"x", "tanpaekstensi")])
def test_berkas_jawaban_berbahaya_ditolak(app, skenario, db, isi, nama):
    t = mk_tugas(db, skenario["kelas"], skenario["id_dosen"])
    r = kumpul(skenario["c"], t, {"berkas": berkas(isi, nama), "isi_jawaban": "ada teks"})
    assert "tidak diizinkan" in teks(r) or "tidak sesuai" in teks(r)
    assert baris_pengumpulan(db, t) is None and isi_folder(app, "jawaban") == []


def test_jawaban_teks_terlalu_panjang_ditolak(skenario, db):
    t = mk_tugas(db, skenario["kelas"], skenario["id_dosen"])
    assert "maksimal 10000" in teks(kumpul(skenario["c"], t, {"isi_jawaban": "a" * 10001}))
    assert baris_pengumpulan(db, t) is None


def test_berkas_melebihi_batas_ditangani_dengan_ramah(app, skenario, db):
    t = mk_tugas(db, skenario["kelas"], skenario["id_dosen"])
    app.config["MAX_CONTENT_LENGTH"] = 2048
    r = kumpul(skenario["c"], t, {"berkas": berkas(PDF + b"0" * 5000, "besar.pdf")}, follow=False)
    assert r.status_code == 413 and "melebihi batas 10 MB" in teks(r)
    assert baris_pengumpulan(db, t) is None


# ------------------------------------------------------------ perbarui
def test_perbarui_jawaban_mengganti_berkas_lama(app, skenario, db):
    t = mk_tugas(db, skenario["kelas"], skenario["id_dosen"])
    kumpul(skenario["c"], t, {"berkas": berkas(PDF, "v1.pdf"), "isi_jawaban": "v1"})
    lama = baris_pengumpulan(db, t)["file_path"]
    kumpul(skenario["c"], t, {"berkas": berkas(ZIPB, "v2.zip"), "isi_jawaban": "v2"})
    row = baris_pengumpulan(db, t)
    assert row["isi_jawaban"] == "v2" and row["file_asli"] == "v2.zip" and row["file_path"] != lama
    assert isi_folder(app, "jawaban") == [row["file_path"]]  # berkas v1 terhapus dari disk
    db.execute("SELECT COUNT(*) AS n FROM pengumpulan_tugas")
    assert db.fetchone()["n"] == 1


def test_perbarui_teks_tanpa_berkas_baru_mempertahankan_berkas(app, skenario, db):
    t = mk_tugas(db, skenario["kelas"], skenario["id_dosen"])
    kumpul(skenario["c"], t, {"berkas": berkas(PDF, "v1.pdf")})
    ada = baris_pengumpulan(db, t)["file_path"]
    kumpul(skenario["c"], t, {"isi_jawaban": "tambahan teks"})
    row = baris_pengumpulan(db, t)
    assert row["file_path"] == ada and row["isi_jawaban"] == "tambahan teks" and isi_folder(app, "jawaban") == [ada]


def test_hapus_berkas_jawaban(app, skenario, db):
    t = mk_tugas(db, skenario["kelas"], skenario["id_dosen"])
    kumpul(skenario["c"], t, {"berkas": berkas(PDF, "v1.pdf"), "isi_jawaban": "teks tetap"})
    kumpul(skenario["c"], t, {"hapus_berkas": "1", "isi_jawaban": "teks tetap"})
    row = baris_pengumpulan(db, t)
    assert row["file_path"] is None and isi_folder(app, "jawaban") == []


def test_jawaban_terkunci_setelah_dinilai_dan_nilai_terlihat(skenario, db):
    t = mk_tugas(db, skenario["kelas"], skenario["id_dosen"])
    kumpul(skenario["c"], t, {"isi_jawaban": "final"})
    p = baris_pengumpulan(db, t)["id_pengumpulan"]
    db.execute("UPDATE pengumpulan_tugas SET nilai = 90, feedback = 'Sangat baik' WHERE id_pengumpulan = %s", (p,))
    html = teks(skenario["c"].get(f"/mahasiswa/tugas/{t}"))
    assert "Nilai: 90.00" in html and "Sangat baik" in html and "tidak dapat diubah" in html and "<textarea" not in html
    assert "sudah dinilai" in teks(kumpul(skenario["c"], t, {"isi_jawaban": "ubah diam-diam"}))
    assert baris_pengumpulan(db, t)["isi_jawaban"] == "final"


# ----------------------------------------------------------- unduh berkas
def test_mahasiswa_lain_tidak_bisa_mengunduh_jawaban_orang(app, skenario, db):
    t = mk_tugas(db, skenario["kelas"], skenario["id_dosen"])
    kumpul(skenario["c"], t, {"berkas": berkas(PDF, "rahasia.pdf")})
    b = masuk_sebagai_mahasiswa(app, db, "b@kampus.test", "Budi")
    ikut_kelas(db, "b@kampus.test", skenario["kelas"])
    r = b.get(f"/mahasiswa/tugas/{t}/berkas")
    assert r.status_code == 404  # Budi belum mengumpulkan, tidak bisa melihat berkas Andi
    assert b"%PDF" not in r.data


def test_unduh_lampiran_tugas_hanya_untuk_peserta(app, skenario, db):
    dpost(dosen_login(app), f"/dosen/kelas/{skenario['kelas']}/tugas/baru",
          {"judul": "Dengan Lampiran", "tenggat_waktu": (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M"),
           "kepentingan": "Penting", "lampiran": berkas(PDF, "soal.pdf")}, content_type="multipart/form-data")
    db.execute("SELECT id_tugas FROM tugas")
    t = db.fetchone()["id_tugas"]
    r = skenario["c"].get(f"/mahasiswa/tugas/{t}/lampiran")
    assert r.status_code == 200 and r.data == PDF
    luar = masuk_sebagai_mahasiswa(app, db, "luar@kampus.test", "Orang Luar")
    assert luar.get(f"/mahasiswa/tugas/{t}/lampiran").status_code == 404
    assert app.test_client().get(f"/mahasiswa/tugas/{t}/lampiran").status_code == 302  # belum login


def test_berkas_tidak_bisa_diakses_lewat_url_langsung(app, skenario, db):
    t = mk_tugas(db, skenario["kelas"], skenario["id_dosen"])
    kumpul(skenario["c"], t, {"berkas": berkas(PDF, "x.pdf")})
    nama = baris_pengumpulan(db, t)["file_path"]
    anon = app.test_client()
    for path in (f"/static/{nama}", f"/uploads/jawaban/{nama}", f"/static/../uploads/jawaban/{nama}"):
        assert anon.get(path).status_code in (404, 308, 301)


# ------------------------------------------------------ dashboard & KRS
def test_dashboard_menampilkan_tugas_terdekat_dan_hilang_setelah_dikumpul(skenario, db):
    t1 = mk_tugas(db, skenario["kelas"], skenario["id_dosen"], "Tugas Dekat", 5)
    mk_tugas(db, skenario["kelas"], skenario["id_dosen"], "Tugas Jauh", 100)
    html = teks(skenario["c"].get("/mahasiswa/"))
    assert "Tugas Dekat" in html and "Tugas Jauh" in html
    assert html.index("Tugas Dekat") < html.index("Tugas Jauh")  # urut tenggat terdekat
    assert 'class="kt-stat-value text-warning">2</div>' in html
    kumpul(skenario["c"], t1, {"isi_jawaban": "ok"})
    html = teks(skenario["c"].get("/mahasiswa/"))
    assert "Tugas Dekat" not in html and 'class="kt-stat-value text-warning">1</div>' in html


def test_batal_krs_diblokir_setelah_mengumpulkan_lewat_alur_nyata(skenario, db):
    t = mk_tugas(db, skenario["kelas"], skenario["id_dosen"])
    kumpul(skenario["c"], t, {"isi_jawaban": "ok"})
    r = mp(skenario["c"], f"/mahasiswa/krs/batal/{skenario['kelas']}", follow_redirects=True)
    assert "sudah mengumpulkan tugas" in teks(r)


def test_alur_lengkap_dosen_beri_tugas_mahasiswa_kumpul_dosen_nilai_mahasiswa_lihat_nilai(app, skenario, db):
    dos = dosen_login(app)
    dpost(dos, f"/dosen/kelas/{skenario['kelas']}/tugas/baru",
          {"judul": "Tugas Akhir Bab", "deskripsi": "Kerjakan", "tenggat_waktu": (datetime.now() + timedelta(days=3)).strftime("%Y-%m-%dT%H:%M"),
           "kepentingan": "Penting"})
    db.execute("SELECT id_tugas FROM tugas")
    t = db.fetchone()["id_tugas"]
    assert "Tugas Akhir Bab" in teks(skenario["c"].get("/mahasiswa/tugas"))
    kumpul(skenario["c"], t, {"isi_jawaban": "Jawaban lengkap saya"})
    db.execute("SELECT id_pengumpulan FROM pengumpulan_tugas")
    p = db.fetchone()["id_pengumpulan"]
    assert "Jawaban lengkap saya" in teks(dos.get(f"/dosen/pengumpulan/{p}/nilai"))
    dpost(dos, f"/dosen/pengumpulan/{p}/nilai", {"nilai": "95", "feedback": "Mantap"})
    html = teks(skenario["c"].get(f"/mahasiswa/tugas/{t}"))
    assert "Nilai: 95.00" in html and "Mantap" in html


# ------------------------------------------------------ permintaan bersamaan
def test_kumpul_serentak_hanya_satu_baris_dan_tanpa_error_500(app, skenario, db):
    t = mk_tugas(db, skenario["kelas"], skenario["id_dosen"])
    c1 = skenario["c"]
    c2 = app.test_client()
    login(c2, "a@kampus.test")
    gerbang, hasil = threading.Barrier(2), []

    def kerja(c):
        token = csrf_token(c, "/mahasiswa/")
        gerbang.wait()
        hasil.append(c.post(f"/mahasiswa/tugas/{t}/kumpul", data={"csrf_token": token, "isi_jawaban": "serentak"}).status_code)

    th = [threading.Thread(target=kerja, args=(c,)) for c in (c1, c2)]
    [x.start() for x in th]
    [x.join() for x in th]
    db.execute("SELECT COUNT(*) AS n FROM pengumpulan_tugas")
    assert db.fetchone()["n"] == 1 and all(h == 302 for h in hasil)
