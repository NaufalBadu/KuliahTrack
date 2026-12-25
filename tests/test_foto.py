"""Foto profil dan menu samping."""
import io

from tests.conftest import login, make_user, post
from tests.test_admin import teks

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32


def kirim(c, alamat="/foto", nama="saya.png", isi=PNG):
    return post(c, alamat, {"foto": (io.BytesIO(isi), nama)}, token_path="/ganti-password",
                content_type="multipart/form-data")


def masuk(app, db, role, email):
    uid = make_user(db, role, email)
    c = app.test_client()
    login(c, email)
    return c, uid


def foto(db, uid):
    db.execute("SELECT foto FROM users WHERE id_user = %s", (uid,))
    return db.fetchone()["foto"]


def test_unggah_tampil_di_menu_dan_hanya_pemilik_atau_admin(app, db):
    m, uid = masuk(app, db, "mahasiswa", "a@kampus.test")
    html = teks(m.get("/mahasiswa/"))
    assert "kt-foto-inisial" in html and 'id="ktSidebar"' in html
    assert kirim(m).status_code == 302 and foto(db, uid)
    assert f'src="/foto/{uid}' in teks(m.get("/mahasiswa/"))
    assert m.get(f"/foto/{uid}").data == PNG

    lain, _ = masuk(app, db, "mahasiswa", "b@kampus.test")
    assert lain.get(f"/foto/{uid}").status_code == 403
    admin, _ = masuk(app, db, "admin", "adm@kampus.test")
    assert admin.get(f"/foto/{uid}").status_code == 200

    post(m, "/foto", {"hapus": "1"}, token_path="/ganti-password")
    assert foto(db, uid) is None and m.get(f"/foto/{uid}").status_code == 404
    assert kirim(admin, f"/admin/pengguna/{uid}/foto").status_code == 302 and foto(db, uid)
    assert kirim(m, f"/admin/pengguna/{uid}/foto").status_code == 403


def test_berkas_bukan_foto_ditolak(app, db):
    m, uid = masuk(app, db, "mahasiswa", "a@kampus.test")
    kirim(m, nama="x.pdf", isi=b"%PDF-1.4")
    kirim(m, nama="x.png", isi=b"<script>alert(1)</script>")
    assert foto(db, uid) is None
