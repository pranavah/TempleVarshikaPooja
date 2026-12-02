"""Karnataka / Ontikoppal (Dharma Sindhu & Nirnaya Sindhu) Panchanga festivals & observances."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache
from typing import Any

from app.i18n import label_lunar_month, label_paksha, label_solar_month, label_weekday
from app.panchanga import (
    DayPanchanga,
    TempleLocation,
    _pradosha_special_tag,
    get_month_days,
    resolve_rule_for_month,
)

# Specifications for Nija Lunar-Month Tithi festivals:
# (lunar_month 1..12, tithi_30 1..30, name, category, kala, preference)
#
# Kalas follow Dharma Sindhu / Nirnaya Sindhu 5-part day & 15-muhurta night division:
# - arunodaya : ~4 ghatikas (4/30 of daytime) immediately before sunrise
# - udaya     : sunrise instant
# - purvahna  : first 2/5 of daytime (Pratah + Sangava)
# - madhyahna : 3rd fifth of daytime (midday)
# - aparahna  : 4th fifth of daytime (afternoon)
# - pradosha  : first 2 night muhurtas (2/15 of night) immediately after sunset
# - nishitha  : 8th night muhurta centered around solar midnight
_TITHI_FESTIVAL_SPECS: list[tuple[int, int, str, str, str, str]] = [
    (1, 1, "Chandramaana Yugadi", "utsava", "udaya", "udaya"),
    (1, 9, "Chandramana Sri Rama Navami", "utsava", "madhyahna", "madhyahna_prefer_full_second"),
    (1, 15, "Sri Hanumajjayanti", "utsava", "udaya", "udaya"),
    (2, 3, "Akshaya Trutiya", "utsava", "purvahna", "purvahna_udaya"),
    (2, 5, "Sri Shankara Jayanti", "utsava", "madhyahna", "madhyahna_prefer_full_second"),
    (2, 14, "Sri Narasimha Jayanti", "utsava", "pradosha", "prefer_first"),
    (2, 30, "Shanishvara Jayanti", "utsava", "aparahna", "prefer_first"),
    (4, 11, "Prathama Ekadashi", "utsava", "udaya", "udaya_strict_vishnu"),
    (4, 15, "Guru Purnima", "utsava", "madhyahna", "madhyahna_prefer_full_second"),
    (5, 5, "Naagara Panchami", "utsava", "purvahna", "purvahna_udaya"),
    (5, 15, "Yajurveda Upaakarma", "utsava", "purvahna", "purvahna_udaya"),
    (5, 23, "Sri Krishna Janmashtami", "utsava", "nishitha", "prefer_first"),
    (6, 3, "Sri Svarna Gouri Vrata", "utsava", "purvahna", "udaya"),
    (6, 4, "Sri Varasiddhi Vinaayaka Vrata", "utsava", "madhyahna", "madhyahna_prefer_full_second"),
    (6, 5, "Rishi Panchami", "utsava", "madhyahna", "madhyahna_prefer_full_second"),
    (6, 12, "Vaamana Jayanti", "utsava", "madhyahna", "madhyahna_prefer_full_second"),
    (6, 14, "Ananta Chaturdashi", "utsava", "madhyahna", "madhyahna_prefer_full_second"),
    (6, 16, "Mahaalaya Paksha Aarambha", "utsava", "aparahna", "prefer_first"),
    (6, 30, "Mahaalaya Amavasya", "utsava", "aparahna", "prefer_first"),
    (7, 8, "Durga Ashtami", "utsava", "purvahna", "purvahna_udaya"),
    (7, 9, "Mahaa Navami", "utsava", "purvahna", "purvahna_udaya"),
    (7, 9, "Ayudha Pooje", "utsava", "purvahna", "purvahna_udaya"),
    (7, 10, "Vijaya Dashami", "utsava", "aparahna", "aparahna_para"),
    (7, 10, "Vijaya Dashami Utsavam", "utsava", "aparahna", "aparahna_para"),
    (7, 28, "Dhanvantri Trayodashi", "utsava", "pradosha", "prefer_first"),
    (7, 29, "Naraka Chaturdashi", "utsava", "arunodaya", "prefer_first"),
    (7, 29, "Mahaabhishekam to Sri Varasiddhi Vinaayaka Swami", "utsava", "arunodaya", "prefer_first"),
    (7, 30, "Dhanalakshmi Pooja", "utsava", "pradosha", "prefer_first"),
    (7, 30, "Deepaavali Amavasye", "utsava", "pradosha", "prefer_first"),
    (8, 1, "Bali Paadyami", "utsava", "udaya", "udaya"),
    (8, 6, "Skanda Shashti", "utsava", "madhyahna", "madhyahna_prefer_full_second"),
    (8, 12, "Utthaana Dvaadashi", "utsava", "pradosha", "prefer_first"),
    (9, 6, "Kumaara Shashti", "utsava", "madhyahna", "madhyahna_prefer_full_second"),
    (9, 13, "Sri Hanumadvrata", "utsava", "purvahna", "purvahna_udaya"),
    (10, 20, "Sri Thyagaraja Aaraadhana", "utsava", "purvahna", "purvahna_udaya"),
    (11, 5, "Sri Panchami", "utsava", "purvahna", "purvahna_udaya"),
    (11, 5, "Pratisthaapana Varshikotsava", "utsava", "purvahna", "purvahna_udaya"),
    (11, 7, "Ratha Saptami", "utsava", "arunodaya", "prefer_first"),
    (12, 30, "Yugaadi Amavasye", "utsava", "aparahna", "prefer_first"),
]


@dataclass(slots=True)
class _CandidateDay:
    gd: date
    day: DayPanchanga
    ov: float
    is_full: bool
    covers_sunrise: bool


def _kala_window(day: DayPanchanga, next_day: DayPanchanga | None, kala: str) -> tuple[float, float]:
    """Return (start_jd, end_jd) of the Dharma/Nirnaya Sindhu Kala on `day`."""
    sr = day.sunrise_jd
    ss = day.sunset_jd
    next_sr = next_day.sunrise_jd if next_day is not None else sr + 1.0
    day_len = ss - sr
    night_len = next_sr - ss

    if kala == "arunodaya":
        return (sr - 4.0 * day_len / 30.0, sr)
    if kala == "udaya":
        return (sr, sr + 1e-5)
    if kala == "purvahna":
        return (sr, sr + 0.4 * day_len)
    if kala == "madhyahna":
        return (sr + 0.4 * day_len, sr + 0.6 * day_len)
    if kala == "aparahna":
        return (sr + 0.6 * day_len, sr + 0.8 * day_len)
    if kala == "sayahna":
        return (sr + 0.8 * day_len, ss)
    if kala == "pradosha":
        return (ss, ss + 2.0 * night_len / 15.0)
    if kala == "nishitha":
        return (ss + 7.0 * night_len / 15.0, ss + 8.0 * night_len / 15.0)
    raise ValueError(f"Unknown kala: {kala}")


def _add_unique_interval(intervals: list[tuple[float, float]], start_jd: float, end_jd: float) -> None:
    if end_jd <= start_jd:
        return
    for ex_s, _ in intervals:
        if abs(start_jd - ex_s) < 1e-3:
            return
    intervals.append((start_jd, end_jd))


def _collect_tithi_intervals(
    sorted_dates: list[date],
    window_map: dict[date, DayPanchanga],
    target_lm: int | None,
    target_tithi: int,
    allow_adhika: bool = False,
) -> list[tuple[float, float, int, bool]]:
    """Collect distinct (start_jd, end_jd, lunar_month, is_adhika) intervals for a Tithi."""
    raw: list[tuple[float, float]] = []
    meta: list[tuple[float, float, int, bool]] = []

    def _push(s: float, e: float, lm: int, is_adh: bool) -> None:
        before = len(raw)
        _add_unique_interval(raw, s, e)
        if len(raw) > before:
            meta.append((s, e, lm, is_adh))

    prev_t = 30 if target_tithi == 1 else target_tithi - 1
    next_t = 1 if target_tithi == 30 else target_tithi + 1

    for i, gd in enumerate(sorted_dates):
        d = window_map[gd]
        next_d = window_map[sorted_dates[i + 1]] if i + 1 < len(sorted_dates) else None

        if (allow_adhika or not d.is_adhika_month) and (target_lm is None or d.lunar_month == target_lm):
            if d.tithi_30 == target_tithi:
                _push(d.tithi_start_jd, d.tithi_end_jd, d.lunar_month, d.is_adhika_month)
            elif d.tithi_30 == prev_t:
                if (
                    d.sunset_tithi_30 == next_t
                    and (target_lm is None or d.sunset_lunar_month == target_lm or target_tithi == 1)
                ):
                    _push(
                        d.tithi_end_jd,
                        d.sunset_tithi_start_jd,
                        d.sunset_lunar_month if target_tithi == 1 else d.lunar_month,
                        d.is_adhika_month,
                    )
                elif (
                    d.sunset_tithi_30 == prev_t
                    and next_d is not None
                    and next_d.tithi_30 == next_t
                    and (target_lm is None or next_d.lunar_month == target_lm or target_tithi != 1)
                ):
                    _push(
                        d.sunset_tithi_end_jd,
                        next_d.tithi_start_jd,
                        next_d.lunar_month if target_tithi == 1 else d.lunar_month,
                        d.is_adhika_month,
                    )

        if (allow_adhika or not d.sunset_is_adhika) and (
            target_lm is None or d.sunset_lunar_month == target_lm
        ):
            if d.sunset_tithi_30 == target_tithi:
                _push(
                    d.sunset_tithi_start_jd,
                    d.sunset_tithi_end_jd,
                    d.sunset_lunar_month,
                    d.sunset_is_adhika,
                )

    return meta


def _collect_nakshatra_intervals(
    sorted_dates: list[date],
    window_map: dict[date, DayPanchanga],
    target_lm: int,
    target_nak: int,
    paksha_filter: str = "any",  # "any" | "shukla" | "krishna" | "ashtami"
) -> list[tuple[float, float]]:
    """Collect (start_jd, end_jd) intervals of `target_nak` in Nija `target_lm`."""
    raw: list[tuple[float, float]] = []
    prev_nak = 27 if target_nak == 1 else target_nak - 1
    next_nak = 1 if target_nak == 27 else target_nak + 1

    def _matches_tithi(d: DayPanchanga) -> bool:
        if paksha_filter == "shukla":
            return d.tithi_30 <= 15
        if paksha_filter == "krishna":
            return d.tithi_30 >= 16
        if paksha_filter == "ashtami":
            return d.tithi_30 in (22, 23, 24)
        return True

    for i, gd in enumerate(sorted_dates):
        d = window_map[gd]
        if d.is_adhika_month or d.lunar_month != target_lm or not _matches_tithi(d):
            continue
        next_d = window_map[sorted_dates[i + 1]] if i + 1 < len(sorted_dates) else None
        if d.nakshatra == target_nak:
            _add_unique_interval(raw, d.nakshatra_start_jd, d.nakshatra_end_jd)
        elif (
            d.nakshatra == prev_nak
            and next_d is not None
            and not next_d.is_adhika_month
            and next_d.lunar_month == target_lm
            and next_d.nakshatra == next_nak
        ):
            _add_unique_interval(raw, d.nakshatra_end_jd, next_d.nakshatra_start_jd)

    return raw


def _pick_day_for_interval(
    sorted_dates: list[date],
    window_map: dict[date, DayPanchanga],
    t_start: float,
    t_end: float,
    kala: str,
    preference: str,
) -> date | None:
    """Select the single civil date for an astronomical [t_start, t_end] interval
    following Dharma Sindhu & Nirnaya Sindhu rules."""
    cands: list[_CandidateDay] = []
    for i, gd in enumerate(sorted_dates):
        d = window_map[gd]
        next_d = window_map[sorted_dates[i + 1]] if i + 1 < len(sorted_dates) else None
        next_sr = next_d.sunrise_jd if next_d is not None else d.sunrise_jd + 1.0
        # Include Arunodaya pre-dawn check if kala == "arunodaya"
        w_start, w_end = _kala_window(d, next_d, kala)
        eff_start = min(d.sunrise_jd, w_start)
        eff_end = max(next_sr, w_end)
        if eff_start < t_end and eff_end > t_start:
            w_len = w_end - w_start
            ov = max(0.0, min(t_end, w_end) - max(t_start, w_start))
            is_full = (ov >= w_len - 1e-6) if w_len > 0.0 else (ov > 0.0)
            covers_sunrise = t_start <= d.sunrise_jd < t_end
            cands.append(_CandidateDay(gd, d, ov, is_full, covers_sunrise))

    if not cands:
        return None

    hits = [c for c in cands if c.ov > 0.0]
    udaya_hits = [c for c in cands if c.covers_sunrise]

    if preference == "udaya":
        return udaya_hits[0].gd if udaya_hits else cands[0].gd

    if preference == "udaya_strict_vishnu":
        if len(udaya_hits) >= 2:
            # Second sunrise avoids Dashami vedha at Arunodaya
            return udaya_hits[1].gd
        if len(udaya_hits) == 1:
            return udaya_hits[0].gd
        # Kshaya Ekadashi -> observe on succeeding Dvadashi day
        return cands[-1].gd

    if preference == "purvahna_udaya":
        if len(hits) >= 2:
            d1, d2 = hits[0], hits[1]
            if not d1.covers_sunrise and d2.covers_sunrise:
                return d2.gd
            return d1.gd
        if len(hits) == 1:
            return hits[0].gd
        return udaya_hits[0].gd if udaya_hits else cands[0].gd

    if preference == "madhyahna_prefer_full_second":
        if len(hits) == 1:
            return hits[0].gd
        if len(hits) >= 2:
            d1, d2 = hits[0], hits[1]
            if d1.is_full and d2.is_full:
                return d1.gd
            if d2.is_full and not d1.is_full:
                return d2.gd
            if d1.is_full and not d2.is_full:
                return d1.gd
            return d2.gd if d2.ov > d1.ov + 1e-6 else d1.gd
        return udaya_hits[0].gd if udaya_hits else cands[0].gd

    if preference == "aparahna_para":
        if len(hits) == 1:
            return hits[0].gd
        if len(hits) >= 2:
            return hits[1].gd
        return udaya_hits[-1].gd if udaya_hits else cands[-1].gd

    # Default ("prefer_first" — Pradosha, Arunodaya, Aparahna, Nishitha):
    if len(hits) == 1:
        return hits[0].gd
    if len(hits) >= 2:
        d1, d2 = hits[0], hits[1]
        if not d1.is_full and d2.is_full:
            return d2.gd
        return d1.gd
    return udaya_hits[0].gd if udaya_hits else cands[0].gd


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
    """Compute all temple poojas, vratas, festivals, and sankramanas for (year, month)
    applying Dharma Sindhu & Nirnaya Sindhu traditions across the 3-month window."""
    prev_y, prev_m = (year - 1, 12) if month == 1 else (year, month - 1)
    next_y, next_m = (year + 1, 1) if month == 12 else (year, month + 1)

    _, prev_days = get_month_days(prev_y, prev_m, loc)
    _, month_days = get_month_days(year, month, loc)
    _, next_days = get_month_days(next_y, next_m, loc)

    window_map: dict[date, DayPanchanga] = {}
    for d in prev_days + month_days + next_days:
        window_map[d.gregorian_date] = d
    sorted_dates = sorted(window_map)
    target_dates = {d.gregorian_date for d in month_days}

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

    # 2. Dharma Sindhu & Nirnaya Sindhu Tithi festivals
    resolved_dates: dict[tuple[int, int, str], list[date]] = {}
    for lm, t30, name, cat, kala, pref in _TITHI_FESTIVAL_SPECS:
        dates_for_spec: list[date] = []
        for s_jd, e_jd, _, _ in _collect_tithi_intervals(sorted_dates, window_map, lm, t30):
            picked = _pick_day_for_interval(sorted_dates, window_map, s_jd, e_jd, kala, pref)
            if picked is not None:
                dates_for_spec.append(picked)
                if picked in target_dates:
                    _add_badge(day_badges, picked.strftime("%Y-%m-%d"), name, cat)
        resolved_dates[(lm, t30, name)] = dates_for_spec

    # Neeru Tumbo Habba: eve of Naraka Chaturdashi Abhyanga Snana
    for naraka_d in resolved_dates.get((7, 29, "Naraka Chaturdashi"), []):
        eve = naraka_d - timedelta(days=1)
        if eve in target_dates:
            _add_badge(day_badges, eve.strftime("%Y-%m-%d"), "Neeru Tumbo Habba", "utsava")

    # Varamahalakshmi Vrata: Friday on or immediately before Nija Shravana Purnima
    for s_jd, e_jd, _, _ in _collect_tithi_intervals(sorted_dates, window_map, 5, 15):
        shravana_purnima = _pick_day_for_interval(
            sorted_dates, window_map, s_jd, e_jd, "pradosha", "prefer_first"
        )
        if shravana_purnima is None:
            continue
        for offset in range(7):
            cand = shravana_purnima - timedelta(days=offset)
            cd = window_map.get(cand)
            if cd and cd.weekday == 4 and not cd.is_adhika_month and cd.lunar_month == 5 and cd.tithi_30 <= 15:
                if cand in target_dates:
                    _add_badge(day_badges, cand.strftime("%Y-%m-%d"), "Varamahalakshmi Vrata", "utsava")
                break

    # Vaikuntha Ekadashi: Shukla Ekadashi falling inside Dhanurmaasa (solar_month == 9)
    for lm_i in range(1, 13):
        for s_jd, e_jd, _, _ in _collect_tithi_intervals(sorted_dates, window_map, lm_i, 11):
            ek_d = _pick_day_for_interval(
                sorted_dates, window_map, s_jd, e_jd, "udaya", "udaya_strict_vishnu"
            )
            if ek_d is not None and ek_d in target_dates and window_map[ek_d].solar_month == 9:
                _add_badge(day_badges, ek_d.strftime("%Y-%m-%d"), "Vaikuntha Ekaadashi", "utsava")

    # Multi-day spans anchored to Dharma/Nirnaya Sindhu start & end dates
    vinayaka_dates = resolved_dates.get((6, 4, "Sri Varasiddhi Vinaayaka Vrata"), [])
    ananta_dates = resolved_dates.get((6, 14, "Ananta Chaturdashi"), [])
    for vd in vinayaka_dates:
        matching_ananta = [ad for ad in ananta_dates if 7 <= (ad - vd).days <= 14]
        end_d = min(matching_ananta) if matching_ananta else (vd + timedelta(days=10))
        cur = vd
        sundays_before_ananta: list[date] = []
        while cur <= end_d:
            if cur in target_dates:
                _add_badge(day_badges, cur.strftime("%Y-%m-%d"), "Sri Ganeshotsavam", "span")
            if cur < end_d and cur.weekday() == 6:
                sundays_before_ananta.append(cur)
            cur += timedelta(days=1)
        if sundays_before_ananta:
            strict_between = [s for s in sundays_before_ananta if s > vd]
            homa_day = strict_between[-1] if strict_between else sundays_before_ananta[-1]
            if homa_day in target_dates:
                _add_badge(
                    day_badges,
                    homa_day.strftime("%Y-%m-%d"),
                    "Mahaganapati Sahasra Modaka Homa",
                    "utsava",
                )

    prathama_dates: list[date] = []
    for s_jd, e_jd, _, _ in _collect_tithi_intervals(sorted_dates, window_map, 7, 1):
        p1 = _pick_day_for_interval(sorted_dates, window_map, s_jd, e_jd, "udaya", "udaya")
        if p1 is not None:
            prathama_dates.append(p1)
    navami_dates = resolved_dates.get((7, 9, "Mahaa Navami"), [])
    for p1 in prathama_dates:
        matching_nav = [nd for nd in navami_dates if 7 <= (nd - p1).days <= 11]
        end_n = min(matching_nav) if matching_nav else (p1 + timedelta(days=8))
        cur = p1
        while cur <= end_n:
            if cur in target_dates:
                _add_badge(day_badges, cur.strftime("%Y-%m-%d"), "Sharannavaraatri Utsavam", "span")
            cur += timedelta(days=1)

    # 3. Nakshatra-based Dharma Sindhu / Nirnaya Sindhu observances
    nak_specs: list[tuple[int, int, str, str, str, str]] = [
        (1, 6, "any", "Sri Ramanuja Jayanti", "purvahna", "purvahna_udaya"),
        (4, 27, "krishna", "Chamundeshwari Janmotsava", "purvahna", "purvahna_udaya"),
        (5, 22, "shukla", "Rig Upaakarma", "purvahna", "purvahna_udaya"),
        (5, 4, "ashtami", "Sri Krishna Jayanti", "madhyahna", "madhyahna_prefer_full_second"),
        (6, 13, "shukla", "Saamaveda Upaakarma", "purvahna", "purvahna_udaya"),
        (7, 19, "shukla", "Sarasvati Pooje", "purvahna", "purvahna_udaya"),
    ]
    for lm, nak, p_filter, name, kala, pref in nak_specs:
        for s_jd, e_jd in _collect_nakshatra_intervals(sorted_dates, window_map, lm, nak, p_filter):
            picked = _pick_day_for_interval(sorted_dates, window_map, s_jd, e_jd, kala, pref)
            if picked is not None and picked in target_dates:
                _add_badge(day_badges, picked.strftime("%Y-%m-%d"), name, "utsava")

    # 4. Mahaa Shivaraatri (Magha Krishna Chaturdashi at Nishitha) & All Maasa Shivaraatris
    for s_jd, e_jd, s_lm, s_adh in _collect_tithi_intervals(
        sorted_dates, window_map, None, 29, allow_adhika=True
    ):
        picked = _pick_day_for_interval(sorted_dates, window_map, s_jd, e_jd, "nishitha", "prefer_first")
        if picked is not None and picked in target_dates:
            label = "Mahaa Shivaraatri" if (not s_adh and s_lm == 11) else "Maasa Shivaraatri"
            _add_badge(day_badges, picked.strftime("%Y-%m-%d"), label, "shivaratri")

    # 5. Solar / Sankramana & Weekday Vrata observances across target month
    for idx_w, gd in enumerate(sorted_dates):
        if gd.year != year or gd.month != month:
            continue
        d = window_map[gd]
        next_d = window_map[sorted_dates[idx_w + 1]] if idx_w + 1 < len(sorted_dates) else None
        ds = gd.strftime("%Y-%m-%d")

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

        if not d.is_adhika_month:
            if d.lunar_month == 5:
                if d.weekday == 0:
                    _add_badge(day_badges, ds, "Shraavana Somavaara", "weekday")
                elif d.weekday == 5:
                    _add_badge(day_badges, ds, "Shraavana Shanivaara", "weekday")

            if d.lunar_month == 8 and d.weekday == 0:
                _add_badge(day_badges, ds, "Kaartika Somavaara", "weekday")
                next_mon = window_map.get(gd + timedelta(days=7))
                if next_mon is None or next_mon.lunar_month != 8 or next_mon.is_adhika_month:
                    _add_badge(day_badges, ds, "Kone Kaartika Somavaara", "utsava")

    # 6. Build chronological highlights summary (grouping continuous spans)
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


# Canonical ordered list of selectable festival/observance days matching get_month_observances() badges
FESTIVAL_CATALOG: list[dict[str, str]] = [
    {"key": "chandramaana_yugadi", "label": "Chandramaana Yugadi"},
    {"key": "chandramana_sri_rama_navami", "label": "Chandramana Sri Rama Navami"},
    {"key": "sri_ramanuja_jayanti", "label": "Sri Ramanuja Jayanti"},
    {"key": "sri_hanumajjayanti", "label": "Sri Hanumajjayanti"},
    {"key": "soura_yugadi", "label": "Soura Yugadi"},
    {"key": "akshaya_trutiya", "label": "Akshaya Trutiya"},
    {"key": "sri_shankara_jayanti", "label": "Sri Shankara Jayanti"},
    {"key": "sri_narasimha_jayanti", "label": "Sri Narasimha Jayanti"},
    {"key": "shanishvara_jayanti", "label": "Shanishvara Jayanti"},
    {"key": "dakshinaayana_punyakaala", "label": "Dakshinaayana Punyakaala"},
    {"key": "prathama_ekadashi", "label": "Prathama Ekadashi"},
    {"key": "guru_purnima", "label": "Guru Purnima"},
    {"key": "chamundeshwari_janmotsava", "label": "Chamundeshwari Janmotsava"},
    {"key": "naagara_panchami", "label": "Naagara Panchami"},
    {"key": "varamahalakshmi_vrata", "label": "Varamahalakshmi Vrata"},
    {"key": "shraavana_somavaara", "label": "Shraavana Somavaara"},
    {"key": "shraavana_shanivaara", "label": "Shraavana Shanivaara"},
    {"key": "rig_upaakarma", "label": "Rig Upaakarma"},
    {"key": "yajurveda_upaakarma", "label": "Yajurveda Upaakarma"},
    {"key": "sri_krishna_janmashtami", "label": "Sri Krishna Janmashtami"},
    {"key": "sri_krishna_jayanti", "label": "Sri Krishna Jayanti"},
    {"key": "saamaveda_upaakarma", "label": "Saamaveda Upaakarma"},
    {"key": "sri_svarna_gouri_vrata", "label": "Sri Svarna Gouri Vrata"},
    {"key": "sri_varasiddhi_vinaayaka_vrata", "label": "Sri Varasiddhi Vinaayaka Vrata"},
    {"key": "rishi_panchami", "label": "Rishi Panchami"},
    {"key": "vaamana_jayanti", "label": "Vaamana Jayanti"},
    {"key": "ananta_chaturdashi", "label": "Ananta Chaturdashi"},
    {"key": "sri_ganeshotsavam", "label": "Sri Ganeshotsavam"},
    {"key": "mahaganapati_sahasra_modaka_homa", "label": "Mahaganapati Sahasra Modaka Homa"},
    {"key": "mahaalaya_paksha_aarambha", "label": "Mahaalaya Paksha Aarambha"},
    {"key": "mahaalaya_amavasya", "label": "Mahaalaya Amavasya"},
    {"key": "sharannavaraatri_utsavam", "label": "Sharannavaraatri Utsavam"},
    {"key": "sarasvati_pooje", "label": "Sarasvati Pooje"},
    {"key": "durga_ashtami", "label": "Durga Ashtami"},
    {"key": "mahaa_navami", "label": "Mahaa Navami"},
    {"key": "ayudha_pooje", "label": "Ayudha Pooje"},
    {"key": "vijaya_dashami", "label": "Vijaya Dashami"},
    {"key": "vijaya_dashami_utsavam", "label": "Vijaya Dashami Utsavam"},
    {"key": "dhanvantri_trayodashi", "label": "Dhanvantri Trayodashi"},
    {"key": "neeru_tumbo_habba", "label": "Neeru Tumbo Habba"},
    {"key": "naraka_chaturdashi", "label": "Naraka Chaturdashi"},
    {"key": "mahaabhishekam_vinayaka", "label": "Mahaabhishekam to Sri Varasiddhi Vinaayaka Swami"},
    {"key": "dhanalakshmi_pooja", "label": "Dhanalakshmi Pooja"},
    {"key": "deepaavali_amavasye", "label": "Deepaavali Amavasye"},
    {"key": "bali_paadyami", "label": "Bali Paadyami"},
    {"key": "kaartika_somavaara", "label": "Kaartika Somavaara"},
    {"key": "kone_kaartika_somavaara", "label": "Kone Kaartika Somavaara"},
    {"key": "skanda_shashti", "label": "Skanda Shashti"},
    {"key": "utthaana_dvaadashi", "label": "Utthaana Dvaadashi"},
    {"key": "kumaara_shashti", "label": "Kumaara Shashti"},
    {"key": "dhanurmaasa_praarambha", "label": "Dhanurmaasa Praarambha"},
    {"key": "dhanurmaasa", "label": "Dhanurmaasa"},
    {"key": "vaikuntha_ekaadashi", "label": "Vaikuntha Ekaadashi"},
    {"key": "sri_hanumadvrata", "label": "Sri Hanumadvrata"},
    {"key": "dhanurmaasa_poojaa_samaapti", "label": "Dhanurmaasa Poojaa Samaapti"},
    {"key": "bhogi_habba", "label": "Bhogi Habba"},
    {"key": "makara_sankramana", "label": "Makara Sankramana"},
    {"key": "uttaraayana_punyakaala", "label": "Uttaraayana Punyakaala"},
    {"key": "sri_thyagaraja_aaraadhana", "label": "Sri Thyagaraja Aaraadhana"},
    {"key": "sri_panchami", "label": "Sri Panchami"},
    {"key": "pratisthaapana_varshikotsava", "label": "Pratisthaapana Varshikotsava"},
    {"key": "ratha_saptami", "label": "Ratha Saptami"},
    {"key": "mahaa_shivaraatri", "label": "Mahaa Shivaraatri"},
    {"key": "maasa_shivaraatri", "label": "Maasa Shivaraatri"},
    {"key": "yugaadi_amavasye", "label": "Yugaadi Amavasye"},
    {"key": "mesha_sankramana", "label": "Mesha Sankramana"},
    {"key": "vrishabha_sankramana", "label": "Vrishabha Sankramana"},
    {"key": "mithuna_sankramana", "label": "Mithuna Sankramana"},
    {"key": "karkataka_sankramana", "label": "Karkataka Sankramana"},
    {"key": "simha_sankramana", "label": "Simha Sankramana"},
    {"key": "kanya_sankramana", "label": "Kanya Sankramana"},
    {"key": "tula_sankramana", "label": "Tula Sankramana"},
    {"key": "vrischika_sankramana", "label": "Vrischika Sankramana"},
    {"key": "dhanu_sankramana", "label": "Dhanu Sankramana"},
    {"key": "kumbha_sankramana", "label": "Kumbha Sankramana"},
    {"key": "meena_sankramana", "label": "Meena Sankramana"},
]

FESTIVAL_BY_KEY: dict[str, str] = {item["key"]: item["label"] for item in FESTIVAL_CATALOG}
FESTIVAL_BY_LOWER_NAME: dict[str, str] = {
    item["label"].lower(): item["key"] for item in FESTIVAL_CATALOG
}


def resolve_festival_key(raw: str | None) -> str:
    """Resolve either a canonical festival_key or a festival display name to its key."""
    s = str(raw or "").strip()
    if not s:
        return ""
    low = s.lower()
    if low in FESTIVAL_BY_KEY:
        return low
    if low in FESTIVAL_BY_LOWER_NAME:
        return FESTIVAL_BY_LOWER_NAME[low]
    slug = low.replace(" ", "_").replace("-", "_")
    if slug in FESTIVAL_BY_KEY:
        return slug
    return ""


def get_festival_label(festival_key: str) -> str:
    resolved = resolve_festival_key(festival_key)
    return FESTIVAL_BY_KEY.get(resolved, festival_key)


@lru_cache(maxsize=256)
def _cached_month_day_badges(
    year: int,
    month: int,
    city: str,
    latitude: float,
    longitude: float,
    elevation: float,
    timezone: str,
    ayanamsa: str,
    solar_rule: str,
) -> dict[str, list[str]]:
    loc = TempleLocation(
        city=city,
        latitude=latitude,
        longitude=longitude,
        elevation=elevation,
        timezone=timezone,
        ayanamsa=ayanamsa,
        solar_rule=solar_rule,
    )
    obs = get_month_observances(year, month, loc, lang="en")
    return {
        ds: [b["name"] for b in badges]
        for ds, badges in obs["day_badges"].items()
    }


def resolve_festival_dates_for_month(
    festival_key_or_name: str,
    year: int,
    month: int,
    loc: TempleLocation,
) -> list[str]:
    """Return sorted yyyy-MM-dd dates in (year, month) for the selected festival,
    calculated using the exact Dharma Sindhu / Nirnaya Sindhu Panchanga Explorer engine."""
    key = resolve_festival_key(festival_key_or_name)
    if not key:
        return []
    target_name = FESTIVAL_BY_KEY[key]
    day_badges = _cached_month_day_badges(
        year,
        month,
        loc.city,
        loc.latitude,
        loc.longitude,
        loc.elevation,
        loc.timezone,
        loc.ayanamsa,
        loc.solar_rule,
    )
    return sorted(ds for ds, names in day_badges.items() if target_name in names)
