// Menggambar semua <canvas data-grafik='[["label", nilai], ...]'>.
document.querySelectorAll("canvas[data-grafik]").forEach((el) => {
  if (!window.Chart) return;
  const data = JSON.parse(el.dataset.grafik);
  const maks = Number(el.dataset.maks) || undefined;
  new Chart(el, {
    type: "bar",
    data: { labels: data.map((d) => d[0]), datasets: [{ data: data.map((d) => d[1]), backgroundColor: "#6366f1" }] },
    options: {
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: { y: { beginAtZero: true, max: maks, ticks: { color: "#8b93a7" } }, x: { ticks: { color: "#8b93a7" } } },
    },
  });
});
