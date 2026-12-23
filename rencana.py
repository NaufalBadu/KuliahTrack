"""Rencana Belajar Otomatis: menaruh langkah Pecah Tugas ke jam kosong di sela jadwal kuliah.

Rencana dihitung setiap kali halaman dibuka (tidak disimpan), sehingga langkah yang sudah dicentang
langsung hilang dan sisanya tersusun ulang. Tugas dengan tenggat terdekat dijadwalkan lebih dulu."""
from datetime import datetime, time, timedelta

from eisenhower import URUTAN_KERJA

HARI = ("Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu")
JAM_BAWAAN = {"mulai": timedelta(hours=19), "selesai": timedelta(hours=22), "libur": set()}
MIN_SESI = timedelta(minutes=30)
MAKS_SESI = timedelta(hours=2)
ISTIRAHAT = timedelta(minutes=15)
MAKS_HARI = 60


def _bulatkan(t):
    """Bulatkan ke atas ke kelipatan 5 menit."""
    t = t.replace(second=0, microsecond=0) + timedelta(minutes=1 if t.second or t.microsecond else 0)
    return t + timedelta(minutes=-t.minute % 5)


def slot_kosong(tanggal, jam, kuliah, sekarang):
    """Rentang (mulai, selesai) yang bisa dipakai belajar pada satu tanggal.
    `kuliah` berisi sesi jadwal dengan kunci hari, jam_mulai, jam_selesai (timedelta)."""
    if tanggal.weekday() in jam["libur"]:
        return []
    nol = datetime.combine(tanggal, time())
    awal, akhir = max(nol + jam["mulai"], _bulatkan(sekarang)), nol + jam["selesai"]
    sibuk = sorted((nol + s["jam_mulai"], nol + s["jam_selesai"]) for s in kuliah if s["hari"] == HARI[tanggal.weekday()])
    hasil = []
    for mulai, selesai in sibuk:
        if min(mulai, akhir) - awal >= MIN_SESI:
            hasil.append((awal, min(mulai, akhir)))
        awal = max(awal, selesai)
    if akhir - awal >= MIN_SESI:
        hasil.append((awal, akhir))
    return hasil


def susun_rencana(tugas, jam, kuliah, sekarang=None):
    """`tugas`: daftar dict {judul, url, tenggat, prioritas, langkah: [{judul, estimasi_jam}]}.
    Hasil: (sesi berurutan waktu, peringatan untuk tugas yang waktunya tidak cukup)."""
    sekarang = sekarang or datetime.now()
    slot = [list(s) for n in range(MAKS_HARI)
            for s in slot_kosong(sekarang.date() + timedelta(days=n), jam, kuliah, sekarang)]
    akhir_rencana = datetime.combine(sekarang.date() + timedelta(days=MAKS_HARI), time())
    sesi, peringatan = [], []
    # Yang masih bisa tepat waktu didahulukan; tugas yang sudah lewat tenggat mengisi sisanya.
    urut = sorted(tugas, key=lambda t: (t["tenggat"] <= sekarang, t["tenggat"], URUTAN_KERJA[t["prioritas"]]))
    for t in urut:
        lewat = t["tenggat"] <= sekarang
        batas = akhir_rencana if lewat else t["tenggat"]
        kurang = timedelta()
        for l in t["langkah"]:
            sisa = timedelta(minutes=round(float(l["estimasi_jam"]) * 60))
            for s in slot:
                while sisa:
                    lama = min(sisa, MAKS_SESI, min(s[1], batas) - s[0])
                    if lama <= timedelta() or (lama < MIN_SESI and lama < sisa):
                        break
                    sesi.append({"mulai": s[0], "selesai": s[0] + lama, "judul": t["judul"], "langkah": l["judul"],
                                 "url": t["url"], "lewat": lewat})
                    s[0] += lama + ISTIRAHAT
                    sisa -= lama
                if not sisa:
                    break
            kurang += sisa
        if kurang and (lewat or t["tenggat"] <= akhir_rencana):
            peringatan.append({"judul": t["judul"], "url": t["url"], "tenggat": t["tenggat"],
                               "kurang_jam": round(kurang.total_seconds() / 3600, 1), "lewat": lewat})
    sesi.sort(key=lambda s: s["mulai"])
    return sesi, peringatan
