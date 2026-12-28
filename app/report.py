"""Month-wise Gregorian report generator with doubt detection and admin override resolution."""

from __future__ import annotations

import csv
from datetime import date, datetime
import io
from typing import Any

from app.db import DatabaseManager
from app.i18n import label_calendar_type, label_gregorian_month, label_pooja_category, t
from app.models import default_extend_start_date
from app.panchanga import (
    TempleLocation,
    get_sankashta_report_header,
    resolve_rule_for_month,
    summarize_rule,
)


def format_seva_end_month_year(seva_end_date: str, lang: str = "en") -> str:
    """Format YYYY-MM-DD (or YYYY-MM) seva_end_date into '<MonthName> <YYYY>'."""
    raw = str(seva_end_date or "").strip()
    if not raw:
        return ""
    for fmt in ("%Y-%m-%d", "%Y-%m"):
        try:
            dt = datetime.strptime(raw, fmt)
            return f"{label_gregorian_month(dt.month, lang)} {dt.year}"
        except ValueError:
            continue
    return raw


def _resolve_report_meta(
    category_filter: str,
    calendar_filter: str,
    lang: str = "en",
) -> tuple[str, str]:
    """Return (report_variant, report_title) for the selected category and calendar filter."""
    report_word = t("report_word", lang)
    if calendar_filter == "sankashta_chaturthi":
        cat_lbl = label_pooja_category("sankashta_chaturthi", lang)
        title = f"{cat_lbl} {report_word}"
        if category_filter and category_filter != "sankashta_chaturthi":
            title = f"{cat_lbl} ({label_pooja_category(category_filter, lang)}) {report_word}"
        return "seva_end_my", title
    if calendar_filter == "satyanarayana_purnima":
        cat_lbl = label_pooja_category("satyanarayana_purnima", lang)
        title = f"{cat_lbl} {report_word}"
        if category_filter and category_filter != "satyanarayana_purnima":
            title = f"{cat_lbl} — {label_pooja_category(category_filter, lang)} {report_word}"
        return "seva_end_my", title
    if category_filter == "shashvata":
        return "shashvata", f"{label_pooja_category('shashvata', lang)} {report_word}"
    if category_filter:
        variant = "masika" if category_filter == "masika" else "standard"
        return variant, f"{label_pooja_category(category_filter, lang)} {report_word}"
    if calendar_filter:
        return "standard", f"{label_calendar_type(calendar_filter, lang)} {report_word}"
    return "standard", t("pooja_report_default", lang)


def location_from_settings(settings: dict[str, Any]) -> TempleLocation:
    return TempleLocation(
        city=str(settings.get("city", "Mysuru (Ontikoppal Panchanga)")),
        latitude=float(settings.get("latitude", 12.2958)),
        longitude=float(settings.get("longitude", 76.6394)),
        elevation=float(settings.get("elevation", 760.0)),
        timezone=str(settings.get("timezone", "Asia/Kolkata")),
        ayanamsa=str(settings.get("ayanamsa", "lahiri")),
        solar_rule=str(settings.get("solar_rule", "sunset")),
    )


EXPIRED_REPORT_CALENDARS = ("sankashta_chaturthi", "satyanarayana_purnima")


def generate_monthly_report(
    db: DatabaseManager,
    year: int,
    month: int,
    lang: str = "en",
    only_doubts: bool = False,
    calendar_filter: str = "",
    category_filter: str = "",
    include_expired: bool = False,
) -> dict[str, Any]:
    """Compute all scheduled poojas in Gregorian (year, month) in yyyy-MM-dd format."""
    effective_category = category_filter
    effective_calendar = calendar_filter
    if category_filter in ("sankashta_chaturthi", "satyanarayana_purnima"):
        effective_calendar = category_filter
        effective_category = ""

    show_expired = bool(
        include_expired and effective_calendar in EXPIRED_REPORT_CALENDARS
    )

    report_variant, report_title = _resolve_report_meta(
        effective_category, effective_calendar, lang=lang
    )

    settings = db.get_settings()
    loc = location_from_settings(settings)
    devotees = db.list_devotees(
        active_only=not show_expired,
        calendar_type=effective_calendar,
        pooja_category=effective_category,
        sort_by_created=False,
    )
    overrides = db.get_overrides_for_month(year, month)
    obs_overrides = db.get_observance_overrides_by_computed()

    rows: list[dict[str, Any]] = []
    skipped_rows: list[dict[str, Any]] = []
    expired_rows: list[dict[str, Any]] = []
    seen_expired_ids: set[str] = set()
    ref_month_start = date(year, month, 1)
    ref_month_start_str = ref_month_start.strftime("%Y-%m-%d")

    for dev in devotees:
        rule = dev.get("schedule", {})
        seva_start = str(dev.get("seva_start_date") or "").strip()
        seva_end = str(dev.get("seva_end_date") or "").strip()
        is_dev_active = bool(dev.get("active", True))
        if not is_dev_active and not (show_expired and seva_end):
            continue
        occurrences = resolve_rule_for_month(
            rule,
            year,
            month,
            loc,
            lang=lang,
            custom_festivals=settings.get("custom_festivals"),
            disabled_festivals=settings.get("disabled_festivals"),
            observance_overrides=obs_overrides,
        )
        if not occurrences:
            if (
                show_expired
                and seva_end
                and seva_end < ref_month_start_str
                and not only_doubts
                and dev["id"] not in seen_expired_ids
            ):
                seen_expired_ids.add(dev["id"])
                expired_rows.append({
                    "devotee_id": dev["id"],
                    "devotee_name": dev.get("name", ""),
                    "gotra": dev.get("gotra", ""),
                "janma_nakshatra": dev.get("janma_nakshatra", ""),
                    "phone": dev.get("phone", ""),
                    "preferred_language": dev.get("preferred_language", "en"),
                    "pooja_category": dev.get("pooja_category", "shashvata"),
                    "pooja_category_label": label_pooja_category(
                        dev.get("pooja_category", "shashvata"), lang
                    ),
                    "pooja_name": dev.get("pooja_name", ""),
                    "sankalpa_notes": dev.get("sankalpa_notes", ""),
                    "receipt_number": dev.get("receipt_number", ""),
                    "seva_start_date": seva_start,
                    "seva_duration_months": dev.get("seva_duration_months"),
                    "seva_end_date": seva_end,
                    "seva_end_month_year": format_seva_end_month_year(seva_end, lang),
                    "calendar_type": rule.get("calendar_type", ""),
                    "calendar_type_label": label_calendar_type(rule.get("calendar_type", ""), lang),
                    "rule_summary": summarize_rule(rule, lang),
                    "occurrence_key": "expired",
                    "computed_date": "",
                    "final_date": "",
                    "has_doubt": False,
                    "needs_decision": False,
                    "is_resolved": False,
                    "resolved_by": "",
                    "resolution_note": "",
                    "doubt_reason": "",
                    "panchanga_details": "",
                    "options": [],
                    "active": is_dev_active,
                    "is_expired": True,
                    "suggested_extend_start": default_extend_start_date(
                        seva_end, reference_date=ref_month_start
                    ),
                })
            continue

        for occ in occurrences:
            ov = overrides.get((dev["id"], occ.occurrence_key))
            raw_computed = occ.override_computed_date or occ.date_str
            if ov is not None:
                is_resolved = True
                computed_date = raw_computed
                final_date = ov["selected_date"]
                resolved_by = ov.get("resolved_by", "")
                resolution_note = ov.get("note", "")
            elif occ.override_computed_date:
                is_resolved = True
                computed_date = occ.override_computed_date
                final_date = occ.date_str
                resolved_by = occ.confirmed_by_admin or "admin"
                resolution_note = occ.confirmed_note or "Confirmed per Published Panchanga"
            else:
                is_resolved = False
                computed_date = occ.date_str
                final_date = occ.date_str
                resolved_by = ""
                resolution_note = ""

            is_expired_row = False
            if final_date and final_date != "SKIP":
                if seva_start and final_date < seva_start:
                    continue
                if seva_end and final_date > seva_end:
                    if show_expired:
                        is_expired_row = True
                    else:
                        continue
            if not is_dev_active and not is_expired_row:
                continue

            has_unresolved_doubt = occ.has_doubt and not is_resolved

            if only_doubts and not (occ.has_doubt or is_resolved):
                continue

            row = {
                "devotee_id": dev["id"],
                "devotee_name": dev.get("name", ""),
                "gotra": dev.get("gotra", ""),
                "janma_nakshatra": dev.get("janma_nakshatra", ""),
                "phone": dev.get("phone", ""),
                "preferred_language": dev.get("preferred_language", "en"),
                "pooja_category": dev.get("pooja_category", "shashvata"),
                "pooja_category_label": label_pooja_category(
                    dev.get("pooja_category", "shashvata"), lang
                ),
                "pooja_name": dev.get("pooja_name", ""),
                "sankalpa_notes": dev.get("sankalpa_notes", ""),
                "receipt_number": dev.get("receipt_number", ""),
                "seva_start_date": seva_start,
                "seva_duration_months": dev.get("seva_duration_months"),
                "seva_end_date": seva_end,
                "seva_end_month_year": format_seva_end_month_year(seva_end, lang),
                "calendar_type": rule.get("calendar_type", ""),
                "calendar_type_label": label_calendar_type(rule.get("calendar_type", ""), lang),
                "rule_summary": occ.rule_summary,
                "occurrence_key": occ.occurrence_key,
                "computed_date": computed_date,
                "final_date": final_date,
                "has_doubt": occ.has_doubt,
                "needs_decision": has_unresolved_doubt,
                "is_resolved": is_resolved,
                "resolved_by": resolved_by,
                "resolution_note": resolution_note,
                "doubt_reason": occ.doubt_reason,
                "panchanga_details": occ.panchanga_details,
                "options": [
                    {"date_str": opt.date_str, "label": opt.label, "details": opt.details}
                    for opt in occ.options
                ],
                "active": is_dev_active,
                "is_expired": is_expired_row,
                "suggested_extend_start": (
                    default_extend_start_date(seva_end, reference_date=ref_month_start)
                    if is_expired_row
                    else ""
                ),
            }
            if is_expired_row:
                if dev["id"] not in seen_expired_ids:
                    seen_expired_ids.add(dev["id"])
                    expired_rows.append(row)
            elif final_date == "SKIP":
                skipped_rows.append(row)
            else:
                rows.append(row)

    rows.sort(key=lambda r: (r["final_date"] or "9999-99-99", r["devotee_name"].lower()))
    expired_rows.sort(key=lambda r: r["devotee_name"].lower())
    expired_rows.sort(key=lambda r: r.get("seva_end_date") or "", reverse=True)

    pending_by_date: dict[str, int] = {}
    for r in rows:
        if r["needs_decision"]:
            c_date = r["computed_date"] or ""
            if c_date:
                pending_by_date[c_date] = pending_by_date.get(c_date, 0) + 1
    for r in rows:
        c_date = r["computed_date"] or ""
        r["pending_same_day_count"] = pending_by_date.get(c_date, 0) if r["needs_decision"] else 0

    needs_decision_count = sum(1 for r in rows if r["needs_decision"])
    resolved_count = sum(1 for r in rows if r["is_resolved"]) + len(skipped_rows)
    scheduled_dates = sorted({r["final_date"] for r in rows if r.get("final_date")})

    sankashta_header = None
    if effective_calendar == "sankashta_chaturthi":
        override_cur = (
            rows[0]["final_date"]
            if rows and rows[0].get("final_date")
            else (
                expired_rows[0]["final_date"]
                if expired_rows and expired_rows[0].get("final_date")
                else ""
            )
        )
        sankashta_header = get_sankashta_report_header(
            year,
            month,
            loc,
            lang=lang,
            observance_overrides=obs_overrides,
            override_current_date=override_cur,
        )

    return {
        "year": year,
        "month": month,
        "lang": lang,
        "pooja_category": category_filter,
        "calendar_type": calendar_filter,
        "include_expired": show_expired,
        "report_variant": report_variant,
        "report_title": report_title,
        "scheduled_dates": scheduled_dates,
        "sankashta_header": sankashta_header,
        "location": loc,
        "rows": rows,
        "expired_rows": expired_rows,
        "skipped_rows": skipped_rows,
        "total_count": len(rows),
        "expired_count": len(expired_rows),
        "needs_decision_count": needs_decision_count,
        "resolved_count": resolved_count,
    }


def generate_report_csv(report: dict[str, Any]) -> str:
    """Serialize a generated monthly report into a UTF-8 BOM CSV string."""
    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.writer(buf)
    variant = report.get("report_variant", "standard")

    if variant == "seva_end_my":
        writer.writerow(["Krama Sankhye", "Name", "Gotra", "Nakshatra", "Receipt Number", "Seva End"])
        for idx, row in enumerate(report["rows"], start=1):
            writer.writerow([
                idx,
                row["devotee_name"],
                row["gotra"],
                row["janma_nakshatra"],
                row.get("receipt_number", ""),
                row.get("seva_end_month_year", ""),
            ])
        expired_rows = report.get("expired_rows") or []
        if expired_rows:
            writer.writerow([])
            writer.writerow([t("expired_sevas_heading", report.get("lang", "en"))])
            writer.writerow([
                "Krama Sankhye",
                "Name",
                "Gotra",
                "Nakshatra",
                "Phone",
                "Receipt Number",
                "Seva End",
                "Exact Seva End Date",
            ])
            for idx, row in enumerate(expired_rows, start=1):
                writer.writerow([
                    idx,
                    row["devotee_name"],
                    row["gotra"],
                    row["janma_nakshatra"],
                    row.get("phone", ""),
                    row.get("receipt_number", ""),
                    row.get("seva_end_month_year", ""),
                    row.get("seva_end_date", ""),
                ])
        return buf.getvalue()

    if variant == "shashvata":
        writer.writerow(["Krama Sankhye", "Name", "Gotra", "Nakshatra", "Date", "Sankalpa / Family Notes"])
        for idx, row in enumerate(report["rows"], start=1):
            writer.writerow([
                idx,
                row["devotee_name"],
                row["gotra"],
                row["janma_nakshatra"],
                row["final_date"],
                row["sankalpa_notes"],
            ])
        return buf.getvalue()

    writer.writerow([
        "Krama Sankhye",
        "Pooja Date (yyyy-MM-dd)",
        "Devotee Name",
        "Gotra",
        "Janma Nakshatra",
        "Phone",
        "Pooja Category",
        "Pooja Name",
        "Receipt No.",
        "Seva End",
        "Calendar Rule",
        "Status",
        "Doubt / Note",
        "Panchanga Details",
        "Sankalpa Notes",
    ])
    for idx, row in enumerate(report["rows"], start=1):
        status = (
            "Admin Confirmed"
            if row["is_resolved"]
            else ("Needs Decision" if row["needs_decision"] else "Confirmed")
        )
        seva_end_val = (
            row.get("seva_end_month_year", "")
            if variant == "masika"
            else row.get("seva_end_date", "")
        )
        writer.writerow([
            idx,
            row["final_date"],
            row["devotee_name"],
            row["gotra"],
            row["janma_nakshatra"],
            row["phone"],
            row["pooja_category"],
            row["pooja_name"],
            row.get("receipt_number", ""),
            seva_end_val,
            row["rule_summary"],
            status,
            row["doubt_reason"],
            row["panchanga_details"],
            row["sankalpa_notes"],
        ])
    return buf.getvalue()
