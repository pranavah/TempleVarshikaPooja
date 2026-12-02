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

  function recalcSevaEndDate() {
    var startEl = qs("seva_start_date");
    var durEl = qs("seva_duration_months");
    var endEl = qs("seva_end_date");
    if (!startEl || !durEl || !endEl) return;
    var startVal = startEl.value;
    var months = parseInt(durEl.value, 10);
    if (!startVal || !months || months < 1) return;

    var parts = startVal.split("-");
    if (parts.length !== 3) return;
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
    endEl.value = yyyy + "-" + mm + "-" + dd;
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
  });
})();
