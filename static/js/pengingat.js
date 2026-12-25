// Notifikasi browser untuk mahasiswa. Berjalan selama ada tab KuliahTrack yang terbuka.
(() => {
  const skrip = document.currentScript;
  const KUNCI = `kt-pengingat-${skrip.dataset.user}`;
  const didukung = "Notification" in window;

  const baca = () => {
    try {
      return { aktif: false, terkirim: [], ...JSON.parse(localStorage.getItem(KUNCI)) };
    } catch (e) {
      return { aktif: false, terkirim: [] };
    }
  };
  const simpan = (data) => {
    try {
      localStorage.setItem(KUNCI, JSON.stringify({ ...data, terkirim: data.terkirim.slice(-200) }));
    } catch (e) { /* penyimpanan diblokir: pengingat bisa muncul ulang */ }
  };
  const menyala = () => didukung && Notification.permission === "granted" && baca().aktif;

  function tampilkan(judul, isi, url, tag) {
    const n = new Notification(judul, { body: isi, tag });
    n.onclick = () => {
      window.focus();
      if (url && typeof url === "string" && url.startsWith("/") && !url.startsWith("//")) window.location.href = url;
      n.close();
    };
  }

  async function periksa() {
    if (!menyala()) return;
    try {
      const r = await fetch(skrip.dataset.url, { headers: { Accept: "application/json" } });
      if (!r.ok || r.redirected) return;
      const { pengingat } = await r.json();
      const data = baca(); // dibaca setelah menunggu, agar tab lain yang lebih dulu ikut terhitung
      pengingat.filter((p) => !data.terkirim.includes(p.kunci)).slice(0, 3).forEach((p) => {
        tampilkan(p.judul, p.isi, p.url, p.kunci);
        data.terkirim.push(p.kunci);
      });
      simpan(data);
    } catch (e) { /* server mati atau jaringan putus: coba lagi nanti */ }
  }

  function segarkanKartu() {
    const status = document.getElementById("statusPengingat");
    if (!status) return;
    const ada = (id) => document.getElementById(id);
    ada("btnAktif").classList.toggle("d-none", !didukung || Notification.permission === "denied" || menyala());
    ada("btnMati").classList.toggle("d-none", !menyala());
    ada("btnCoba").classList.toggle("d-none", !menyala());
    if (!didukung) status.textContent = "Browser ini tidak mendukung notifikasi.";
    else if (Notification.permission === "denied") status.textContent = "Notifikasi diblokir. Izinkan lewat ikon di kiri alamat situs, lalu muat ulang.";
    else status.textContent = menyala() ? "Aktif. Biarkan satu tab KuliahTrack tetap terbuka." : "Belum aktif.";
  }

  document.getElementById("btnAktif")?.addEventListener("click", async () => {
    const izin = await Notification.requestPermission();
    simpan({ ...baca(), aktif: izin === "granted" });
    segarkanKartu();
    periksa();
  });
  document.getElementById("btnMati")?.addEventListener("click", () => {
    simpan({ ...baca(), aktif: false });
    segarkanKartu();
  });
  document.getElementById("btnCoba")?.addEventListener("click", () => {
    tampilkan("KuliahTrack", "Contoh pengingat: notifikasi berfungsi.", null, `coba-${Date.now()}`);
  });

  segarkanKartu();
  periksa();
  setInterval(periksa, 60000);
})();
