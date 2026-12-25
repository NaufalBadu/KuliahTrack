// Mode Fokus: hitung maju dari waktu yang dicatat server. Muat ulang halaman tidak mengulang hitungan.
(() => {
  const jam = document.getElementById("waktuFokus");
  if (!jam) return;
  const awal = Number(jam.dataset.detik);
  const batas = Number(jam.dataset.batas);
  const tersimpan = Number(jam.dataset.tersimpan);
  const dibuka = Date.now();
  const judul = document.title;
  let timer = null;

  const format = (detik) => {
    const dua = (n) => String(n).padStart(2, "0");
    return `${dua(Math.floor(detik / 3600))}:${dua(Math.floor(detik / 60) % 60)}:${dua(detik % 60)}`;
  };

  function tampil() {
    const sesi = Math.min(awal + Math.floor((Date.now() - dibuka) / 1000), batas);
    jam.textContent = format(tersimpan + sesi);
    document.title = `${format(tersimpan + sesi)} · ${judul}`;
    if (sesi >= batas) {
      const elBatas = document.getElementById("fokusBatas");
      if (elBatas) elBatas.classList.remove("d-none");
      if (timer) clearInterval(timer);
    }
  }

  tampil();
  timer = setInterval(tampil, 1000);
})();
