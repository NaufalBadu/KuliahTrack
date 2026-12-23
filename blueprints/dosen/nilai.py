"""Dosen: memberi nilai, mengunduh berkas jawaban, dan rekap nilai (halaman + CSV)."""
import csv
import hashlib
import io
import re
from datetime import datetime
from decimal import Decimal

from flask import Response, abort, flash, redirect, render_template, request, url_for

from db import get_db_cursor
from notifikasi import kirim_ke_mahasiswa
from security import audit, role_required
from uploads import send_upload
from utils import aman_csv

from . import bp
from .common import get_dosen, get_kelas_milik

NILAI_REGEX = re.compile(r"^\d{1,3}([.,]\d{1,2})?$")


def parse_nilai(teks):
    """'85', '85,5', '100' -> Decimal dengan 2 desimal. None bila tidak valid (harus 0-100).
    Hanya angka biasa yang diterima (bukan notasi ilmiah seperti 1e2)."""
    teks = (teks or "").strip()
    if not NILAI_REGEX.match(teks):
        return None
    d = Decimal(teks.replace(",", "."))
    return d.quantize(Decimal("0.01")) if 0 <= d <= 100 else None


def versi_jawaban(p):
    """Sidik isi jawaban yang dilihat dosen, untuk mendeteksi perubahan sebelum nilai disimpan."""
    data = repr((p["isi_jawaban"], p["file_path"], str(p["waktu_kumpul"])))
    return hashlib.sha256(data.encode("utf-8", "surrogatepass")).hexdigest()


def _get_pengumpulan_milik(cur, id_pengumpulan, id_dosen):
    cur.execute(
        """
        SELECT p.id_pengumpulan, p.id_tugas, p.isi_jawaban, p.file_path, p.file_asli, p.waktu_kumpul, p.status,
               p.nilai, p.feedback, t.judul, t.tenggat_waktu, t.id_kelas, k.kode_kelas, mk.kode_matkul,
               m.id_mahasiswa, m.nim, u.nama_lengkap
        FROM pengumpulan_tugas p
        JOIN tugas t ON t.id_tugas = p.id_tugas
        JOIN kelas_kuliah k ON k.id_kelas = t.id_kelas AND k.id_dosen = %s
        JOIN mata_kuliah mk ON mk.id_matkul = k.id_matkul
        JOIN mahasiswa m ON m.id_mahasiswa = p.id_mahasiswa
        JOIN users u ON u.id_user = m.id_user
        WHERE p.id_pengumpulan = %s
        """, (id_dosen, id_pengumpulan))
    row = cur.fetchone()
    if not row:
        abort(404)
    return row


@bp.route("/pengumpulan/<int:id_pengumpulan>/nilai", methods=["GET", "POST"])
@role_required("dosen")
def nilai_form(id_pengumpulan):
    with get_db_cursor() as (_, cur):
        dosen = get_dosen(cur)
        p = _get_pengumpulan_milik(cur, id_pengumpulan, dosen["id_dosen"])
    form = {"nilai": "" if p["nilai"] is None else f"{p['nilai']:.2f}".rstrip("0").rstrip("."), "feedback": p["feedback"] or ""}
    if request.method == "POST":
        form = {"nilai": request.form.get("nilai", "").strip(), "feedback": request.form.get("feedback", "").strip()}
        nilai = parse_nilai(form["nilai"])
        errors = []
        if nilai is None:
            errors.append("Nilai harus berupa angka 0-100 (maksimal 2 desimal).")
        if len(form["feedback"]) > 2000:
            errors.append("Feedback maksimal 2000 karakter.")
        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template("dosen/nilai_form.html", p=p, form=form, versi=request.form.get("versi", "")), 400
        with get_db_cursor() as (_, cur):
            # Kunci baris: mahasiswa tidak bisa mengubah jawaban di antara pemeriksaan dan penyimpanan.
            cur.execute("SELECT isi_jawaban, file_path, file_asli, waktu_kumpul, status FROM pengumpulan_tugas "
                        "WHERE id_pengumpulan = %s FOR UPDATE", (id_pengumpulan,))
            terkini = cur.fetchone()
            if request.form.get("versi") != versi_jawaban(terkini):
                flash("Jawaban diperbarui mahasiswa saat Anda menilai. Periksa jawaban terbaru, lalu simpan lagi.", "warning")
                p.update(terkini)
                return render_template("dosen/nilai_form.html", p=p, form=form, versi=versi_jawaban(terkini)), 409
            cur.execute(
                "UPDATE pengumpulan_tugas SET nilai = %s, feedback = %s, dinilai_oleh = %s, dinilai_pada = NOW() "
                "WHERE id_pengumpulan = %s", (nilai, form["feedback"] or None, dosen["id_dosen"], id_pengumpulan))
        audit("nilai_diberikan", "pengumpulan_tugas", id_pengumpulan, f"{p['nim']} - {p['judul']}: {nilai}")
        kirim_ke_mahasiswa(p["id_mahasiswa"], f"Nilai tugas {p['judul']} sudah tersedia.",
                           url_for("mahasiswa.tugas_detail", id_tugas=p["id_tugas"]))
        flash(f"Nilai {p['nama_lengkap']} disimpan ({nilai}).", "success")
        return redirect(url_for("dosen.tugas_detail", id_tugas=p["id_tugas"]))
    return render_template("dosen/nilai_form.html", p=p, form=form, versi=versi_jawaban(p))


@bp.route("/pengumpulan/<int:id_pengumpulan>/berkas")
@role_required("dosen")
def pengumpulan_berkas(id_pengumpulan):
    with get_db_cursor() as (_, cur):
        p = _get_pengumpulan_milik(cur, id_pengumpulan, get_dosen(cur)["id_dosen"])
    return send_upload("jawaban", p["file_path"], p["file_asli"])


def _data_rekap(cur, id_kelas, terlewat_nol=False):
    cur.execute(
        "SELECT pk.id_mahasiswa, m.nim, u.nama_lengkap FROM peserta_kelas pk JOIN mahasiswa m ON m.id_mahasiswa = pk.id_mahasiswa "
        "JOIN users u ON u.id_user = m.id_user WHERE pk.id_kelas = %s AND pk.status = 'aktif' ORDER BY u.nama_lengkap", (id_kelas,))
    peserta = cur.fetchall()
    cur.execute("SELECT id_tugas, judul, bobot, tenggat_waktu FROM tugas WHERE id_kelas = %s ORDER BY tenggat_waktu, id_tugas", (id_kelas,))
    tugas = cur.fetchall()
    cur.execute(
        "SELECT p.id_tugas, p.id_mahasiswa, p.nilai, p.status FROM pengumpulan_tugas p JOIN tugas t ON t.id_tugas = p.id_tugas "
        "WHERE t.id_kelas = %s", (id_kelas,))
    peta = {(r["id_tugas"], r["id_mahasiswa"]): r for r in cur.fetchall()}
    sekarang = datetime.now()
    for m in peserta:
        m["sel"] = []
        dihitung = []
        for t in tugas:
            sel = peta.get((t["id_tugas"], m["id_mahasiswa"]))
            # Terlewat: belum mengumpulkan sama sekali dan tenggat sudah lewat. Yang menunggu dinilai tidak dihitung.
            if sel is None and terlewat_nol and t["tenggat_waktu"] < sekarang:
                sel = {"nilai": Decimal(0), "status": "terlewat"}
            m["sel"].append(sel)
            if sel and sel["nilai"] is not None:
                dihitung.append((sel["nilai"], t["bobot"]))
        m["rata_rata"] = (sum(n * w for n, w in dihitung) / sum(w for _, w in dihitung)).quantize(Decimal("0.01")) if dihitung else None
    return peserta, tugas


@bp.route("/kelas/<int:id_kelas>/nilai")
@role_required("dosen")
def rekap(id_kelas):
    with get_db_cursor() as (_, cur):
        kelas = get_kelas_milik(cur, id_kelas, get_dosen(cur)["id_dosen"])
        terlewat = request.args.get("terlewat") == "1"
        peserta, tugas = _data_rekap(cur, id_kelas, terlewat)
    data_grafik = []
    for i, t in enumerate(tugas):
        nilai = [m["sel"][i]["nilai"] for m in peserta if m["sel"][i] and m["sel"][i]["nilai"] is not None and m["sel"][i]["status"] != "terlewat"]
        if nilai:
            data_grafik.append([t["judul"], round(float(sum(nilai)) / len(nilai), 2)])
    return render_template("dosen/rekap.html", kelas=kelas, peserta=peserta, tugas=tugas, data_grafik=data_grafik, terlewat=terlewat)


@bp.route("/kelas/<int:id_kelas>/nilai.csv")
@role_required("dosen")
def rekap_csv(id_kelas):
    with get_db_cursor() as (_, cur):
        kelas = get_kelas_milik(cur, id_kelas, get_dosen(cur)["id_dosen"])
        peserta, tugas = _data_rekap(cur, id_kelas, request.args.get("terlewat") == "1")
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["NIM", "Nama"] + [aman_csv(t["judul"]) for t in tugas] + ["Rata-rata"])
    for m in peserta:
        w.writerow([aman_csv(m["nim"]), aman_csv(m["nama_lengkap"])]
                   + [aman_csv(s["nilai"]) if s else "" for s in m["sel"]] + [aman_csv(m["rata_rata"])])
    nama = re.sub(r"[^A-Za-z0-9_-]+", "-", f"rekap-nilai-{kelas['kode_matkul']}-{kelas['kode_kelas']}")
    return Response("\ufeff" + buf.getvalue(), mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{nama}.csv"'})
