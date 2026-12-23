"""Matriks Eisenhower dan pengingat tenggat untuk mahasiswa.

Sumber tugas:
  1. tugas dari dosen yang belum dikumpulkan (prioritas pribadi disimpan di prioritas_tugas_mahasiswa),
  2. catatan tugas pribadi yang belum selesai (tabel tugas_pribadi).

Tanpa pilihan manual, kuadran ditentukan otomatis:
  penting  = kepentingan tugas 'Penting' (dari dosen) atau prioritas yang dipilih sendiri,
  mendesak = tenggat dalam 72 jam ke depan (atau sudah lewat).
"""
from datetime import datetime, timedelta

from flask import url_for

PRIORITAS = ("Mendesak dan Penting", "Penting", "Mendesak", "Tidak Mendesak")
STATUS_PRIBADI = ("Belum Dikerjakan", "Sedang Dikerjakan", "Selesai")

KUADRAN = {
    "Mendesak dan Penting": {"no": "I", "aksi": "Lakukan segera", "badge": "danger"},
    "Penting": {"no": "II", "aksi": "Jadwalkan secara terencana", "badge": "primary"},
    "Mendesak": {"no": "III", "aksi": "Selesaikan cepat", "badge": "warning"},
    "Tidak Mendesak": {"no": "IV", "aksi": "Evaluasi atau tunda", "badge": "secondary"},
}

BATAS_MENDESAK = timedelta(hours=72)
BATAS_PENGINGAT = timedelta(days=3)
MAKS_PENGINGAT = 8
# Urutan pengerjaan: yang mendesak didahulukan karena tidak bisa ditunda.
URUTAN_KERJA = {"Mendesak dan Penting": 0, "Mendesak": 1, "Penting": 2, "Tidak Mendesak": 3}
JUMLAH_MINGGU = 4
BATAS_PADAT = 3  # jumlah tugas dalam seminggu yang dianggap padat
BULAN = ("Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des")


def prioritas_otomatis(kepentingan, tenggat, sekarang):
    mendesak = tenggat <= sekarang + BATAS_MENDESAK
    penting = kepentingan == "Penting"
    if mendesak and penting:
        return "Mendesak dan Penting"
    if penting:
        return "Penting"
    return "Mendesak" if mendesak else "Tidak Mendesak"


def ambil_item(cur, id_mahasiswa, id_tahun, sekarang=None):
    """Gabungan tugas dosen (belum dikumpulkan) dan catatan pribadi (belum selesai), urut tenggat."""
    sekarang = sekarang or datetime.now()
    items = []
    if id_tahun:
        cur.execute(
            """
            SELECT t.id_tugas, t.judul, t.tenggat_waktu, t.kepentingan, t.bobot, mk.kode_matkul, k.kode_kelas,
                   pp.prioritas AS prioritas_pribadi, pp.waktu_pengingat
            FROM tugas t
            JOIN kelas_kuliah k ON k.id_kelas = t.id_kelas AND k.id_tahun = %s
            JOIN peserta_kelas pk ON pk.id_kelas = k.id_kelas AND pk.id_mahasiswa = %s AND pk.status = 'aktif'
            JOIN mata_kuliah mk ON mk.id_matkul = k.id_matkul
            LEFT JOIN pengumpulan_tugas p ON p.id_tugas = t.id_tugas AND p.id_mahasiswa = %s
            LEFT JOIN prioritas_tugas_mahasiswa pp ON pp.id_tugas = t.id_tugas AND pp.id_mahasiswa = %s
            WHERE p.id_pengumpulan IS NULL
            """, (id_tahun, id_mahasiswa, id_mahasiswa, id_mahasiswa))
        for r in cur.fetchall():
            otomatis = prioritas_otomatis(r["kepentingan"], r["tenggat_waktu"], sekarang)
            items.append({
                "tipe": "dosen", "id": r["id_tugas"], "judul": r["judul"], "tenggat": r["tenggat_waktu"],
                "matkul": f"{r['kode_matkul']} {r['kode_kelas']}", "prioritas": r["prioritas_pribadi"] or otomatis,
                "otomatis": r["prioritas_pribadi"] is None, "bobot": r["bobot"], "pengingat": r["waktu_pengingat"], "status": None,
                "url": url_for("mahasiswa.tugas_detail", id_tugas=r["id_tugas"]),
            })
    cur.execute(
        """
        SELECT tp.id_tugas_pribadi, tp.judul_tugas, tp.tenggat_waktu, tp.tingkat_prioritas, tp.status_pengerjaan,
               tp.waktu_pengingat, mk.kode_matkul
        FROM tugas_pribadi tp
        LEFT JOIN kelas_kuliah k ON k.id_kelas = tp.id_kelas
        LEFT JOIN mata_kuliah mk ON mk.id_matkul = k.id_matkul
        WHERE tp.id_mahasiswa = %s AND tp.status_pengerjaan <> 'Selesai'
        """, (id_mahasiswa,))
    for r in cur.fetchall():
        items.append({
            "tipe": "pribadi", "id": r["id_tugas_pribadi"], "judul": r["judul_tugas"], "tenggat": r["tenggat_waktu"],
            "matkul": r["kode_matkul"], "prioritas": r["tingkat_prioritas"], "otomatis": False, "bobot": None,
            "pengingat": r["waktu_pengingat"], "status": r["status_pengerjaan"],
            "url": url_for("mahasiswa.pribadi_edit", id_pribadi=r["id_tugas_pribadi"]),
        })
    for it in items:
        it["terlambat"] = it["tenggat"] < sekarang
    items.sort(key=lambda i: i["tenggat"])
    return items


def kelompokkan(items):
    """{'Mendesak dan Penting': [...], 'Penting': [...], ...} pada urutan kuadran."""
    hasil = {p: [] for p in PRIORITAS}
    for it in items:
        hasil[it["prioritas"]].append(it)
    return hasil


def _alasan(it, sekarang):
    if it["tenggat"] < sekarang:
        return "Terlewat"
    if it["pengingat"] and it["pengingat"] <= sekarang:
        return "Pengingat Anda"
    sisa = it["tenggat"] - sekarang
    if sisa.days >= 1:
        return f"{sisa.days} hari lagi"
    return f"{max(1, sisa.seconds // 3600)} jam lagi"


def ambil_pengingat(items, sekarang=None, batas=MAKS_PENGINGAT):
    """Item yang perlu diingatkan: waktu pengingat sudah tiba, atau tenggat dalam 3 hari (termasuk terlewat)."""
    sekarang = sekarang or datetime.now()
    hasil = []
    for it in items:
        if (it["pengingat"] and it["pengingat"] <= sekarang) or it["tenggat"] <= sekarang + BATAS_PENGINGAT:
            hasil.append({**it, "alasan": _alasan(it, sekarang)})
    return hasil[:batas]


def kerjakan_sekarang(items, sekarang=None):
    """Satu item yang paling perlu dikerjakan beserta alasannya, atau None.
    Urutan: kuadran, lalu yang masih bisa tepat waktu, tenggat terdekat, dan bobot terbesar."""
    sekarang = sekarang or datetime.now()
    if not items:
        return None
    it = min(items, key=lambda i: (URUTAN_KERJA[i["prioritas"]], i["tenggat"] < sekarang, i["tenggat"], -(i["bobot"] or 0)))
    sisa = it["tenggat"] - sekarang
    if sisa.total_seconds() < 0:
        waktu = "sudah lewat tenggat"
    elif sisa.days >= 1:
        waktu = f"tenggat {sisa.days} hari lagi"
    else:
        waktu = f"tenggat {max(1, sisa.seconds // 3600)} jam lagi"
    alasan = [it["prioritas"], waktu]
    if it["bobot"] and it["bobot"] > 1:
        alasan.append(f"bobot {it['bobot']}")
    return {**it, "alasan": " · ".join(alasan)}


def radar_beban(items, sekarang=None):
    """Beban per minggu (Senin-Minggu) mulai minggu ini. Item yang sudah lewat tenggat tidak dihitung."""
    sekarang = sekarang or datetime.now()
    senin = sekarang.date() - timedelta(days=sekarang.weekday())
    minggu = []
    for n in range(JUMLAH_MINGGU):
        awal = senin + timedelta(weeks=n)
        akhir = awal + timedelta(days=6)
        isi = [i for i in items if i["tenggat"] >= sekarang and awal <= i["tenggat"].date() <= akhir]
        minggu.append({
            "label": "Minggu ini" if n == 0 else "Minggu depan" if n == 1 else f"{n} minggu lagi",
            "rentang": f"{awal.day} {BULAN[awal.month - 1]} - {akhir.day} {BULAN[akhir.month - 1]}",
            "items": isi, "jumlah": len(isi), "padat": len(isi) >= BATAS_PADAT,
        })
    return minggu
