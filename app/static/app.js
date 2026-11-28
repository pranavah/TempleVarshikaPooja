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

    // Auto-adjust frequency for weekly
    if (cal === "weekly") {
      freqEl.value = "weekly";
      freq = "weekly";
    } else if (freq === "weekly") {
      freqEl.value = "yearly";
      freq = "yearly";
    }

    // Show/hide month_scope only when relevant (sankashta_chaturthi or weekly)
    var showScope = cal === "sankashta_chaturthi" || cal === "weekly";
    toggleGroup("grp_month_scope", showScope);

    var scope = scopeEl.value;

    var showLunarMonth =
      ((cal === "lunar_tithi" || cal === "lunar_nakshatra") && freq !== "monthly") ||
      (showScope && scope === "lunar");
    var showSolarMonth =
      ((cal === "solar_date" && freq !== "monthly") ||
        cal === "solar_lunar_tithi" ||
        cal === "solar_nakshatra") ||
      (showScope && scope === "solar");
    var showGregMonth =
      ((cal === "gregorian_date" && freq !== "monthly") ||
        cal === "gregorian_lunar_tithi" ||
        cal === "gregorian_nakshatra") ||
      (showScope && scope === "gregorian");

    var showGregDay = cal === "gregorian_date";
    var showSolarTedi = cal === "solar_date";
    var showPakshaTithi =
      cal === "lunar_tithi" || cal === "solar_lunar_tithi" || cal === "gregorian_lunar_tithi";
    var showNakshatra =
      cal === "lunar_nakshatra" || cal === "solar_nakshatra" || cal === "gregorian_nakshatra";
    var showWeekday = cal === "weekly";
    var showAdhika =
      showLunarMonth || cal === "lunar_tithi" || cal === "lunar_nakshatra" || cal === "sankashta_chaturthi";

    toggleGroup("grp_lunar_month", showLunarMonth);
    toggleGroup("grp_solar_month", showSolarMonth);
    toggleGroup("grp_gregorian_month", showGregMonth);
    toggleGroup("grp_gregorian_day", showGregDay);
    toggleGroup("grp_solar_tedi", showSolarTedi);
    toggleGroup("grp_paksha", showPakshaTithi);
    toggleGroup("grp_tithi", showPakshaTithi);
    toggleGroup("grp_nakshatra", showNakshatra);
    toggleGroup("grp_weekday", showWeekday);
    toggleGroup("grp_adhika_preference", showAdhika);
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
      "adhika_preference",
    ];
    fields.forEach(function (f) {
      var el = qs(f);
      if (el && el.value !== "") {
        params.set(f, el.value);
      }
    });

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
    ["calendar_type", "frequency", "month_scope"].forEach(function (id) {
      var el = qs(id);
      if (el) el.addEventListener("change", updateDevoteeRuleVisibility);
    });
    var prevBtn = qs("btn_preview_rule");
    if (prevBtn) {
      prevBtn.addEventListener("click", refreshRulePreview);
    }
  });
})();
