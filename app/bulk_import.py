"""Bulk Excel (.xlsx with Data Validation dropdowns) and CSV template & import helpers."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from app.festivals import FESTIVAL_CATALOG
from app.i18n import (
    GREGORIAN_MONTHS,
    LUNAR_MONTHS,
    NAKSHATRAS,
    PAKSHAS,
    SOLAR_MONTHS,
    TITHIS,
    WEEKDAYS,
)
from app.models import build_devotee_doc_from_form

TEMPLATE_COLUMNS = [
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
    "receipt_number",
    "seva_start_date",
    "seva_duration_months",
    "seva_end_date",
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
    "weekday_occurrence",
    "adhika_preference",
    "pradosha_paksha",
    "selected_dates",
    "festival_key",
]

# Backward-compatible alias
CSV_TEMPLATE_COLUMNS = TEMPLATE_COLUMNS

DROPDOWN_OPTIONS: dict[str, list[str]] = {
    "preferred_language": ["en", "kn", "sa", "hi", "te", "ta", "ml", "mr", "gu", "bn", "or", "other"],
    "pooja_category": ["shashvata", "varshika", "masika", "saptahika", "pradosha"],
    "active": ["true", "false"],
    "calendar_type": [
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
    ],
    "frequency": ["yearly", "monthly", "weekly", "fortnightly"],
    "month_scope": ["all", "every_lunar", "every_solar", "lunar", "solar", "gregorian"],
    "lunar_month": [LUNAR_MONTHS[i]["en"] for i in range(1, 13)],
    "solar_month": [SOLAR_MONTHS[i]["en"] for i in range(1, 13)],
    "gregorian_month": [GREGORIAN_MONTHS[i]["en"] for i in range(1, 13)],
    "gregorian_day": [str(i) for i in range(1, 32)],
    "solar_tedi": [str(i) for i in range(1, 33)],
    "paksha": ["shukla", "krishna"],
    "tithi": [TITHIS[i]["en"] for i in range(1, 15)] + ["Purnima", "Amavasya"],
    "nakshatra": [NAKSHATRAS[i]["en"] for i in range(1, 28)],
    "weekday": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
    "weekday_occurrence": ["1", "2", "3", "4", "5", "Last"],
    "adhika_preference": ["nija", "both", "adhika", "ask"],
    "pradosha_paksha": ["both", "shukla", "krishna"],
    "festival_key": [item["label"] for item in FESTIVAL_CATALOG],
}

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
        "gregorian_month": "July",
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
        "tithi": "Chaturthi",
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

_WEEKDAY_OCC_MAP = {
    "1": "1", "1st": "1", "first": "1",
    "2": "2", "2nd": "2", "second": "2",
    "3": "3", "3rd": "3", "third": "3",
    "4": "4", "4th": "4", "fourth": "4",
    "5": "5", "5th": "5", "fifth": "5",
    "-1": "-1", "last": "-1",
}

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

_POORVA_PAKSHA_15 = {"purnima", "poornima", "hunnime", "ಹುಣ್ಣಿಮೆ", "पूर्णिमा"}
_KRISHNA_PAKSHA_15 = {"amavasya", "amavaasya", "ಅಮಾವಾಸ್ಯೆ", "अमावस्या"}


@dataclass
class BulkRowError:
    row_num: int
    name: str
    error: str


@dataclass
class BulkSkippedRow:
    row_num: int
    name: str
    phone: str
    pooja_name: str
    calendar_type: str
    reason: str
    doc: dict[str, Any] = field(default_factory=dict)


@dataclass
class BulkParseResult:
    valid_docs: list[dict[str, Any]] = field(default_factory=list)
    row_numbers: list[int] = field(default_factory=list)
    errors: list[BulkRowError] = field(default_factory=list)
    skipped_rows: list[BulkSkippedRow] = field(default_factory=list)
    skipped_duplicates: int = 0
    total_rows: int = 0


def generate_xlsx_template(include_samples: bool = True, max_validation_rows: int = 500) -> bytes:
    """Generate an Excel .xlsx workbook with native dropdown Data Validation for all option columns."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Devotees"
    ws.freeze_panes = "A2"

    ws_lists = wb.create_sheet(title="DropdownLists")
    ws_lists.sheet_state = "hidden"

    header_fill = PatternFill(start_color="8B261D", end_color="8B261D", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=11)
    header_align = Alignment(horizontal="left", vertical="center")

    col_index_map = {col: idx + 1 for idx, col in enumerate(TEMPLATE_COLUMNS)}

    # Write header row
    for col_idx, col_name in enumerate(TEMPLATE_COLUMNS, start=1):
        cell = ws.cell(row=1, column=col_idx, value=col_name)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = header_align
        # Set comfortable column widths
        width = 24 if col_name in {"name", "address", "pooja_name", "sankalpa_notes", "calendar_type"} else 17
        ws.column_dimensions[get_column_letter(col_idx)].width = width
    ws.row_dimensions[1].height = 24

    # Write sample rows
    if include_samples:
        for r_idx, sample in enumerate(SAMPLE_ROWS, start=2):
            for col_idx, col_name in enumerate(TEMPLATE_COLUMNS, start=1):
                val = sample.get(col_name, "")
                # Keep numeric days as ints for clean Excel formatting
                if col_name in {"gregorian_day", "solar_tedi"} and val != "":
                    cell_val: Any = int(val)
                else:
                    cell_val = val
                c = ws.cell(row=r_idx, column=col_idx, value=cell_val)
                if col_name == "phone":
                    c.number_format = "@"

    # Populate DropdownLists sheet and attach DataValidation dropdowns to Devotees sheet
    list_col_idx = 1
    for field_name, options in DROPDOWN_OPTIONS.items():
        if field_name not in col_index_map:
            continue
        list_col_letter = get_column_letter(list_col_idx)
        ws_lists.cell(row=1, column=list_col_idx, value=field_name)
        for opt_idx, opt_val in enumerate(options, start=2):
            # Store day numbers as integers so Excel matches integer cells cleanly
            ws_lists.cell(
                row=opt_idx,
                column=list_col_idx,
                value=int(opt_val) if field_name in {"gregorian_day", "solar_tedi"} else opt_val,
            )

        end_opt_row = len(options) + 1
        formula = f"=DropdownLists!${list_col_letter}$2:${list_col_letter}${end_opt_row}"
        dv = DataValidation(
            type="list",
            formula1=formula,
            allow_blank=True,
            showDropDown=False,  # False in openpyxl means DO show the in-cell dropdown arrow in Excel!
        )
        dv.errorStyle = "warning"
        dv.errorTitle = f"Check {field_name}"
        dv.error = f"Select a value from the {field_name} dropdown list."
        ws.add_data_validation(dv)

        target_col_letter = get_column_letter(col_index_map[field_name])
        dv.add(f"{target_col_letter}2:{target_col_letter}{max_validation_rows}")
        list_col_idx += 1

    # Format phone column as text across data rows
    phone_letter = get_column_letter(col_index_map["phone"])
    for r in range(2, max_validation_rows + 1):
        ws[f"{phone_letter}{r}"].number_format = "@"

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def generate_csv_template(include_samples: bool = True) -> str:
    """Return a UTF-8 BOM CSV template ready for Excel / Google Sheets."""
    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.DictWriter(buf, fieldnames=TEMPLATE_COLUMNS, extrasaction="ignore")
    writer.writeheader()
    if include_samples:
        for row in SAMPLE_ROWS:
            full_row = {col: row.get(col, "") for col in TEMPLATE_COLUMNS}
            writer.writerow(full_row)
    return buf.getvalue()


def _decode_csv_bytes(raw_bytes: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw_bytes.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode("utf-8", errors="replace")


def _cell_to_str(val: Any) -> str:
    if val is None:
        return ""
    if hasattr(val, "strftime"):
        return val.strftime("%Y-%m-%d")
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, float):
        if val.is_integer():
            return str(int(val))
        return str(val)
    return str(val).strip()


def _normalize_mapped(val: str, mapping: dict[str, str], field_label: str) -> str:
    cleaned = val.strip()
    if not cleaned:
        return ""
    hit = mapping.get(cleaned.lower())
    if hit is not None:
        return hit
    if cleaned.isdigit():
        return cleaned
    raise ValueError(f"Unrecognized {field_label}: '{cleaned}'")


def _normalize_month_csv(val: str, mapping: dict[str, str], field_label: str) -> tuple[str, list[str]]:
    """Parse single or comma/semicolon-separated month names/numbers into (first, list)."""
    cleaned = val.strip()
    if not cleaned:
        return "", []
    parts = [p.strip() for p in cleaned.replace(";", ",").split(",") if p.strip()]
    resolved = [_normalize_mapped(p, mapping, field_label) for p in parts]
    return resolved[0], resolved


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
    elif cal == "festival":
        if not sched.get("festival_key"):
            raise ValueError("festival_key is required for festival")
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


def _process_row_dicts(
    rows_iter: list[tuple[int, dict[str, str]]],
    existing_keys: set[tuple[str, str, str]] | None,
    skip_duplicates: bool,
) -> BulkParseResult:
    result = BulkParseResult()
    db_keys = set(existing_keys) if existing_keys else set()
    file_key_row: dict[tuple[str, str, str], int] = {}

    for idx, norm_row in rows_iter:
        if not any(norm_row.values()):
            continue

        result.total_rows += 1
        row_name = norm_row.get("name", "")
        try:
            if not row_name:
                raise ValueError("name is required")

            raw_tithi = norm_row.get("tithi", "")
            raw_paksha = norm_row.get("paksha", "")
            if not raw_paksha and raw_tithi.lower() in _POORVA_PAKSHA_15:
                raw_paksha = "shukla"
            elif not raw_paksha and raw_tithi.lower() in _KRISHNA_PAKSHA_15:
                raw_paksha = "krishna"

            raw_lang = norm_row.get("preferred_language", "kn").lower()
            pref_lang = _LANG_MAP.get(raw_lang, raw_lang or "kn")

            raw_active = norm_row.get("active", "true").lower()
            active_str = "false" if raw_active in {"false", "0", "no", "inactive", "paused"} else "true"

            lm_first, lm_list = _normalize_month_csv(norm_row.get("lunar_month", ""), _LUNAR_MAP, "lunar_month")
            sm_first, sm_list = _normalize_month_csv(norm_row.get("solar_month", ""), _SOLAR_MAP, "solar_month")
            gm_first, gm_list = _normalize_month_csv(norm_row.get("gregorian_month", ""), _GREG_MAP, "gregorian_month")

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
                "pooja_name": norm_row.get("pooja_name") or "",
                "sankalpa_notes": norm_row.get("sankalpa_notes", ""),
                "receipt_number": norm_row.get("receipt_number", ""),
                "seva_start_date": norm_row.get("seva_start_date", ""),
                "seva_duration_months": norm_row.get("seva_duration_months", ""),
                "seva_end_date": norm_row.get("seva_end_date", ""),
                "active": active_str,
                "calendar_type": (norm_row.get("calendar_type") or "lunar_tithi").lower(),
                "frequency": (norm_row.get("frequency") or "yearly").lower(),
                "month_scope": (norm_row.get("month_scope") or "all").lower(),
                "lunar_month": lm_first,
                "solar_month": sm_first,
                "gregorian_month": gm_first,
                "lunar_months": lm_list,
                "solar_months": sm_list,
                "gregorian_months": gm_list,
                "gregorian_day": norm_row.get("gregorian_day", ""),
                "solar_tedi": norm_row.get("solar_tedi", ""),
                "paksha": _normalize_mapped(raw_paksha, _PAKSHA_MAP, "paksha"),
                "tithi": _normalize_mapped(raw_tithi, _TITHI_MAP, "tithi"),
                "nakshatra": _normalize_mapped(norm_row.get("nakshatra", ""), _NAKSHATRA_MAP, "nakshatra"),
                "weekday": _normalize_mapped(norm_row.get("weekday", ""), _WEEKDAY_MAP, "weekday"),
                "weekday_occurrence": _normalize_mapped(norm_row.get("weekday_occurrence", ""), _WEEKDAY_OCC_MAP, "weekday_occurrence"),
                "adhika_preference": (norm_row.get("adhika_preference") or "nija").lower(),
                "pradosha_paksha": (norm_row.get("pradosha_paksha") or "both").lower(),
                "selected_dates": norm_row.get("selected_dates", ""),
                "festival_key": norm_row.get("festival_key", ""),
            }

            doc = build_devotee_doc_from_form(form_data)
            _validate_rule_completeness(doc)

            dkey = devotee_dedup_key(doc)
            if skip_duplicates and (dkey in db_keys or dkey in file_key_row):
                if dkey in db_keys:
                    reason = "Matches existing registration in database (Name + Phone + Calendar Type)"
                else:
                    reason = f"Duplicate of earlier row #{file_key_row[dkey]} in uploaded file"
                result.skipped_duplicates += 1
                result.skipped_rows.append(
                    BulkSkippedRow(
                        row_num=idx,
                        name=doc.get("name", ""),
                        phone=doc.get("phone", ""),
                        pooja_name=doc.get("pooja_name", ""),
                        calendar_type=doc.get("schedule", {}).get("calendar_type", ""),
                        reason=reason,
                        doc=doc,
                    )
                )
                continue
            file_key_row.setdefault(dkey, idx)

            result.valid_docs.append(doc)
            result.row_numbers.append(idx)
        except Exception as exc:
            result.errors.append(BulkRowError(row_num=idx, name=row_name, error=str(exc)))

    return result


def parse_bulk_xlsx(
    raw_bytes: bytes,
    existing_keys: set[tuple[str, str, str]] | None = None,
    skip_duplicates: bool = True,
) -> BulkParseResult:
    """Parse uploaded .xlsx workbook into validated devotee documents."""
    try:
        wb = load_workbook(io.BytesIO(raw_bytes), data_only=True, read_only=True)
    except Exception as exc:
        res = BulkParseResult()
        res.errors.append(BulkRowError(row_num=1, name="", error=f"Could not read Excel (.xlsx) file: {exc}"))
        return res

    try:
        ws = wb["Devotees"] if "Devotees" in wb.sheetnames else wb.worksheets[0]
        rows_raw = list(ws.iter_rows(values_only=True))
    finally:
        wb.close()

    if not rows_raw:
        res = BulkParseResult()
        res.errors.append(BulkRowError(row_num=1, name="", error="Excel sheet is empty."))
        return res

    headers = [_cell_to_str(h).lower().replace(" ", "_") for h in rows_raw[0]]
    if not any(headers):
        res = BulkParseResult()
        res.errors.append(BulkRowError(row_num=1, name="", error="Excel sheet has no header row."))
        return res

    rows_iter: list[tuple[int, dict[str, str]]] = []
    for row_idx, row_vals in enumerate(rows_raw[1:], start=2):
        norm_row: dict[str, str] = {}
        for col_idx, h in enumerate(headers):
            if not h:
                continue
            val = row_vals[col_idx] if col_idx < len(row_vals) else None
            norm_row[h] = _cell_to_str(val)
        rows_iter.append((row_idx, norm_row))

    return _process_row_dicts(rows_iter, existing_keys, skip_duplicates)


def parse_bulk_csv(
    raw_bytes: bytes,
    existing_keys: set[tuple[str, str, str]] | None = None,
    skip_duplicates: bool = True,
) -> BulkParseResult:
    """Parse uploaded CSV bytes into validated devotee documents and row-level errors."""
    text = _decode_csv_bytes(raw_bytes)
    reader = csv.DictReader(io.StringIO(text))

    if not reader.fieldnames:
        res = BulkParseResult()
        res.errors.append(BulkRowError(row_num=1, name="", error="CSV file has no header row."))
        return res

    rows_iter: list[tuple[int, dict[str, str]]] = []
    for idx, raw_row in enumerate(reader, start=2):
        norm_row: dict[str, str] = {}
        for k, v in raw_row.items():
            if k is None:
                continue
            nk = k.strip().lower().replace(" ", "_")
            norm_row[nk] = (v or "").strip()
        rows_iter.append((idx, norm_row))

    return _process_row_dicts(rows_iter, existing_keys, skip_duplicates)


def parse_bulk_upload(
    raw_bytes: bytes,
    filename: str = "",
    existing_keys: set[tuple[str, str, str]] | None = None,
    skip_duplicates: bool = True,
) -> BulkParseResult:
    """Auto-detect Excel (.xlsx) or CSV upload and parse into validated devotee documents."""
    fname = (filename or "").lower().strip()
    # Legacy .xls (OLE2 compound file signature)
    if fname.endswith(".xls") or raw_bytes.startswith(b"\xd0\xcf\x11\xe0"):
        res = BulkParseResult()
        res.errors.append(
            BulkRowError(
                row_num=1,
                name="",
                error="Legacy .xls format is not supported. Please download the .xlsx template or save your spreadsheet as .xlsx (Excel Workbook).",
            )
        )
        return res

    # .xlsx is a ZIP archive starting with PK\x03\x04
    if fname.endswith(".xlsx") or raw_bytes.startswith(b"PK\x03\x04"):
        return parse_bulk_xlsx(raw_bytes, existing_keys=existing_keys, skip_duplicates=skip_duplicates)

    return parse_bulk_csv(raw_bytes, existing_keys=existing_keys, skip_duplicates=skip_duplicates)
