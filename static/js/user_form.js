  // Tampilkan kolom sesuai role yang dipilih (di halaman ubah, role tetap).
  (function () {
    const select = document.getElementById("selectRole");
    const role = () => (select ? select.value : document.getElementById("formUser").dataset.role);
    function sync() {
      document.querySelectorAll("[data-role-field]").forEach((el) => {
        el.classList.toggle("d-none", !el.dataset.roleField.split(" ").includes(role()));
      });
    }
    if (select) select.addEventListener("change", sync);
    sync();
  })();
