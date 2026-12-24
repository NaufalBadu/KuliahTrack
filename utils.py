"""Fungsi bantu umum: paginasi, pembersihan input, dan format jam."""
import csv
import io
import re
from datetime import datetime, time, timedelta

from flask import Response, request

PER_PAGE = 10


def current_page():
    try:
        return max(1, int(request.args.get("page", 1)))
    except ValueError:
        return 1


def paginate(total, page, per_page=PER_PAGE):
    pages = max(1, (total + per_page - 1) // per_page)
    page = min(page, pages)
    return {
        "page": page, "pages": pages, "per_page": per_page, "total": total,
        "offset": (page - 1) * per_page, "has_prev": page > 1, "has_next": page < pages,
    }


def clean(value):
    """Rapikan spasi: hapus spasi di ujung dan ubah spasi ganda menjadi satu."""
    return re.sub(r"\s+", " ", (value or "").strip())


def parse_int(value):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def parse_time(value):
    """Menerima 'HH:MM' atau 'HH:MM:SS'. Mengembalikan datetime.time atau None."""
    for fmt in ("%H:%M", "%H:%M:%S"):
        try:
            return datetime.strptime((value or "").strip(), fmt).time()
        except ValueError:
            continue
    return None


def fmt_time(value):
    """Ubah nilai TIME dari MySQL (timedelta/time/str) menjadi 'HH:MM'."""
    if isinstance(value, timedelta):
        total = int(value.total_seconds())
        return f"{total // 3600:02d}:{(total % 3600) // 60:02d}"
    if isinstance(value, time):
        return value.strftime("%H:%M")
    return str(value)[:5] if value is not None else ""


NAMA_HARI = ("Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu")


def hari_ini():
    """Nama hari ini dalam bahasa Indonesia (Senin sampai Minggu)."""
    return NAMA_HARI[datetime.now().weekday()]


def parse_datetime(value):
    """Menerima nilai input datetime-local ('2026-12-20T23:59') atau bentuk serupa."""
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime((value or "").strip(), fmt)
        except ValueError:
            continue
    return None


def fmt_lama(detik):
    """Lama waktu dari detik: '45 dtk', '25 mnt', atau '1 j 5 mnt'."""
    detik = int(detik)
    if detik < 60:
        return f"{detik} dtk"
    jam, menit = detik // 3600, detik % 3600 // 60
    return f"{jam} j {menit} mnt" if jam else f"{menit} mnt"


def fmt_datetime(value):
    """'12 Des 2026, 23:59' untuk tampilan; kosong bila tidak ada."""
    if not value:
        return ""
    bulan = ("Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des")
    return f"{value.day} {bulan[value.month - 1]} {value.year}, {value:%H:%M}"


def input_datetime(value):
    """Nilai untuk <input type=datetime-local>."""
    return value.strftime("%Y-%m-%dT%H:%M") if value else ""


def aman_csv(nilai):
    """Cegah formula injection saat CSV dibuka di Excel."""
    teks = "" if nilai is None else str(nilai)
    return "'" + teks if teks[:1] in ("=", "+", "-", "@", "\t", "\r") else teks


def respons_csv(nama_berkas, kepala, baris):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([aman_csv(k) for k in kepala])
    for b in baris:
        w.writerow([aman_csv(x) for x in b])
    nama = re.sub(r"[^A-Za-z0-9_-]+", "-", nama_berkas)
    return Response("\ufeff" + buf.getvalue(), mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{nama}.csv"'})
