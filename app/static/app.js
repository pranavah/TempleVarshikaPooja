(function () {
  function qs(id) {
    return document.getElementById(id);
  }

  function updateDevoteeRuleVisibility() {
    var calEl = qs("calendar_type");
    var freqEl = qs("frequency");
    var scopeEl = qs("month_scope");
    if (!calEl || !freqEl || !scopeEl) return;

    var cal = calEl.value;
    var freq = freqEl.value;

    // Auto-adjust frequency for weekly / pradosha / satyanarayana / festival
    var wdOccEl = qs("weekday_occurrence");
    var wdOcc = wdOccEl ? wdOccEl.value : "";
    if (cal === "weekly") {
      if (wdOcc !== "") {
        var sc = scopeEl.value;
        if (sc === "all" || sc === "every_lunar" || sc === "every_solar") {
          freqEl.value = "monthly";
        } else {
          var checkedCnt = document.querySelectorAll("input[name='" + sc + "_months']:checked").length;
          freqEl.value = checkedCnt > 1 ? "monthly" : "yearly";
        }
      } else {
        freqEl.value = "weekly";
      }
      freq = freqEl.value;
    } else if (cal === "pradosha_pooja") {
      freqEl.value = "fortnightly";
      freq = "fortnightly";
    } else if (cal === "festival") {
      var fkEl = qs("festival_key");
      freqEl.value = (fkEl && fkEl.value === "maasa_shivaraatri") ? "monthly" : "yearly";
      freq = freqEl.value;
    } else if (freq === "weekly" || freq === "fortnightly") {
      freqEl.value = cal === "satyanarayana_purnima" ? "monthly" : "yearly";
      freq = freqEl.value;
    }

    var showScope =
      cal === "sankashta_chaturthi" ||
      cal === "weekly" ||
      (cal === "satyanarayana_purnima" && freq === "yearly");
    toggleGroup("grp_month_scope", showScope);

    var scope = scopeEl.value;

    var isMultiMonthWeekly = cal === "weekly" && showScope;
    var showLunarMonth =
      !isMultiMonthWeekly &&
      (((cal === "lunar_tithi" || cal === "lunar_nakshatra") && freq !== "monthly") ||
        (showScope && scope === "lunar"));
    var showSolarMonth =
      !isMultiMonthWeekly &&
      (((cal === "solar_date" && freq !== "monthly") ||
        cal === "solar_lunar_tithi" ||
        cal === "solar_nakshatra") ||
        (showScope && scope === "solar"));
    var showGregMonth =
      !isMultiMonthWeekly &&
      (((cal === "gregorian_date" && freq !== "monthly") ||
        cal === "gregorian_lunar_tithi" ||
        cal === "gregorian_nakshatra") ||
        (showScope && scope === "gregorian"));

    var showLunarMonthsMulti = isMultiMonthWeekly && scope === "lunar";
    var showSolarMonthsMulti = isMultiMonthWeekly && scope === "solar";
    var showGregMonthsMulti = isMultiMonthWeekly && scope === "gregorian";

    var showGregDay = cal === "gregorian_date";
    var showSolarTedi = cal === "solar_date";
    var showPakshaTithi =
      cal === "lunar_tithi" || cal === "solar_lunar_tithi" || cal === "gregorian_lunar_tithi";
    var showNakshatra =
      cal === "lunar_nakshatra" || cal === "solar_nakshatra" || cal === "gregorian_nakshatra";
    var showWeekday = cal === "weekly";
    var showAdhika =
      showLunarMonth ||
      showLunarMonthsMulti ||
      cal === "lunar_tithi" ||
      cal === "lunar_nakshatra" ||
      cal === "sankashta_chaturthi" ||
      cal === "satyanarayana_purnima" ||
      (cal === "weekly" && (scope === "lunar" || scope === "every_lunar"));

    var isPradosha = cal === "pradosha_pooja";
    var isFestival = cal === "festival";
    var pradoshaModeEl = qs("pradosha_mode");
    var pradoshaMode = pradoshaModeEl ? pradoshaModeEl.value : "recurring";

    toggleGroup("grp_festival", isFestival);
    toggleGroup("grp_lunar_month", showLunarMonth);
    toggleGroup("grp_solar_month", showSolarMonth);
    toggleGroup("grp_gregorian_month", showGregMonth);
    toggleGroup("grp_lunar_months", showLunarMonthsMulti);
    toggleGroup("grp_solar_months", showSolarMonthsMulti);
    toggleGroup("grp_gregorian_months", showGregMonthsMulti);

    // Disable hidden multi-month checkboxes so they are never submitted for non-weekly rules
    [
      ["lunar_months", showLunarMonthsMulti],
      ["solar_months", showSolarMonthsMulti],
      ["gregorian_months", showGregMonthsMulti],
    ].forEach(function (pair) {
      document.querySelectorAll("input[name='" + pair[0] + "']").forEach(function (cb) {
        cb.disabled = !pair[1];
      });
    });
    toggleGroup("grp_gregorian_day", showGregDay);
    toggleGroup("grp_solar_tedi", showSolarTedi);
    toggleGroup("grp_paksha", showPakshaTithi);
    toggleGroup("grp_tithi", showPakshaTithi);
    toggleGroup("grp_nakshatra", showNakshatra);
    toggleGroup("grp_weekday", showWeekday);
    toggleGroup("grp_weekday_occurrence", showWeekday);
    toggleGroup("grp_adhika_preference", showAdhika);
    toggleGroup("grp_pradosha_paksha", isPradosha);
    toggleGroup("grp_pradosha_mode", isPradosha);
    toggleGroup("grp_pradosha_dates", isPradosha && pradoshaMode === "selected_dates");

    if (isPradosha && pradoshaMode === "selected_dates") {
      var listEl = qs("pradosha_dates_list");
      if (listEl && listEl.dataset.loaded !== "true") {
        loadUpcomingPradoshas();
      }
    }
  }

  function toggleGroup(id, visible) {
    var el = qs(id);
    if (!el) return;
    if (visible) {
      el.classList.remove("hidden");
    } else {
      el.classList.add("hidden");
    }
  }

  function computeSevaEnd(startVal, months) {
    if (!startVal || !months || months < 1) return "";
    var parts = startVal.split("-");
    if (parts.length !== 3) return "";
    var y = parseInt(parts[0], 10);
    var m = parseInt(parts[1], 10) - 1;
    var d = parseInt(parts[2], 10);

    var targetTotalMonths = y * 12 + m + months;
    var endY = Math.floor(targetTotalMonths / 12);
    var endM = targetTotalMonths % 12;
    var daysInTargetMonth = new Date(endY, endM + 1, 0).getDate();
    var anniv = new Date(endY, endM, Math.min(d, daysInTargetMonth));
    anniv.setDate(anniv.getDate() - 1);

    var yyyy = anniv.getFullYear();
    var mm = String(anniv.getMonth() + 1).padStart(2, "0");
    var dd = String(anniv.getDate()).padStart(2, "0");
    return yyyy + "-" + mm + "-" + dd;
  }

  function recalcSevaEndDate() {
    var startEl = qs("seva_start_date");
    var durEl = qs("seva_duration_months");
    var endEl = qs("seva_end_date");
    if (!startEl || !durEl || !endEl) return;
    var computed = computeSevaEnd(startEl.value, parseInt(durEl.value, 10));
    if (computed) endEl.value = computed;
  }

  async function loadUpcomingPradoshas() {
    var listEl = qs("pradosha_dates_list");
    if (!listEl) return;
    var startEl = qs("seva_start_date");
    var pkEl = qs("pradosha_paksha");
    var startDate = startEl && startEl.value ? startEl.value : "";
    var paksha = pkEl ? pkEl.value : "both";

    // Preserve any currently checked dates
    var checkedSet = new Set();
    var existingJson = listEl.dataset.selected || "[]";
    try {
      JSON.parse(existingJson).forEach(function (d) { checkedSet.add(d); });
    } catch (e) {}
    listEl.querySelectorAll("input[name='selected_dates']:checked").forEach(function (cb) {
      checkedSet.add(cb.value);
    });

    listEl.innerHTML = "<span class='small-muted'>Loading upcoming Pradosha dates...</span>";
    try {
      var params = new URLSearchParams({
        start_date: startDate,
        months: "12",
        pradosha_paksha: paksha,
      });
      var resp = await fetch("/api/upcoming-pradoshas?" + params.toString());
      var data = await resp.json();
      var items = data.pradoshas || [];
      if (items.length === 0) {
        listEl.innerHTML = "<span class='small-muted'>No Pradosha dates found.</span>";
        return;
      }
      var html = "<div style='display:grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap:6px;'>";
      items.forEach(function (item) {
        var checked = checkedSet.has(item.date_str) ? "checked" : "";
        html +=
          "<label style='display:flex; align-items:center; gap:6px; font-weight:500; padding:5px 8px; background:#fff; border:1px solid var(--border); border-radius:6px;'>" +
          "<input type='checkbox' name='selected_dates' value='" + escapeHtml(item.date_str) + "' " + checked + " />" +
          "<span><span class='date-mono'>" + escapeHtml(item.date_str) + "</span> — " + escapeHtml(item.tag) +
          " <span class='small-muted'>(" + escapeHtml(item.lunar_month) + " " + escapeHtml(item.paksha) + ", Sunset " + escapeHtml(item.sunset_ist) + ")</span></span>" +
          "</label>";
      });
      html += "</div>";
      listEl.innerHTML = html;
      listEl.dataset.loaded = "true";
    } catch (err) {
      listEl.innerHTML = "<span class='alert alert-danger'>Could not load Pradosha dates.</span>";
    }
  }

  window.selectPradoshaCount = function (count) {
    var listEl = qs("pradosha_dates_list");
    if (!listEl) return;
    var cbs = listEl.querySelectorAll("input[name='selected_dates']");
    cbs.forEach(function (cb, idx) {
      cb.checked = idx < count;
    });
  };

  window.loadUpcomingPradoshas = loadUpcomingPradoshas;

  window.selectMonthPreset = function (fieldName, mode) {
    document.querySelectorAll("input[name='" + fieldName + "']").forEach(function (cb) {
      var val = parseInt(cb.value, 10);
      if (mode === "odd") cb.checked = val % 2 === 1;
      else if (mode === "even") cb.checked = val % 2 === 0;
      else if (mode === "all") cb.checked = true;
      else cb.checked = false;
    });
    updateDevoteeRuleVisibility();
  };

  async function refreshRulePreview() {
    var btn = qs("btn_preview_rule");
    var out = qs("preview_results");
    var form = qs("devotee_form");
    if (!btn || !out || !form) return;

    var yearEl = qs("preview_year");
    var year = yearEl ? yearEl.value : new Date().getFullYear();

    var params = new URLSearchParams();
    params.set("year", year);
    var fields = [
      "calendar_type",
      "frequency",
      "month_scope",
      "lunar_month",
      "solar_month",
      "gregorian_month",
      "gregorian_day",
      "solar_tedi",
      "paksha",
      "tithi",
      "nakshatra",
      "weekday",
      "weekday_occurrence",
      "adhika_preference",
      "pradosha_paksha",
      "pradosha_mode",
      "festival_key",
    ];
    fields.forEach(function (f) {
      var el = qs(f);
      if (el && el.value !== "") {
        params.set(f, el.value);
      }
    });

    var checkedDates = [];
    document.querySelectorAll("input[name='selected_dates']:checked").forEach(function (cb) {
      checkedDates.push(cb.value);
    });
    if (checkedDates.length > 0) {
      params.set("selected_dates", checkedDates.join(","));
    }

    var activeCal = qs("calendar_type") ? qs("calendar_type").value : "";
    var activeScope = qs("month_scope") ? qs("month_scope").value : "";
    if (activeCal === "weekly") {
      ["lunar", "solar", "gregorian"].forEach(function (sc) {
        if (activeScope !== sc) return;
        var mField = sc + "_months";
        var vals = [];
        document.querySelectorAll("input[name='" + mField + "']:checked").forEach(function (cb) {
          vals.push(cb.value);
        });
        if (vals.length > 0) {
          params.set(mField, vals.join(","));
        }
      });
    }

    out.innerHTML = "<p class='small-muted'>Computing Panchanga dates...</p>";
    try {
      var resp = await fetch("/api/preview-rule?" + params.toString());
      var data = await resp.json();
      if (!data.occurrences || data.occurrences.length === 0) {
        out.innerHTML =
          "<p><strong>" +
          escapeHtml(data.rule_summary) +
          "</strong>: No matching dates in " +
          escapeHtml(String(data.year)) +
          ".</p>";
        return;
      }
      var html = "<p><strong>" + escapeHtml(data.rule_summary) + "</strong> (" + data.year + "):</p><ul style='margin:6px 0;padding-left:20px;'>";
      data.occurrences.forEach(function (occ) {
        var badge = occ.has_doubt
          ? " <span class='badge badge-warning'>Doubt: " + escapeHtml(occ.doubt_reason) + "</span>"
          : " <span class='badge badge-success'>Exact</span>";
        html +=
          "<li><span class='date-mono'>" +
          escapeHtml(occ.date) +
          "</span>" +
          badge +
          "<div class='small-muted'>" +
          escapeHtml(occ.panchanga_details) +
          "</div>";
        if (occ.options && occ.options.length > 0) {
          html += "<div class='small-muted'>Options: " + occ.options.map(function (o) { return escapeHtml(o.label); }).join(" | ") + "</div>";
        }
        html += "</li>";
      });
      html += "</ul>";
      out.innerHTML = html;
    } catch (err) {
      out.innerHTML = "<p class='alert alert-danger'>Preview failed: " + escapeHtml(String(err)) + "</p>";
    }
  }

  function escapeHtml(s) {
    return String(s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  window.applyCityPreset = function (sel) {
    var opt = sel.options[sel.selectedIndex];
    if (!opt || !opt.dataset.lat) return;
    qs("city").value = opt.value;
    qs("latitude").value = opt.dataset.lat;
    qs("longitude").value = opt.dataset.lon;
    qs("elevation").value = opt.dataset.elev;
    qs("timezone").value = opt.dataset.tz;
  };

  window.toggleCustomDateInput = function (selectEl, customId) {
    var input = qs(customId);
    if (!input) return;
    if (selectEl.value === "CUSTOM") {
      input.classList.remove("hidden");
      input.required = true;
    } else {
      input.classList.add("hidden");
      input.required = false;
    }
  };

  document.addEventListener("DOMContentLoaded", function () {
    updateDevoteeRuleVisibility();
    ["calendar_type", "frequency", "month_scope", "pradosha_mode", "weekday_occurrence", "festival_key"].forEach(function (id) {
      var el = qs(id);
      if (el) el.addEventListener("change", updateDevoteeRuleVisibility);
    });
    document.querySelectorAll("input[name='lunar_months'], input[name='solar_months'], input[name='gregorian_months']").forEach(function (cb) {
      cb.addEventListener("change", updateDevoteeRuleVisibility);
    });
    var pkEl = qs("pradosha_paksha");
    if (pkEl) {
      pkEl.addEventListener("change", function () {
        var modeEl = qs("pradosha_mode");
        if (modeEl && modeEl.value === "selected_dates") {
          loadUpcomingPradoshas();
        }
      });
    }
    ["seva_start_date", "seva_duration_months"].forEach(function (id) {
      var el = qs(id);
      if (el) el.addEventListener("change", recalcSevaEndDate);
    });
    var prevBtn = qs("btn_preview_rule");
    if (prevBtn) {
      prevBtn.addEventListener("click", refreshRulePreview);
    }
    initReportResolutionHandlers();
    initReportExpiredHandlers();
  });

  function initReportExpiredHandlers() {
    var grpExpired = qs("grp_include_expired");
    var cbExpired = qs("include_expired");
    var catFilter = qs("pooja_category");
    var calFilter = qs("calendar_type");
    if (grpExpired && (catFilter || calFilter)) {
      var syncExpiredOption = function () {
        var expiredSupported = ["sankashta_chaturthi", "satyanarayana_purnima"];
        var supportsExpired =
          (catFilter && expiredSupported.indexOf(catFilter.value) !== -1) ||
          (calFilter && expiredSupported.indexOf(calFilter.value) !== -1);
        if (supportsExpired) {
          grpExpired.classList.remove("hidden");
        } else {
          grpExpired.classList.add("hidden");
          if (cbExpired) cbExpired.checked = false;
        }
      };
      if (catFilter) catFilter.addEventListener("change", syncExpiredOption);
      if (calFilter) calFilter.addEventListener("change", syncExpiredOption);
      syncExpiredOption();
    }

    var expTable = qs("expired-reports-table");
    if (!expTable) return;

    function recalcExtendForm(form) {
      var startEl = form.querySelector(".js-extend-start");
      var durEl = form.querySelector(".js-extend-months");
      var endEl = form.querySelector(".js-extend-end");
      if (!startEl || !durEl || !endEl) return;
      var computed = computeSevaEnd(startEl.value, parseInt(durEl.value, 10));
      if (computed) endEl.value = computed;
    }

    expTable.querySelectorAll("form.js-extend-seva-form").forEach(function (form) {
      recalcExtendForm(form);
      var startEl = form.querySelector(".js-extend-start");
      var durEl = form.querySelector(".js-extend-months");
      if (startEl) startEl.addEventListener("change", function () { recalcExtendForm(form); });
      if (durEl) durEl.addEventListener("change", function () { recalcExtendForm(form); });
    });

    expTable.querySelectorAll(".js-toggle-extend-seva").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var cell = btn.closest("td");
        if (!cell) return;
        var form = cell.querySelector("form.js-extend-seva-form");
        if (!form) return;
        recalcExtendForm(form);
        btn.classList.add("hidden");
        form.classList.remove("hidden");
      });
    });

    expTable.querySelectorAll(".js-cancel-extend-seva").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var cell = btn.closest("td");
        if (!cell) return;
        var form = cell.querySelector("form.js-extend-seva-form");
        var toggleBtn = cell.querySelector(".js-toggle-extend-seva");
        if (form) form.classList.add("hidden");
        if (toggleBtn) toggleBtn.classList.remove("hidden");
      });
    });
  }

  function initReportResolutionHandlers() {
    var table = qs("reports-table");
    if (!table) return;

    var resolvedLabel = table.dataset.resolvedLabel || "Admin Confirmed";
    var doubtLabel = table.dataset.doubtLabel || "Needs Admin Decision";
    var liveBanner = qs("reports-live-status");
    var pendingCountEl = qs("report-needs-decision-count");
    var resolvedCountEl = qs("report-resolved-count");

    function showLiveStatus(message) {
      if (!liveBanner) return;
      liveBanner.textContent = message;
      liveBanner.classList.remove("hidden");
    }

    function adjustCount(el, delta) {
      if (!el || !delta) return;
      var cur = parseInt(el.textContent, 10);
      if (isNaN(cur)) cur = 0;
      el.textContent = String(Math.max(0, cur + delta));
    }

    function findNextPendingRow(currentRow) {
      var rows = Array.prototype.slice.call(table.querySelectorAll("tbody tr"));
      var curIdx = rows.indexOf(currentRow);
      for (var i = curIdx + 1; i < rows.length; i++) {
        if (rows[i].dataset.pending === "true") return rows[i];
      }
      for (var j = 0; j < curIdx; j++) {
        if (rows[j].dataset.pending === "true") return rows[j];
      }
      return null;
    }

    function refreshSameDayGroups() {
      var rows = Array.prototype.slice.call(table.querySelectorAll("tbody tr"));
      var countsByDate = {};
      rows.forEach(function (r) {
        if (r.dataset.pending === "true") {
          var cd = r.dataset.computedDate || "";
          if (cd) countsByDate[cd] = (countsByDate[cd] || 0) + 1;
        }
      });
      rows.forEach(function (r) {
        var wrap = r.querySelector(".js-same-day-wrap");
        if (!wrap) return;
        var cb = wrap.querySelector("input[name='apply_same_day']");
        var lbl = wrap.querySelector(".js-same-day-label");
        var cd = r.dataset.computedDate || "";
        var cnt = countsByDate[cd] || 0;
        if (r.dataset.pending === "true" && cnt > 1) {
          wrap.classList.remove("hidden");
          if (lbl) lbl.textContent = "Confirm all " + cnt + " pending entries on " + cd + " together";
        } else {
          wrap.classList.add("hidden");
          if (cb) cb.checked = false;
        }
      });
    }

    function applyRowSavedState(targetRow, data) {
      if (!targetRow) return;
      var targetCell = targetRow.querySelector(".js-report-decision-cell");
      var dateCell = targetRow.querySelector(".js-report-date-cell");
      var badge = targetCell ? targetCell.querySelector(".js-status-badge") : null;
      var metaEl = targetCell ? targetCell.querySelector(".js-resolved-meta") : null;
      var editBar = targetCell ? targetCell.querySelector(".js-confirmed-edit-bar") : null;
      var editor = targetCell ? targetCell.querySelector(".js-decision-editor") : null;
      var targetForm = targetCell ? targetCell.querySelector("form.js-resolve-form") : null;
      var clearBtn = targetForm ? targetForm.querySelector(".js-clear-override-btn") : null;
      var cancelBtn = targetForm ? targetForm.querySelector(".js-cancel-edit-btn") : null;
      var sameDayWrap = targetForm ? targetForm.querySelector(".js-same-day-wrap") : null;
      var computedDate = targetRow.dataset.computedDate || "";
      var wasPending = targetRow.dataset.pending === "true";
      var wasResolved = targetRow.dataset.resolved === "true";

      if (dateCell) {
        var dHtml = escapeHtml(data.final_date);
        if (computedDate && computedDate !== data.final_date) {
          dHtml += "<div class='small-muted'>Computed: " + escapeHtml(computedDate) + "</div>";
        }
        dateCell.innerHTML = dHtml;
      }
      if (badge) {
        badge.className = "badge " + (data.final_date === "SKIP" ? "badge-warning" : "badge-success") + " js-status-badge";
        badge.textContent = data.final_date === "SKIP" ? (resolvedLabel + " (Skipped)") : resolvedLabel;
      }
      if (metaEl) {
        metaEl.textContent = "By " + data.resolved_by + (data.note ? " \u2014 " + data.note : "");
        metaEl.classList.remove("hidden");
      }
      if (targetForm) {
        var noteField = targetForm.querySelector("input[name='note']");
        if (noteField) noteField.value = data.note || "";
        var selField = targetForm.querySelector("select[name='selected_date']");
        if (selField) {
          var matchedOpt = false;
          for (var i = 0; i < selField.options.length; i++) {
            if (selField.options[i].value === data.final_date) {
              selField.value = data.final_date;
              matchedOpt = true;
              break;
            }
          }
          if (!matchedOpt && data.final_date !== "SKIP") {
            selField.value = "CUSTOM";
            var customInput = targetForm.querySelector("input[name='custom_date']");
            if (customInput) customInput.value = data.final_date;
          }
          if (selField.dataset.customId) {
            window.toggleCustomDateInput(selField, selField.dataset.customId);
          }
        }
      }
      if (sameDayWrap) {
        sameDayWrap.classList.add("hidden");
        var sdCb = sameDayWrap.querySelector("input[name='apply_same_day']");
        if (sdCb) sdCb.checked = false;
      }
      if (clearBtn) clearBtn.classList.remove("hidden");
      if (cancelBtn) cancelBtn.classList.remove("hidden");
      if (editor) editor.classList.add("hidden");
      if (editBar) editBar.classList.remove("hidden");

      targetRow.classList.remove("row-doubt", "row-pending-focus");
      targetRow.classList.add("row-just-updated");
      targetRow.dataset.pending = "false";
      targetRow.dataset.resolved = "true";

      if (wasPending) adjustCount(pendingCountEl, -1);
      if (!wasResolved) adjustCount(resolvedCountEl, 1);
    }

    table.querySelectorAll(".js-edit-decision").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var cell = btn.closest(".js-report-decision-cell");
        if (!cell) return;
        var editBar = cell.querySelector(".js-confirmed-edit-bar");
        var editor = cell.querySelector(".js-decision-editor");
        if (editBar) editBar.classList.add("hidden");
        if (editor) {
          editor.classList.remove("hidden");
          var sel = editor.querySelector("select[name='selected_date']");
          if (sel) {
            if (sel.dataset.customId) {
              window.toggleCustomDateInput(sel, sel.dataset.customId);
            }
            sel.focus();
          }
        }
      });
    });

    table.querySelectorAll(".js-cancel-edit-btn").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var cell = btn.closest(".js-report-decision-cell");
        if (!cell) return;
        var editBar = cell.querySelector(".js-confirmed-edit-bar");
        var editor = cell.querySelector(".js-decision-editor");
        var errBox = cell.querySelector(".js-resolve-error");
        if (errBox) errBox.classList.add("hidden");
        if (editor) editor.classList.add("hidden");
        if (editBar) editBar.classList.remove("hidden");
      });
    });

    table.querySelectorAll("form.js-resolve-form").forEach(function (form) {
      form.addEventListener("submit", async function (e) {
        e.preventDefault();
        var row = form.closest("tr");
        var cell = form.closest(".js-report-decision-cell");
        if (!row || !cell) return;

        var errBox = form.querySelector(".js-resolve-error");
        if (errBox) errBox.classList.add("hidden");

        var submitter = e.submitter || null;
        var actionVal = submitter && submitter.value ? submitter.value : "save";
        var formData = new FormData(form);
        formData.set("action", actionVal);

        var buttons = form.querySelectorAll("button[type='submit']");
        buttons.forEach(function (b) { b.disabled = true; });

        try {
          var resp = await fetch(form.getAttribute("action") || "/reports/resolve", {
            method: "POST",
            body: formData,
            headers: {
              Accept: "application/json",
              "X-Requested-With": "fetch",
            },
          });
          var data = await resp.json();
          if (!resp.ok || !data.ok) {
            if (errBox) {
              errBox.textContent = (data && data.error) ? data.error : "Could not save decision.";
              errBox.classList.remove("hidden");
            }
            return;
          }

          var dateCell = row.querySelector(".js-report-date-cell");
          var badge = cell.querySelector(".js-status-badge");
          var metaEl = cell.querySelector(".js-resolved-meta");
          var editBar = cell.querySelector(".js-confirmed-edit-bar");
          var editor = cell.querySelector(".js-decision-editor");
          var clearBtn = form.querySelector(".js-clear-override-btn");
          var cancelBtn = form.querySelector(".js-cancel-edit-btn");
          var computedDate = row.dataset.computedDate || "";
          var wasPending = row.dataset.pending === "true";
          var wasResolved = row.dataset.resolved === "true";
          var hasDoubt = row.dataset.hasDoubt === "true";

          if (data.action === "saved") {
            var updatedItems = (data.updated_items && data.updated_items.length)
              ? data.updated_items
              : [{ devotee_id: row.dataset.devoteeId, occurrence_key: row.dataset.occurrenceKey }];
            updatedItems.forEach(function (item) {
              var targetRow = qs("report-row-" + item.devotee_id + "-" + item.occurrence_key) || row;
              applyRowSavedState(targetRow, data);
            });
            refreshSameDayGroups();

            var countLabel = updatedItems.length > 1 ? (" across " + updatedItems.length + " entries") : "";
            var nextPending = findNextPendingRow(row);
            if (nextPending) {
              showLiveStatus("Saved decision (" + data.final_date + ")" + countLabel + ". Moved to next pending confirmation.");
              table.querySelectorAll("tbody tr.row-pending-focus").forEach(function (r) {
                r.classList.remove("row-pending-focus");
              });
              nextPending.classList.add("row-pending-focus");
              nextPending.scrollIntoView({ behavior: "smooth", block: "center" });
              var nextSel = nextPending.querySelector("select[name='selected_date']");
              if (nextSel) {
                try { nextSel.focus({ preventScroll: true }); } catch (_e) { nextSel.focus(); }
              }
            } else {
              showLiveStatus("Saved decision (" + data.final_date + ")" + countLabel + ". No pending confirmations remain for this view.");
            }
          } else if (data.action === "cleared") {
            if (dateCell) {
              dateCell.textContent = computedDate;
            }
            if (metaEl) {
              metaEl.textContent = "";
              metaEl.classList.add("hidden");
            }
            var noteInput = form.querySelector("input[name='note']");
            if (noteInput) noteInput.value = "";
            var sel = form.querySelector("select[name='selected_date']");
            if (sel && computedDate) {
              for (var k = 0; k < sel.options.length; k++) {
                if (sel.options[k].value === computedDate) {
                  sel.value = computedDate;
                  break;
                }
              }
              if (sel.dataset.customId) {
                window.toggleCustomDateInput(sel, sel.dataset.customId);
              }
            }
            if (wasResolved) adjustCount(resolvedCountEl, -1);
            if (hasDoubt) {
              if (!wasPending) adjustCount(pendingCountEl, 1);
              row.dataset.pending = "true";
              row.dataset.resolved = "false";
              row.classList.add("row-doubt");
              row.classList.remove("row-just-updated");
              if (badge) {
                badge.className = "badge badge-warning js-status-badge";
                badge.textContent = doubtLabel;
              }
              if (clearBtn) clearBtn.classList.add("hidden");
              if (cancelBtn) cancelBtn.classList.add("hidden");
              if (editBar) editBar.classList.add("hidden");
              if (editor) editor.classList.remove("hidden");
              refreshSameDayGroups();
              showLiveStatus("Override cleared; reverted to computed Panchanga date.");
            } else {
              row.dataset.pending = "false";
              row.dataset.resolved = "false";
              row.classList.remove("row-doubt", "row-just-updated");
              if (badge) {
                badge.className = "badge badge-success js-status-badge";
                badge.textContent = "Confirmed";
              }
              if (editor) editor.classList.add("hidden");
              if (editBar) editBar.classList.add("hidden");
              refreshSameDayGroups();
              showLiveStatus("Override cleared; reverted to confirmed Panchanga date.");
            }
          }
        } catch (err) {
          if (errBox) {
            errBox.textContent = "Request failed: " + String(err);
            errBox.classList.remove("hidden");
          }
        } finally {
          buttons.forEach(function (b) { b.disabled = false; });
        }
      });
    });
  }
})();
