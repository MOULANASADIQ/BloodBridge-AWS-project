// Interactive enhancements for BloodBridge UI

const BLOOD_COMPATIBILITY = {
  "O-": { receiveFrom: ["O-"], donateTo: ["O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+"] },
  "O+": { receiveFrom: ["O-", "O+"], donateTo: ["O+", "A+", "B+", "AB+"] },
  "A-": { receiveFrom: ["O-", "A-"], donateTo: ["A-", "A+", "AB-", "AB+"] },
  "A+": { receiveFrom: ["O-", "O+", "A-", "A+"], donateTo: ["A+", "AB+"] },
  "B-": { receiveFrom: ["O-", "B-"], donateTo: ["B-", "B+", "AB-", "AB+"] },
  "B+": { receiveFrom: ["O-", "O+", "B-", "B+"], donateTo: ["B+", "AB+"] },
  "AB-": { receiveFrom: ["O-", "A-", "B-", "AB-"], donateTo: ["AB-", "AB+"] },
  "AB+": { receiveFrom: ["O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+"], donateTo: ["AB+"] },
};

document.addEventListener("DOMContentLoaded", () => {
  initMobileNav();
  initFlashAlerts();
  initTabs();
  initInventoryFilter();
  initLiveInventorySync();
  initAdminLiveSync();
  initCompatibilityExplorer();
  initTableFilters();
  initSteppers();
  initPasswordToggles();
  initRegistrationValidation();
  initUrgencyHighlighter();
  initDateMinimums();
  initConfirmActions();
});

function initMobileNav() {
  const toggle = document.getElementById("nav-toggle");
  const links = document.getElementById("nav-links");
  if (!toggle || !links) return;
  toggle.addEventListener("click", () => {
    const isOpen = links.classList.toggle("open");
    toggle.setAttribute("aria-expanded", String(isOpen));
  });
}

function initFlashAlerts() {
  const alerts = document.querySelectorAll(".flash-stack .alert");
  alerts.forEach((el) => {
    const closeBtn = el.querySelector(".alert-close");
    if (closeBtn) {
      closeBtn.addEventListener("click", () => el.remove());
    }
  });
  if (alerts.length > 0) {
    setTimeout(() => {
      alerts.forEach((el) => {
        el.style.transition = "opacity 0.4s ease, transform 0.4s ease";
        el.style.opacity = "0";
        el.style.transform = "translateY(-6px)";
        setTimeout(() => el.remove(), 400);
      });
    }, 6000);
  }
}

function initTabs() {
  const buttons = document.querySelectorAll(".tab-btn[data-tab]");
  const panels = document.querySelectorAll(".tab-panel[data-tab-panel]");
  if (!buttons.length || !panels.length) return;

  const activate = (tabName) => {
    buttons.forEach((b) => b.classList.toggle("active", b.dataset.tab === tabName));
    panels.forEach((p) => p.classList.toggle("active", p.dataset.tabPanel === tabName));
    try {
      sessionStorage.setItem(`bb_tab_${window.location.pathname}`, tabName);
    } catch (_) {}
  };

  buttons.forEach((btn) => {
    btn.addEventListener("click", () => activate(btn.dataset.tab));
  });

  let initial = buttons[0].dataset.tab;
  try {
    const saved = sessionStorage.getItem(`bb_tab_${window.location.pathname}`);
    if (saved && document.querySelector(`.tab-btn[data-tab="${saved}"]`)) {
      initial = saved;
    }
  } catch (_) {}
  activate(initial);
}

function initInventoryFilter() {
  const filterBtns = document.querySelectorAll("[data-inv-filter]");
  const cards = document.querySelectorAll(".inventory-card[data-status]");
  if (!filterBtns.length || !cards.length) return;

  filterBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      const mode = btn.dataset.invFilter;
      filterBtns.forEach((b) => b.classList.toggle("active", b === btn));
      cards.forEach((card) => {
        const match = mode === "all" || card.dataset.status === mode;
        card.classList.toggle("hidden", !match);
      });
    });
  });
}

function buildOdometerHtml(digitsStr) {
  return (
    `<span class="odometer" aria-label="${digitsStr}">` +
    digitsStr
      .split("")
      .map((ch) => {
        if (!/\d/.test(ch)) {
          return `<span class="odometer-slot"><span>${ch}</span></span>`;
        }
        const rows = Array.from({ length: 10 }, (_, d) => `<span class="odometer-digit">${d}</span>`).join("");
        return `<span class="odometer-slot"><span class="odometer-reel" data-target="${ch}">${rows}</span></span>`;
      })
      .join("") +
    `</span>`
  );
}

function animateOdometer(el, newVal, prevVal = null) {
  if (!el) return;
  const target = Math.max(0, Number(newVal) || 0);
  const currentStored = el.dataset.value !== undefined ? Number(el.dataset.value) : null;
  const fromVal = prevVal !== null ? Number(prevVal) : currentStored;

  const targetStr = String(target);
  el.dataset.value = targetStr;

  if (fromVal === null || fromVal === target || Number.isNaN(fromVal)) {
    el.innerHTML = buildOdometerHtml(targetStr);
    el.querySelectorAll(".odometer-reel").forEach((reel) => {
      const d = Number(reel.dataset.target) || 0;
      reel.style.transition = "none";
      reel.style.transform = `translateY(${-d * 1.25}em)`;
    });
    return;
  }

  const fromStr = String(Math.max(0, fromVal)).padStart(targetStr.length, "0");
  el.innerHTML = buildOdometerHtml(targetStr);
  const reels = el.querySelectorAll(".odometer-reel");

  // Start each reel at the previous digit without transition
  reels.forEach((reel, idx) => {
    const startDigit = Number(fromStr[idx] || 0);
    reel.style.transition = "none";
    reel.style.transform = `translateY(${-startDigit * 1.25}em)`;
  });

  // Trigger CSS rolling animation on next paint
  requestAnimationFrame(() => {
    requestAnimationFrame(() => {
      reels.forEach((reel) => {
        const endDigit = Number(reel.dataset.target) || 0;
        reel.style.transition = "transform 0.85s cubic-bezier(0.22, 1, 0.36, 1)";
        reel.style.transform = `translateY(${-endDigit * 1.25}em)`;
      });
    });
  });

  // Brief color highlight on count element
  el.classList.remove("count-up", "count-down");
  el.classList.add(target > fromVal ? "count-up" : "count-down");
  setTimeout(() => el.classList.remove("count-up", "count-down"), 1400);
}

function showCardChangeEffect(card, diff) {
  if (!card || diff === 0) return;
  card.classList.remove("card-updated", "card-up", "card-down");
  void card.offsetWidth;
  card.classList.add(diff > 0 ? "card-up" : "card-down");

  const existingBadge = card.querySelector(".delta-badge");
  if (existingBadge) existingBadge.remove();

  const badge = document.createElement("span");
  badge.className = `delta-badge ${diff > 0 ? "up" : "down"}`;
  badge.textContent = diff > 0 ? `+${diff}` : `${diff}`;
  card.appendChild(badge);
  setTimeout(() => badge.remove(), 2200);
}

function initLiveInventorySync() {
  const syncBtn = document.getElementById("sync-inventory-btn");
  const syncLabel = document.getElementById("sync-timestamp");
  const hasInventoryUI =
    document.querySelector(".inventory-card[data-group]") ||
    document.querySelector(".mini-inv-cell[data-mini-group]");
  const liveBadges = document.querySelectorAll(".live-status-badge");
  const AUTO_SYNC_INTERVAL_MS = 10000;
  const STORAGE_KEY = "bb_prev_inventory";
  const STORAGE_TOTAL_KEY = "bb_prev_total";

  const loadSavedMap = () => {
    try {
      return JSON.parse(sessionStorage.getItem(STORAGE_KEY) || "{}");
    } catch (_) {
      return {};
    }
  };

  const saveCurrentMap = (map, total) => {
    try {
      sessionStorage.setItem(STORAGE_KEY, JSON.stringify(map));
      sessionStorage.setItem(STORAGE_TOTAL_KEY, String(total));
    } catch (_) {}
  };

  // Initialize odometers on initial load and animate if values changed since previous page visit
  const initializeVisibleCounters = () => {
    const prevMap = loadSavedMap();
    const currentMap = {};
    let total = 0;

    document.querySelectorAll(".inventory-card[data-group]").forEach((card) => {
      const group = card.dataset.group;
      const countEl = card.querySelector(".units-count");
      if (!countEl) return;
      const val = Number(countEl.textContent.trim()) || 0;
      currentMap[group] = val;
      total += val;
      const prev = prevMap[group] !== undefined ? Number(prevMap[group]) : null;
      animateOdometer(countEl, val, prev);
      if (prev !== null && prev !== val) {
        showCardChangeEffect(card, val - prev);
      }
    });

    const heroTotal = document.getElementById("hero-total-units");
    if (heroTotal) {
      const currTotal = Number(heroTotal.textContent.trim()) || total;
      let prevTotal = null;
      try {
        const storedTotal = sessionStorage.getItem(STORAGE_TOTAL_KEY);
        if (storedTotal !== null) prevTotal = Number(storedTotal);
      } catch (_) {}
      animateOdometer(heroTotal, currTotal, prevTotal);
    }

    if (Object.keys(currentMap).length > 0) {
      saveCurrentMap(currentMap, total);
    }
  };

  initializeVisibleCounters();

  const setLiveState = (isOnline) => {
    liveBadges.forEach((badge) => {
      badge.classList.toggle("offline", !isOnline);
      const textEl = badge.querySelector(".live-status-text");
      if (textEl) {
        textEl.textContent = isOnline ? "LIVE" : "RECONNECTING";
      }
    });
  };

  const applyActiveFilter = () => {
    const activeFilter = document.querySelector("[data-inv-filter].active");
    if (!activeFilter) return;
    const mode = activeFilter.dataset.invFilter;
    document.querySelectorAll(".inventory-card[data-status]").forEach((card) => {
      const match = mode === "all" || card.dataset.status === mode;
      card.classList.toggle("hidden", !match);
    });
  };

  let isSyncing = false;
  const syncNow = async (manual = false) => {
    if (isSyncing) return;
    isSyncing = true;
    const origText = syncBtn ? syncBtn.textContent : "";
    if (manual && syncBtn) {
      syncBtn.disabled = true;
      syncBtn.textContent = "Syncing...";
    }
    try {
      const res = await fetch("/api/inventory", {
        headers: { Accept: "application/json" },
        cache: "no-store",
      });
      if (!res.ok) throw new Error("Sync failed");
      const data = await res.json();
      const items = data.inventory || [];

      let totalUnits = 0;
      let lowGroups = 0;
      const latestMap = {};

      items.forEach((item) => {
        const units = Number(item.units_available) || 0;
        const threshold = Number(item.min_threshold) || 5;
        const isLow = units <= threshold;
        totalUnits += units;
        if (isLow) lowGroups += 1;
        latestMap[item.blood_group] = units;

        const card = document.querySelector(`.inventory-card[data-group="${item.blood_group}"]`);
        if (card) {
          const countEl = card.querySelector(".units-count");
          const barFill = card.querySelector(".stock-bar-fill");
          const pill = card.querySelector(".status-pill");
          const prevVal =
            countEl && countEl.dataset.value !== undefined
              ? Number(countEl.dataset.value)
              : null;

          if (countEl && prevVal !== units) {
            animateOdometer(countEl, units, prevVal);
            if (prevVal !== null) {
              showCardChangeEffect(card, units - prevVal);
            }
          }
          card.classList.toggle("low-stock", isLow);
          card.dataset.status = isLow ? "low" : "ok";
          if (barFill) {
            const pct = Math.min(100, Math.round((units / Math.max(1, threshold * 3)) * 100));
            barFill.style.width = `${pct}%`;
          }
          if (pill) {
            pill.textContent = isLow ? "Low Stock" : "Available";
            pill.className = `status-pill ${isLow ? "pill-danger" : "pill-ok"}`;
          }
        }

        const miniCell = document.querySelector(`.mini-inv-cell[data-mini-group="${item.blood_group}"]`);
        if (miniCell) {
          const strongEl = miniCell.querySelector("strong");
          if (strongEl) strongEl.textContent = `${units} units`;
        }
      });

      const heroTotal = document.getElementById("hero-total-units");
      const heroLow = document.getElementById("hero-low-groups");
      if (heroTotal) {
        const prevHero = heroTotal.dataset.value !== undefined ? Number(heroTotal.dataset.value) : null;
        if (prevHero !== totalUnits) {
          animateOdometer(heroTotal, totalUnits, prevHero);
        }
      }
      if (heroLow) heroLow.textContent = String(lowGroups);

      if (Object.keys(latestMap).length > 0) {
        saveCurrentMap(latestMap, totalUnits);
      }

      applyActiveFilter();
      setLiveState(true);
      if (syncLabel) {
        syncLabel.textContent = `Live synced at ${new Date().toLocaleTimeString()} (auto-updates every 10s)`;
      }
    } catch (_) {
      setLiveState(false);
      if (syncLabel) syncLabel.textContent = "Reconnecting to live inventory...";
    } finally {
      isSyncing = false;
      if (manual && syncBtn) {
        syncBtn.disabled = false;
        syncBtn.textContent = origText;
      }
    }
  };

  if (syncBtn) {
    syncBtn.addEventListener("click", () => syncNow(true));
  }

  if (hasInventoryUI) {
    setInterval(() => {
      if (document.visibilityState === "visible") {
        syncNow(false);
      }
    }, AUTO_SYNC_INTERVAL_MS);

    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "visible") {
        syncNow(false);
      }
    });
  }
}

function initCompatibilityExplorer() {
  const chips = document.querySelectorAll(".compat-chip[data-compat]");
  const receiveBox = document.getElementById("compat-receive");
  const donateBox = document.getElementById("compat-donate");
  if (!chips.length || !receiveBox || !donateBox) return;

  const selectGroup = (group) => {
    const info = BLOOD_COMPATIBILITY[group];
    if (!info) return;

    chips.forEach((c) => c.classList.toggle("active", c.dataset.compat === group));
    receiveBox.innerHTML = info.receiveFrom.map((g) => `<span class="blood-tag">${g}</span>`).join(" ");
    donateBox.innerHTML = info.donateTo.map((g) => `<span class="blood-tag">${g}</span>`).join(" ");

    document.querySelectorAll(".inventory-card[data-group]").forEach((card) => {
      const cg = card.dataset.group;
      card.classList.toggle("compat-donor", info.receiveFrom.includes(cg));
    });
  };

  chips.forEach((chip) => {
    chip.addEventListener("click", () => selectGroup(chip.dataset.compat));
  });
  selectGroup(chips[0].dataset.compat);
}

function initTableFilters() {
  document.querySelectorAll("input[data-table-filter]").forEach((input) => {
    const targetId = input.dataset.tableFilter;
    const table = document.getElementById(targetId);
    if (!table) return;
    input.addEventListener("input", () => {
      const q = input.value.trim().toLowerCase();
      table.querySelectorAll("tbody tr").forEach((row) => {
        const text = row.textContent.toLowerCase();
        row.classList.toggle("hidden", q !== "" && !text.includes(q));
      });
    });
  });
}

function initSteppers() {
  document.querySelectorAll("[data-step]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const delta = parseInt(btn.dataset.step, 10);
      const input = btn.parentElement.querySelector('input[type="number"]');
      if (!input) return;
      const min = parseInt(input.min || "0", 10);
      const current = parseInt(input.value || "0", 10);
      input.value = Math.max(min, current + delta);
    });
  });
}

function initPasswordToggles() {
  document.querySelectorAll("[data-pw-toggle]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const input = btn.parentElement.querySelector("input");
      if (!input) return;
      const showing = input.type === "text";
      input.type = showing ? "password" : "text";
      btn.textContent = showing ? "Show" : "Hide";
    });
  });
}

function initRegistrationValidation() {
  const form = document.getElementById("register-form");
  const phoneInput = document.getElementById("reg-phone");
  const phoneHint = document.getElementById("phone-hint");
  const pwInput = document.getElementById("reg-password");
  const strengthFill = document.getElementById("pw-strength-fill");
  const strengthLabel = document.getElementById("pw-strength-label");
  const checklist = document.getElementById("pw-checklist");
  if (!form || !phoneInput || !pwInput) return;

  const updatePhoneState = () => {
    // Strip non-digit characters and cap at 10 digits
    const digits = phoneInput.value.replace(/\D/g, "").slice(0, 10);
    if (phoneInput.value !== digits) {
      phoneInput.value = digits;
    }
    const valid = /^\d{10}$/.test(digits);
    if (phoneHint) {
      phoneHint.textContent = valid
        ? "✓ Valid 10-digit mobile number"
        : `${digits.length} / 10 digits required`;
      phoneHint.classList.toggle("valid", valid);
      phoneHint.classList.toggle("invalid", digits.length > 0 && !valid);
    }
    phoneInput.setCustomValidity(valid ? "" : "Please enter an exact 10-digit mobile number.");
    return valid;
  };

  const checkPasswordRules = (val) => ({
    length: val.length >= 8,
    upper: /[A-Z]/.test(val),
    lower: /[a-z]/.test(val),
    number: /\d/.test(val),
    special: /[^A-Za-z0-9\s]/.test(val),
  });

  const updatePasswordState = () => {
    const val = pwInput.value || "";
    const rules = checkPasswordRules(val);
    let passed = 0;

    Object.entries(rules).forEach(([key, ok]) => {
      if (ok) passed += 1;
      const item = checklist ? checklist.querySelector(`[data-rule="${key}"]`) : null;
      if (item) item.classList.toggle("met", ok);
    });

    if (strengthFill && strengthLabel) {
      const pct = (passed / 5) * 100;
      strengthFill.style.width = `${pct}%`;
      if (val.length === 0) {
        strengthFill.style.background = "#dc2626";
        strengthLabel.textContent = "Enter a strong password";
        strengthLabel.className = "field-hint";
      } else if (passed <= 2) {
        strengthFill.style.background = "#dc2626";
        strengthLabel.textContent = "Weak password";
        strengthLabel.className = "field-hint invalid";
      } else if (passed <= 4) {
        strengthFill.style.background = "#f59e0b";
        strengthLabel.textContent = "Almost there — meet all 5 rules";
        strengthLabel.className = "field-hint";
      } else {
        strengthFill.style.background = "#10b981";
        strengthLabel.textContent = "✓ Strong password";
        strengthLabel.className = "field-hint valid";
      }
    }

    const allOk = passed === 5;
    pwInput.setCustomValidity(
      allOk
        ? ""
        : "Password must have 8+ characters, uppercase, lowercase, number, and special character."
    );
    return allOk;
  };

  phoneInput.addEventListener("input", updatePhoneState);
  pwInput.addEventListener("input", updatePasswordState);
  updatePhoneState();
  updatePasswordState();

  form.addEventListener("submit", (e) => {
    const phoneOk = updatePhoneState();
    const pwOk = updatePasswordState();
    if (!phoneOk || !pwOk) {
      e.preventDefault();
      form.reportValidity();
    }
  });
}

function initUrgencyHighlighter() {
  const select = document.getElementById("urgency-select");
  const callout = document.getElementById("urgency-callout");
  const submitBtn = document.getElementById("request-submit-btn");
  if (!select || !callout || !submitBtn) return;

  const update = () => {
    const isEmergency = select.value === "emergency";
    callout.classList.toggle("visible", isEmergency);
    submitBtn.textContent = isEmergency ? "Send Emergency Blood Request" : "Submit Request";
  };
  select.addEventListener("change", update);
  update();
}

function initDateMinimums() {
  const today = new Date().toISOString().split("T")[0];
  document.querySelectorAll('input[type="date"][data-min-today]').forEach((input) => {
    input.min = today;
    if (!input.value) input.value = today;
  });
}

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function applyTableFilterFor(tableId) {
  const input = document.querySelector(`input[data-table-filter="${tableId}"]`);
  const table = document.getElementById(tableId);
  if (!input || !table) return;
  const q = input.value.trim().toLowerCase();
  table.querySelectorAll("tbody tr").forEach((row) => {
    const text = row.textContent.toLowerCase();
    row.classList.toggle("hidden", q !== "" && !text.includes(q));
  });
}

function initAdminLiveSync() {
  const root = document.getElementById("admin-live-root");
  if (!root) return;

  const syncBtn = document.getElementById("admin-sync-btn");
  const syncLabel = document.getElementById("admin-sync-timestamp");
  const banner = document.getElementById("admin-live-banner");
  const liveBadges = document.querySelectorAll(".live-status-badge");
  const POLL_MS = 5000;

  const statIds = {
    total_units: "stat-total-units",
    pending_requests: "stat-pending-requests",
    emergency_pending: "stat-emergency-pending",
    active_donors: "stat-active-donors",
    scheduled_donations: "stat-scheduled-donations",
    blocked_users: "stat-blocked-users",
  };

  // Initialize stat odometers cleanly
  const prevStats = {};
  Object.entries(statIds).forEach(([key, id]) => {
    const el = document.getElementById(id);
    if (!el) return;
    const val = Number(el.textContent.trim()) || 0;
    prevStats[key] = val;
    animateOdometer(el, val, null);
  });

  let prevRequestIds = new Set(
    Array.from(document.querySelectorAll("#requests-table tbody tr[data-request-id]")).map(
      (r) => r.dataset.requestId
    )
  );
  // Seed initial count baseline even before first poll adds data-request-id
  let prevPendingCount = prevStats.pending_requests || 0;
  let prevEmergencyCount = prevStats.emergency_pending || 0;
  let firstPoll = true;

  const setLiveState = (online) => {
    liveBadges.forEach((badge) => {
      badge.classList.toggle("offline", !online);
      const t = badge.querySelector(".live-status-text");
      if (t) t.textContent = online ? "LIVE" : "RECONNECTING";
    });
  };

  const showLiveAlert = (titleText, isEmergency) => {
    if (!banner) return;
    banner.className = `alert ${isEmergency ? "alert-danger" : "alert-warning"}`;
    banner.innerHTML = `
      <span><strong>${escapeHtml(titleText)}</strong></span>
      <div class="btn-group">
        <button type="button" class="btn btn-primary btn-xs" id="jump-to-requests-btn">View Blood Requests</button>
        <button type="button" class="alert-close" aria-label="Dismiss">&times;</button>
      </div>
    `;
    const jumpBtn = document.getElementById("jump-to-requests-btn");
    if (jumpBtn) {
      jumpBtn.addEventListener("click", () => {
        const reqTab = document.querySelector('.tab-btn[data-tab="requests"]');
        if (reqTab) reqTab.click();
        banner.className = "hidden";
      });
    }
    const closeBtn = banner.querySelector(".alert-close");
    if (closeBtn) {
      closeBtn.addEventListener("click", () => {
        banner.className = "hidden";
      });
    }
  };

  const renderRequestsRows = (requestsList) => {
    const tbody = document.querySelector("#requests-table tbody");
    if (!tbody) return;
    if (!requestsList.length) {
      tbody.innerHTML = '<tr><td colspan="6" class="muted">No blood requests recorded.</td></tr>';
      return;
    }
    tbody.innerHTML = requestsList
      .map((req) => {
        const isEmg = req.urgency === "emergency";
        const badgeClass = isEmg ? "badge-emergency" : "badge-normal";
        const blockedTag = req.is_recipient_blocked
          ? ' <span class="badge badge-emergency">Blocked</span>'
          : "";
        const statusTitle = req.status
          ? req.status.charAt(0).toUpperCase() + req.status.slice(1)
          : "";
        let actionsHtml = '<span class="muted">Closed</span>';
        if (req.status === "pending" || req.status === "approved") {
          const approveBtn =
            req.status === "pending"
              ? `<form method="post" action="/admin/requests/${encodeURIComponent(req.request_id)}/status">
                   <input type="hidden" name="status" value="approved">
                   <button type="submit" class="btn btn-outline btn-xs">Approve</button>
                 </form>`
              : "";
          actionsHtml = `
            <div class="btn-group">
              ${approveBtn}
              <form method="post" action="/admin/requests/${encodeURIComponent(req.request_id)}/status">
                <input type="hidden" name="status" value="fulfilled">
                <button type="submit" class="btn btn-primary btn-xs">Fulfill</button>
              </form>
              <form method="post" action="/admin/requests/${encodeURIComponent(req.request_id)}/status"
                    data-confirm="Reject this blood request?">
                <input type="hidden" name="status" value="rejected">
                <button type="submit" class="btn btn-danger btn-xs">Reject</button>
              </form>
            </div>`;
        }
        return `
          <tr data-request-id="${escapeHtml(req.request_id)}">
            <td><span class="badge ${badgeClass}">${escapeHtml((req.urgency || "normal").toUpperCase())}</span></td>
            <td><span class="blood-tag">${escapeHtml(req.blood_group)}</span></td>
            <td><strong>${escapeHtml(req.units_needed)}</strong></td>
            <td>
              <strong>${escapeHtml(req.recipient_name)}</strong>${blockedTag}<br>
              <small class="muted">${escapeHtml(req.hospital_name)} (${escapeHtml(req.city)}) &bull; ${escapeHtml(req.contact_phone)}</small>
            </td>
            <td><span class="status-pill status-${escapeHtml(req.status)}">${escapeHtml(statusTitle)}</span></td>
            <td>${actionsHtml}</td>
          </tr>`;
      })
      .join("");
    applyTableFilterFor("requests-table");
  };

  const renderSchedulesRows = (schedules) => {
    const tbody = document.querySelector("#schedules-table tbody");
    if (!tbody) return;
    if (!schedules.length) {
      tbody.innerHTML = '<tr><td colspan="6" class="muted">No donor appointments yet.</td></tr>';
      return;
    }
    tbody.innerHTML = schedules
      .map((s) => {
        const statusTitle = s.status ? s.status.charAt(0).toUpperCase() + s.status.slice(1) : "";
        const actions =
          s.status === "scheduled"
            ? `<div class="btn-group">
                 <form method="post" action="/admin/schedules/${encodeURIComponent(s.schedule_id)}/status">
                   <input type="hidden" name="status" value="completed">
                   <button type="submit" class="btn btn-primary btn-xs">Complete (+1 Unit)</button>
                 </form>
                 <form method="post" action="/admin/schedules/${encodeURIComponent(s.schedule_id)}/status"
                       data-confirm="Cancel this donor appointment?">
                   <input type="hidden" name="status" value="cancelled">
                   <button type="submit" class="btn btn-outline btn-xs">Cancel</button>
                 </form>
               </div>`
            : `<span class="muted">${escapeHtml(statusTitle)}</span>`;
        return `
          <tr>
            <td><strong>${escapeHtml(s.donor_name)}</strong></td>
            <td><span class="blood-tag">${escapeHtml(s.blood_group)}</span></td>
            <td>${escapeHtml(s.scheduled_date)} (${escapeHtml(s.time_slot)})</td>
            <td>${escapeHtml(s.center_name)}</td>
            <td><span class="status-pill status-${escapeHtml(s.status)}">${escapeHtml(statusTitle)}</span></td>
            <td>${actions}</td>
          </tr>`;
      })
      .join("");
    applyTableFilterFor("schedules-table");
  };

  const renderUsersRows = (users) => {
    const tbody = document.querySelector("#donors-table tbody");
    if (!tbody) return;
    if (!users.length) {
      tbody.innerHTML = '<tr><td colspan="6" class="muted">No registered users yet.</td></tr>';
      return;
    }
    tbody.innerHTML = users
      .map((u) => {
        const roleTitle = u.role ? u.role.charAt(0).toUpperCase() + u.role.slice(1) : "";
        let statusHtml = '<span class="status-pill pill-ok">Active</span>';
        if (u.is_blocked) {
          statusHtml = '<span class="status-pill pill-danger">Blocked</span>';
        } else if (u.role === "donor") {
          statusHtml = u.is_available
            ? '<span class="status-pill pill-ok">Active (Available)</span>'
            : '<span class="status-pill pill-warn">Active (Unavailable)</span>';
        }
        const modBtn = u.is_blocked
          ? `<form method="post" action="/admin/users/${encodeURIComponent(u.user_id)}/block">
               <input type="hidden" name="action" value="unblock">
               <button type="submit" class="btn btn-outline btn-xs">Unblock</button>
             </form>`
          : `<form method="post" action="/admin/users/${encodeURIComponent(u.user_id)}/block"
                   data-confirm="Block ${escapeHtml(u.email)}? They will be logged out and unable to submit requests.">
               <input type="hidden" name="action" value="block">
               <button type="submit" class="btn btn-danger btn-xs">Block User</button>
             </form>`;
        return `
          <tr class="${u.is_blocked ? "row-warn" : ""}">
            <td><strong>${escapeHtml(u.name)}</strong><br><small class="muted">${escapeHtml(u.email)}</small></td>
            <td><span class="status-pill">${escapeHtml(roleTitle)}</span></td>
            <td><span class="blood-tag">${escapeHtml(u.blood_group)}</span></td>
            <td>${escapeHtml(u.city || "—")}<br><small class="muted">${escapeHtml(u.phone || "—")}</small></td>
            <td>${statusHtml}</td>
            <td>${modBtn}</td>
          </tr>`;
      })
      .join("");
    applyTableFilterFor("donors-table");
  };

  const renderNotifications = (notifications) => {
    const list = document.getElementById("admin-notifications-list");
    if (!list) return;
    if (!notifications.length) {
      list.innerHTML = '<li class="muted">No notifications yet.</li>';
      return;
    }
    list.innerHTML = notifications
      .map(
        (n) => `
          <li class="notif-item notif-${escapeHtml(n.urgency)}">
            <strong>${escapeHtml(n.title)}</strong>
            <p>${escapeHtml(n.message)}</p>
          </li>`
      )
      .join("");
  };

  const updateInventoryRows = (inventory) => {
    inventory.forEach((item) => {
      const row = document.querySelector(`#admin-inventory-table tr[data-inv-row="${item.blood_group}"]`);
      if (!row) return;
      const isLow = Number(item.units_available) <= Number(item.min_threshold);
      row.classList.toggle("row-warn", isLow);
      const unitsCell = row.querySelector(".inv-units-cell strong");
      const minCell = row.querySelector(".inv-min-cell");
      if (unitsCell) unitsCell.textContent = String(item.units_available);
      if (minCell) minCell.textContent = String(item.min_threshold);

      const unitsInput = row.querySelector('input[name="units_available"]');
      const minInput = row.querySelector('input[name="min_threshold"]');
      if (unitsInput && document.activeElement !== unitsInput) {
        unitsInput.value = String(item.units_available);
      }
      if (minInput && document.activeElement !== minInput) {
        minInput.value = String(item.min_threshold);
      }
    });
  };

  let polling = false;
  let lastRequestsJson = "";
  let lastSchedulesJson = "";
  let lastUsersJson = "";
  let lastNotifsJson = "";
  const pollAdmin = async (manual = false) => {
    if (polling) return;
    polling = true;
    const origText = syncBtn ? syncBtn.textContent : "";
    if (manual && syncBtn) {
      syncBtn.disabled = true;
      syncBtn.textContent = "Refreshing...";
    }
    try {
      const res = await fetch("/admin/api/live", {
        headers: { Accept: "application/json" },
        cache: "no-store",
      });
      if (!res.ok) throw new Error("Admin live sync failed");
      const data = await res.json();
      const stats = data.stats || {};

      Object.entries(statIds).forEach(([key, id]) => {
        const el = document.getElementById(id);
        const nextVal = Number(stats[key]) || 0;
        if (el && prevStats[key] !== nextVal) {
          animateOdometer(el, nextVal, prevStats[key]);
        }
        prevStats[key] = nextVal;
      });

      const requestsList = data.requests_list || [];
      const schedules = data.schedules || [];
      const managedUsers = data.managed_users || [];
      const inventory = data.inventory || [];

      const countMap = {
        "tab-count-inventory": inventory.length,
        "tab-count-requests": requestsList.length,
        "tab-count-schedules": schedules.length,
        "tab-count-donors": managedUsers.length,
      };
      Object.entries(countMap).forEach(([id, val]) => {
        const el = document.getElementById(id);
        if (el) el.textContent = String(val);
      });

      const currentReqIds = new Set(requestsList.map((r) => r.request_id));
      const newEmergency = Number(stats.emergency_pending) || 0;
      const newPending = Number(stats.pending_requests) || 0;

      if (!firstPoll) {
        const added = requestsList.filter((r) => !prevRequestIds.has(r.request_id));
        if (added.length > 0) {
          const hasEmg = added.some((r) => r.urgency === "emergency") || newEmergency > prevEmergencyCount;
          const first = added[0];
          showLiveAlert(
            hasEmg
              ? `URGENT: New Emergency Blood Request (${first.blood_group}, ${first.units_needed} unit(s)) at ${first.hospital_name}`
              : `New Blood Request (${first.blood_group}, ${first.units_needed} unit(s)) from ${first.recipient_name}`,
            hasEmg
          );
        } else if (newEmergency > prevEmergencyCount) {
          showLiveAlert("New Emergency Blood Request received!", true);
        } else if (newPending > prevPendingCount) {
          showLiveAlert("New Blood Request received!", false);
        }
      }
      firstPoll = false;
      prevRequestIds = currentReqIds;
      prevPendingCount = newPending;
      prevEmergencyCount = newEmergency;

      updateInventoryRows(inventory);
      const reqJson = JSON.stringify(requestsList);
      if (reqJson !== lastRequestsJson) {
        renderRequestsRows(requestsList);
        lastRequestsJson = reqJson;
      }
      const schedJson = JSON.stringify(schedules);
      if (schedJson !== lastSchedulesJson) {
        renderSchedulesRows(schedules);
        lastSchedulesJson = schedJson;
      }
      const usersJson = JSON.stringify(managedUsers);
      if (usersJson !== lastUsersJson) {
        renderUsersRows(managedUsers);
        lastUsersJson = usersJson;
      }
      const notifs = data.notifications || [];
      const notifsJson = JSON.stringify(notifs);
      if (notifsJson !== lastNotifsJson) {
        renderNotifications(notifs);
        lastNotifsJson = notifsJson;
      }

      setLiveState(true);
      if (syncLabel) {
        syncLabel.textContent = `Live synced at ${new Date().toLocaleTimeString()} (auto-updates every 5s)`;
      }
    } catch (_) {
      setLiveState(false);
      if (syncLabel) syncLabel.textContent = "Reconnecting to live Admin feed...";
    } finally {
      polling = false;
      if (manual && syncBtn) {
        syncBtn.disabled = false;
        syncBtn.textContent = origText;
      }
    }
  };

  if (syncBtn) {
    syncBtn.addEventListener("click", () => pollAdmin(true));
  }
  pollAdmin(false);
  setInterval(() => {
    if (document.visibilityState === "visible") {
      pollAdmin(false);
    }
  }, POLL_MS);
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") {
      pollAdmin(false);
    }
  });
}

function initConfirmActions() {
  document.addEventListener("submit", (e) => {
    const form = e.target;
    if (!form || !form.matches || !form.matches("form[data-confirm]")) return;
    const msg = form.dataset.confirm || "Are you sure?";
    if (!window.confirm(msg)) {
      e.preventDefault();
    }
  });
}
