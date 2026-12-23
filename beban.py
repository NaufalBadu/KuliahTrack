"""Cek Tabrakan: beban tugas mahasiswa satu kelas di sekitar tanggal tenggat yang dipilih dosen.

Hanya angka gabungan yang dikembalikan. Yang dihitung hanya tugas dari dosen yang belum dikumpulkan;
catatan dan langkah pribadi mahasiswa tidak dibaca."""
from datetime import date, timedelta

from eisenhower import BATAS_PADAT

GESER_HARI = 3


def cek_tenggat(cur, id_kelas, id_tahun, tanggal, kecuali=0, hari_ini=None):
    hari_ini = hari_ini or date.today()
    cur.execute("SELECT COUNT(*) AS n FROM peserta_kelas WHERE id_kelas = %s AND status = 'aktif'", (id_kelas,))
    peserta = cur.fetchone()["n"]
    # Cukup luas untuk minggu (Senin-Minggu) dari setiap tanggal alternatif.
    awal, akhir = tanggal - timedelta(days=GESER_HARI + 6), tanggal + timedelta(days=GESER_HARI + 7)
    cur.execute(
        """
        SELECT pk.id_mahasiswa, DATE(t.tenggat_waktu) AS tgl
        FROM peserta_kelas pk
        JOIN peserta_kelas lain ON lain.id_mahasiswa = pk.id_mahasiswa AND lain.status = 'aktif'
        JOIN kelas_kuliah k ON k.id_kelas = lain.id_kelas AND k.id_tahun = %s
        JOIN tugas t ON t.id_kelas = k.id_kelas AND t.id_tugas <> %s
        LEFT JOIN pengumpulan_tugas p ON p.id_tugas = t.id_tugas AND p.id_mahasiswa = pk.id_mahasiswa
        WHERE pk.id_kelas = %s AND pk.status = 'aktif' AND p.id_pengumpulan IS NULL
          AND t.tenggat_waktu >= %s AND t.tenggat_waktu < %s
        """, (id_tahun, kecuali, id_kelas, awal, akhir))
    baris = cur.fetchall()

    def hitung(hari):
        senin = hari - timedelta(days=hari.weekday())
        di_hari, seminggu = set(), {}
        for b in baris:
            if b["tgl"] == hari:
                di_hari.add(b["id_mahasiswa"])
            if senin <= b["tgl"] < senin + timedelta(days=7):
                seminggu[b["id_mahasiswa"]] = seminggu.get(b["id_mahasiswa"], 0) + 1
        # Padat bila ditambah tugas ini jumlahnya mencapai batas radar mahasiswa.
        padat = sum(1 for n in seminggu.values() if n + 1 >= BATAS_PADAT)
        return {"tanggal": hari.isoformat(), "hari": len(di_hari), "padat": padat}

    dipilih = hitung(tanggal)
    calon = [tanggal + timedelta(days=d) for d in range(-GESER_HARI, GESER_HARI + 1) if d]
    lebih_ringan = [h for h in (hitung(c) for c in calon if c > hari_ini)
                    if (h["hari"], h["padat"]) < (dipilih["hari"], dipilih["padat"])]
    lebih_ringan.sort(key=lambda h: (h["hari"], h["padat"], abs((date.fromisoformat(h["tanggal"]) - tanggal).days)))
    return {"peserta": peserta, **dipilih, "saran": lebih_ringan[:2]}
