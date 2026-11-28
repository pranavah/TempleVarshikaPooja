"""Pydantic models and form parsing helpers for Temple Varshika Pooja Management."""

from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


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
    "weekly",
]


class PoojaScheduleRule(BaseModel):
    calendar_type: CalendarType = "lunar_tithi"
    frequency: Literal["yearly", "monthly", "weekly"] = "yearly"
    month_scope: Literal["all", "lunar", "solar", "gregorian"] = "all"
    lunar_month: int | None = Field(default=None, ge=1, le=12)
    solar_month: int | None = Field(default=None, ge=1, le=12)
    gregorian_month: int | None = Field(default=None, ge=1, le=12)
    gregorian_day: int | None = Field(default=None, ge=1, le=31)
    solar_tedi: int | None = Field(default=None, ge=1, le=32)
    paksha: Literal["shukla", "krishna"] | None = None
    tithi: int | None = Field(default=None, ge=1, le=15)
    nakshatra: int | None = Field(default=None, ge=1, le=27)
    weekday: int | None = Field(default=None, ge=0, le=6)
    adhika_preference: Literal["nija", "adhika", "both", "ask"] = "nija"


class DevoteePayload(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    gotra: str = Field(default="", max_length=120)
    janma_nakshatra: str = Field(default="", max_length=120)
    rashi: str = Field(default="", max_length=120)
    phone: str = Field(default="", max_length=40)
    email: str = Field(default="", max_length=160)
    address: str = Field(default="", max_length=500)
    preferred_language: str = Field(default="kn", max_length=20)
    pooja_category: Literal["shashvata", "varshika", "masika", "saptahika"] = "shashvata"
    pooja_name: str = Field(default="Archana / Abhisheka", max_length=200)
    sankalpa_notes: str = Field(default="", max_length=1000)
    active: bool = True
    schedule: PoojaScheduleRule


def _opt_int(val: Any) -> int | None:
    if val is None or str(val).strip() == "":
        return None
    return int(val)


def build_devotee_doc_from_form(form: dict[str, Any]) -> dict[str, Any]:
    """Normalize submitted HTML form fields into a validated MongoDB document dict."""
    cal_type = str(form.get("calendar_type", "lunar_tithi"))
    freq = str(form.get("frequency", "yearly"))

    # Infer sensible frequency / month_scope defaults for specific calendar modes
    if cal_type == "weekly":
        freq = "weekly"
    month_scope = str(form.get("month_scope", "all"))
    if cal_type in ("lunar_tithi", "lunar_nakshatra"):
        month_scope = "all" if freq == "monthly" else "lunar"
    elif cal_type in ("solar_date", "solar_lunar_tithi", "solar_nakshatra"):
        month_scope = "all" if (freq == "monthly" and cal_type == "solar_date") else "solar"
    elif cal_type in ("gregorian_date", "gregorian_lunar_tithi", "gregorian_nakshatra"):
        month_scope = "all" if (freq == "monthly" and cal_type == "gregorian_date") else "gregorian"

    rule = PoojaScheduleRule(
        calendar_type=cal_type,  # type: ignore[arg-type]
        frequency=freq,  # type: ignore[arg-type]
        month_scope=month_scope,  # type: ignore[arg-type]
        lunar_month=_opt_int(form.get("lunar_month")),
        solar_month=_opt_int(form.get("solar_month")),
        gregorian_month=_opt_int(form.get("gregorian_month")),
        gregorian_day=_opt_int(form.get("gregorian_day")),
        solar_tedi=_opt_int(form.get("solar_tedi")),
        paksha=str(form["paksha"]) if form.get("paksha") else None,  # type: ignore[arg-type]
        tithi=_opt_int(form.get("tithi")),
        nakshatra=_opt_int(form.get("nakshatra")),
        weekday=_opt_int(form.get("weekday")),
        adhika_preference=str(form.get("adhika_preference", "nija")),  # type: ignore[arg-type]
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
        pooja_name=str(form.get("pooja_name", "Shashvata Pooja")).strip() or "Shashvata Pooja",
        sankalpa_notes=str(form.get("sankalpa_notes", "")).strip(),
        active=str(form.get("active", "true")).lower() in {"true", "1", "on", "yes"},
        schedule=rule,
    )
    return payload.model_dump()
