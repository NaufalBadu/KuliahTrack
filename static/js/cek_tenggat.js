// Cek Tabrakan: tampilkan beban tugas mahasiswa saat dosen memilih tenggat.
(() => {
  const kotak = document.getElementById("cekTenggat");
  const input = document.querySelector("input[name=tenggat_waktu]");
  if (!kotak || !input) return;

  const format = (iso) => new Date(iso + "T00:00").toLocaleDateString("id-ID", { weekday: "long", day: "numeric", month: "long" });
  let urutan = 0;

  async function periksa() {
    const tanggal = input.value.slice(0, 10);
    const ini = ++urutan;
    kotak.classList.add("d-none");
    if (!tanggal) return;
    let data;
    try {
      const r = await fetch(`${kotak.dataset.url}?tanggal=${encodeURIComponent(tanggal)}&kecuali=${kotak.dataset.kecuali}`);
      if (!r.ok) return;
      data = await r.json();
    } catch (e) {
      return;
    }
    if (ini !== urutan || !data.peserta) return;

    const ramai = data.hari > 0 || data.padat > 0;
    kotak.replaceChildren();
    const baris = (teks) => {
      const div = document.createElement("div");
      div.textContent = teks;
      kotak.append(div);
    };
    if (!ramai) {
      baris(`Aman: belum ada dari ${data.peserta} mahasiswa yang punya tugas lain di hari itu atau minggu yang padat.`);
    } else {
      baris(`Dari ${data.peserta} mahasiswa: ${data.hari} sudah punya tugas lain di hari itu, ${data.padat} akan punya 3 tugas atau lebih di minggu itu.`);
      data.saran.forEach((s) => baris(`Lebih ringan: ${format(s.tanggal)} (${s.hari} di hari itu, ${s.padat} padat).`));
    }
    kotak.className = `col-12 alert mb-0 ${ramai ? "alert-warning" : "alert-success"}`;
  }

  input.addEventListener("change", periksa);
  periksa();
})();
