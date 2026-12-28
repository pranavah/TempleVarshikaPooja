"""Pydantic models and form parsing helpers for Temple Varshika Pooja Management."""

from __future__ import annotations

import calendar
from datetime import date, datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

CalendarType = Literal[
    "gregorian_date",
    "lunar_tithi",
    "lunar_nakshatra",
    "solar_date",
    "solar_lunar_tithi",
    "solar_nakshatra",
    "gregorian_lunar_tithi",
    "gregorian_nakshatra",
    "sankashta_chaturthi",
    "satyanarayana_purnima",
    "pradosha_pooja",
    "weekly",
    "festival",
]


class PoojaScheduleRule(BaseModel):
    calendar_type: CalendarType = "lunar_tithi"
    frequency: Literal["yearly", "monthly", "weekly", "fortnightly"] = "yearly"
    month_scope: Literal["all", "lunar", "solar", "gregorian", "every_lunar", "every_solar"] = "all"
    lunar_month: int | None = Field(default=None, ge=1, le=12)
    solar_month: int | None = Field(default=None, ge=1, le=12)
    gregorian_month: int | None = Field(default=None, ge=1, le=12)
    lunar_months: list[int] = Field(default_factory=list)
    solar_months: list[int] = Field(default_factory=list)
    gregorian_months: list[int] = Field(default_factory=list)
    gregorian_day: int | None = Field(default=None, ge=1, le=31)
    solar_tedi: int | None = Field(default=None, ge=1, le=32)
    paksha: Literal["shukla", "krishna"] | None = None
    tithi: int | None = Field(default=None, ge=1, le=15)
    nakshatra: int | None = Field(default=None, ge=1, le=27)
    weekday: int | None = Field(default=None, ge=0, le=6)
    weekday_occurrence: int | None = Field(default=None)
    adhika_preference: Literal["nija", "adhika", "both", "ask"] = "nija"
    pradosha_paksha: Literal["both", "shukla", "krishna"] = "both"
    pradosha_mode: Literal["recurring", "selected_dates"] = "recurring"
    selected_dates: list[str] = Field(default_factory=list)
    festival_key: str = ""
    festival_label: str = ""

    @field_validator("weekday_occurrence")
    @classmethod
    def _validate_weekday_occurrence(cls, v: int | None) -> int | None:
        if v is not None and v not in (-1, 1, 2, 3, 4, 5):
            raise ValueError("weekday_occurrence must be 1..5 or -1 (Last)")
        return v


class DevoteePayload(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    gotra: str = Field(default="", max_length=120)
    janma_nakshatra: str = Field(default="", max_length=120)
    rashi: str = Field(default="", max_length=120)
    phone: str = Field(default="", max_length=40)
    email: str = Field(default="", max_length=160)
    address: str = Field(default="", max_length=500)
    preferred_language: str = Field(default="kn", max_length=20)
    pooja_category: Literal["shashvata", "varshika", "masika", "saptahika", "pradosha"] = "shashvata"
    pooja_name: str = Field(default="Archana / Abhisheka", max_length=200)
    sankalpa_notes: str = Field(default="", max_length=1000)
    receipt_number: str = Field(default="", max_length=80)
    seva_start_date: str = Field(default="", max_length=10)
    seva_duration_months: int | None = Field(default=None, ge=1, le=120)
    seva_end_date: str = Field(default="", max_length=10)
    active: bool = True
    schedule: PoojaScheduleRule


def _opt_int(val: Any) -> int | None:
    if val is None or str(val).strip() == "":
        return None
    return int(val)


def _parse_month_list(raw: Any, fallback_single: Any = None) -> list[int]:
    """Parse one or multiple month integers (1..12) from list/comma-separated inputs."""
    items: list[Any] = []
    if isinstance(raw, (list, tuple)):
        items = [it for it in raw if str(it).strip() != ""]
    elif raw is not None and str(raw).strip() != "":
        items = [p.strip() for p in str(raw).replace(";", ",").split(",") if p.strip()]

    if not items and fallback_single is not None and str(fallback_single).strip() != "":
        items = [fallback_single]

    out: list[int] = []
    seen: set[int] = set()
    for it in items:
        s = str(it).strip()
        if not s:
            continue
        m = int(s)
        if not (1 <= m <= 12):
            raise ValueError(f"Month number must be 1..12, got {m}")
        if m not in seen:
            seen.add(m)
            out.append(m)
    out.sort()
    return out


def _normalize_date_str(val: Any) -> str:
    s = str(val or "").strip()
    if not s:
        return ""
    datetime.strptime(s, "%Y-%m-%d")
    return s


def compute_seva_end_date(start_date_str: str, duration_months: int | None) -> str:
    """Compute inclusive end date (yyyy-MM-dd) from start_date + duration_months."""
    if not start_date_str or not duration_months:
        return ""
    start = datetime.strptime(start_date_str, "%Y-%m-%d").date()
    total_months = (start.year * 12 + (start.month - 1)) + duration_months
    end_year, end_month_zero = divmod(total_months, 12)
    end_month = end_month_zero + 1
    max_day = calendar.monthrange(end_year, end_month)[1]
    anniversary = date(end_year, end_month, min(start.day, max_day))
    end_dt = anniversary - timedelta(days=1)
    return end_dt.strftime("%Y-%m-%d")


def default_extend_start_date(existing_end_date: str, reference_date: date | None = None) -> str:
    """Suggest renewal start date: day after previous seva_end_date, or reference_date if later."""
    ref = reference_date or date.today()
    prev_end = str(existing_end_date or "").strip()
    if prev_end:
        try:
            next_day = datetime.strptime(prev_end, "%Y-%m-%d").date() + timedelta(days=1)
            return max(next_day, ref).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return ref.strftime("%Y-%m-%d")


def build_seva_extension_update(
    existing_dev: dict[str, Any],
    extend_start_date: str = "",
    extend_months: int | None = None,
    new_seva_end_date: str = "",
    receipt_number: str = "",
) -> dict[str, Any]:
    """Compute validated devotee fields for extending an expired/completed seva."""
    start_norm = _normalize_date_str(extend_start_date)
    end_norm = _normalize_date_str(new_seva_end_date)
    prev_end = str(existing_dev.get("seva_end_date") or "").strip()

    if not end_norm:
        if extend_months is None or extend_months < 1 or extend_months > 120:
            raise ValueError("Specify extension duration (1–120 months) or a new Seva End Date.")
        if not start_norm:
            start_norm = default_extend_start_date(prev_end)
        end_norm = compute_seva_end_date(start_norm, extend_months)
    elif extend_months is not None and (extend_months < 1 or extend_months > 120):
        raise ValueError("Extension duration must be between 1 and 120 months.")

    if not end_norm:
        raise ValueError("New Seva End Date could not be determined.")
    if prev_end and end_norm <= prev_end:
        raise ValueError(
            f"Extended Seva End Date ({end_norm}) must be after the previous Seva End Date ({prev_end})."
        )

    existing_start = str(existing_dev.get("seva_start_date") or "").strip()
    cleaned_receipt = str(receipt_number or "").strip()
    update_fields: dict[str, Any] = {
        "seva_start_date": existing_start or start_norm,
        "seva_end_date": end_norm,
        "active": True,
    }
    if extend_months is not None:
        update_fields["seva_duration_months"] = extend_months
    if cleaned_receipt:
        update_fields["receipt_number"] = cleaned_receipt
    return update_fields


def _parse_selected_dates(raw: Any) -> list[str]:
    if not raw:
        return []
    if isinstance(raw, (list, tuple)):
        items = [str(x).strip() for x in raw]
    else:
        items = [x.strip() for x in str(raw).replace(";", ",").split(",")]
    valid: list[str] = []
    seen: set[str] = set()
    for item in items:
        if not item:
            continue
        norm = _normalize_date_str(item)
        if norm not in seen:
            seen.add(norm)
            valid.append(norm)
    valid.sort()
    return valid


def build_devotee_doc_from_form(
    form: dict[str, Any], custom_festivals: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    """Normalize submitted HTML form fields into a validated MongoDB document dict."""
    cal_type = str(form.get("calendar_type", "lunar_tithi"))
    freq = str(form.get("frequency", "yearly"))
    month_scope = str(form.get("month_scope", "all"))
    wd_occ = _opt_int(form.get("weekday_occurrence"))

    lunar_month_single = _opt_int(form.get("lunar_month"))
    solar_month_single = _opt_int(form.get("solar_month"))
    gregorian_month_single = _opt_int(form.get("gregorian_month"))

    lunar_months_list: list[int] = []
    solar_months_list: list[int] = []
    gregorian_months_list: list[int] = []

    if cal_type == "weekly":
        if month_scope == "lunar":
            lunar_months_list = _parse_month_list(form.get("lunar_months"), lunar_month_single)
            if not lunar_months_list:
                raise ValueError("Please select at least one Lunar month.")
            lunar_month_single = lunar_months_list[0]
        elif month_scope == "solar":
            solar_months_list = _parse_month_list(form.get("solar_months"), solar_month_single)
            if not solar_months_list:
                raise ValueError("Please select at least one Solar month.")
            solar_month_single = solar_months_list[0]
        elif month_scope == "gregorian":
            gregorian_months_list = _parse_month_list(form.get("gregorian_months"), gregorian_month_single)
            if not gregorian_months_list:
                raise ValueError("Please select at least one Gregorian month.")
            gregorian_month_single = gregorian_months_list[0]

    if cal_type == "weekly":
        if wd_occ is not None:
            is_multi = (
                month_scope in ("all", "every_lunar", "every_solar")
                or len(lunar_months_list) > 1
                or len(solar_months_list) > 1
                or len(gregorian_months_list) > 1
            )
            freq = "monthly" if is_multi else "yearly"
        else:
            freq = "weekly"
    elif cal_type == "pradosha_pooja":
        freq = "fortnightly"
    elif cal_type == "satyanarayana_purnima" and freq not in ("yearly", "monthly"):
        freq = "monthly"
    elif cal_type == "festival":
        month_scope = "all"

    festival_key = ""
    festival_label = ""
    if cal_type == "festival":
        from app.festivals import get_festival_label, resolve_festival_key

        raw_fest = form.get("festival_key") or form.get("festival") or ""
        festival_key = resolve_festival_key(str(raw_fest), custom_festivals=custom_festivals)
        if not festival_key:
            raise ValueError("Please select a valid festival day.")
        festival_label = get_festival_label(festival_key, custom_festivals=custom_festivals)
        freq = "monthly" if festival_key == "maasa_shivaraatri" else "yearly"

    if cal_type in ("lunar_tithi", "lunar_nakshatra"):
        month_scope = "all" if freq == "monthly" else "lunar"
    elif cal_type in ("solar_date", "solar_lunar_tithi", "solar_nakshatra"):
        month_scope = "all" if (freq == "monthly" and cal_type == "solar_date") else "solar"
    elif cal_type in ("gregorian_date", "gregorian_lunar_tithi", "gregorian_nakshatra"):
        month_scope = "all" if (freq == "monthly" and cal_type == "gregorian_date") else "gregorian"
    elif cal_type == "pradosha_pooja":
        month_scope = "all"

    selected_dates = _parse_selected_dates(form.get("selected_dates"))
    pradosha_mode = str(form.get("pradosha_mode") or ("selected_dates" if selected_dates else "recurring"))
    if cal_type != "pradosha_pooja":
        selected_dates = []
        pradosha_mode = "recurring"
    elif pradosha_mode == "recurring":
        selected_dates = []

    seva_start = _normalize_date_str(form.get("seva_start_date"))
    seva_duration = _opt_int(form.get("seva_duration_months"))
    seva_end = _normalize_date_str(form.get("seva_end_date"))
    if not seva_end and seva_start and seva_duration:
        seva_end = compute_seva_end_date(seva_start, seva_duration)

    default_pooja_name = "Shashvata Pooja"
    if cal_type == "satyanarayana_purnima":
        default_pooja_name = "Satyanarayana Pooja (Purnima)"
    elif cal_type == "pradosha_pooja":
        default_pooja_name = "Pradosha Pooja (Shiva Panchayatana Sannidhi)"
    elif cal_type == "sankashta_chaturthi":
        default_pooja_name = "Sankashta Hara Chaturthi Pooja"
    elif cal_type == "festival" and festival_key:
        default_pooja_name = festival_label or festival_key

    rule = PoojaScheduleRule(
        calendar_type=cal_type,  # type: ignore[arg-type]
        frequency=freq,  # type: ignore[arg-type]
        month_scope=month_scope,  # type: ignore[arg-type]
        lunar_month=lunar_month_single,
        solar_month=solar_month_single,
        gregorian_month=gregorian_month_single,
        lunar_months=lunar_months_list,
        solar_months=solar_months_list,
        gregorian_months=gregorian_months_list,
        gregorian_day=_opt_int(form.get("gregorian_day")),
        solar_tedi=_opt_int(form.get("solar_tedi")),
        paksha=str(form["paksha"]) if form.get("paksha") else None,  # type: ignore[arg-type]
        tithi=_opt_int(form.get("tithi")),
        nakshatra=_opt_int(form.get("nakshatra")),
        weekday=_opt_int(form.get("weekday")),
        weekday_occurrence=wd_occ if cal_type == "weekly" else None,
        adhika_preference=str(form.get("adhika_preference", "nija")),  # type: ignore[arg-type]
        pradosha_paksha=str(form.get("pradosha_paksha") or "both"),  # type: ignore[arg-type]
        pradosha_mode=pradosha_mode,  # type: ignore[arg-type]
        selected_dates=selected_dates,
        festival_key=festival_key,
        festival_label=festival_label,
    )

    payload = DevoteePayload(
        name=str(form.get("name", "")).strip(),
        gotra=str(form.get("gotra", "")).strip(),
        janma_nakshatra=str(form.get("janma_nakshatra", "")).strip(),
        rashi=str(form.get("rashi", "")).strip(),
        phone=str(form.get("phone", "")).strip(),
        email=str(form.get("email", "")).strip(),
        address=str(form.get("address", "")).strip(),
        preferred_language=str(form.get("preferred_language", "kn")).strip(),
        pooja_category=str(form.get("pooja_category", "shashvata")),  # type: ignore[arg-type]
        pooja_name=str(form.get("pooja_name", "")).strip() or default_pooja_name,
        sankalpa_notes=str(form.get("sankalpa_notes", "")).strip(),
        receipt_number=str(form.get("receipt_number", "")).strip(),
        seva_start_date=seva_start,
        seva_duration_months=seva_duration,
        seva_end_date=seva_end,
        active=str(form.get("active", "true")).lower() in {"true", "1", "on", "yes"},
        schedule=rule,
    )
    return payload.model_dump()
