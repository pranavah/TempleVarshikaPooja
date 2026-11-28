"""Bulk CSV template generation and tolerant UTF-8 parsing for devotee registrations."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from typing import Any

from app.i18n import (
    GREGORIAN_MONTHS,
    LUNAR_MONTHS,
    NAKSHATRAS,
    PAKSHAS,
    SOLAR_MONTHS,
    TITHI_15_NAMES,
    TITHIS,
    WEEKDAYS,
)
from app.models import build_devotee_doc_from_form

CSV_TEMPLATE_COLUMNS = [
    "name",
    "gotra",
    "janma_nakshatra",
    "rashi",
    "phone",
    "email",
    "address",
    "preferred_language",
    "pooja_category",
    "pooja_name",
    "sankalpa_notes",
    "active",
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
]

SAMPLE_ROWS = [
    {
        "name": "ಶ್ರೀ ರಾಘವೇಂದ್ರ ರಾವ್",
        "gotra": "ಭಾರದ್ವಾಜ",
        "janma_nakshatra": "ರೋಹಿಣಿ",
        "rashi": "ವೃಷಭ",
        "phone": "9845011223",
        "email": "raghavendra@example.com",
        "address": "Jayanagar, Mysuru",
        "preferred_language": "kn",
        "pooja_category": "shashvata",
        "pooja_name": "ಶಾಶ್ವತ ಪೂಜೆ (Rama Navami)",
        "sankalpa_notes": "ಕುಟುಂಬ ಕ್ಷೇಮಕ್ಕಾಗಿ",
        "active": "true",
        "calendar_type": "lunar_tithi",
        "frequency": "yearly",
        "month_scope": "lunar",
        "lunar_month": "Chaitra",
        "paksha": "shukla",
        "tithi": "Navami",
        "adhika_preference": "nija",
    },
    {
        "name": "Ananya Iyer",
        "gotra": "Kashyapa",
        "janma_nakshatra": "Shravana",
        "rashi": "Makara",
        "phone": "9900112233",
        "preferred_language": "en",
        "pooja_category": "varshika",
        "pooja_name": "Annual Archana",
        "active": "true",
        "calendar_type": "gregorian_date",
        "frequency": "yearly",
        "month_scope": "gregorian",
        "gregorian_month": "7",
        "gregorian_day": "15",
    },
    {
        "name": "रामचन्द्र शर्मा",
        "gotra": "वसिष्ठ",
        "janma_nakshatra": "पुनर्वसु",
        "phone": "9880055443",
        "preferred_language": "sa",
        "pooja_category": "shashvata",
        "pooja_name": "सङ्कष्टहर गणपति पूजा",
        "active": "true",
        "calendar_type": "sankashta_chaturthi",
        "frequency": "monthly",
        "month_scope": "all",
    },
    {
        "name": "Lakshmi Narasimha",
        "gotra": "Atreya",
        "phone": "9740099887",
        "preferred_language": "kn",
        "pooja_category": "shashvata",
        "pooja_name": "Simha Maasa Chaturthi Seva",
        "active": "true",
        "calendar_type": "solar_lunar_tithi",
        "frequency": "yearly",
        "month_scope": "solar",
        "solar_month": "Simha",
        "paksha": "krishna",
        "tithi": "4",
    },
    {
        "name": "Venkatesh Murthy",
        "gotra": "Gautama",
        "phone": "9448012345",
        "preferred_language": "kn",
        "pooja_category": "saptahika",
        "pooja_name": "Kartika Somavara Abhisheka",
        "active": "true",
        "calendar_type": "weekly",
        "frequency": "weekly",
        "month_scope": "lunar",
        "lunar_month": "Kartika",
        "weekday": "Monday",
    },
]


def _build_lookup_map(source: dict[int | str, dict[str, str]]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for key, langs in source.items():
        skey = str(key)
        mapping[skey.lower()] = skey
        for label in langs.values():
            clean = label.strip().lower()
            mapping[clean] = skey
            # Also match prefix before parentheses, e.g. "Monday (Somavara)" -> "monday"
            if "(" in clean:
                mapping[clean.split("(", 1)[0].strip()] = skey
    return mapping


_LUNAR_MAP = _build_lookup_map(LUNAR_MONTHS)
_SOLAR_MAP = _build_lookup_map(SOLAR_MONTHS)
_GREG_MAP = _build_lookup_map(GREGORIAN_MONTHS)
_GREG_SHORT = {
    "jan": "1", "feb": "2", "mar": "3", "apr": "4", "may": "5", "jun": "6",
    "jul": "7", "aug": "8", "sep": "9", "sept": "9", "oct": "10", "nov": "11", "dec": "12",
}
_GREG_MAP.update(_GREG_SHORT)

_PAKSHA_MAP = _build_lookup_map(PAKSHAS)
_PAKSHA_MAP.update({"shukla paksha": "shukla", "krishna paksha": "krishna", "s": "shukla", "k": "krishna"})

_TITHI_MAP = _build_lookup_map(TITHIS)
_TITHI_MAP.update({
    "purnima": "15", "poornima": "15", "hunnime": "15", "ಹುಣ್ಣಿಮೆ": "15", "पूर्णिमा": "15",
    "amavasya": "15", "amavaasya": "15", "ಅಮಾವಾಸ್ಯೆ": "15", "अमावस्या": "15",
    "prathama": "1", "pratipada": "1", "dwitiya": "2", "dvitiya": "2",
    "tritiya": "3", "chaturthi": "4", "panchami": "5", "shashthi": "6", "shashti": "6",
    "saptami": "7", "ashtami": "8", "navami": "9", "dashami": "10",
    "ekadashi": "11", "dwadashi": "12", "dvadashi": "12", "trayodashi": "13", "chaturdashi": "14",
})

_NAKSHATRA_MAP = _build_lookup_map(NAKSHATRAS)
_NAKSHATRA_MAP.update({"purnavasu": "7", "punarvasu": "7", "sharavana": "22", "shravana": "22"})

_WEEKDAY_MAP = _build_lookup_map(WEEKDAYS)
_WEEKDAY_MAP.update({
    "mon": "0", "monday": "0", "somavara": "0",
    "tue": "1", "tuesday": "1", "mangalavara": "1",
    "wed": "2", "wednesday": "2", "budhavara": "2",
    "thu": "3", "thursday": "3", "guruvara": "3",
    "fri": "4", "friday": "4", "shukravara": "4",
    "sat": "5", "saturday": "5", "shanivara": "5",
    "sun": "6", "sunday": "6", "bhanuvara": "6", "ravivara": "6",
})

_LANG_MAP = {
    "english": "en", "en": "en",
    "kannada": "kn", "kn": "kn", "ಕನ್ನಡ": "kn",
    "sanskrit": "sa", "sa": "sa", "संस्कृतम्": "sa",
    "hindi": "hi", "hi": "hi", "हिन्दी": "hi",
    "telugu": "te", "te": "te", "తెలుగు": "te",
    "tamil": "ta", "ta": "ta", "தமிழ்": "ta",
    "malayalam": "ml", "ml": "ml", "മലയാളം": "ml",
    "marathi": "mr", "mr": "mr",
    "gujarati": "gu", "gu": "gu",
    "bengali": "bn", "bn": "bn",
    "odia": "or", "or": "or",
}

_POORVA_PAKHSA_15 = {"purnima", "poornima", "hunnime", "ಹುಣ್ಣಿಮೆ", "पूर्णिमा"}
_KRISHNA_PAKSHA_15 = {"amavasya", "amavaasya", "ಅಮಾವಾಸ್ಯೆ", "अमावस्या"}


@dataclass
class BulkRowError:
    row_num: int
    name: str
    error: str


@dataclass
class BulkParseResult:
    valid_docs: list[dict[str, Any]] = field(default_factory=list)
    row_numbers: list[int] = field(default_factory=list)
    errors: list[BulkRowError] = field(default_factory=list)
    skipped_duplicates: int = 0
    total_rows: int = 0


def generate_csv_template(include_samples: bool = True) -> str:
    """Return a UTF-8 BOM CSV template ready for Excel / Google Sheets."""
    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.DictWriter(buf, fieldnames=CSV_TEMPLATE_COLUMNS, extrasaction="ignore")
    writer.writeheader()
    if include_samples:
        for row in SAMPLE_ROWS:
            full_row = {col: row.get(col, "") for col in CSV_TEMPLATE_COLUMNS}
            writer.writerow(full_row)
    return buf.getvalue()


def _decode_csv_bytes(raw_bytes: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw_bytes.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode("utf-8", errors="replace")


def _normalize_mapped(val: str, mapping: dict[str, str], field_label: str) -> str:
    cleaned = val.strip()
    if not cleaned:
        return ""
    hit = mapping.get(cleaned.lower())
    if hit is not None:
        return hit
    # Check numeric string
    if cleaned.isdigit():
        return cleaned
    raise ValueError(f"Unrecognized {field_label}: '{cleaned}'")


def _validate_rule_completeness(doc: dict[str, Any]) -> None:
    sched = doc["schedule"]
    cal = sched["calendar_type"]
    freq = sched["frequency"]
    scope = sched["month_scope"]

    if cal == "gregorian_date":
        if not sched.get("gregorian_day"):
            raise ValueError("gregorian_day is required for gregorian_date")
        if freq == "yearly" and not sched.get("gregorian_month"):
            raise ValueError("gregorian_month is required for yearly gregorian_date")
    elif cal == "lunar_tithi":
        if not sched.get("paksha") or not sched.get("tithi"):
            raise ValueError("paksha and tithi are required for lunar_tithi")
        if freq == "yearly" and not sched.get("lunar_month"):
            raise ValueError("lunar_month is required for yearly lunar_tithi")
    elif cal == "lunar_nakshatra":
        if not sched.get("nakshatra"):
            raise ValueError("nakshatra is required for lunar_nakshatra")
        if freq == "yearly" and not sched.get("lunar_month"):
            raise ValueError("lunar_month is required for yearly lunar_nakshatra")
    elif cal == "solar_date":
        if not sched.get("solar_tedi"):
            raise ValueError("solar_tedi is required for solar_date")
        if freq == "yearly" and not sched.get("solar_month"):
            raise ValueError("solar_month is required for yearly solar_date")
    elif cal == "solar_lunar_tithi":
        if not sched.get("solar_month") or not sched.get("paksha") or not sched.get("tithi"):
            raise ValueError("solar_month, paksha, and tithi are required for solar_lunar_tithi")
    elif cal == "solar_nakshatra":
        if not sched.get("solar_month") or not sched.get("nakshatra"):
            raise ValueError("solar_month and nakshatra are required for solar_nakshatra")
    elif cal == "gregorian_lunar_tithi":
        if not sched.get("gregorian_month") or not sched.get("paksha") or not sched.get("tithi"):
            raise ValueError("gregorian_month, paksha, and tithi are required for gregorian_lunar_tithi")
    elif cal == "gregorian_nakshatra":
        if not sched.get("gregorian_month") or not sched.get("nakshatra"):
            raise ValueError("gregorian_month and nakshatra are required for gregorian_nakshatra")
    elif cal == "weekly":
        if sched.get("weekday") is None:
            raise ValueError("weekday is required for weekly")
    if cal in ("weekly", "sankashta_chaturthi"):
        if scope == "lunar" and not sched.get("lunar_month"):
            raise ValueError("lunar_month is required when month_scope is 'lunar'")
        if scope == "solar" and not sched.get("solar_month"):
            raise ValueError("solar_month is required when month_scope is 'solar'")
        if scope == "gregorian" and not sched.get("gregorian_month"):
            raise ValueError("gregorian_month is required when month_scope is 'gregorian'")


def devotee_dedup_key(doc: dict[str, Any]) -> tuple[str, str, str]:
    return (
        str(doc.get("name", "")).strip().lower(),
        str(doc.get("phone", "")).strip(),
        str(doc.get("schedule", {}).get("calendar_type", "")),
    )


def parse_bulk_csv(
    raw_bytes: bytes,
    existing_keys: set[tuple[str, str, str]] | None = None,
    skip_duplicates: bool = True,
) -> BulkParseResult:
    """Parse uploaded CSV bytes into validated devotee documents and row-level errors."""
    text = _decode_csv_bytes(raw_bytes)
    reader = csv.DictReader(io.StringIO(text))
    result = BulkParseResult()

    if not reader.fieldnames:
        result.errors.append(BulkRowError(row_num=1, name="", error="CSV file has no header row."))
        return result

    # Map normalized header -> original header
    seen_keys = set(existing_keys) if existing_keys else set()

    for idx, raw_row in enumerate(reader, start=2):  # Row 1 is header
        norm_row: dict[str, str] = {}
        for k, v in raw_row.items():
            if k is None:
                continue
            nk = k.strip().lower().replace(" ", "_")
            norm_row[nk] = (v or "").strip()

        # Skip completely blank lines
        if not any(norm_row.values()):
            continue

        result.total_rows += 1
        row_name = norm_row.get("name", "")
        try:
            if not row_name:
                raise ValueError("name is required")

            raw_tithi = norm_row.get("tithi", "")
            raw_paksha = norm_row.get("paksha", "")
            if not raw_paksha and raw_tithi.lower() in _POORVA_PAKHSA_15:
                raw_paksha = "shukla"
            elif not raw_paksha and raw_tithi.lower() in _KRISHNA_PAKSHA_15:
                raw_paksha = "krishna"

            raw_lang = norm_row.get("preferred_language", "kn").lower()
            pref_lang = _LANG_MAP.get(raw_lang, raw_lang or "kn")

            raw_active = norm_row.get("active", "true").lower()
            active_str = "false" if raw_active in {"false", "0", "no", "inactive", "paused"} else "true"

            form_data: dict[str, Any] = {
                "name": row_name,
                "gotra": norm_row.get("gotra", ""),
                "janma_nakshatra": norm_row.get("janma_nakshatra", ""),
                "rashi": norm_row.get("rashi", ""),
                "phone": norm_row.get("phone", ""),
                "email": norm_row.get("email", ""),
                "address": norm_row.get("address", ""),
                "preferred_language": pref_lang,
                "pooja_category": (norm_row.get("pooja_category") or "shashvata").lower(),
                "pooja_name": norm_row.get("pooja_name") or "Shashvata Pooja",
                "sankalpa_notes": norm_row.get("sankalpa_notes", ""),
                "active": active_str,
                "calendar_type": (norm_row.get("calendar_type") or "lunar_tithi").lower(),
                "frequency": (norm_row.get("frequency") or "yearly").lower(),
                "month_scope": (norm_row.get("month_scope") or "all").lower(),
                "lunar_month": _normalize_mapped(norm_row.get("lunar_month", ""), _LUNAR_MAP, "lunar_month"),
                "solar_month": _normalize_mapped(norm_row.get("solar_month", ""), _SOLAR_MAP, "solar_month"),
                "gregorian_month": _normalize_mapped(norm_row.get("gregorian_month", ""), _GREG_MAP, "gregorian_month"),
                "gregorian_day": norm_row.get("gregorian_day", ""),
                "solar_tedi": norm_row.get("solar_tedi", ""),
                "paksha": _normalize_mapped(raw_paksha, _PAKSHA_MAP, "paksha"),
                "tithi": _normalize_mapped(raw_tithi, _TITHI_MAP, "tithi"),
                "nakshatra": _normalize_mapped(norm_row.get("nakshatra", ""), _NAKSHATRA_MAP, "nakshatra"),
                "weekday": _normalize_mapped(norm_row.get("weekday", ""), _WEEKDAY_MAP, "weekday"),
                "adhika_preference": (norm_row.get("adhika_preference") or "nija").lower(),
            }

            doc = build_devotee_doc_from_form(form_data)
            _validate_rule_completeness(doc)

            dkey = devotee_dedup_key(doc)
            if skip_duplicates and dkey in seen_keys:
                result.skipped_duplicates += 1
                continue
            seen_keys.add(dkey)

            result.valid_docs.append(doc)
            result.row_numbers.append(idx)
        except Exception as exc:
            result.errors.append(BulkRowError(row_num=idx, name=row_name, error=str(exc)))

    return result
