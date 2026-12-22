import threading

import mysql.connector
import pytest

from tests.conftest import csrf_token, login, make_user, post
from tests.test_admin import mk_dosen, mk_jadwal, mk_kelas, mk_matkul, mk_tahun, teks


# ----------------------------------------------------------------- bantu
def id_mhs(db, email):
    db.execute("SELECT m.id_mahasiswa FROM mahasiswa m JOIN users u ON u.id_user = m.id_user WHERE u.email = %s", (email,))
    return db.fetchone()["id_mahasiswa"]


def masuk_sebagai_mahasiswa(app, db, email="mhs@kampus.test", nama="Mahasiswa Uji"):
    make_user(db, "mahasiswa", email, nama=nama)
    c = app.test_client()
    login(c, email)
    return c


@pytest.fixture
def mhs(app, db):
    return masuk_sebagai_mahasiswa(app, db)


def mpost(client, path, **kw):
    return post(client, path, {}, token_path="/mahasiswa/", follow_redirects=True, **kw)


def peserta(db, id_kelas, status="aktif"):
    db.execute("SELECT COUNT(*) AS n FROM peserta_kelas WHERE id_kelas = %s AND status = %s", (id_kelas, status))
    return db.fetchone()["n"]


def dunia(db, sks=3):
    """Satu tahun aktif, satu dosen, dan satu kelas siap diambil dengan jadwal Senin 08:00-10:00."""
    tahun = mk_tahun(db, aktif=1)
    dosen = mk_dosen(db, "dosen@kampus.test", "Bu Dina")
    matkul = mk_matkul(db, "IF101", "Pemrograman Web", sks)
    kelas = mk_kelas(db, matkul, tahun, dosen, "A")
    mk_jadwal(db, kelas, "Senin", "08:00", "10:00", "R1")
    return dict(tahun=tahun, dosen=dosen, matkul=matkul, kelas=kelas)


# ------------------------------------------------------------------ RBAC
@pytest.mark.parametrize("role", ["admin", "dosen"])
@pytest.mark.parametrize("path", ["/mahasiswa/krs", "/mahasiswa/jadwal"])
def test_halaman_krs_hanya_untuk_mahasiswa(app, db, role, path):
    make_user(db, role, "x@kampus.test")
    c = app.test_client()
    login(c, "x@kampus.test")
    assert c.get(path).status_code == 403


def test_aksi_krs_oleh_dosen_ditolak(app, db):
    d = dunia(db)
    make_user(db, "dosen", "x@kampus.test")
    c = app.test_client()
    login(c, "x@kampus.test")
    r = post(c, f"/mahasiswa/krs/ambil/{d['kelas']}", {}, token_path="/dosen/")
    assert r.status_code == 403 and peserta(db, d["kelas"]) == 0


# ------------------------------------------------------------ halaman KRS
def test_krs_tanpa_tahun_aktif(mhs, db):
    mk_tahun(db, aktif=0)
    html = teks(mhs.get("/mahasiswa/krs"))
    assert "Belum ada semester aktif" in html


def test_krs_hanya_menampilkan_kelas_tahun_aktif(mhs, db):
    d = dunia(db)
    lama = mk_tahun(db, "2025/2026", "Genap", 0)
    mk_kelas(db, mk_matkul(db, "IF999", "Matkul Tahun Lama"), lama, d["dosen"])
    html = teks(mhs.get("/mahasiswa/krs"))
    assert "Pemrograman Web" in html and "Matkul Tahun Lama" not in html


def test_krs_pencarian(mhs, db):
    d = dunia(db)
    mk_kelas(db, mk_matkul(db, "IF102", "Basis Data"), d["tahun"], d["dosen"])
    html = teks(mhs.get("/mahasiswa/krs?q=Basis"))
    assert "Basis Data" in html and "Pemrograman Web" not in html


# ---------------------------------------------------------- ambil kelas
def test_ambil_kelas_berhasil(mhs, db):
    d = dunia(db)
    r = mpost(mhs, f"/mahasiswa/krs/ambil/{d['kelas']}")
    assert "berhasil diambil" in teks(r)
    assert peserta(db, d["kelas"]) == 1
    html = teks(mhs.get("/mahasiswa/krs"))
    assert "Kelas yang Saya Ambil (1)" in html and "3 / 24 SKS" in html
    db.execute("SELECT aksi FROM audit_log WHERE aksi = 'krs_ambil'")
    assert db.fetchone() is not None


def test_ambil_kelas_dua_kali_ditolak(mhs, db):
    d = dunia(db)
    mpost(mhs, f"/mahasiswa/krs/ambil/{d['kelas']}")
    r = mpost(mhs, f"/mahasiswa/krs/ambil/{d['kelas']}")
    assert "sudah mengambil kelas ini" in teks(r) and peserta(db, d["kelas"]) == 1


def test_mata_kuliah_sama_di_kelas_lain_ditolak(mhs, db):
    d = dunia(db)
    kelas_b = mk_kelas(db, d["matkul"], d["tahun"], d["dosen"], "B")
    mk_jadwal(db, kelas_b, "Selasa", "08:00", "10:00", "R2")
    mpost(mhs, f"/mahasiswa/krs/ambil/{d['kelas']}")
    r = mpost(mhs, f"/mahasiswa/krs/ambil/{kelas_b}")
    assert "sudah mengambil IF101 di kelas A" in teks(r) and peserta(db, kelas_b) == 0


def test_kelas_penuh_ditolak_dan_ditandai(app, db):
    d = dunia(db)
    db.execute("UPDATE kelas_kuliah SET kapasitas = 1 WHERE id_kelas = %s", (d["kelas"],))
    a = masuk_sebagai_mahasiswa(app, db, "a@kampus.test", "Andi")
    b = masuk_sebagai_mahasiswa(app, db, "b@kampus.test", "Budi")
    mpost(a, f"/mahasiswa/krs/ambil/{d['kelas']}")
    assert "Kelas penuh." in teks(b.get("/mahasiswa/krs"))
    r = mpost(b, f"/mahasiswa/krs/ambil/{d['kelas']}")
    assert "sudah penuh" in teks(r) and peserta(db, d["kelas"]) == 1


def test_bentrok_dengan_kelas_yang_sudah_diambil(mhs, db):
    d = dunia(db)
    k2 = mk_kelas(db, mk_matkul(db, "IF102", "Basis Data"), d["tahun"], mk_dosen(db, "d2@kampus.test", "Pak Raka"))
    mk_jadwal(db, k2, "Senin", "09:00", "11:00", "R2")
    mpost(mhs, f"/mahasiswa/krs/ambil/{d['kelas']}")
    assert "Bentrok dengan IF101 kelas A pada Senin 08:00-10:00" in teks(mhs.get("/mahasiswa/krs"))  # tampil sebagai peringatan
    r = mpost(mhs, f"/mahasiswa/krs/ambil/{k2}")
    assert "Bentrok dengan IF101 kelas A pada Senin 08:00-10:00" in teks(r) and peserta(db, k2) == 0


def test_jadwal_berurutan_dan_hari_lain_tidak_bentrok(mhs, db):
    d = dunia(db)
    dosen2 = mk_dosen(db, "d2@kampus.test", "Pak Raka")
    berurutan = mk_kelas(db, mk_matkul(db, "IF102", "Basis Data"), d["tahun"], dosen2)
    mk_jadwal(db, berurutan, "Senin", "10:00", "12:00", "R2")
    hari_lain = mk_kelas(db, mk_matkul(db, "IF103", "Jaringan"), d["tahun"], dosen2)
    mk_jadwal(db, hari_lain, "Selasa", "08:00", "10:00", "R2")
    for k in (d["kelas"], berurutan, hari_lain):
        assert "berhasil diambil" in teks(mpost(mhs, f"/mahasiswa/krs/ambil/{k}"))


def test_batas_sks_per_semester(mhs, db):
    d = dunia(db)
    ids = []
    for i, hari in enumerate(["Selasa", "Rabu", "Kamis"]):
        m = mk_matkul(db, f"BIG{i}", f"Besar {i}", 12 if i < 2 else 1)
        k = mk_kelas(db, m, d["tahun"], d["dosen"], "A")
        mk_jadwal(db, k, hari, "08:00", "10:00", f"R{i + 5}")
        ids.append(k)
    assert "berhasil" in teks(mpost(mhs, f"/mahasiswa/krs/ambil/{ids[0]}"))
    assert "berhasil" in teks(mpost(mhs, f"/mahasiswa/krs/ambil/{ids[1]}"))      # 24 SKS tepat
    r = mpost(mhs, f"/mahasiswa/krs/ambil/{ids[2]}")                              # 25 SKS
    assert "melebihi batas 24" in teks(r) and peserta(db, ids[2]) == 0


def test_kelas_tahun_nonaktif_atau_tidak_ada_ditolak(mhs, db):
    d = dunia(db)
    lama = mk_tahun(db, "2025/2026", "Genap", 0)
    k_lama = mk_kelas(db, mk_matkul(db, "IF888", "Lama"), lama, d["dosen"])
    assert "tidak tersedia pada semester aktif" in teks(mpost(mhs, f"/mahasiswa/krs/ambil/{k_lama}"))
    assert "tidak tersedia pada semester aktif" in teks(mpost(mhs, "/mahasiswa/krs/ambil/99999"))
    assert peserta(db, k_lama) == 0


def test_ambil_tanpa_tahun_aktif(mhs, db):
    mk_tahun(db, aktif=0)
    r = mpost(mhs, "/mahasiswa/krs/ambil/1")
    assert "Belum ada tahun akademik aktif" in teks(r)


# ------------------------------------------------------------ batal kelas
def test_batal_kelas_membebaskan_kursi_dan_bisa_diambil_lagi(app, db):
    d = dunia(db)
    db.execute("UPDATE kelas_kuliah SET kapasitas = 1 WHERE id_kelas = %s", (d["kelas"],))
    a = masuk_sebagai_mahasiswa(app, db, "a@kampus.test", "Andi")
    b = masuk_sebagai_mahasiswa(app, db, "b@kampus.test", "Budi")
    mpost(a, f"/mahasiswa/krs/ambil/{d['kelas']}")
    assert "sudah penuh" in teks(mpost(b, f"/mahasiswa/krs/ambil/{d['kelas']}"))
    assert "dibatalkan dari KRS" in teks(mpost(a, f"/mahasiswa/krs/batal/{d['kelas']}"))
    assert peserta(db, d["kelas"], "keluar") == 1
    assert "berhasil diambil" in teks(mpost(b, f"/mahasiswa/krs/ambil/{d['kelas']}"))   # kursi bebas
    # a membatalkan lalu ambil lagi (kursi sudah diambil b) -> penuh; setelah b keluar, a bisa kembali
    mpost(b, f"/mahasiswa/krs/batal/{d['kelas']}")
    assert "berhasil diambil" in teks(mpost(a, f"/mahasiswa/krs/ambil/{d['kelas']}"))
    db.execute("SELECT COUNT(*) AS n FROM peserta_kelas WHERE id_mahasiswa = %s", (id_mhs(db, "a@kampus.test"),))
    assert db.fetchone()["n"] == 1  # baris yang sama diaktifkan lagi, bukan duplikat


def test_batal_diblokir_bila_sudah_mengumpulkan_tugas(mhs, db):
    d = dunia(db)
    mpost(mhs, f"/mahasiswa/krs/ambil/{d['kelas']}")
    db.execute("INSERT INTO tugas (id_kelas, id_dosen, judul, tenggat_waktu) VALUES (%s, %s, 'Tugas 1', NOW() + INTERVAL 1 DAY)",
               (d["kelas"], d["dosen"]))
    id_tugas = db.lastrowid
    db.execute("INSERT INTO pengumpulan_tugas (id_tugas, id_mahasiswa, waktu_kumpul) VALUES (%s, %s, NOW())",
               (id_tugas, id_mhs(db, "mhs@kampus.test")))
    r = mpost(mhs, f"/mahasiswa/krs/batal/{d['kelas']}")
    assert "sudah mengumpulkan tugas" in teks(r) and peserta(db, d["kelas"]) == 1


def test_batal_kelas_yang_bukan_milik_sendiri(mhs, db):
    d = dunia(db)
    r = mpost(mhs, f"/mahasiswa/krs/batal/{d['kelas']}")
    assert "tidak ada dalam KRS Anda" in teks(r)


# --------------------------------------------------- jadwal dan dashboard
def test_jadwal_mingguan_hanya_kelas_sendiri(app, db):
    d = dunia(db)
    k2 = mk_kelas(db, mk_matkul(db, "IF102", "Basis Data"), d["tahun"], mk_dosen(db, "d2@kampus.test", "Pak Raka"))
    mk_jadwal(db, k2, "Rabu", "13:00", "15:00", "R9")
    a = masuk_sebagai_mahasiswa(app, db, "a@kampus.test", "Andi")
    b = masuk_sebagai_mahasiswa(app, db, "b@kampus.test", "Budi")
    mpost(a, f"/mahasiswa/krs/ambil/{d['kelas']}")
    mpost(b, f"/mahasiswa/krs/ambil/{k2}")
    ja, jb = teks(a.get("/mahasiswa/jadwal")), teks(b.get("/mahasiswa/jadwal"))
    assert "Pemrograman Web" in ja and "08:00 - 10:00" in ja and "Basis Data" not in ja
    assert "Basis Data" in jb and "13:00 - 15:00" in jb and "Pemrograman Web" not in jb


def test_jadwal_kosong_mengarahkan_ke_krs(mhs, db):
    dunia(db)
    assert "Belum ada jadwal" in teks(mhs.get("/mahasiswa/jadwal"))


def test_dashboard_menampilkan_sks_dan_jadwal_hari_ini(mhs, db, monkeypatch):
    d = dunia(db)
    mpost(mhs, f"/mahasiswa/krs/ambil/{d['kelas']}")
    monkeypatch.setattr("blueprints.mahasiswa.dashboard.hari_ini", lambda: "Senin")
    html = teks(mhs.get("/mahasiswa/"))
    assert "Jadwal Hari Ini (Senin)" in html and "Pemrograman Web" in html and "08:00 - 10:00" in html
    assert 'class="kt-stat-value ">3</div>' in html  # 3 SKS
    monkeypatch.setattr("blueprints.mahasiswa.dashboard.hari_ini", lambda: "Minggu")
    assert "Tidak ada kuliah hari ini" in teks(mhs.get("/mahasiswa/"))


def test_dashboard_tanpa_kelas_mengarahkan_ke_krs(mhs, db, monkeypatch):
    dunia(db)
    monkeypatch.setattr("blueprints.mahasiswa.dashboard.hari_ini", lambda: "Senin")
    assert "Belum ada kelas" in teks(mhs.get("/mahasiswa/"))


def test_menu_mahasiswa_di_navbar(mhs):
    html = teks(mhs.get("/mahasiswa/"))
    for label in ("Dashboard", "KRS", "Jadwal"):
        assert f">{label}</a>" in html


def test_admin_melihat_peserta_kelas(app, db):
    d = dunia(db)
    m = masuk_sebagai_mahasiswa(app, db, "a@kampus.test", "Andi Wijaya")
    mpost(m, f"/mahasiswa/krs/ambil/{d['kelas']}")
    make_user(db, "admin", "admin@kampus.test")
    adm = app.test_client()
    login(adm, "admin@kampus.test")
    html = teks(adm.get(f"/admin/kelas/{d['kelas']}"))
    assert "Peserta Kelas (1)" in html and "Andi Wijaya" in html


# ----------------------------------------------------- init-db dan galat DB
def test_cli_init_db(app, db):
    runner = app.test_cli_runner()
    batal = runner.invoke(args=["init-db"], input="n\n")
    assert batal.exit_code != 0
    r = runner.invoke(args=["init-db", "--yes"])
    assert r.exit_code == 0 and "16 tabel dibuat" in r.output
    db.execute("SHOW TABLES")
    assert len(db.fetchall()) == 16


def test_halaman_galat_database_menampilkan_kode(app, db, monkeypatch):
    make_user(db, "admin", "admin@kampus.test")
    c = app.test_client()
    login(c, "admin@kampus.test")

    def rusak():
        raise mysql.connector.Error("Table 'rahasia.users' doesn't exist", errno=1146)

    monkeypatch.setattr("blueprints.admin.dashboard.get_db_cursor", rusak)
    r = c.get("/admin/")
    html = teks(r)
    assert r.status_code == 500 and "Kode galat MySQL: 1146" in html
    assert "rahasia.users" not in html  # pesan lengkap tidak bocor saat bukan mode debug


# ------------------------------------------------- permintaan bersamaan
def _kirim_serentak(klien_dan_url):
    gerbang = threading.Barrier(len(klien_dan_url))
    hasil = []

    def kerja(c, url):
        token = csrf_token(c, "/mahasiswa/")
        gerbang.wait()  # semua permintaan dikirim pada saat yang sama
        hasil.append(c.post(url, data={"csrf_token": token}).status_code)

    th = [threading.Thread(target=kerja, args=(c, u)) for c, u in klien_dan_url]
    [t.start() for t in th]
    [t.join() for t in th]
    return hasil


def test_rebutan_kursi_terakhir_tidak_melebihi_kapasitas(app, db):
    d = dunia(db)
    db.execute("UPDATE kelas_kuliah SET kapasitas = 3 WHERE id_kelas = %s", (d["kelas"],))
    klien = [masuk_sebagai_mahasiswa(app, db, f"m{i}@kampus.test", f"Mahasiswa {i}") for i in range(10)]
    status = _kirim_serentak([(c, f"/mahasiswa/krs/ambil/{d['kelas']}") for c in klien])
    assert peserta(db, d["kelas"]) == 3
    assert all(s == 302 for s in status)  # tidak ada error 500


def test_klik_ganda_mahasiswa_yang_sama_hanya_satu_baris(app, db):
    d = dunia(db)
    c = masuk_sebagai_mahasiswa(app, db, "dobel@kampus.test", "Dobel")
    c2 = app.test_client()
    login(c2, "dobel@kampus.test")
    status = _kirim_serentak([(c, f"/mahasiswa/krs/ambil/{d['kelas']}"), (c2, f"/mahasiswa/krs/ambil/{d['kelas']}")])
    assert peserta(db, d["kelas"]) == 1
    assert all(s == 302 for s in status)
