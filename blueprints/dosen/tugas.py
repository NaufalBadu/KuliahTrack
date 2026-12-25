"""Dosen: membuat, mengubah, menghapus tugas, serta melihat status pengumpulan."""
from datetime import date, datetime

from flask import flash, redirect, render_template, request, url_for

from beban import cek_tenggat
from db import get_db_cursor
from notifikasi import kirim_ke_kelas
from security import audit, role_required
from uploads import UploadError, daftar_ekstensi, delete_upload, has_file, nama_tampil, save_upload, send_upload
from utils import clean, parse_datetime, parse_int

from . import bp
from .common import get_dosen, get_kelas_milik, get_tugas_milik

KEPENTINGAN = ("Penting", "Biasa")


def _baca_form():
    return {
        "judul": clean(request.form.get("judul", "")),
        "deskripsi": request.form.get("deskripsi", "").strip(),
        "tenggat_waktu": request.form.get("tenggat_waktu", "").strip(),
        "kepentingan": request.form.get("kepentingan", "Penting"),
        "bobot": request.form.get("bobot", "1").strip(),
    }


def _validasi(form, tenggat_harus_masa_depan):
    errors, tenggat = [], parse_datetime(form["tenggat_waktu"])
    if not form["judul"] or len(form["judul"]) > 150:
        errors.append("Judul tugas wajib diisi (maksimal 150 karakter).")
    if len(form["deskripsi"]) > 5000:
        errors.append("Deskripsi maksimal 5000 karakter.")
    if tenggat is None:
        errors.append("Tenggat waktu wajib diisi dengan format tanggal dan jam yang benar.")
    elif tenggat_harus_masa_depan and tenggat <= datetime.now():
        errors.append("Tenggat waktu harus di masa depan.")
    if form["kepentingan"] not in KEPENTINGAN:
        errors.append("Tingkat kepentingan harus Penting atau Biasa.")
    if parse_int(form["bobot"]) not in range(1, 101):
        errors.append("Bobot harus bilangan bulat 1-100.")
    return tenggat, errors


@bp.route("/kelas/<int:id_kelas>/tugas/baru", methods=["GET", "POST"])
@role_required("dosen")
def tugas_new(id_kelas):
    with get_db_cursor() as (_, cur):
        idd = get_dosen(cur)["id_dosen"]
        kelas = get_kelas_milik(cur, id_kelas, idd)
    form = {"kepentingan": "Penting", "bobot": "1"}
    if request.method == "POST":
        form = _baca_form()
        tenggat, errors = _validasi(form, tenggat_harus_masa_depan=True)
        lampiran = None
        if not errors and has_file(request.files.get("lampiran")):
            try:
                lampiran, _ = save_upload(request.files["lampiran"], "tugas", keep_name=True)
            except UploadError as err:
                errors.append(str(err))
        if not errors:
            try:
                with get_db_cursor() as (_, cur):
                    cur.execute(
                        "INSERT INTO tugas (id_kelas, id_dosen, judul, deskripsi, tenggat_waktu, kepentingan, lampiran, bobot) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                        (id_kelas, idd, form["judul"], form["deskripsi"] or None, tenggat, form["kepentingan"], lampiran, int(form["bobot"])))
                    id_tugas = cur.lastrowid
            except Exception:
                delete_upload("tugas", lampiran)
                raise
            audit("tugas_dibuat", "tugas", id_tugas, f"{kelas['kode_matkul']} {kelas['kode_kelas']}: {form['judul']}")
            kirim_ke_kelas(id_kelas, f"Tugas baru {kelas['kode_matkul']}: {form['judul']}",
                           url_for("mahasiswa.tugas_detail", id_tugas=id_tugas))
            flash("Tugas berhasil dibuat.", "success")
            return redirect(url_for("dosen.tugas_detail", id_tugas=id_tugas))
        for e in errors:
            flash(e, "danger")
        return render_template("dosen/tugas_form.html", kelas=kelas, form=form, mode="baru", ekstensi=daftar_ekstensi()), 400
    return render_template("dosen/tugas_form.html", kelas=kelas, form=form, mode="baru", ekstensi=daftar_ekstensi())


@bp.route("/kelas/<int:id_kelas>/cek-tenggat")
@role_required("dosen")
def tenggat_cek(id_kelas):
    with get_db_cursor() as (_, cur):
        kelas = get_kelas_milik(cur, id_kelas, get_dosen(cur)["id_dosen"])
        try:
            tanggal = date.fromisoformat(request.args.get("tanggal", ""))
        except ValueError:
            return {"galat": "Tanggal tidak valid."}, 400
        if not 2000 <= tanggal.year <= 2100:
            return {"galat": "Tanggal tidak valid."}, 400
        return cek_tenggat(cur, id_kelas, kelas["id_tahun"], tanggal, parse_int(request.args.get("kecuali", "")) or 0)


@bp.route("/tugas/<int:id_tugas>/ubah", methods=["GET", "POST"])
@role_required("dosen")
def tugas_edit(id_tugas):
    with get_db_cursor() as (_, cur):
        idd = get_dosen(cur)["id_dosen"]
        tugas = get_tugas_milik(cur, id_tugas, idd)
    kelas = {"kode_matkul": tugas["kode_matkul"], "nama_matkul": tugas["nama_matkul"], "kode_kelas": tugas["kode_kelas"], "id_kelas": tugas["id_kelas"]}
    form = {"judul": tugas["judul"], "deskripsi": tugas["deskripsi"] or "", "kepentingan": tugas["kepentingan"], "bobot": str(tugas["bobot"]),
            "tenggat_waktu": tugas["tenggat_waktu"].strftime("%Y-%m-%dT%H:%M")}
    if request.method == "POST":
        form = _baca_form()
        tenggat, errors = _validasi(form, tenggat_harus_masa_depan=False)
        baru = None
        if not errors and has_file(request.files.get("lampiran")):
            try:
                baru, _ = save_upload(request.files["lampiran"], "tugas", keep_name=True)
            except UploadError as err:
                errors.append(str(err))
        if not errors:
            lampiran = tugas["lampiran"]
            if baru:
                lampiran = baru
            elif request.form.get("hapus_lampiran"):
                lampiran = None
            try:
                with get_db_cursor() as (_, cur):
                    cur.execute(
                        "UPDATE tugas SET judul = %s, deskripsi = %s, tenggat_waktu = %s, kepentingan = %s, lampiran = %s, bobot = %s "
                        "WHERE id_tugas = %s", (form["judul"], form["deskripsi"] or None, tenggat, form["kepentingan"], lampiran, int(form["bobot"]), id_tugas))
            except Exception:
                delete_upload("tugas", baru)
                raise
            if lampiran != tugas["lampiran"]:
                delete_upload("tugas", tugas["lampiran"])
            audit("tugas_diubah", "tugas", id_tugas, form["judul"])
            flash("Tugas berhasil diperbarui.", "success")
            return redirect(url_for("dosen.tugas_detail", id_tugas=id_tugas))
        for e in errors:
            flash(e, "danger")
        return render_template("dosen/tugas_form.html", kelas=kelas, form=form, mode="ubah", tugas=tugas, ekstensi=daftar_ekstensi(),
                               nama_lampiran=nama_tampil(tugas["lampiran"])), 400
    return render_template("dosen/tugas_form.html", kelas=kelas, form=form, mode="ubah", tugas=tugas, ekstensi=daftar_ekstensi(),
                           nama_lampiran=nama_tampil(tugas["lampiran"]))


@bp.route("/tugas/<int:id_tugas>/hapus", methods=["POST"])
@role_required("dosen")
def tugas_delete(id_tugas):
    with get_db_cursor() as (_, cur):
        idd = get_dosen(cur)["id_dosen"]
        tugas = get_tugas_milik(cur, id_tugas, idd)
        cur.execute("SELECT COUNT(*) AS n FROM pengumpulan_tugas WHERE id_tugas = %s FOR UPDATE", (id_tugas,))
        n = cur.fetchone()["n"]
        if n > 0:
            flash(f"Tugas ini sudah memiliki {n} pengumpulan sehingga tidak dapat dihapus.", "danger")
            return redirect(url_for("dosen.tugas_detail", id_tugas=id_tugas))
        cur.execute("DELETE FROM tugas WHERE id_tugas = %s", (id_tugas,))
    delete_upload("tugas", tugas["lampiran"])
    audit("tugas_dihapus", "tugas", id_tugas, tugas["judul"])
    flash(f"Tugas \"{tugas['judul']}\" dihapus.", "success")
    return redirect(url_for("dosen.kelas_detail", id_kelas=tugas["id_kelas"]))


@bp.route("/tugas/<int:id_tugas>")
@role_required("dosen")
def tugas_detail(id_tugas):
    with get_db_cursor() as (_, cur):
        idd = get_dosen(cur)["id_dosen"]
        tugas = get_tugas_milik(cur, id_tugas, idd)
        cur.execute(
            """
            SELECT m.nim, u.nama_lengkap, p.id_pengumpulan, p.status, p.waktu_kumpul, p.nilai, p.file_asli, p.isi_jawaban
            FROM peserta_kelas pk
            JOIN mahasiswa m ON m.id_mahasiswa = pk.id_mahasiswa
            JOIN users u ON u.id_user = m.id_user
            LEFT JOIN pengumpulan_tugas p ON p.id_tugas = %s AND p.id_mahasiswa = pk.id_mahasiswa
            WHERE pk.id_kelas = %s AND pk.status = 'aktif'
            ORDER BY u.nama_lengkap
            """, (id_tugas, tugas["id_kelas"]))
        baris = cur.fetchall()
    ringkas = {
        "peserta": len(baris),
        "terkumpul": sum(1 for b in baris if b["id_pengumpulan"]),
        "dinilai": sum(1 for b in baris if b["nilai"] is not None),
        "terlambat": sum(1 for b in baris if b["status"] == "terlambat"),
    }
    return render_template("dosen/tugas_detail.html", tugas=tugas, baris=baris, ringkas=ringkas,
                           nama_lampiran=nama_tampil(tugas["lampiran"]), sekarang=datetime.now())


@bp.route("/tugas/<int:id_tugas>/lampiran")
@role_required("dosen")
def tugas_lampiran(id_tugas):
    with get_db_cursor() as (_, cur):
        tugas = get_tugas_milik(cur, id_tugas, get_dosen(cur)["id_dosen"])
    return send_upload("tugas", tugas["lampiran"], nama_tampil(tugas["lampiran"]))
