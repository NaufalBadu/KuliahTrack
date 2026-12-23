"""Pengingat di laptop: data notifikasi browser dan berkas kalender (.ics)."""
from datetime import datetime, timedelta

H1 = timedelta(hours=24)
TIGA_JAM = timedelta(hours=3)
BERLAKU_PENGINGAT = timedelta(hours=24)  # pengingat buatan sendiri yang lebih lama dari ini tidak dimunculkan lagi


def sisa_waktu(selisih):
    menit = max(1, int(selisih.total_seconds() // 60))
    jam, menit = divmod(menit, 60)
    if jam >= 24:
        return f"{jam // 24} hari lagi"
    if jam:
        return f"{jam} jam {menit} menit lagi" if menit else f"{jam} jam lagi"
    return f"{menit} menit lagi"


def jatuh_tempo(items, sekarang=None):
    """Pengingat yang layak muncul saat ini. `kunci` dipakai browser agar tiap pengingat muncul sekali;
    kunci memuat waktunya, jadi tenggat yang diubah akan diingatkan lagi."""
    sekarang = sekarang or datetime.now()
    hasil = []
    for it in items:
        tenggat, atur = it["tenggat"], it["pengingat"]
        jenis = []
        if sekarang < tenggat:
            if tenggat - sekarang <= TIGA_JAM:
                jenis.append(("3jam", tenggat))
            elif tenggat - sekarang <= H1:
                jenis.append(("h1", tenggat))
        if atur and atur <= sekarang < atur + BERLAKU_PENGINGAT:
            jenis.append(("atur", atur))
        for nama, waktu in jenis[:1]:
            isi = sisa_waktu(tenggat - sekarang) if sekarang < tenggat else "sudah lewat tenggat"
            hasil.append({"kunci": f"{it['tipe']}-{it['id']}-{nama}-{waktu:%Y%m%d%H%M}", "item": it,
                          "judul": it["judul"], "isi": f"{it['matkul'] or 'Pribadi'} \u00b7 {isi}"})
    return hasil


def _teks(s):
    return (s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
             .replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\\n"))


def _lipat(baris):
    """RFC 5545: baris maksimal 75 oktet; lanjutannya diawali spasi."""
    hasil, potong = [], ""
    for huruf in baris:
        if len((potong + huruf).encode("utf-8")) > 75:
            hasil.append(potong)
            potong = " "
        potong += huruf
    return "\r\n".join(hasil + [potong])


def buat_ics(items, sekarang_utc, sekarang=None):
    """Kalender berisi tenggat yang belum lewat, dengan alarm H-1, 3 jam, dan pengingat buatan sendiri.
    Waktu ditulis tanpa zona (waktu lokal), sama seperti yang tersimpan di database."""
    sekarang = sekarang or datetime.now()
    f = "%Y%m%dT%H%M%S"
    baris = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//KuliahTrack//Pengingat//ID", "X-WR-CALNAME:KuliahTrack"]
    for it in items:
        tenggat = it["tenggat"]
        if tenggat < sekarang:
            continue
        judul = _teks(f"Tenggat: {it['judul']} ({it['matkul'] or 'Pribadi'})")
        baris += ["BEGIN:VEVENT", f"UID:{it['tipe']}-{it['id']}@kuliahtrack", f"DTSTAMP:{sekarang_utc:{f}}Z",
                  f"DTSTART:{tenggat:{f}}", f"DTEND:{tenggat + timedelta(minutes=30):{f}}", f"SUMMARY:{judul}"]
        alarm = [24 * 60, 3 * 60]
        if it["pengingat"] and it["pengingat"] < tenggat:
            alarm.append(int((tenggat - it["pengingat"]).total_seconds() // 60))
        for menit in sorted(set(alarm), reverse=True):
            baris += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{judul}", f"TRIGGER:-PT{menit}M", "END:VALARM"]
        baris.append("END:VEVENT")
    baris.append("END:VCALENDAR")
    return "".join(_lipat(b) + "\r\n" for b in baris)
