"""Simulasi Nilai: berapa nilai minimal pada tugas yang belum dinilai agar target tercapai."""
from decimal import ROUND_CEILING, Decimal


def simulasi(tugas, target=None):
    """tugas: [{'bobot': int, 'nilai': Decimal | None}, ...] untuk satu kelas. target: Decimal 0-100 atau None.

    status: 'belum' (target belum diisi), 'aman' (tercapai walau sisanya 0), 'perlu', 'mustahil',
    'selesai_tercapai' / 'selesai_gagal' (tidak ada lagi tugas yang menunggu nilai).
    """
    dinilai = [t for t in tugas if t["nilai"] is not None]
    bobot_dinilai = sum(t["bobot"] for t in dinilai)
    bobot_sisa = sum(t["bobot"] for t in tugas if t["nilai"] is None)
    poin = sum((t["nilai"] * t["bobot"] for t in dinilai), Decimal(0))
    total = bobot_dinilai + bobot_sisa
    hasil = {
        "sekarang": poin / bobot_dinilai if bobot_dinilai else None,
        "maksimal": (poin + 100 * bobot_sisa) / total if total else None,
        "jumlah_sisa": len(tugas) - len(dinilai),
        "bobot_sisa": bobot_sisa, "bobot_total": total, "perlu": None, "status": "belum",
    }
    if target is None or not total:
        return hasil
    if not bobot_sisa:
        hasil["status"] = "selesai_tercapai" if hasil["sekarang"] >= target else "selesai_gagal"
        return hasil
    perlu = (target * total - poin) / bobot_sisa
    if perlu <= 0:
        hasil["status"] = "aman"
    elif perlu > 100:
        hasil["status"] = "mustahil"
    else:  # dibulatkan ke atas agar angka yang ditampilkan pasti cukup
        hasil["status"], hasil["perlu"] = "perlu", perlu.quantize(Decimal("0.1"), rounding=ROUND_CEILING)
    return hasil
