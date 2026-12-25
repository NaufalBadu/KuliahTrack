"""Penyimpanan berkas unggahan yang aman.

- Disimpan di luar folder static/ (tidak bisa dibuka lewat URL langsung).
- Nama di disk acak (uuid), nama asli hanya dipakai sebagai nama unduhan.
- Hanya ekstensi tertentu yang diizinkan, dan isi berkas dicocokkan dengan ekstensinya.
- Pengunduhan berkas selalu lewat route yang memeriksa hak akses (umumnya sebagai attachment; foto profil dikirim inline untuk tag <img>).
"""
import re
import uuid
from pathlib import Path

from flask import abort, current_app, send_from_directory
from werkzeug.utils import secure_filename

MAX_BYTES = 10 * 1024 * 1024

ZIP = (b"PK\x03\x04", b"PK\x05\x06")
OLE = (b"\xd0\xcf\x11\xe0",)
ALLOWED = {
    ".pdf": (b"%PDF",), ".png": (b"\x89PNG\r\n\x1a\n",), ".jpg": (b"\xff\xd8\xff",), ".jpeg": (b"\xff\xd8\xff",),
    ".zip": ZIP, ".docx": ZIP, ".pptx": ZIP, ".xlsx": ZIP, ".doc": OLE, ".ppt": OLE, ".xls": OLE,
    ".txt": None, ".csv": None, ".py": None, ".sql": None,
}


class UploadError(ValueError):
    """Berkas ditolak (jenis, isi, atau ukuran tidak sesuai)."""


def upload_root():
    return Path(current_app.config["UPLOAD_DIR"])


def has_file(storage):
    return bool(storage and storage.filename)


def daftar_ekstensi():
    return ", ".join(sorted(ALLOWED))


def save_upload(storage, subdir, keep_name=False):
    """Simpan berkas dan kembalikan (nama_tersimpan, nama_asli_bersih).
    keep_name=True menaruh nama asli (dibersihkan) setelah awalan acak."""
    asli = (storage.filename or "").strip()
    ext = Path(asli).suffix.lower()
    if ext not in ALLOWED:
        raise UploadError(f"Jenis berkas {ext or 'tanpa ekstensi'} tidak diizinkan. Gunakan: {daftar_ekstensi()}.")
    awal = storage.stream.read(16)
    storage.stream.seek(0)
    tanda = ALLOWED[ext]
    if tanda and not any(awal.startswith(t) for t in tanda):
        raise UploadError("Isi berkas tidak sesuai dengan ekstensinya.")
    bersih = re.sub(r"\.{2,}", ".", secure_filename(asli)) or f"berkas{ext}"
    if not bersih.lower().endswith(ext):
        bersih += ext
    tersimpan = f"{uuid.uuid4().hex}_{bersih[:100]}" if keep_name else f"{uuid.uuid4().hex}{ext}"
    tujuan = upload_root() / subdir
    tujuan.mkdir(parents=True, exist_ok=True)
    storage.save(tujuan / tersimpan)
    if (tujuan / tersimpan).stat().st_size > MAX_BYTES:
        (tujuan / tersimpan).unlink(missing_ok=True)
        raise UploadError("Ukuran berkas melebihi batas 10 MB.")
    return tersimpan, bersih


EKSTENSI_FOTO = (".jpg", ".jpeg", ".png")
MAKS_FOTO = 5 * 1024 * 1024


def save_foto(storage):
    """Foto profil: hanya JPG/PNG (isi diperiksa), maksimal 5 MB. Mengembalikan nama tersimpan."""
    if Path(storage.filename or "").suffix.lower() not in EKSTENSI_FOTO:
        raise UploadError("Foto harus berformat JPG atau PNG.")
    tersimpan, _ = save_upload(storage, "foto")
    if (upload_root() / "foto" / tersimpan).stat().st_size > MAKS_FOTO:
        delete_upload("foto", tersimpan)
        raise UploadError("Ukuran foto maksimal 5 MB.")
    return tersimpan


def _nama_aman(tersimpan):
    return bool(tersimpan and tersimpan not in (".", "..") and Path(tersimpan).name == tersimpan)


def ganti_foto(cur, id_user, storage):
    """Simpan atau hapus (storage=None) foto pengguna. Mengembalikan nama foto lama untuk dibuang."""
    baru = save_foto(storage) if storage else None
    try:
        cur.execute("SELECT foto FROM users WHERE id_user = %s FOR UPDATE", (id_user,))
        row = cur.fetchone()
        if not row:
            delete_upload("foto", baru)
            return None
        lama = row["foto"]
        cur.execute("UPDATE users SET foto = %s WHERE id_user = %s", (baru, id_user))
    except Exception:
        delete_upload("foto", baru)
        raise
    return lama


def delete_upload(subdir, tersimpan):
    if _nama_aman(tersimpan):
        try:
            (upload_root() / subdir / tersimpan).unlink(missing_ok=True)
        except OSError:
            current_app.logger.warning("Gagal menghapus berkas %s/%s", subdir, tersimpan)


def send_upload(subdir, tersimpan, nama_unduhan):
    if not _nama_aman(tersimpan):
        abort(404)
    return send_from_directory(upload_root() / subdir, tersimpan, as_attachment=True, download_name=nama_unduhan)


def nama_tampil(tersimpan):
    """Nama asli dari berkas yang disimpan dengan keep_name=True."""
    return tersimpan.split("_", 1)[1] if tersimpan and "_" in tersimpan else tersimpan
