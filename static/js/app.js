document.addEventListener("DOMContentLoaded", () => {
  // 1. Theme Switcher & color-scheme Synchronization [Frontend #8]
  const root = document.documentElement;
  const savedTheme = localStorage.getItem("kuliahtrack-theme") || "dark";
  applyTheme(savedTheme);

  function applyTheme(theme) {
    root.setAttribute("data-theme", theme);
    root.style.colorScheme = theme;
    localStorage.setItem("kuliahtrack-theme", theme);
    document.querySelectorAll("[data-theme-icon]").forEach((icon) => {
      icon.className = theme === "dark" ? "bi bi-sun" : "bi bi-moon-stars";
    });
  }

  document.querySelectorAll("[data-theme-toggle]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const current = root.getAttribute("data-theme") || "dark";
      applyTheme(current === "dark" ? "light" : "dark");
    });
  });

  // 2. Unified Collapsible Form Pattern + Auto-Focus from Dashboard [Frontend #2 & #7]
  const urlParams = new URLSearchParams(window.location.search);
  const shouldFocus = urlParams.get("focus") === "1";

  document.querySelectorAll("[data-toggle-form]").forEach((btn) => {
    const targetSelector = btn.getAttribute("data-toggle-form");
    const formCard = document.querySelector(targetSelector);
    if (!formCard) return;

    const openAndFocus = () => {
      formCard.classList.remove("d-none");
      formCard.scrollIntoView({ behavior: "smooth", block: "nearest" });
      const firstInput = formCard.querySelector("input:not([type='hidden']), select, textarea");
      if (firstInput) {
        setTimeout(() => firstInput.focus(), 120);
      }
    };

    btn.addEventListener("click", () => {
      if (formCard.classList.contains("d-none")) {
        openAndFocus();
      } else {
        formCard.classList.add("d-none");
      }
    });

    if (shouldFocus) {
      openAndFocus();
    }
  });

  // Konfirmasi dan kirim otomatis tanpa skrip sebaris (dibutuhkan oleh CSP).
  document.querySelectorAll("form[data-confirm]").forEach((form) => {
    form.addEventListener("submit", (e) => {
      if (!window.confirm(form.dataset.confirm)) e.preventDefault();
    });
  });
  document.querySelectorAll("[data-autosubmit]").forEach((el) => {
    el.addEventListener("change", () => el.form.submit());
  });

  // 3. Custom Delete Confirmation Modal [Frontend #5]
  const deleteModalEl = document.getElementById("confirmDeleteModal");
  if (deleteModalEl && window.bootstrap) {
    const deleteModal = new bootstrap.Modal(deleteModalEl);
    const deleteForm = document.getElementById("confirmDeleteForm");
    const deleteItemName = document.getElementById("confirmDeleteItemName");
    const deleteItemNote = document.getElementById("confirmDeleteItemNote");

    document.querySelectorAll("[data-delete-url]").forEach((trigger) => {
      trigger.addEventListener("click", () => {
        deleteForm.setAttribute("action", trigger.getAttribute("data-delete-url"));
        deleteItemName.textContent = trigger.getAttribute("data-delete-name") || "item ini";
        const note = trigger.getAttribute("data-delete-note") || "";
        deleteItemNote.textContent = note;
        deleteItemNote.classList.toggle("d-none", !note);
        deleteModal.show();
      });
    });
  }

  // 4. Client-Side Password Min-Length Validation on Register [Frontend #11]
  const regPassword = document.getElementById("registerPassword");
  const regFeedback = document.getElementById("registerPasswordFeedback");
  if (regPassword && regFeedback) {
    regPassword.addEventListener("input", () => {
      const len = regPassword.value.length;
      if (len === 0) {
        regFeedback.textContent = "Gunakan minimal 8 karakter.";
        regFeedback.className = "small mt-1 text-secondary";
      } else if (len < 8) {
        regFeedback.textContent = `Kurang ${8 - len} karakter lagi (minimal 8 karakter).`;
        regFeedback.className = "small mt-1 text-warning";
      } else {
        regFeedback.textContent = "Panjang password memenuhi syarat.";
        regFeedback.className = "small mt-1 text-success";
      }
    });
  }

  // 5. Real-Time Time Range Validation on Jadwal Forms [Frontend #12]
  document.querySelectorAll("form[data-validate-schedule]").forEach((form) => {
    const startInput = form.querySelector("input[name='jam_mulai']");
    const endInput = form.querySelector("input[name='jam_selesai']");
    const errBox = form.querySelector("[data-schedule-error]");

    const validateTimes = () => {
      if (!startInput || !endInput) return true;
      if (startInput.value && endInput.value && endInput.value <= startInput.value) {
        if (errBox) {
          errBox.textContent = "Jam selesai harus lebih akhir daripada jam mulai.";
          errBox.classList.remove("d-none");
        }
        endInput.setCustomValidity("Jam selesai harus lebih akhir daripada jam mulai.");
        return false;
      }
      if (errBox) errBox.classList.add("d-none");
      endInput.setCustomValidity("");
      return true;
    };

    if (startInput) startInput.addEventListener("change", validateTimes);
    if (endInput) endInput.addEventListener("change", validateTimes);
    form.addEventListener("submit", (e) => {
      if (!validateTimes()) {
        e.preventDefault();
        endInput.reportValidity();
      }
    });
  });

  // 6. Real-Time Reminder vs Deadline Validation on Tugas Forms [Frontend #12]
  document.querySelectorAll("form[data-validate-task]").forEach((form) => {
    const deadlineInput = form.querySelector("input[name='tenggat_waktu']");
    const reminderInput = form.querySelector("input[name='waktu_pengingat']");
    const errBox = form.querySelector("[data-task-error]");

    const validateReminder = () => {
      if (!deadlineInput || !reminderInput) return true;
      if (deadlineInput.value && reminderInput.value && reminderInput.value > deadlineInput.value) {
        if (errBox) {
          errBox.textContent = "Waktu pengingat tidak boleh melewati tenggat waktu tugas.";
          errBox.classList.remove("d-none");
        }
        reminderInput.setCustomValidity("Waktu pengingat tidak boleh melewati tenggat waktu.");
        return false;
      }
      if (errBox) errBox.classList.add("d-none");
      reminderInput.setCustomValidity("");
      return true;
    };

    if (deadlineInput) deadlineInput.addEventListener("change", validateReminder);
    if (reminderInput) reminderInput.addEventListener("change", validateReminder);
    form.addEventListener("submit", (e) => {
      if (!validateReminder()) {
        e.preventDefault();
        reminderInput.reportValidity();
      }
    });
  });

  // 7. Instant Day Filtering + Empty State on Jadwal Page [Frontend #6]
  const dayPills = document.querySelectorAll("[data-filter-day]");
  const scheduleRows = document.querySelectorAll("[data-schedule-day]");
  const scheduleEmptyState = document.getElementById("scheduleFilterEmpty");
  const scheduleEmptyDayText = document.getElementById("scheduleEmptyDayText");
  const scheduleTableWrapper = document.getElementById("scheduleTableWrapper");

  if (dayPills.length > 0) {
    dayPills.forEach((pill) => {
      pill.addEventListener("click", () => {
        dayPills.forEach((p) => p.classList.remove("active"));
        pill.classList.add("active");

        const selectedDay = pill.getAttribute("data-filter-day");
        let visibleCount = 0;

        scheduleRows.forEach((row) => {
          const rowDay = row.getAttribute("data-schedule-day");
          const match = selectedDay === "ALL" || rowDay === selectedDay;
          row.classList.toggle("d-none", !match);
          if (match) visibleCount++;
        });

        if (scheduleEmptyState && scheduleTableWrapper) {
          if (scheduleRows.length > 0 && visibleCount === 0) {
            scheduleEmptyDayText.textContent = selectedDay;
            scheduleEmptyState.classList.remove("d-none");
            scheduleTableWrapper.classList.add("d-none");
          } else {
            scheduleEmptyState.classList.add("d-none");
            scheduleTableWrapper.classList.remove("d-none");
          }
        }
      });
    });
  }

  // 8. Instant Priority & Status Filtering + View Switcher (Table vs Eisenhower 2x2) [Frontend #4 & #6]
  const filterPrioritySelect = document.getElementById("filterPriorityClient");
  const filterStatusSelect = document.getElementById("filterStatusClient");
  const resetTaskFilterBtn = document.getElementById("resetTaskFilterBtn");
  const taskItems = document.querySelectorAll("[data-task-item]");
  const taskFilterEmpty = document.getElementById("taskFilterEmpty");
  const taskTableContainer = document.getElementById("taskTableContainer");
  const taskMatrixContainer = document.getElementById("taskMatrixContainer");
  const viewSwitchBtns = document.querySelectorAll("[data-task-view]");

  let currentTaskView = localStorage.getItem("kuliahtrack-task-view") || "table";

  function applyTaskView(view) {
    currentTaskView = view;
    localStorage.setItem("kuliahtrack-task-view", view);
    viewSwitchBtns.forEach((btn) => {
      btn.classList.toggle("active", btn.getAttribute("data-task-view") === view);
    });
    if (taskTableContainer && taskMatrixContainer) {
      taskTableContainer.classList.toggle("d-none", view !== "table");
      taskMatrixContainer.classList.toggle("d-none", view !== "matrix");
    }
    applyTaskFilters();
  }

  function applyTaskFilters() {
    if (!filterPrioritySelect || !filterStatusSelect) return;
    const prioVal = filterPrioritySelect.value;
    const statusVal = filterStatusSelect.value;

    if (resetTaskFilterBtn) {
      resetTaskFilterBtn.classList.toggle("d-none", !prioVal && !statusVal);
    }

    let visibleTableCount = 0;
    taskItems.forEach((item) => {
      const itemPrio = item.getAttribute("data-priority");
      const itemStatus = item.getAttribute("data-status");
      const match = (!prioVal || itemPrio === prioVal) && (!statusVal || itemStatus === statusVal);
      item.classList.toggle("d-none", !match);
      if (match && item.tagName === "TR") {
        visibleTableCount++;
      }
    });

    // Update quadrant empty messages in matrix view
    document.querySelectorAll("[data-quadrant-list]").forEach((qList) => {
      const visibleCards = qList.querySelectorAll("[data-task-item]:not(.d-none)").length;
      const qEmpty = qList.parentElement.querySelector("[data-quadrant-empty]");
      const qCount = qList.parentElement.querySelector("[data-quadrant-count]");
      if (qEmpty) qEmpty.classList.toggle("d-none", visibleCards > 0);
      if (qCount) qCount.textContent = visibleCards;
    });

    if (taskFilterEmpty && taskTableContainer) {
      const totalRows = document.querySelectorAll("tr[data-task-item]").length;
      if (currentTaskView === "table" && totalRows > 0 && visibleTableCount === 0) {
        taskFilterEmpty.classList.remove("d-none");
        taskTableContainer.classList.add("d-none");
      } else if (currentTaskView === "table") {
        taskFilterEmpty.classList.add("d-none");
        taskTableContainer.classList.remove("d-none");
      } else {
        taskFilterEmpty.classList.add("d-none");
      }
    }
  }

  if (viewSwitchBtns.length > 0) {
    viewSwitchBtns.forEach((btn) => {
      btn.addEventListener("click", () => applyTaskView(btn.getAttribute("data-task-view")));
    });
    applyTaskView(currentTaskView);
  }

  if (filterPrioritySelect && filterStatusSelect) {
    filterPrioritySelect.addEventListener("change", applyTaskFilters);
    filterStatusSelect.addEventListener("change", applyTaskFilters);
    if (resetTaskFilterBtn) {
      resetTaskFilterBtn.addEventListener("click", () => {
        filterPrioritySelect.value = "";
        filterStatusSelect.value = "";
        applyTaskFilters();
      });
    }
  }

  // 9. Hybrid AJAX Status Update without Page Reload [Backend #26]
  const toastEl = document.getElementById("ktToast");
  const toastTextEl = document.getElementById("ktToastText");
  let toastTimer = null;

  function showToast(message) {
    if (!toastEl || !toastTextEl) return;
    toastTextEl.textContent = message;
    toastEl.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toastEl.classList.remove("show"), 2600);
  }

  const csrfToken = document.querySelector('meta[name="csrf-token"]')?.getAttribute("content") || "";

  document.querySelectorAll("[data-ajax-status-select]").forEach((select) => {
    select.addEventListener("change", async (e) => {
      const taskId = select.getAttribute("data-task-id");
      const url = select.getAttribute("data-status-url");
      const newStatus = select.value;

      try {
        const res = await fetch(url, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-Requested-With": "XMLHttpRequest",
            "X-CSRFToken": csrfToken,
          },
          body: JSON.stringify({ status_pengerjaan: newStatus }),
        });

        const data = await res.json();
        if (!res.ok || !data.success) {
          throw new Error(data.message || "Gagal memperbarui status.");
        }

        // Sync both table row & matrix card for this task ID
        document.querySelectorAll(`[data-task-id-item="${taskId}"]`).forEach((el) => {
          el.setAttribute("data-status", newStatus);
          el.classList.toggle("kt-task-completed", newStatus === "Selesai");
        });
        document.querySelectorAll(`[data-ajax-status-select][data-task-id="${taskId}"]`).forEach((otherSel) => {
          otherSel.value = newStatus;
        });

        applyTaskFilters();
        showToast(`Status diperbarui ke "${newStatus}"`);
      } catch (err) {
        showToast(err.message || "Gagal menyimpan status.");
      }
    });
  });
});
