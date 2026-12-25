"""Halaman lintas role: pengumuman, materi, notifikasi, dan ekspor CSV."""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from db import get_db_cursor
from notifikasi import kirim_ke_kelas, kirim_ke_semua
from scheduling import get_student_sessions
from security import audit, login_required, role_required
from uploads import UploadError, daftar_ekstensi, delete_upload, has_file, nama_tampil, save_upload, send_upload
from utils import clean, current_page, fmt_time, paginate, parse_int, respons_csv

from .dosen.common import get_dosen
from .mahasiswa.common import get_mahasiswa, get_tahun_aktif

bp = Blueprint("umum", __name__)


@bp.app_context_processor
def lencana_notifikasi():
    if not g.get("user"):
        return {}
    try:
        with get_db_cursor() as (_, cur):
            cur.execute("SELECT COUNT(*) AS n FROM notifikasi WHERE id_user = %s AND dibaca = 0", (g.user["id_user"],))
            return {"jumlah_notifikasi": cur.fetchone()["n"]}
    except Exception:  # lencana tidak boleh merusak halaman
        return {}


def _kelas_saya(cur):
    """Kelas yang diampu (dosen) atau diikuti (mahasiswa)."""
    if g.user["role"] == "dosen":
        syarat, nilai = "k.id_dosen = %s", get_dosen(cur)["id_dosen"]
    elif g.user["role"] == "mahasiswa":
        syarat = ("EXISTS (SELECT 1 FROM peserta_kelas pk WHERE pk.id_kelas = k.id_kelas "
                  "AND pk.id_mahasiswa = %s AND pk.status = 'aktif')")
        nilai = get_mahasiswa(cur)["id_mahasiswa"]
    else:
        return []
    cur.execute(
        "SELECT k.id_kelas, k.kode_kelas, mk.kode_matkul, mk.nama_matkul, t.nama AS tahun, t.semester, "
        "(SELECT COUNT(*) FROM materi m WHERE m.id_kelas = k.id_kelas) AS jumlah_materi "
        "FROM kelas_kuliah k JOIN mata_kuliah mk ON mk.id_matkul = k.id_matkul "
        "JOIN tahun_akademik t ON t.id_tahun = k.id_tahun WHERE " + syarat +
        " ORDER BY t.nama DESC, t.semester DESC, mk.kode_matkul", (nilai,))
    return cur.fetchall()


def _kelas_boleh(cur, id_kelas):
    kelas = next((k for k in _kelas_saya(cur) if k["id_kelas"] == id_kelas), None)
    if not kelas:
        abort(404)
    return kelas


# ------------------------------------------------------------ pengumuman
@bp.route("/pengumuman", methods=["GET", "POST"])
@login_required
def pengumuman():
    role = g.user["role"]
    form, errors = {}, []
    with get_db_cursor() as (_, cur):
        kelas = _kelas_saya(cur)
    if request.method == "POST":
        if role == "mahasiswa":
            abort(403)
        form = {"judul": clean(request.form.get("judul", "")), "isi": request.form.get("isi", "").strip(),
                "id_kelas": request.form.get("id_kelas", "")}
        id_kelas = parse_int(form["id_kelas"])
        if role == "dosen" and id_kelas not in [k["id_kelas"] for k in kelas]:
            errors.append("Pilih salah satu kelas yang Anda ampu.")
        if role == "admin":
            id_kelas = None
        if not form["judul"] or len(form["judul"]) > 150:
            errors.append("Judul wajib diisi (maksimal 150 karakter).")
        if not form["isi"] or len(form["isi"]) > 5000:
            errors.append("Isi wajib diisi (maksimal 5000 karakter).")
        if not errors:
            with get_db_cursor() as (_, cur):
                cur.execute("INSERT INTO pengumuman (id_kelas, id_user, judul, isi) VALUES (%s, %s, %s, %s)",
                            (id_kelas, g.user["id_user"], form["judul"], form["isi"]))
                id_baru = cur.lastrowid
            pesan, tujuan = f"Pengumuman baru: {form['judul']}", url_for("umum.pengumuman")
            if id_kelas:
                kirim_ke_kelas(id_kelas, pesan, tujuan)
            else:
                kirim_ke_semua(pesan, tujuan, g.user["id_user"])
            audit("pengumuman_dibuat", "pengumuman", id_baru, form["judul"])
            flash("Pengumuman diterbitkan.", "success")
            return redirect(url_for("umum.pengumuman"))
        for e in errors:
            flash(e, "danger")

    where, params = "1 = 1", []
    ids = [k["id_kelas"] for k in kelas]
    if role != "admin":
        where = "p.id_kelas IS NULL"
        if ids:
            where = f"(p.id_kelas IS NULL OR p.id_kelas IN ({', '.join(['%s'] * len(ids))}))"
            params = ids
    with get_db_cursor() as (_, cur):
        cur.execute("SELECT COUNT(*) AS n FROM pengumuman p WHERE " + where, params)
        hal = paginate(cur.fetchone()["n"], current_page())
        cur.execute(
            "SELECT p.id_pengumuman, p.id_user, p.judul, p.isi, p.created_at, u.nama_lengkap AS pembuat, "
            "mk.kode_matkul, k.kode_kelas FROM pengumuman p JOIN users u ON u.id_user = p.id_user "
            "LEFT JOIN kelas_kuliah k ON k.id_kelas = p.id_kelas "
            "LEFT JOIN mata_kuliah mk ON mk.id_matkul = k.id_matkul "
            "WHERE " + where + " ORDER BY p.id_pengumuman DESC LIMIT %s OFFSET %s",
            params + [hal["per_page"], hal["offset"]])
        daftar = cur.fetchall()
    return render_template("umum/pengumuman.html", daftar=daftar, p=hal, kelas=kelas, form=form), (400 if errors else 200)


@bp.route("/pengumuman/<int:id_pengumuman>/hapus", methods=["POST"])
@role_required("admin", "dosen")
def pengumuman_hapus(id_pengumuman):
    with get_db_cursor() as (_, cur):
        cur.execute("SELECT id_user, judul FROM pengumuman WHERE id_pengumuman = %s", (id_pengumuman,))
        row = cur.fetchone()
        if not row or (g.user["role"] != "admin" and row["id_user"] != g.user["id_user"]):
            abort(404)
        cur.execute("DELETE FROM pengumuman WHERE id_pengumuman = %s", (id_pengumuman,))
    audit("pengumuman_dihapus", "pengumuman", id_pengumuman, row["judul"])
    flash("Pengumuman dihapus.", "success")
    return redirect(url_for("umum.pengumuman"))


# ---------------------------------------------------------------- materi
@bp.route("/materi")
@role_required("dosen", "mahasiswa")
def materi_kelas():
    with get_db_cursor() as (_, cur):
        kelas = _kelas_saya(cur)
    return render_template("umum/materi_kelas.html", kelas=kelas)


@bp.route("/kelas/<int:id_kelas>/materi", methods=["GET", "POST"])
@role_required("dosen", "mahasiswa")
def materi(id_kelas):
    form, errors = {}, []
    with get_db_cursor() as (_, cur):
        kelas = _kelas_boleh(cur, id_kelas)
    if request.method == "POST":
        if g.user["role"] != "dosen":
            abort(403)
        form = {"judul": clean(request.form.get("judul", "")), "deskripsi": request.form.get("deskripsi", "").strip(),
                "tautan": request.form.get("tautan", "").strip()}
        berkas = request.files.get("berkas")
        if not form["judul"] or len(form["judul"]) > 150:
            errors.append("Judul wajib diisi (maksimal 150 karakter).")
        if len(form["deskripsi"]) > 2000:
            errors.append("Deskripsi maksimal 2000 karakter.")
        from urllib.parse import urlsplit
        _parsed_url = urlsplit(form["tautan"]) if form["tautan"] else None
        if form["tautan"] and (_parsed_url.scheme.lower() not in ("http", "https") or not _parsed_url.netloc or " " in form["tautan"] or len(form["tautan"]) > 500):
            errors.append("Tautan harus diawali http:// atau https:// (maksimal 500 karakter).")
        if not form["tautan"] and not has_file(berkas):
            errors.append("Unggah berkas atau isi tautan materi.")
        tersimpan = None
        if not errors and has_file(berkas):
            try:
                tersimpan, _ = save_upload(berkas, "materi", keep_name=True)
            except UploadError as err:
                errors.append(str(err))
        if not errors:
            try:
                with get_db_cursor() as (_, cur):
                    cur.execute("INSERT INTO materi (id_kelas, judul, deskripsi, berkas, tautan) VALUES (%s, %s, %s, %s, %s)",
                                (id_kelas, form["judul"], form["deskripsi"] or None, tersimpan, form["tautan"] or None))
                    id_materi = cur.lastrowid
            except Exception:
                delete_upload("materi", tersimpan)
                raise
            kirim_ke_kelas(id_kelas, f"Materi baru {kelas['kode_matkul']}: {form['judul']}",
                           url_for("umum.materi", id_kelas=id_kelas))
            audit("materi_dibuat", "materi", id_materi, form["judul"])
            flash("Materi ditambahkan.", "success")
            return redirect(url_for("umum.materi", id_kelas=id_kelas))
        for e in errors:
            flash(e, "danger")
    with get_db_cursor() as (_, cur):
        cur.execute("SELECT * FROM materi WHERE id_kelas = %s ORDER BY id_materi DESC", (id_kelas,))
        daftar = cur.fetchall()
    for m in daftar:
        m["nama_berkas"] = nama_tampil(m["berkas"])
    return render_template("umum/materi.html", kelas=kelas, daftar=daftar, form=form,
                           ekstensi=daftar_ekstensi()), (400 if errors else 200)


def _get_materi(cur, id_materi):
    cur.execute("SELECT * FROM materi WHERE id_materi = %s", (id_materi,))
    m = cur.fetchone()
    if not m:
        abort(404)
    _kelas_boleh(cur, m["id_kelas"])
    return m


@bp.route("/materi/<int:id_materi>/unduh")
@role_required("dosen", "mahasiswa")
def materi_unduh(id_materi):
    with get_db_cursor() as (_, cur):
        m = _get_materi(cur, id_materi)
    return send_upload("materi", m["berkas"], nama_tampil(m["berkas"]))


@bp.route("/materi/<int:id_materi>/hapus", methods=["POST"])
@role_required("dosen")
def materi_hapus(id_materi):
    with get_db_cursor() as (_, cur):
        m = _get_materi(cur, id_materi)
        cur.execute("DELETE FROM materi WHERE id_materi = %s", (id_materi,))
    delete_upload("materi", m["berkas"])
    audit("materi_dihapus", "materi", id_materi, m["judul"])
    flash("Materi dihapus.", "success")
    return redirect(url_for("umum.materi", id_kelas=m["id_kelas"]))


# ------------------------------------------------------------ notifikasi
@bp.route("/notifikasi")
@login_required
def notifikasi():
    with get_db_cursor() as (_, cur):
        cur.execute("SELECT COUNT(*) AS n FROM notifikasi WHERE id_user = %s", (g.user["id_user"],))
        p = paginate(cur.fetchone()["n"], current_page())
        cur.execute("SELECT id_notifikasi, pesan, dibaca, created_at FROM notifikasi WHERE id_user = %s "
                    "ORDER BY id_notifikasi DESC LIMIT %s OFFSET %s", (g.user["id_user"], p["per_page"], p["offset"]))
        daftar = cur.fetchall()
    return render_template("umum/notifikasi.html", daftar=daftar, p=p)


@bp.route("/notifikasi/<int:id_notifikasi>/buka", methods=["POST"])
@login_required
def notifikasi_buka(id_notifikasi):
    with get_db_cursor() as (_, cur):
        cur.execute("SELECT url FROM notifikasi WHERE id_notifikasi = %s AND id_user = %s",
                    (id_notifikasi, g.user["id_user"]))
        row = cur.fetchone()
        if not row:
            abort(404)
        cur.execute("UPDATE notifikasi SET dibaca = 1 WHERE id_notifikasi = %s", (id_notifikasi,))
    return redirect(row["url"])


@bp.route("/notifikasi/baca-semua", methods=["POST"])
@login_required
def notifikasi_baca_semua():
    with get_db_cursor() as (_, cur):
        cur.execute("UPDATE notifikasi SET dibaca = 1 WHERE id_user = %s", (g.user["id_user"],))
    return redirect(url_for("umum.notifikasi"))


# ----------------------------------------------------------------- ekspor
@bp.route("/ekspor/pengguna.csv")
@role_required("admin")
def ekspor_pengguna():
    with get_db_cursor() as (_, cur):
        cur.execute("SELECT u.nama_lengkap, u.email, u.role, u.status, m.nim, d.nidn FROM users u "
                    "LEFT JOIN mahasiswa m ON m.id_user = u.id_user LEFT JOIN dosen d ON d.id_user = u.id_user "
                    "ORDER BY u.role, u.nama_lengkap")
        rows = cur.fetchall()
    audit("ekspor_pengguna", "users", g.user["id_user"], f"Mengekspor {len(rows)} data pengguna ke CSV")
    return respons_csv("daftar-pengguna", ["Nama", "Email", "Role", "Status", "NIM", "NIDN"],
                       [[r["nama_lengkap"], r["email"], r["role"], r["status"], r["nim"], r["nidn"]] for r in rows])


@bp.route("/ekspor/jadwal.csv")
@role_required("mahasiswa")
def ekspor_jadwal():
    with get_db_cursor() as (_, cur):
        mhs, tahun = get_mahasiswa(cur), get_tahun_aktif(cur)
        sesi = get_student_sessions(cur, mhs["id_mahasiswa"], tahun["id_tahun"]) if tahun else []
    return respons_csv(f"jadwal-{mhs['nim']}", ["Hari", "Mulai", "Selesai", "Kode", "Mata Kuliah", "Kelas", "Ruangan", "Dosen"],
                       [[s["hari"], fmt_time(s["jam_mulai"]), fmt_time(s["jam_selesai"]), s["kode_matkul"],
                         s["nama_matkul"], s["kode_kelas"], s["ruangan"], s["dosen"]] for s in sesi])


@bp.route("/ekspor/nilai.csv")
@role_required("mahasiswa")
def ekspor_nilai():
    with get_db_cursor() as (_, cur):
        mhs = get_mahasiswa(cur)
        cur.execute(
            "SELECT CONCAT(th.nama, ' ', th.semester) AS semester, mk.kode_matkul, mk.nama_matkul, t.judul, t.bobot, p.nilai, p.feedback FROM pengumpulan_tugas p "
            "JOIN tugas t ON t.id_tugas = p.id_tugas JOIN kelas_kuliah k ON k.id_kelas = t.id_kelas "
            "JOIN mata_kuliah mk ON mk.id_matkul = k.id_matkul "
            "JOIN tahun_akademik th ON th.id_tahun = k.id_tahun "
            "WHERE p.id_mahasiswa = %s AND p.nilai IS NOT NULL ORDER BY th.nama, th.semester, mk.kode_matkul, t.tenggat_waktu",
            (mhs["id_mahasiswa"],))
        rows = cur.fetchall()
    return respons_csv(f"nilai-{mhs['nim']}", ["Semester", "Kode", "Mata Kuliah", "Tugas", "Bobot", "Nilai", "Feedback"],
                       [[r["semester"], r["kode_matkul"], r["nama_matkul"], r["judul"], r["bobot"], r["nilai"], r["feedback"]] for r in rows])
