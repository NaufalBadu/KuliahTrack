import io
import re
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from tests.conftest import login, make_user, post
from tests.test_admin import mk_dosen, mk_jadwal, mk_kelas, mk_matkul, mk_tahun, teks
from tests.test_mahasiswa_krs import id_mhs, masuk_sebagai_mahasiswa

PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n"
ZIPB = b"PK\x03\x04" + b"\x00" * 30


# ----------------------------------------------------------------- bantu
def depan(jam=48):
    return (datetime.now() + timedelta(hours=jam)).strftime("%Y-%m-%dT%H:%M")


def dunia(db, email_dosen="dosen@kampus.test"):
    tahun = mk_tahun(db, aktif=1)
    id_dosen = mk_dosen(db, email_dosen, "Bu Dina")
    kelas = mk_kelas(db, mk_matkul(db, "IF101", "Pemrograman Web"), tahun, id_dosen, "A")
    mk_jadwal(db, kelas, "Senin", "08:00", "10:00", "R1")
    return dict(tahun=tahun, id_dosen=id_dosen, kelas=kelas)


def dosen_login(app, email="dosen@kampus.test"):
    c = app.test_client()
    login(c, email)
    return c


def ikut_kelas(db, email, kelas):
    db.execute("INSERT INTO peserta_kelas (id_kelas, id_mahasiswa) VALUES (%s, %s)", (kelas, id_mhs(db, email)))


def mk_tugas(db, kelas, id_dosen, judul="Tugas 1", jam=48, lampiran=None):
    db.execute("INSERT INTO tugas (id_kelas, id_dosen, judul, tenggat_waktu, lampiran) VALUES (%s, %s, %s, %s, %s)",
               (kelas, id_dosen, judul, datetime.now() + timedelta(hours=jam), lampiran))
    return db.lastrowid


def dpost(c, path, data=None, token_path="/dosen/", **kw):
    if "/pengumpulan/" in path and path.endswith("/nilai"):  # sertakan versi jawaban seperti form asli
        m = re.search(r'name="versi" value="([0-9a-f]+)"', c.get(path).get_data(as_text=True))
        if m:
            data = {"versi": m.group(1), **(data or {})}
    return post(c, path, data, token_path=token_path, **kw)


def berkas(isi=PDF, nama="soal.pdf"):
    return (io.BytesIO(isi), nama)


def isi_folder(app, sub):
    d = Path(app.config["UPLOAD_DIR"]) / sub
    return sorted(p.name for p in d.iterdir()) if d.exists() else []


# ------------------------------------------------------------------ RBAC
@pytest.mark.parametrize("role", ["admin", "mahasiswa"])
@pytest.mark.parametrize("path", ["/dosen/kelas", "/dosen/kelas/1", "/dosen/kelas/1/tugas/baru", "/dosen/tugas/1",
                                  "/dosen/pengumpulan/1/nilai", "/dosen/kelas/1/nilai", "/dosen/kelas/1/nilai.csv"])
def test_halaman_dosen_menolak_role_lain(app, db, role, path):
    make_user(db, role, "x@kampus.test")
    c = app.test_client()
    login(c, "x@kampus.test")
    assert c.get(path).status_code == 403


# ---------------------------------------------------------------- kelas
def test_dosen_hanya_melihat_kelas_sendiri(app, db):
    d = dunia(db)
    lain = mk_dosen(db, "lain@kampus.test", "Pak Lain")
    k_lain = mk_kelas(db, mk_matkul(db, "IF999", "Matkul Dosen Lain"), d["tahun"], lain, "A")
    c = dosen_login(app)
    html = teks(c.get("/dosen/kelas"))
    assert "Pemrograman Web" in html and "Matkul Dosen Lain" not in html
    assert c.get(f"/dosen/kelas/{d['kelas']}").status_code == 200
    assert c.get(f"/dosen/kelas/{k_lain}").status_code == 404
    assert c.get(f"/dosen/kelas/{k_lain}/tugas/baru").status_code == 404


def test_detail_kelas_menampilkan_peserta_dan_jadwal(app, db):
    d = dunia(db)
    masuk_sebagai_mahasiswa(app, db, "a@kampus.test", "Andi Wijaya")
    ikut_kelas(db, "a@kampus.test", d["kelas"])
    html = teks(dosen_login(app).get(f"/dosen/kelas/{d['kelas']}"))
    assert "Andi Wijaya" in html and "Senin 08:00-10:00 (R1)" in html and "Peserta (1)" in html


# ----------------------------------------------------------------- tugas
def tugas_data(**kw):
    d = dict(judul="Tugas ERD", deskripsi="Buat ERD", tenggat_waktu=depan(), kepentingan="Penting")
    d.update(kw)
    return d


def test_buat_tugas_tanpa_lampiran(app, db):
    d = dunia(db)
    c = dosen_login(app)
    r = dpost(c, f"/dosen/kelas/{d['kelas']}/tugas/baru", tugas_data(), follow_redirects=True)
    assert "Tugas berhasil dibuat" in teks(r) and "Tugas ERD" in teks(r)
    db.execute("SELECT id_dosen, lampiran FROM tugas")
    row = db.fetchone()
    assert row == {"id_dosen": d["id_dosen"], "lampiran": None}


def test_buat_tugas_dengan_lampiran_disimpan_aman(app, db):
    d = dunia(db)
    c = dosen_login(app)
    dpost(c, f"/dosen/kelas/{d['kelas']}/tugas/baru", {**tugas_data(), "lampiran": berkas(PDF, "Soal ../../Latihan.pdf")},
          content_type="multipart/form-data")
    db.execute("SELECT id_tugas, lampiran FROM tugas")
    row = db.fetchone()
    nama = row["lampiran"]
    assert nama.endswith("Latihan.pdf") and "/" not in nama and "\\" not in nama and ".." not in nama
    assert isi_folder(app, "tugas") == [nama]
    r = c.get(f"/dosen/tugas/{row['id_tugas']}/lampiran")
    assert r.status_code == 200 and r.data == PDF
    assert "attachment" in r.headers["Content-Disposition"] and r.headers["X-Content-Type-Options"] == "nosniff"


@pytest.mark.parametrize("ubah,pesan", [
    (dict(judul=""), "Judul tugas wajib"),
    (dict(judul="x" * 151), "Judul tugas wajib"),
    (dict(tenggat_waktu=""), "Tenggat waktu wajib"),
    (dict(tenggat_waktu="besok sore"), "Tenggat waktu wajib"),
    (dict(tenggat_waktu=depan(-2)), "harus di masa depan"),
    (dict(kepentingan="Genting"), "Penting atau Biasa"),
])
def test_buat_tugas_validasi(app, db, ubah, pesan):
    d = dunia(db)
    r = dpost(dosen_login(app), f"/dosen/kelas/{d['kelas']}/tugas/baru", tugas_data(**ubah))
    assert r.status_code == 400 and pesan in teks(r)
    db.execute("SELECT COUNT(*) AS n FROM tugas")
    assert db.fetchone()["n"] == 0


@pytest.mark.parametrize("isi,nama,pesan", [
    (b"<script>alert(1)</script>", "x.html", "tidak diizinkan"),
    (b"MZ\x90\x00", "virus.exe", "tidak diizinkan"),
    (b"bukan pdf sungguhan", "palsu.pdf", "tidak sesuai dengan ekstensinya"),
    (b"bukan zip", "palsu.docx", "tidak sesuai dengan ekstensinya"),
    (b"GIF89a", "gambar.png", "tidak sesuai dengan ekstensinya"),
])
def test_lampiran_berbahaya_ditolak(app, db, isi, nama, pesan):
    d = dunia(db)
    r = dpost(dosen_login(app), f"/dosen/kelas/{d['kelas']}/tugas/baru", {**tugas_data(), "lampiran": berkas(isi, nama)},
              content_type="multipart/form-data")
    assert r.status_code == 400 and pesan in teks(r)
    assert isi_folder(app, "tugas") == []
    db.execute("SELECT COUNT(*) AS n FROM tugas")
    assert db.fetchone()["n"] == 0


def test_ubah_tugas_ganti_dan_hapus_lampiran(app, db):
    d = dunia(db)
    c = dosen_login(app)
    dpost(c, f"/dosen/kelas/{d['kelas']}/tugas/baru", {**tugas_data(), "lampiran": berkas(PDF, "lama.pdf")}, content_type="multipart/form-data")
    db.execute("SELECT id_tugas, lampiran FROM tugas")
    t = db.fetchone()
    dpost(c, f"/dosen/tugas/{t['id_tugas']}/ubah", {**tugas_data(judul="Judul Baru"), "lampiran": berkas(ZIPB, "baru.zip")}, content_type="multipart/form-data")
    db.execute("SELECT judul, lampiran FROM tugas")
    row = db.fetchone()
    assert row["judul"] == "Judul Baru" and row["lampiran"].endswith("baru.zip")
    assert isi_folder(app, "tugas") == [row["lampiran"]]  # berkas lama terhapus dari disk
    dpost(c, f"/dosen/tugas/{t['id_tugas']}/ubah", {**tugas_data(judul="Judul Baru"), "hapus_lampiran": "1"})
    db.execute("SELECT lampiran FROM tugas")
    assert db.fetchone()["lampiran"] is None and isi_folder(app, "tugas") == []


def test_hapus_tugas_aturan(app, db):
    d = dunia(db)
    masuk_sebagai_mahasiswa(app, db, "a@kampus.test")
    ikut_kelas(db, "a@kampus.test", d["kelas"])
    kosong, terisi = mk_tugas(db, d["kelas"], d["id_dosen"], "Kosong"), mk_tugas(db, d["kelas"], d["id_dosen"], "Terisi")
    db.execute("INSERT INTO pengumpulan_tugas (id_tugas, id_mahasiswa, waktu_kumpul) VALUES (%s, %s, NOW())", (terisi, id_mhs(db, "a@kampus.test")))
    c = dosen_login(app)
    assert "sudah memiliki 1 pengumpulan" in teks(dpost(c, f"/dosen/tugas/{terisi}/hapus", follow_redirects=True))
    assert "dihapus" in teks(dpost(c, f"/dosen/tugas/{kosong}/hapus", follow_redirects=True))
    db.execute("SELECT judul FROM tugas")
    assert [r["judul"] for r in db.fetchall()] == ["Terisi"]


def test_dosen_lain_tidak_bisa_mengubah_atau_menghapus_tugas(app, db):
    d = dunia(db)
    mk_dosen(db, "lain@kampus.test", "Pak Lain")
    t = mk_tugas(db, d["kelas"], d["id_dosen"])
    c = dosen_login(app, "lain@kampus.test")
    assert c.get(f"/dosen/tugas/{t}").status_code == 404
    assert dpost(c, f"/dosen/tugas/{t}/ubah", tugas_data(judul="Dibajak")).status_code == 404
    assert dpost(c, f"/dosen/tugas/{t}/hapus").status_code == 404
    db.execute("SELECT judul FROM tugas WHERE id_tugas = %s", (t,))
    assert db.fetchone()["judul"] == "Tugas 1"


# ------------------------------------------------- status & penilaian
def kumpul_langsung(db, id_tugas, email, terlambat=False, isi="jawaban saya", file_path=None, file_asli=None):
    db.execute(
        "INSERT INTO pengumpulan_tugas (id_tugas, id_mahasiswa, isi_jawaban, file_path, file_asli, waktu_kumpul, status) "
        "VALUES (%s, %s, %s, %s, %s, NOW(), %s)",
        (id_tugas, id_mhs(db, email), isi, file_path, file_asli, "terlambat" if terlambat else "terkumpul"))
    return db.lastrowid


def test_detail_tugas_menampilkan_status_setiap_mahasiswa(app, db):
    d = dunia(db)
    for em, nm in [("a@kampus.test", "Andi"), ("b@kampus.test", "Budi"), ("c@kampus.test", "Cici")]:
        masuk_sebagai_mahasiswa(app, db, em, nm)
        ikut_kelas(db, em, d["kelas"])
    t = mk_tugas(db, d["kelas"], d["id_dosen"])
    kumpul_langsung(db, t, "a@kampus.test")
    kumpul_langsung(db, t, "b@kampus.test", terlambat=True)
    html = teks(dosen_login(app).get(f"/dosen/tugas/{t}"))
    assert "Terkumpul" in html and "Terlambat" in html and "Belum mengumpulkan" in html
    assert "Peserta</div><div class=\"kt-stat-value\">3" in html.replace("\n", "").replace("  ", "")


def test_beri_nilai_valid(app, db):
    d = dunia(db)
    masuk_sebagai_mahasiswa(app, db, "a@kampus.test", "Andi")
    ikut_kelas(db, "a@kampus.test", d["kelas"])
    t = mk_tugas(db, d["kelas"], d["id_dosen"])
    p = kumpul_langsung(db, t, "a@kampus.test")
    c = dosen_login(app)
    r = dpost(c, f"/dosen/pengumpulan/{p}/nilai", {"nilai": "85,5", "feedback": "Bagus"}, follow_redirects=True)
    assert "Nilai Andi disimpan" in teks(r)
    db.execute("SELECT nilai, feedback, dinilai_oleh, dinilai_pada FROM pengumpulan_tugas WHERE id_pengumpulan = %s", (p,))
    row = db.fetchone()
    assert float(row["nilai"]) == 85.5 and row["feedback"] == "Bagus" and row["dinilai_oleh"] == d["id_dosen"] and row["dinilai_pada"]


@pytest.mark.parametrize("nilai", ["", "abc", "101", "-1", "85.555", "NaN", "Infinity", "1e2"])
def test_nilai_tidak_valid_ditolak(app, db, nilai):
    d = dunia(db)
    masuk_sebagai_mahasiswa(app, db, "a@kampus.test")
    ikut_kelas(db, "a@kampus.test", d["kelas"])
    p = kumpul_langsung(db, mk_tugas(db, d["kelas"], d["id_dosen"]), "a@kampus.test")
    r = dpost(dosen_login(app), f"/dosen/pengumpulan/{p}/nilai", {"nilai": nilai})
    assert r.status_code == 400 and "angka 0-100" in teks(r)
    db.execute("SELECT nilai FROM pengumpulan_tugas WHERE id_pengumpulan = %s", (p,))
    assert db.fetchone()["nilai"] is None


def test_nilai_batas_0_dan_100_diterima(app, db):
    d = dunia(db)
    masuk_sebagai_mahasiswa(app, db, "a@kampus.test")
    ikut_kelas(db, "a@kampus.test", d["kelas"])
    p = kumpul_langsung(db, mk_tugas(db, d["kelas"], d["id_dosen"]), "a@kampus.test")
    c = dosen_login(app)
    for v in ("0", "100"):
        assert dpost(c, f"/dosen/pengumpulan/{p}/nilai", {"nilai": v}).status_code == 302


def test_dosen_lain_tidak_bisa_menilai(app, db):
    d = dunia(db)
    mk_dosen(db, "lain@kampus.test", "Pak Lain")
    masuk_sebagai_mahasiswa(app, db, "a@kampus.test")
    ikut_kelas(db, "a@kampus.test", d["kelas"])
    p = kumpul_langsung(db, mk_tugas(db, d["kelas"], d["id_dosen"]), "a@kampus.test")
    c = dosen_login(app, "lain@kampus.test")
    assert c.get(f"/dosen/pengumpulan/{p}/nilai").status_code == 404
    assert dpost(c, f"/dosen/pengumpulan/{p}/nilai", {"nilai": "100"}).status_code == 404
    assert c.get(f"/dosen/pengumpulan/{p}/berkas").status_code == 404
    db.execute("SELECT nilai FROM pengumpulan_tugas WHERE id_pengumpulan = %s", (p,))
    assert db.fetchone()["nilai"] is None


def test_dosen_mengunduh_berkas_jawaban_mahasiswa(app, db):
    d = dunia(db)
    masuk_sebagai_mahasiswa(app, db, "a@kampus.test")
    ikut_kelas(db, "a@kampus.test", d["kelas"])
    simpan = Path(app.config["UPLOAD_DIR"]) / "jawaban"
    simpan.mkdir(parents=True)
    (simpan / "abc123.pdf").write_bytes(PDF)
    p = kumpul_langsung(db, mk_tugas(db, d["kelas"], d["id_dosen"]), "a@kampus.test", file_path="abc123.pdf", file_asli="Laporan Andi.pdf")
    r = dosen_login(app).get(f"/dosen/pengumpulan/{p}/berkas")
    assert r.status_code == 200 and r.data == PDF and "Laporan Andi.pdf" in r.headers["Content-Disposition"]


# --------------------------------------------------------- rekap nilai
def siapkan_rekap(app, db):
    d = dunia(db)
    for em, nm in [("a@kampus.test", "Andi"), ("b@kampus.test", "=CMD|' /C calc'!A0")]:
        masuk_sebagai_mahasiswa(app, db, em, nm)
        ikut_kelas(db, em, d["kelas"])
    t1, t2 = mk_tugas(db, d["kelas"], d["id_dosen"], "Tugas 1", 24), mk_tugas(db, d["kelas"], d["id_dosen"], "Tugas 2", 48)
    for t, em, n in [(t1, "a@kampus.test", 80), (t2, "a@kampus.test", 90), (t1, "b@kampus.test", 70)]:
        p = kumpul_langsung(db, t, em)
        db.execute("UPDATE pengumpulan_tugas SET nilai = %s WHERE id_pengumpulan = %s", (n, p))
    return d


def test_halaman_rekap_nilai(app, db):
    d = siapkan_rekap(app, db)
    html = teks(dosen_login(app).get(f"/dosen/kelas/{d['kelas']}/nilai"))
    assert "Tugas 1" in html and "Tugas 2" in html and "85.00" in html and "70.00" in html


def test_rekap_csv_isi_dan_proteksi_formula(app, db):
    d = siapkan_rekap(app, db)
    r = dosen_login(app).get(f"/dosen/kelas/{d['kelas']}/nilai.csv")
    assert r.status_code == 200 and "attachment" in r.headers["Content-Disposition"] and "rekap-nilai-IF101-A.csv" in r.headers["Content-Disposition"]
    isi = r.get_data(as_text=True)
    assert isi.startswith("\ufeff")
    baris = isi.lstrip("\ufeff").strip().splitlines()
    assert baris[0] == "NIM,Nama,Tugas 1,Tugas 2,Rata-rata"
    # urut nama: "=CMD..." lebih dulu daripada "Andi"
    assert "'=CMD" in baris[1] and ",=CMD" not in baris[1]  # tidak ada sel yang diawali '='
    assert baris[1].endswith("70.00,,70.00")
    assert baris[2].endswith("Andi,80.00,90.00,85.00")


def test_rekap_dosen_lain_ditolak(app, db):
    d = siapkan_rekap(app, db)
    mk_dosen(db, "lain@kampus.test", "Pak Lain")
    c = dosen_login(app, "lain@kampus.test")
    assert c.get(f"/dosen/kelas/{d['kelas']}/nilai").status_code == 404
    assert c.get(f"/dosen/kelas/{d['kelas']}/nilai.csv").status_code == 404


# ----------------------------------------------------------- dashboard
def test_dashboard_dosen_menampilkan_kelas_dan_antrean_nilai(app, db):
    d = dunia(db)
    masuk_sebagai_mahasiswa(app, db, "a@kampus.test", "Andi Wijaya")
    ikut_kelas(db, "a@kampus.test", d["kelas"])
    kumpul_langsung(db, mk_tugas(db, d["kelas"], d["id_dosen"], "Tugas Antre"), "a@kampus.test")
    html = teks(dosen_login(app).get("/dosen/"))
    assert "Pemrograman Web" in html and "Andi Wijaya" in html and "Tugas Antre" in html
    assert 'class="kt-stat-value text-warning">1</div>' in html


def test_menu_dosen_di_navbar(app, db):
    dunia(db)
    html = teks(dosen_login(app).get("/dosen/"))
    for label in ("Dashboard", "Kelas Saya"):
        assert f">{label}</a>" in html
