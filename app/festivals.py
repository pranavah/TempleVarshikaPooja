"""Karnataka / Ontikoppal Panchanga festivals, vratas, sankramanas, and temple observances."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from app.i18n import label_lunar_month, label_paksha, label_solar_month, label_weekday
from app.panchanga import (
    DayPanchanga,
    TempleLocation,
    _pradosha_special_tag,
    get_month_days,
    resolve_rule_for_month,
)

# Maps (lunar_month 1..12, tithi_30 1..30) -> list of (name, category) for Nija lunar months
_LUNAR_TITHI_FESTIVALS: dict[tuple[int, int], list[tuple[str, str]]] = {
    (1, 1): [("Chandramaana Yugadi", "utsava")],
    (1, 9): [("Chandramana Sri Rama Navami", "utsava")],
    (1, 15): [("Sri Hanumajjayanti", "utsava")],
    (2, 3): [("Akshaya Trutiya", "utsava")],
    (2, 5): [("Sri Shankara Jayanti", "utsava")],
    (2, 14): [("Sri Narasimha Jayanti", "utsava")],
    (2, 30): [("Shanishvara Jayanti", "utsava")],
    (4, 11): [("Prathama Ekadashi", "utsava")],
    (4, 15): [("Guru Purnima", "utsava")],
    (5, 5): [("Naagara Panchami", "utsava")],
    (5, 15): [("Yajurveda Upaakarma", "utsava")],
    (6, 3): [("Sri Svarna Gouri Vrata", "utsava")],
    (6, 4): [("Sri Varasiddhi Vinaayaka Vrata", "utsava")],
    (6, 5): [("Rishi Panchami", "utsava")],
    (6, 12): [("Vaamana Jayanti", "utsava")],
    (6, 14): [("Ananta Chaturdashi", "utsava")],
    (6, 16): [("Mahaalaya Paksha Aarambha", "utsava")],
    (6, 30): [("Mahaalaya Amavasya", "utsava")],
    (7, 8): [("Durga Ashtami", "utsava")],
    (7, 9): [("Mahaa Navami", "utsava"), ("Ayudha Pooje", "utsava")],
    (7, 10): [("Vijaya Dashami", "utsava"), ("Vijaya Dashami Utsavam", "utsava")],
    (7, 28): [("Neeru Tumbo Habba", "utsava"), ("Dhanvantri Trayodashi", "utsava")],
    (7, 29): [
        ("Naraka Chaturdashi", "utsava"),
        ("Mahaabhishekam to Sri Varasiddhi Vinaayaka Swami", "utsava"),
    ],
    (7, 30): [("Dhanalakshmi Pooja", "utsava"), ("Deepaavali Amavasye", "utsava")],
    (8, 1): [("Bali Paadyami", "utsava")],
    (8, 6): [("Skanda Shashti", "utsava")],
    (8, 12): [("Utthaana Dvaadashi", "utsava")],
    (9, 6): [("Kumaara Shashti", "utsava")],
    (9, 13): [("Sri Hanumadvrata", "utsava")],
    (10, 20): [("Sri Thyagaraja Aaraadhana", "utsava")],
    (11, 5): [("Sri Panchami", "utsava"), ("Pratisthaapana Varshikotsava", "utsava")],
    (11, 7): [("Ratha Saptami", "utsava")],
    (12, 30): [("Yugaadi Amavasye", "utsava")],
}


def _nishitha_tithi_30(day: DayPanchanga, next_day: DayPanchanga | None) -> int:
    """Return the Tithi (1..30) prevailing around Midnight (Nishitha Kaala)."""
    mid_jd = day.sunrise_jd + 0.75
    if day.sunset_tithi_start_jd <= mid_jd < day.sunset_tithi_end_jd:
        return day.sunset_tithi_30
    if next_day is not None and next_day.tithi_start_jd <= mid_jd < next_day.tithi_end_jd:
        return next_day.tithi_30
    return day.sunset_tithi_30


def _nishitha_lunar_month(day: DayPanchanga, next_day: DayPanchanga | None) -> tuple[int, bool]:
    mid_jd = day.sunrise_jd + 0.75
    if day.sunset_tithi_start_jd <= mid_jd < day.sunset_tithi_end_jd:
        return day.sunset_lunar_month, day.sunset_is_adhika
    if next_day is not None:
        return next_day.lunar_month, next_day.is_adhika_month
    return day.sunset_lunar_month, day.sunset_is_adhika


def _add_badge(
    day_badges: dict[str, list[dict[str, str]]],
    d_str: str,
    name: str,
    category: str,
) -> None:
    lst = day_badges.setdefault(d_str, [])
    if not any(b["name"] == name for b in lst):
        lst.append({"name": name, "category": category})


def get_month_observances(
    year: int, month: int, loc: TempleLocation, lang: str = "en"
) -> dict[str, Any]:
    """Compute all temple poojas, vratas, festivals, and sankramanas for (year, month)."""
    prev_y, prev_m = (year - 1, 12) if month == 1 else (year, month - 1)
    next_y, next_m = (year + 1, 1) if month == 12 else (year, month + 1)

    _, prev_days = get_month_days(prev_y, prev_m, loc)
    _, month_days = get_month_days(year, month, loc)
    _, next_days = get_month_days(next_y, next_m, loc)

    window_map: dict[date, DayPanchanga] = {}
    for d in prev_days + month_days + next_days:
        window_map[d.gregorian_date] = d
    sorted_dates = sorted(window_map)

    day_badges: dict[str, list[dict[str, str]]] = {}

    # 1. Core recurring temple poojas (Pradosha, Satyanarayana Purnima, Sankashta Chaturthi)
    pradosha_occs = resolve_rule_for_month(
        {"calendar_type": "pradosha_pooja", "frequency": "fortnightly", "pradosha_paksha": "both"},
        year,
        month,
        loc,
        lang=lang,
    )
    purnima_occs = resolve_rule_for_month(
        {"calendar_type": "satyanarayana_purnima", "frequency": "monthly"},
        year,
        month,
        loc,
        lang=lang,
    )
    sankashta_occs = resolve_rule_for_month(
        {"calendar_type": "sankashta_chaturthi", "frequency": "monthly", "month_scope": "all"},
        year,
        month,
        loc,
        lang=lang,
    )

    month_map = {d.gregorian_date.strftime("%Y-%m-%d"): d for d in month_days}

    pradoshas = []
    for occ in pradosha_occs:
        ds = occ.date_str or ""
        d = month_map.get(ds)
        tag = _pradosha_special_tag(d) if d else "Pradosha"
        _add_badge(day_badges, ds, f"{tag} Pooja", "pradosha")
        pradoshas.append({
            "date_str": ds,
            "weekday": label_weekday(d.weekday, lang) if d else "",
            "tag": tag,
            "paksha": label_paksha(d.sunset_paksha, lang) if d else "",
            "sunset_ist": d.sunset_ist if d else "",
            "lunar_month": label_lunar_month(d.sunset_lunar_month, lang) if d else "",
            "has_doubt": occ.has_doubt,
            "doubt_reason": occ.doubt_reason,
        })

    purnimas = []
    for occ in purnima_occs:
        ds = occ.date_str or ""
        d = month_map.get(ds)
        _add_badge(day_badges, ds, "Satyanarayana Pooja (Purnima)", "purnima")
        purnimas.append({
            "date_str": ds,
            "weekday": label_weekday(d.weekday, lang) if d else "",
            "lunar_month": label_lunar_month(
                d.sunset_lunar_month if d and d.sunset_tithi_30 == 15 else (d.lunar_month if d else 1),
                lang,
            ),
            "sunset_ist": d.sunset_ist if d else "",
            "has_doubt": occ.has_doubt,
            "doubt_reason": occ.doubt_reason,
        })

    sankashtas = []
    for occ in sankashta_occs:
        ds = occ.date_str or ""
        d = month_map.get(ds)
        _add_badge(day_badges, ds, "Sankashta Hara Chaturthi", "sankashta")
        if d is not None:
            mr_lm = (
                d.moonrise_lunar_month
                if d.moonrise_lunar_month is not None
                else d.lunar_month
            )
            s_weekday = label_weekday(d.weekday, lang)
            s_moonrise = d.moonrise_ist or ""
        else:
            mr_lm = 1
            s_weekday = ""
            s_moonrise = ""
        sankashtas.append({
            "date_str": ds,
            "weekday": s_weekday,
            "lunar_month": label_lunar_month(mr_lm, lang),
            "moonrise_ist": s_moonrise,
            "has_doubt": occ.has_doubt,
            "doubt_reason": occ.doubt_reason,
        })

    # 2. Precompute Nija Shravana Purnima date(s) in window to detect Varamahalakshmi Vrata
    #    (Friday in Nija Shravana Shukla Paksha immediately preceding Shravana Purnima)
    shravana_purnima_dates: list[date] = []
    for i, gd in enumerate(sorted_dates):
        d = window_map[gd]
        if not d.is_adhika_month and d.lunar_month == 5 and d.tithi_30 == 15:
            shravana_purnima_dates.append(gd)
        elif (
            not d.is_adhika_month
            and d.lunar_month == 5
            and d.tithi_30 == 14
            and i + 1 < len(sorted_dates)
            and window_map[sorted_dates[i + 1]].tithi_30 == 16
        ):
            shravana_purnima_dates.append(gd)

    varamahalakshmi_dates: set[date] = set()
    for p_date in shravana_purnima_dates:
        # Walk backwards 0..6 days to find the Friday on or just before Shravana Purnima
        for offset in range(7):
            cand = p_date - timedelta(days=offset)
            cd = window_map.get(cand)
            if cd and cd.weekday == 4 and not cd.is_adhika_month and cd.lunar_month == 5 and cd.tithi_30 <= 15:
                varamahalakshmi_dates.add(cand)
                break

    # 3. Walk every day of target (year, month) for all Solar, Lunar, Weekday, and Span observances
    for idx_w, gd in enumerate(sorted_dates):
        if gd.year != year or gd.month != month:
            continue
        d = window_map[gd]
        prev_d = window_map[sorted_dates[idx_w - 1]] if idx_w > 0 else None
        next_d = window_map[sorted_dates[idx_w + 1]] if idx_w + 1 < len(sorted_dates) else None
        ds = gd.strftime("%Y-%m-%d")

        # --- Solar Observances & Sankramanas ---
        if d.solar_tedi == 1:
            sm_name = label_solar_month(d.solar_month, lang)
            _add_badge(day_badges, ds, f"{sm_name} Sankramana", "sankramana")
            if d.solar_month == 1:
                _add_badge(day_badges, ds, "Soura Yugadi", "sankramana")
            elif d.solar_month == 4:
                _add_badge(day_badges, ds, "Dakshinaayana Punyakaala", "sankramana")
            elif d.solar_month == 9:
                _add_badge(day_badges, ds, "Dhanurmaasa Praarambha", "sankramana")
            elif d.solar_month == 10:
                _add_badge(day_badges, ds, "Uttaraayana Punyakaala", "sankramana")

        if d.solar_month == 9:
            _add_badge(day_badges, ds, "Dhanurmaasa", "span")
            if next_d is not None and next_d.solar_month == 10 and next_d.solar_tedi == 1:
                _add_badge(day_badges, ds, "Dhanurmaasa Poojaa Samaapti", "utsava")
                _add_badge(day_badges, ds, "Bhogi Habba", "utsava")

        # Vaikuntha Ekadashi: Shukla Ekadashi falling during Dhanurmaasa (solar_month == 9)
        if d.solar_month == 9 and (
            d.tithi_30 == 11
            or (d.tithi_30 == 10 and next_d is not None and next_d.tithi_30 == 12)
        ):
            _add_badge(day_badges, ds, "Vaikuntha Ekaadashi", "utsava")

        # --- Nija Lunar Month Festivals ---
        if not d.is_adhika_month:
            # Direct sunrise Tithi matches
            for name, cat in _LUNAR_TITHI_FESTIVALS.get((d.lunar_month, d.tithi_30), []):
                _add_badge(day_badges, ds, name, cat)

            # Handle Kshaya Tithis (started after sunrise(d) and ended before sunrise(next_d))
            if next_d is not None and not next_d.is_adhika_month:
                next_expected = 1 if d.tithi_30 == 30 else d.tithi_30 + 1
                if next_d.tithi_30 != d.tithi_30 and next_d.tithi_30 != next_expected:
                    skipped_lm = next_d.lunar_month if next_expected == 1 else d.lunar_month
                    for name, cat in _LUNAR_TITHI_FESTIVALS.get((skipped_lm, next_expected), []):
                        _add_badge(day_badges, ds, name, cat)

            # Deepavali / Dhanalakshmi Pooja also if Ashvayuja Amavasya prevails at Sunset
            if not d.sunset_is_adhika and d.sunset_lunar_month == 7 and d.sunset_tithi_30 == 30:
                _add_badge(day_badges, ds, "Dhanalakshmi Pooja", "utsava")
                _add_badge(day_badges, ds, "Deepaavali Amavasye", "utsava")

            # Sri Ramanuja Jayanti (Chaitra Ardra Nakshatra)
            if d.lunar_month == 1 and d.nakshatra == 6:
                _add_badge(day_badges, ds, "Sri Ramanuja Jayanti", "utsava")

            # Chamundeshwari Janmotsava (Ashadha Krishna Paksha Revati Nakshatra)
            if d.lunar_month == 4 and d.tithi_30 >= 16 and d.nakshatra == 27:
                _add_badge(day_badges, ds, "Chamundeshwari Janmotsava", "utsava")

            # Varamahalakshmi Vrata
            if gd in varamahalakshmi_dates:
                _add_badge(day_badges, ds, "Varamahalakshmi Vrata", "utsava")

            # Shraavana Somavaara & Shraavana Shanivaara
            if d.lunar_month == 5:
                if d.weekday == 0:
                    _add_badge(day_badges, ds, "Shraavana Somavaara", "weekday")
                elif d.weekday == 5:
                    _add_badge(day_badges, ds, "Shraavana Shanivaara", "weekday")
                # Rig Upaakarma (Shravana Shukla Shravana Nakshatra)
                if d.tithi_30 <= 15 and d.nakshatra == 22:
                    _add_badge(day_badges, ds, "Rig Upaakarma", "utsava")

            # Sri Krishna Janmashtami (Shravana Krishna Ashtami at Nishitha/Midnight) &
            # Sri Krishna Jayanti (Shravana Krishna Rohini Nakshatra around Ashtami)
            nish_tithi = _nishitha_tithi_30(d, next_d)
            nish_lm, nish_adh = _nishitha_lunar_month(d, next_d)
            prev_nish_tithi = _nishitha_tithi_30(prev_d, d) if prev_d is not None else None
            if (not nish_adh and nish_lm == 5 and nish_tithi == 23) or (
                d.lunar_month == 5
                and d.tithi_30 == 23
                and d.sunset_tithi_30 == 23
                and prev_nish_tithi != 23
                and d.sunset_tithi_end_jd >= (d.sunrise_jd + 0.75) - 0.02
            ):
                _add_badge(day_badges, ds, "Sri Krishna Janmashtami", "utsava")
            if d.lunar_month == 5 and d.tithi_30 in (22, 23, 24) and d.nakshatra == 4:
                _add_badge(day_badges, ds, "Sri Krishna Jayanti", "utsava")

            # Saamaveda Upaakarma (Bhadrapada Shukla Hasta Nakshatra)
            if d.lunar_month == 6 and d.tithi_30 <= 15 and d.nakshatra == 13:
                _add_badge(day_badges, ds, "Saamaveda Upaakarma", "utsava")

            # Sri Ganeshotsavam (Bhadrapada Shukla Chaturthi 4 through Ananta Chaturdashi 14)
            if d.lunar_month == 6 and 4 <= d.tithi_30 <= 14:
                _add_badge(day_badges, ds, "Sri Ganeshotsavam", "span")

            # Sharannavaraatri Utsavam (Ashvayuja Shukla Prathama 1 through Mahaa Navami 9)
            if d.lunar_month == 7 and 1 <= d.tithi_30 <= 9:
                _add_badge(day_badges, ds, "Sharannavaraatri Utsavam", "span")

            # Sarasvati Pooje (Ashvayuja Shukla Moola Nakshatra)
            if d.lunar_month == 7 and d.tithi_30 <= 10 and d.nakshatra == 19:
                _add_badge(day_badges, ds, "Sarasvati Pooje", "utsava")

            # Kaartika Somavaara & Kone Kaartika Somavaara (last Monday of Kartika Maasa)
            if d.lunar_month == 8 and d.weekday == 0:
                _add_badge(day_badges, ds, "Kaartika Somavaara", "weekday")
                next_mon = window_map.get(gd + timedelta(days=7))
                if next_mon is None or next_mon.lunar_month != 8 or next_mon.is_adhika_month:
                    _add_badge(day_badges, ds, "Kone Kaartika Somavaara", "utsava")

        # --- Mahaa Shivaraatri (Magha Krishna Chaturdashi at Nishitha) & All Maasa Shivaraatris ---
        nish_t30 = _nishitha_tithi_30(d, next_d)
        nish_lm2, nish_adh2 = _nishitha_lunar_month(d, next_d)
        if nish_t30 == 29:
            if not nish_adh2 and nish_lm2 == 11:
                _add_badge(day_badges, ds, "Mahaa Shivaraatri", "shivaratri")
            else:
                _add_badge(day_badges, ds, "Maasa Shivaraatri", "shivaratri")

    # Build chronological highlights summary (grouping continuous spans like Dhanurmaasa / Ganeshotsavam / Sharannavaraatri)
    span_names = {"Dhanurmaasa", "Sri Ganeshotsavam", "Sharannavaraatri Utsavam"}
    span_ranges: dict[str, list[str]] = {}
    point_events: list[dict[str, Any]] = []

    for d in month_days:
        ds = d.gregorian_date.strftime("%Y-%m-%d")
        badges = day_badges.get(ds, [])
        non_span = [b for b in badges if b["name"] not in span_names]
        for b in badges:
            if b["name"] in span_names:
                span_ranges.setdefault(b["name"], []).append(ds)
        if non_span:
            point_events.append({
                "date_str": ds,
                "weekday": label_weekday(d.weekday, lang),
                "lunar_month": label_lunar_month(d.lunar_month, lang),
                "badges": non_span,
            })

    spans_summary = [
        {"name": s_name, "start": dates[0], "end": dates[-1], "days": len(dates)}
        for s_name, dates in span_ranges.items()
    ]

    return {
        "pradoshas": pradoshas,
        "purnimas": purnimas,
        "sankashtas": sankashtas,
        "day_badges": day_badges,
        "point_events": point_events,
        "spans": spans_summary,
    }
