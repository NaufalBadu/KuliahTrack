// Tampilkan kolom sesuai role yang dipilih (di halaman ubah, role tetap).
(function () {
  const select = document.getElementById("selectRole");
  const role = () => (select ? select.value : document.getElementById("formUser").dataset.role);
  function sync() {
    document.querySelectorAll("[data-role-field]").forEach((el) => {
      const aktif = el.dataset.roleField.split(" ").includes(role());
      el.classList.toggle("d-none", !aktif);
      el.querySelectorAll("input, select, textarea").forEach((input) => {
        input.disabled = !aktif;
      });
    });
  }
  if (select) select.addEventListener("change", sync);
  sync();
})();
