"""Month-wise Gregorian report generator with doubt detection and admin override resolution."""

from __future__ import annotations

from typing import Any

from app.db import DatabaseManager
from app.i18n import label_calendar_type
from app.panchanga import TempleLocation, resolve_rule_for_month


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


def generate_monthly_report(
    db: DatabaseManager,
    year: int,
    month: int,
    lang: str = "en",
    only_doubts: bool = False,
    calendar_filter: str = "",
) -> dict[str, Any]:
    """Compute all scheduled poojas in Gregorian (year, month) in yyyy-MM-dd format."""
    settings = db.get_settings()
    loc = location_from_settings(settings)
    devotees = db.list_devotees(active_only=True, calendar_type=calendar_filter, sort_by_created=False)
    overrides = db.get_overrides_for_month(year, month)

    rows: list[dict[str, Any]] = []
    skipped_rows: list[dict[str, Any]] = []

    for dev in devotees:
        rule = dev.get("schedule", {})
        occurrences = resolve_rule_for_month(rule, year, month, loc, lang=lang)
        for occ in occurrences:
            ov = overrides.get((dev["id"], occ.occurrence_key))
            is_resolved = ov is not None
            computed_date = occ.date_str
            final_date = ov["selected_date"] if ov else occ.date_str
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
                "pooja_name": dev.get("pooja_name", ""),
                "sankalpa_notes": dev.get("sankalpa_notes", ""),
                "calendar_type": rule.get("calendar_type", ""),
                "calendar_type_label": label_calendar_type(rule.get("calendar_type", ""), lang),
                "rule_summary": occ.rule_summary,
                "occurrence_key": occ.occurrence_key,
                "computed_date": computed_date,
                "final_date": final_date,
                "has_doubt": occ.has_doubt,
                "needs_decision": has_unresolved_doubt,
                "is_resolved": is_resolved,
                "resolved_by": ov.get("resolved_by", "") if ov else "",
                "resolution_note": ov.get("note", "") if ov else "",
                "doubt_reason": occ.doubt_reason,
                "panchanga_details": occ.panchanga_details,
                "options": [
                    {"date_str": opt.date_str, "label": opt.label, "details": opt.details}
                    for opt in occ.options
                ],
            }
            if final_date == "SKIP":
                skipped_rows.append(row)
            else:
                rows.append(row)

    rows.sort(key=lambda r: (r["final_date"] or "9999-99-99", r["devotee_name"].lower()))

    needs_decision_count = sum(1 for r in rows if r["needs_decision"])
    resolved_count = sum(1 for r in rows if r["is_resolved"]) + len(skipped_rows)

    return {
        "year": year,
        "month": month,
        "location": loc,
        "rows": rows,
        "skipped_rows": skipped_rows,
        "total_count": len(rows),
        "needs_decision_count": needs_decision_count,
        "resolved_count": resolved_count,
    }
