"""Ontikoppal (Amavasyanta) Panchanga, Sauramana Solar & Gregorian calculation engine.

Uses Swiss Ephemeris (pyswisseph) with Lahiri/Chitrapaksha (configurable) sidereal
coordinates, exact local Sunrise (Hindu disc-center) and Moonrise times for the
configured temple latitude/longitude/elevation/timezone.
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from functools import lru_cache
import threading
from typing import Any
from zoneinfo import ZoneInfo

import swisseph as swe

from app.i18n import (
    label_gregorian_month,
    label_lunar_month,
    label_nakshatra,
    label_paksha,
    label_solar_month,
    label_tithi,
    label_weekday,
)

AYANAMSA_MAP = {
    "lahiri": swe.SIDM_LAHIRI,
    "raman": swe.SIDM_RAMAN,
    "krishnamurti": swe.SIDM_KRISHNAMURTI,
}

# 45-minute threshold around sunrise/moonrise to flag borderline transitions for admin review
BOUNDARY_MINUTES = 45.0

_UTC_TZ = ZoneInfo("UTC")
_SWE_LOCK = threading.RLock()
_CALC_FLAGS = swe.FLG_SIDEREAL | swe.FLG_SPEED


@dataclass(frozen=True, slots=True)
class TempleLocation:
    city: str = "Mysuru (Ontikoppal Panchanga)"
    latitude: float = 12.2958
    longitude: float = 76.6394
    elevation: float = 760.0
    timezone: str = "Asia/Kolkata"
    ayanamsa: str = "lahiri"
    solar_rule: str = "sunset"  # "sunset" | "sunrise" | "midnight"


@dataclass(slots=True)
class DayPanchanga:
    gregorian_date: date
    weekday: int
    sunrise_jd: float
    sunset_jd: float
    moonrise_jd: float | None
    sunrise_ist: str
    sunset_ist: str
    moonrise_ist: str | None
    # At sunrise:
    tithi_30: int
    paksha: str
    tithi_15: int
    tithi_start_jd: float
    tithi_end_jd: float
    nakshatra: int
    nakshatra_start_jd: float
    nakshatra_end_jd: float
    lunar_month: int
    is_adhika_month: bool
    # Solar (Sauramana):
    solar_month: int
    solar_tedi: int
    solar_boundary_note: str | None = None
    # Before moonrise (for Sankashta Hara Chaturthi):
    moonrise_tithi_30: int | None = None
    moonrise_paksha: str | None = None
    moonrise_tithi_15: int | None = None
    moonrise_tithi_start_jd: float | None = None
    moonrise_tithi_end_jd: float | None = None
    moonrise_lunar_month: int | None = None
    moonrise_is_adhika: bool = False


@dataclass(slots=True)
class DateOption:
    date_str: str  # yyyy-MM-dd
    label: str
    details: str


@dataclass(slots=True)
class ComputedOccurrence:
    occurrence_key: str
    date_str: str | None  # yyyy-MM-dd
    has_doubt: bool = False
    doubt_reason: str = ""
    options: list[DateOption] = field(default_factory=list)
    panchanga_details: str = ""
    rule_summary: str = ""
    is_skipped: bool = False


def _set_ayanamsa(ayanamsa: str) -> None:
    sidm = AYANAMSA_MAP.get(ayanamsa.lower(), swe.SIDM_LAHIRI)
    swe.set_sid_mode(sidm)


def _dt_to_jd(dt: datetime) -> float:
    dt_utc = dt.astimezone(_UTC_TZ)
    hour = (
        dt_utc.hour
        + dt_utc.minute / 60.0
        + dt_utc.second / 3600.0
        + dt_utc.microsecond / 3_600_000_000.0
    )
    return swe.julday(dt_utc.year, dt_utc.month, dt_utc.day, hour)


def _jd_to_local_dt(jd: float, tz: ZoneInfo | str) -> datetime:
    tz_obj = tz if isinstance(tz, ZoneInfo) else ZoneInfo(tz)
    y, m, d, h_float = swe.revjul(jd)
    total_seconds = int(round(h_float * 3600.0))
    base = datetime(y, m, d, 0, 0, 0, tzinfo=_UTC_TZ) + timedelta(seconds=total_seconds)
    return base.astimezone(tz_obj)


def _fmt_jd_time(jd: float | None, tz: ZoneInfo | str) -> str | None:
    if jd is None:
        return None
    return _jd_to_local_dt(jd, tz).strftime("%Y-%m-%d %H:%M")


def _fmt_jd_hhmm(jd: float | None, tz: ZoneInfo | str) -> str | None:
    if jd is None:
        return None
    return _jd_to_local_dt(jd, tz).strftime("%H:%M")


def _sun_lon_and_speed(jd: float) -> tuple[float, float]:
    res, _ = swe.calc_ut(jd, swe.SUN, _CALC_FLAGS)
    return res[0] % 360.0, res[3]


def _moon_lon_and_speed(jd: float) -> tuple[float, float]:
    res, _ = swe.calc_ut(jd, swe.MOON, _CALC_FLAGS)
    return res[0] % 360.0, res[3]


def _sun_sidereal_lon(jd: float) -> float:
    res, _ = swe.calc_ut(jd, swe.SUN, swe.FLG_SIDEREAL)
    return res[0] % 360.0


def _moon_sidereal_lon(jd: float) -> float:
    res, _ = swe.calc_ut(jd, swe.MOON, swe.FLG_SIDEREAL)
    return res[0] % 360.0


def _tithi_angle(jd: float) -> float:
    return (_moon_sidereal_lon(jd) - _sun_sidereal_lon(jd)) % 360.0


def _tithi_angle_and_speed(jd: float) -> tuple[float, float]:
    m_lon, m_spd = _moon_lon_and_speed(jd)
    s_lon, s_spd = _sun_lon_and_speed(jd)
    return (m_lon - s_lon) % 360.0, m_spd - s_spd


def _signed_angle_diff(angle: float, target: float) -> float:
    return ((angle - target + 180.0) % 360.0) - 180.0


def _find_crossing_newton(eval_fn, jd_guess: float, target_deg: float) -> float:
    """Fast Newton-Raphson root finder using angular velocity (~1-3 calls to < 1.5s precision)."""
    cur = jd_guess
    for _ in range(8):
        ang, spd = eval_fn(cur)
        err = _signed_angle_diff(ang, target_deg)
        if abs(err) < 0.0002 or abs(spd) < 1e-6:
            break
        cur -= err / spd
    return cur


def _find_tithi_bounds(jd: float, tithi_30: int, known_start: float | None = None) -> tuple[float, float]:
    """Find exact start and end Julian Days for the tithi active around jd."""
    start_deg = ((tithi_30 - 1) * 12.0) % 360.0
    end_deg = (tithi_30 * 12.0) % 360.0
    t_start = known_start if known_start is not None else _find_crossing_newton(_tithi_angle_and_speed, jd, start_deg)
    t_end = _find_crossing_newton(_tithi_angle_and_speed, jd, end_deg)
    return t_start, t_end


def _find_nakshatra_bounds(jd: float, nakshatra: int, known_start: float | None = None) -> tuple[float, float]:
    """Find exact start and end Julian Days for the nakshatra active around jd."""
    span = 360.0 / 27.0
    start_deg = ((nakshatra - 1) * span) % 360.0
    end_deg = (nakshatra * span) % 360.0
    n_start = known_start if known_start is not None else _find_crossing_newton(_moon_lon_and_speed, jd, start_deg)
    n_end = _find_crossing_newton(_moon_lon_and_speed, jd, end_deg)
    return n_start, n_end


def _calc_sunrise_sunset_moonrise(
    d: date, loc: TempleLocation, tz: ZoneInfo | None = None
) -> tuple[float, float, float | None]:
    tz_obj = tz or ZoneInfo(loc.timezone)
    local_midnight = datetime(d.year, d.month, d.day, 0, 0, 0, tzinfo=tz_obj)
    jd_mid = _dt_to_jd(local_midnight)
    geopos = (loc.longitude, loc.latitude, loc.elevation)

    sunrise_flags = swe.CALC_RISE | swe.BIT_DISC_CENTER | swe.BIT_NO_REFRACTION
    sunset_flags = swe.CALC_SET | swe.BIT_DISC_CENTER | swe.BIT_NO_REFRACTION

    res_sr, vals_sr = swe.rise_trans(jd_mid, swe.SUN, sunrise_flags, geopos)
    sunrise_jd = vals_sr[0] if res_sr == 0 else jd_mid + 0.25

    res_ss, vals_ss = swe.rise_trans(jd_mid, swe.SUN, sunset_flags, geopos)
    sunset_jd = vals_ss[0] if res_ss == 0 else jd_mid + 0.75

    res_mr, vals_mr = swe.rise_trans(jd_mid, swe.MOON, swe.CALC_RISE, geopos)
    moonrise_jd = vals_mr[0] if (res_mr == 0 and jd_mid <= vals_mr[0] < jd_mid + 1.0) else None

    return sunrise_jd, sunset_jd, moonrise_jd


def _compute_new_moons(jd_start: float, jd_end: float) -> list[float]:
    """Find all New Moon (Amavasya end) Julian Days within [jd_start, jd_end] via phase jump + Newton."""
    new_moons: list[float] = []
    ang, spd = _tithi_angle_and_speed(jd_start)
    days_to_nm = (360.0 - ang) / max(spd, 11.5)
    nm_jd = _find_crossing_newton(_tithi_angle_and_speed, jd_start + days_to_nm, 0.0)
    if nm_jd < jd_start:
        nm_jd = _find_crossing_newton(_tithi_angle_and_speed, nm_jd + 29.53059, 0.0)
    while nm_jd <= jd_end:
        new_moons.append(nm_jd)
        nm_jd = _find_crossing_newton(_tithi_angle_and_speed, nm_jd + 29.53059, 0.0)
    return new_moons


def _build_lunar_cycles(jd_start: float, jd_end: float, ayanamsa: str) -> tuple[list[float], list[dict[str, Any]]]:
    _set_ayanamsa(ayanamsa)
    nms = _compute_new_moons(jd_start, jd_end)
    cycles: list[dict[str, Any]] = []
    starts: list[float] = []
    for i in range(len(nms) - 1):
        s_jd, e_jd = nms[i], nms[i + 1]
        rashi_start = int(_sun_sidereal_lon(s_jd) // 30.0)
        rashi_end = int(_sun_sidereal_lon(e_jd) // 30.0)
        is_adhika = rashi_start == rashi_end
        lunar_month = ((rashi_end + 1) % 12) + 1 if is_adhika else rashi_end + 1
        starts.append(s_jd)
        cycles.append({
            "start_jd": s_jd,
            "end_jd": e_jd,
            "lunar_month": lunar_month,
            "is_adhika": is_adhika,
            "kshaya": ((rashi_end - rashi_start) % 12) == 2,
        })
    return starts, cycles


def _compute_sankrantis(
    start_date: date, end_date: date, loc: TempleLocation, tz: ZoneInfo
) -> tuple[list[date], list[dict[str, Any]]]:
    _set_ayanamsa(loc.ayanamsa)
    jd_start = _dt_to_jd(datetime(start_date.year, start_date.month, start_date.day, tzinfo=tz))
    jd_end = _dt_to_jd(datetime(end_date.year, end_date.month, end_date.day, tzinfo=tz))

    sankrantis: list[dict[str, Any]] = []
    tedi_1_dates: list[date] = []

    lon, spd = _sun_lon_and_speed(jd_start)
    next_rashi = (int(lon // 30.0) + 1) % 12
    target_deg = next_rashi * 30.0
    days_to_sk = ((target_deg - lon) % 360.0) / max(spd, 0.94)
    sk_jd = _find_crossing_newton(_sun_lon_and_speed, jd_start + days_to_sk, target_deg)

    while sk_jd <= jd_end:
        local_dt = _jd_to_local_dt(sk_jd, tz)
        s_date = local_dt.date()
        sr_jd, ss_jd, _ = _calc_sunrise_sunset_moonrise(s_date, loc, tz)

        if loc.solar_rule == "sunrise":
            tedi_1 = s_date if sk_jd <= sr_jd else s_date + timedelta(days=1)
        elif loc.solar_rule == "midnight":
            tedi_1 = s_date
        else:
            tedi_1 = s_date if sk_jd <= ss_jd else s_date + timedelta(days=1)

        boundary_note = None
        if sr_jd < sk_jd <= ss_jd:
            boundary_note = (
                f"Sankranti at {local_dt.strftime('%Y-%m-%d %H:%M')} (between sunrise & sunset)"
            )

        tedi_1_dates.append(tedi_1)
        sankrantis.append({
            "sankranti_jd": sk_jd,
            "solar_month": next_rashi + 1,
            "tedi_1_date": tedi_1,
            "boundary_note": boundary_note,
        })

        next_rashi = (next_rashi + 1) % 12
        target_deg = next_rashi * 30.0
        sk_jd = _find_crossing_newton(_sun_lon_and_speed, sk_jd + 30.4368, target_deg)

    return tedi_1_dates, sankrantis


def _lookup_lunar_cycle(
    jd: float, cycle_starts: list[float], cycles: list[dict[str, Any]]
) -> tuple[int, bool]:
    if not cycles:
        return 1, False
    idx = bisect_right(cycle_starts, jd) - 1
    if idx < 0:
        idx = 0
    elif idx >= len(cycles):
        idx = len(cycles) - 1
    c = cycles[idx]
    return c["lunar_month"], c["is_adhika"]


def _decode_tithi(tithi_30: int) -> tuple[str, int]:
    if tithi_30 <= 15:
        return "shukla", tithi_30
    return "krishna", tithi_30 - 15


def encode_tithi(paksha: str, tithi_15: int) -> int:
    if paksha == "shukla":
        return tithi_15
    return 15 + tithi_15


@lru_cache(maxsize=128)
def compute_month_days_cached(
    year: int,
    month: int,
    latitude: float,
    longitude: float,
    elevation: float,
    timezone: str,
    ayanamsa: str,
    solar_rule: str,
) -> tuple[DayPanchanga, ...]:
    """Compute DayPanchanga for every day in month plus 2 padding days on each side."""
    loc = TempleLocation(
        latitude=latitude,
        longitude=longitude,
        elevation=elevation,
        timezone=timezone,
        ayanamsa=ayanamsa,
        solar_rule=solar_rule,
    )
    first_day = date(year, month, 1)
    next_first = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    last_day = next_first - timedelta(days=1)

    pad_start = first_day - timedelta(days=2)
    pad_end = last_day + timedelta(days=2)

    tz = ZoneInfo(loc.timezone)
    jd_range_start = _dt_to_jd(datetime(pad_start.year, pad_start.month, pad_start.day, tzinfo=tz) - timedelta(days=45))
    jd_range_end = _dt_to_jd(datetime(pad_end.year, pad_end.month, pad_end.day, tzinfo=tz) + timedelta(days=45))

    results: list[DayPanchanga] = []
    with _SWE_LOCK:
        _set_ayanamsa(loc.ayanamsa)
        cycle_starts, cycles = _build_lunar_cycles(jd_range_start, jd_range_end, loc.ayanamsa)
        tedi_1_dates, sankrantis = _compute_sankrantis(
            pad_start - timedelta(days=40), pad_end + timedelta(days=40), loc, tz
        )

        # Boundary reuse caches across consecutive days / sunrise-to-moonrise
        prev_t: tuple[float, float, int] | None = None
        prev_n: tuple[float, float, int] | None = None

        cur_date = pad_start
        while cur_date <= pad_end:
            sr_jd, ss_jd, mr_jd = _calc_sunrise_sunset_moonrise(cur_date, loc, tz)

            # Sunrise Tithi (reuse cached bounds when sunrise falls within the same tithi)
            if prev_t is not None and prev_t[0] <= sr_jd < prev_t[1]:
                t_start, t_end, tithi_30 = prev_t
            else:
                t_ang = _tithi_angle(sr_jd)
                tithi_30 = min(30, int(t_ang // 12.0) + 1)
                known_ts = prev_t[1] if (prev_t is not None and _is_prev_tithi(prev_t[2], tithi_30)) else None
                t_start, t_end = _find_tithi_bounds(sr_jd, tithi_30, known_start=known_ts)
                prev_t = (t_start, t_end, tithi_30)
            paksha, tithi_15 = _decode_tithi(tithi_30)

            # Sunrise Nakshatra (reuse cached bounds when sunrise falls within the same nakshatra)
            if prev_n is not None and prev_n[0] <= sr_jd < prev_n[1]:
                n_start, n_end, nak = prev_n
            else:
                m_lon = _moon_sidereal_lon(sr_jd)
                nak = min(27, int(m_lon // (360.0 / 27.0)) + 1)
                known_ns = prev_n[1] if (prev_n is not None and _is_prev_nakshatra(prev_n[2], nak)) else None
                n_start, n_end = _find_nakshatra_bounds(sr_jd, nak, known_start=known_ns)
                prev_n = (n_start, n_end, nak)

            lunar_month, is_adhika = _lookup_lunar_cycle(sr_jd, cycle_starts, cycles)

            # Solar month & Tedi via binary search O(log K)
            sk_idx = bisect_right(tedi_1_dates, cur_date) - 1
            active_sk = sankrantis[sk_idx] if sk_idx >= 0 else None
            solar_month = active_sk["solar_month"] if active_sk else 1
            solar_tedi = (cur_date - active_sk["tedi_1_date"]).days + 1 if active_sk else 1
            solar_note = active_sk["boundary_note"] if active_sk and solar_tedi == 1 else None

            # Before Moonrise (1 minute before moonrise for Sankashta Hara Chaturthi)
            mr_tithi_30 = None
            mr_paksha = None
            mr_tithi_15 = None
            mr_t_start = None
            mr_t_end = None
            mr_lunar_month = None
            mr_is_adhika = False
            if mr_jd is not None:
                eval_jd = mr_jd - (1.0 / 1440.0)
                if prev_t is not None and prev_t[0] <= eval_jd < prev_t[1]:
                    mr_t_start, mr_t_end, mr_tithi_30 = prev_t
                else:
                    mr_ang = _tithi_angle(eval_jd)
                    mr_tithi_30 = min(30, int(mr_ang // 12.0) + 1)
                    known_ts = prev_t[1] if (prev_t is not None and _is_prev_tithi(prev_t[2], mr_tithi_30)) else None
                    mr_t_start, mr_t_end = _find_tithi_bounds(eval_jd, mr_tithi_30, known_start=known_ts)
                    prev_t = (mr_t_start, mr_t_end, mr_tithi_30)
                mr_paksha, mr_tithi_15 = _decode_tithi(mr_tithi_30)
                mr_lunar_month, mr_is_adhika = _lookup_lunar_cycle(eval_jd, cycle_starts, cycles)

            results.append(
                DayPanchanga(
                    gregorian_date=cur_date,
                    weekday=cur_date.weekday(),
                    sunrise_jd=sr_jd,
                    sunset_jd=ss_jd,
                    moonrise_jd=mr_jd,
                    sunrise_ist=_fmt_jd_hhmm(sr_jd, tz) or "",
                    sunset_ist=_fmt_jd_hhmm(ss_jd, tz) or "",
                    moonrise_ist=_fmt_jd_hhmm(mr_jd, tz),
                    tithi_30=tithi_30,
                    paksha=paksha,
                    tithi_15=tithi_15,
                    tithi_start_jd=t_start,
                    tithi_end_jd=t_end,
                    nakshatra=nak,
                    nakshatra_start_jd=n_start,
                    nakshatra_end_jd=n_end,
                    lunar_month=lunar_month,
                    is_adhika_month=is_adhika,
                    solar_month=solar_month,
                    solar_tedi=solar_tedi,
                    solar_boundary_note=solar_note,
                    moonrise_tithi_30=mr_tithi_30,
                    moonrise_paksha=mr_paksha,
                    moonrise_tithi_15=mr_tithi_15,
                    moonrise_tithi_start_jd=mr_t_start,
                    moonrise_tithi_end_jd=mr_t_end,
                    moonrise_lunar_month=mr_lunar_month,
                    moonrise_is_adhika=mr_is_adhika,
                )
            )
            cur_date += timedelta(days=1)

    return tuple(results)


def get_month_days(year: int, month: int, loc: TempleLocation) -> tuple[list[DayPanchanga], list[DayPanchanga]]:
    """Return (all_padded_days, target_month_days)."""
    all_days = list(
        compute_month_days_cached(
            year,
            month,
            round(loc.latitude, 6),
            round(loc.longitude, 6),
            round(loc.elevation, 2),
            loc.timezone,
            loc.ayanamsa,
            loc.solar_rule,
        )
    )
    target_days = [d for d in all_days if d.gregorian_date.year == year and d.gregorian_date.month == month]
    return all_days, target_days


def format_day_panchanga(day: DayPanchanga, loc: TempleLocation, lang: str = "en") -> str:
    adhika_prefix = "Adhika " if day.is_adhika_month else ""
    lm = f"{adhika_prefix}{label_lunar_month(day.lunar_month, lang)}"
    pk = label_paksha(day.paksha, lang)
    ti = label_tithi(day.paksha, day.tithi_15, lang)
    nk = label_nakshatra(day.nakshatra, lang)
    sm = label_solar_month(day.solar_month, lang)
    wd = label_weekday(day.weekday, lang)
    t_end_str = _fmt_jd_time(day.tithi_end_jd, loc.timezone)
    n_end_str = _fmt_jd_time(day.nakshatra_end_jd, loc.timezone)
    return (
        f"{wd} | {lm} {pk} {ti} (ends {t_end_str}) | "
        f"{nk} (ends {n_end_str}) | {sm} Tedi {day.solar_tedi} | Sunrise {day.sunrise_ist}"
    )


def summarize_rule(rule: dict[str, Any], lang: str = "en") -> str:
    """Human-readable summary of a devotee's pooja schedule rule."""
    cal = rule.get("calendar_type", "gregorian_date")
    freq = rule.get("frequency", "yearly")
    scope = rule.get("month_scope", "all")

    def month_scope_label() -> str:
        if scope == "lunar" and rule.get("lunar_month"):
            return label_lunar_month(int(rule["lunar_month"]), lang)
        if scope == "solar" and rule.get("solar_month"):
            return label_solar_month(int(rule["solar_month"]), lang)
        if scope == "gregorian" and rule.get("gregorian_month"):
            return label_gregorian_month(int(rule["gregorian_month"]), lang)
        return "Every Month"

    if cal == "gregorian_date":
        day = rule.get("gregorian_day", 1)
        if freq == "monthly":
            return f"Monthly on Gregorian Day {day}"
        gm = label_gregorian_month(int(rule.get("gregorian_month", 1)), lang)
        return f"Yearly on {gm} {day}"

    if cal == "lunar_tithi":
        pk = label_paksha(rule.get("paksha", "shukla"), lang)
        ti = label_tithi(rule.get("paksha", "shukla"), int(rule.get("tithi", 1)), lang)
        if freq == "monthly":
            return f"Monthly Lunar: {pk} {ti}"
        lm = label_lunar_month(int(rule.get("lunar_month", 1)), lang)
        return f"{lm} {pk} {ti}"

    if cal == "lunar_nakshatra":
        nk = label_nakshatra(int(rule.get("nakshatra", 1)), lang)
        if freq == "monthly":
            return f"Monthly Lunar: {nk}"
        lm = label_lunar_month(int(rule.get("lunar_month", 1)), lang)
        return f"{lm} {nk}"

    if cal == "solar_date":
        tedi = rule.get("solar_tedi", 1)
        if freq == "monthly":
            return f"Monthly Solar Tedi {tedi}"
        sm = label_solar_month(int(rule.get("solar_month", 1)), lang)
        return f"{sm} Tedi {tedi}"

    if cal == "solar_lunar_tithi":
        sm = label_solar_month(int(rule.get("solar_month", 1)), lang)
        pk = label_paksha(rule.get("paksha", "shukla"), lang)
        ti = label_tithi(rule.get("paksha", "shukla"), int(rule.get("tithi", 1)), lang)
        return f"{sm} {pk} {ti}"

    if cal == "solar_nakshatra":
        sm = label_solar_month(int(rule.get("solar_month", 1)), lang)
        nk = label_nakshatra(int(rule.get("nakshatra", 1)), lang)
        return f"{sm} {nk}"

    if cal == "gregorian_lunar_tithi":
        gm = label_gregorian_month(int(rule.get("gregorian_month", 1)), lang)
        pk = label_paksha(rule.get("paksha", "shukla"), lang)
        ti = label_tithi(rule.get("paksha", "shukla"), int(rule.get("tithi", 1)), lang)
        return f"{gm} {pk} {ti}"

    if cal == "gregorian_nakshatra":
        gm = label_gregorian_month(int(rule.get("gregorian_month", 1)), lang)
        nk = label_nakshatra(int(rule.get("nakshatra", 1)), lang)
        return f"{gm} {nk}"

    if cal == "sankashta_chaturthi":
        return f"Sankashta Hara Chaturthi ({month_scope_label()})"

    if cal == "weekly":
        wd = label_weekday(int(rule.get("weekday", 0)), lang)
        if scope == "all":
            return f"Every {wd}"
        return f"Every {wd} in {month_scope_label()}"

    return f"{cal} ({freq})"


def _day_matches_month_filter(day: DayPanchanga, cal_type: str, rule: dict[str, Any], use_moonrise: bool = False) -> bool:
    adhika_pref = rule.get("adhika_preference", "nija")

    def lunar_matches(target_lm: int) -> bool:
        lm = day.moonrise_lunar_month if (use_moonrise and day.moonrise_lunar_month) else day.lunar_month
        is_adh = day.moonrise_is_adhika if (use_moonrise and day.moonrise_lunar_month) else day.is_adhika_month
        if lm != target_lm:
            return False
        if is_adh and adhika_pref == "nija":
            return False
        if not is_adh and adhika_pref == "adhika":
            return False
        return True

    if cal_type in ("lunar_tithi", "lunar_nakshatra"):
        if rule.get("frequency") == "monthly":
            return True
        return lunar_matches(int(rule.get("lunar_month", 1)))

    if cal_type in ("solar_lunar_tithi", "solar_nakshatra", "solar_date"):
        if rule.get("frequency") == "monthly" and cal_type == "solar_date":
            return True
        return day.solar_month == int(rule.get("solar_month", 1))

    if cal_type in ("gregorian_lunar_tithi", "gregorian_nakshatra"):
        return day.gregorian_date.month == int(rule.get("gregorian_month", 1))

    if cal_type in ("sankashta_chaturthi", "weekly"):
        scope = rule.get("month_scope", "all")
        if scope == "all":
            return True
        if scope == "lunar":
            return lunar_matches(int(rule.get("lunar_month", 1)))
        if scope == "solar":
            return day.solar_month == int(rule.get("solar_month", 1))
        if scope == "gregorian":
            return day.gregorian_date.month == int(rule.get("gregorian_month", 1))
        return True

    return True


def _is_prev_tithi(prev_val: int, target_val: int) -> bool:
    if target_val == 1:
        return prev_val == 30
    return prev_val == target_val - 1


def _is_prev_nakshatra(prev_val: int, target_val: int) -> bool:
    if target_val == 1:
        return prev_val == 27
    return prev_val == target_val - 1


def _build_option(day: DayPanchanga, loc: TempleLocation, lang: str, extra: str = "") -> DateOption:
    d_str = day.gregorian_date.strftime("%Y-%m-%d")
    wd = label_weekday(day.weekday, lang)
    details = format_day_panchanga(day, loc, lang)
    if extra:
        details = f"{extra} | {details}"
    return DateOption(date_str=d_str, label=f"{d_str} ({wd})", details=details)


def _resolve_sunrise_element_clusters(
    all_days: list[DayPanchanga],
    target_year: int,
    target_month: int,
    cal_type: str,
    rule: dict[str, Any],
    loc: TempleLocation,
    lang: str,
    is_tithi: bool,
    target_val: int,
) -> list[ComputedOccurrence]:
    """Resolve Tithi or Nakshatra occurrences at Sunrise in (target_year, target_month),
    detecting Vriddhi, Kshaya, near-sunrise boundary doubts, and multiple occurrences.
    """
    # Map date -> index in all_days
    # Inspect indices corresponding to target_month
    target_indices = [
        i
        for i, d in enumerate(all_days)
        if d.gregorian_date.year == target_year and d.gregorian_date.month == target_month
    ]
    if not target_indices:
        return []

    clusters: list[dict[str, Any]] = []
    used_indices: set[int] = set()

    for idx in target_indices:
        if idx in used_indices:
            continue
        day = all_days[idx]
        val = day.tithi_30 if is_tithi else day.nakshatra
        start_jd = day.tithi_start_jd if is_tithi else day.nakshatra_start_jd
        end_jd = day.tithi_end_jd if is_tithi else day.nakshatra_end_jd

        if val == target_val:
            if not _day_matches_month_filter(day, cal_type, rule):
                continue
            # Check consecutive days (Vriddhi)
            group_indices = [idx]
            nxt = idx + 1
            while nxt < len(all_days):
                nxt_day = all_days[nxt]
                nxt_val = nxt_day.tithi_30 if is_tithi else nxt_day.nakshatra
                if nxt_val == target_val and _day_matches_month_filter(nxt_day, cal_type, rule):
                    group_indices.append(nxt)
                    used_indices.add(nxt)
                    nxt += 1
                else:
                    break
            used_indices.add(idx)

            reasons: list[str] = []
            option_indices = list(group_indices)

            if len(group_indices) > 1:
                reasons.append("Vriddhi: prevails at sunrise on consecutive days")
            else:
                mins_after_start = (day.sunrise_jd - start_jd) * 1440.0
                mins_before_end = (end_jd - day.sunrise_jd) * 1440.0
                if mins_after_start < BOUNDARY_MINUTES and idx - 1 >= 0:
                    reasons.append(
                        f"Started {int(round(mins_after_start))} min before sunrise"
                    )
                    if (idx - 1) not in option_indices:
                        option_indices.insert(0, idx - 1)
                if mins_before_end < BOUNDARY_MINUTES and idx + 1 < len(all_days):
                    reasons.append(
                        f"Ends {int(round(mins_before_end))} min after sunrise"
                    )
                    if (idx + 1) not in option_indices:
                        option_indices.append(idx + 1)

            # Adhika Maasa awareness note
            if day.is_adhika_month:
                reasons.append("Occurs during Adhika Maasa")

            clusters.append({
                "primary_idx": idx,
                "option_indices": option_indices,
                "reasons": reasons,
                "kshaya": False,
            })

        else:
            # Check Kshaya: target_val fell strictly between sunrise(idx) and sunrise(idx+1)
            if idx + 1 < len(all_days):
                nxt_day = all_days[idx + 1]
                nxt_val = nxt_day.tithi_30 if is_tithi else nxt_day.nakshatra
                prev_ok = _is_prev_tithi(val, target_val) if is_tithi else _is_prev_nakshatra(val, target_val)
                # Check if target_val was skipped between val and nxt_val
                if prev_ok and nxt_val != target_val and nxt_val != val:
                    # Verify skipped target indeed happened between sr(idx) and sr(idx+1)
                    # by checking midpoint
                    mid_jd = 0.5 * (day.sunrise_jd + nxt_day.sunrise_jd)
                    mid_val = (
                        min(30, int(_tithi_angle(mid_jd) // 12.0) + 1)
                        if is_tithi
                        else min(27, int(_moon_sidereal_lon(mid_jd) // (360.0 / 27.0)) + 1)
                    )
                    if mid_val == target_val or (
                        _is_prev_tithi(val, target_val) and _is_prev_tithi(target_val, nxt_val)
                        if is_tithi
                        else _is_prev_nakshatra(val, target_val) and _is_prev_nakshatra(target_val, nxt_val)
                    ):
                        # Verify month filter against the day(s) where target_val actually occurs:
                        # For Shukla Prathama (tithi 1), the new Amavasyanta month starts with Prathama (nxt_day).
                        if is_tithi and target_val == 1 and cal_type == "lunar_tithi":
                            month_ok = _day_matches_month_filter(nxt_day, cal_type, rule)
                        elif is_tithi and target_val == 30 and cal_type == "lunar_tithi":
                            month_ok = _day_matches_month_filter(day, cal_type, rule)
                        else:
                            month_ok = _day_matches_month_filter(day, cal_type, rule) or _day_matches_month_filter(
                                nxt_day, cal_type, rule
                            )
                        if not month_ok:
                            continue
                        t_s, t_e = (
                            _find_tithi_bounds(mid_jd, target_val)
                            if is_tithi
                            else _find_nakshatra_bounds(mid_jd, target_val)
                        )
                        s_str = _fmt_jd_time(t_s, loc.timezone)
                        e_str = _fmt_jd_time(t_e, loc.timezone)
                        clusters.append({
                            "primary_idx": idx,
                            "option_indices": [idx, idx + 1],
                            "reasons": [
                                f"Kshaya (does not touch sunrise; active {s_str} to {e_str})"
                            ],
                            "kshaya": True,
                        })

    if not clusters:
        return []

    # If yearly rule (e.g., gregorian_lunar_tithi or solar_lunar_tithi) occurs twice in the month:
    # Select the 1st occurrence per user instruction, and attach the 2nd as an admin option!
    is_yearly_single = rule.get("frequency", "yearly") == "yearly" and cal_type in (
        "gregorian_lunar_tithi",
        "gregorian_nakshatra",
        "solar_lunar_tithi",
        "solar_nakshatra",
        "lunar_tithi",
        "lunar_nakshatra",
    )

    if is_yearly_single and len(clusters) > 1:
        first = clusters[0]
        combined_option_indices: list[int] = []
        for c in clusters:
            for oi in c["option_indices"]:
                if oi not in combined_option_indices:
                    combined_option_indices.append(oi)
        reasons = list(first["reasons"])
        second_date = all_days[clusters[1]["primary_idx"]].gregorian_date.strftime("%Y-%m-%d")
        reasons.insert(
            0,
            f"Occurs {len(clusters)} times in this period; 1st selected ({all_days[first['primary_idx']].gregorian_date.strftime('%Y-%m-%d')}), also occurs on {second_date}",
        )
        p_day = all_days[first["primary_idx"]]
        opts = [_build_option(all_days[oi], loc, lang) for oi in combined_option_indices]
        return [
            ComputedOccurrence(
                occurrence_key="1",
                date_str=p_day.gregorian_date.strftime("%Y-%m-%d"),
                has_doubt=True,
                doubt_reason="; ".join(reasons),
                options=opts,
                panchanga_details=format_day_panchanga(p_day, loc, lang),
                rule_summary=summarize_rule(rule, lang),
            )
        ]

    # Otherwise (monthly frequency, or single cluster) emit each cluster
    occurrences: list[ComputedOccurrence] = []
    for k, c in enumerate(clusters, start=1):
        p_day = all_days[c["primary_idx"]]
        has_doubt = len(c["reasons"]) > 0 or len(c["option_indices"]) > 1
        opts = [_build_option(all_days[oi], loc, lang) for oi in c["option_indices"]] if has_doubt else []
        occurrences.append(
            ComputedOccurrence(
                occurrence_key=str(k),
                date_str=p_day.gregorian_date.strftime("%Y-%m-%d"),
                has_doubt=has_doubt,
                doubt_reason="; ".join(c["reasons"]),
                options=opts,
                panchanga_details=format_day_panchanga(p_day, loc, lang),
                rule_summary=summarize_rule(rule, lang),
            )
        )
    return occurrences


def _resolve_sankashta_chaturthi(
    all_days: list[DayPanchanga],
    target_year: int,
    target_month: int,
    rule: dict[str, Any],
    loc: TempleLocation,
    lang: str,
) -> list[ComputedOccurrence]:
    """Sankashta Hara Chaturthi: Krishna Paksha Chaturthi (tithi 19) before Moonrise."""
    target_tithi_30 = 19
    target_indices = [
        i
        for i, d in enumerate(all_days)
        if d.gregorian_date.year == target_year and d.gregorian_date.month == target_month
    ]
    if not target_indices:
        return []

    clusters: list[dict[str, Any]] = []
    used: set[int] = set()

    for idx in target_indices:
        if idx in used:
            continue
        day = all_days[idx]
        if not _day_matches_month_filter(day, "sankashta_chaturthi", rule, use_moonrise=True):
            continue

        mr_val = day.moonrise_tithi_30
        if mr_val == target_tithi_30:
            group = [idx]
            nxt = idx + 1
            while nxt < len(all_days):
                nd = all_days[nxt]
                if nd.moonrise_tithi_30 == target_tithi_30 and _day_matches_month_filter(
                    nd, "sankashta_chaturthi", rule, use_moonrise=True
                ):
                    group.append(nxt)
                    used.add(nxt)
                    nxt += 1
                else:
                    break
            used.add(idx)

            reasons: list[str] = []
            opt_indices = list(group)
            if len(group) > 1:
                reasons.append("Krishna Chaturthi prevails at moonrise on two consecutive evenings")
            elif day.moonrise_jd and day.moonrise_tithi_start_jd and day.moonrise_tithi_end_jd:
                m_after = (day.moonrise_jd - day.moonrise_tithi_start_jd) * 1440.0
                m_before = (day.moonrise_tithi_end_jd - day.moonrise_jd) * 1440.0
                if m_after < BOUNDARY_MINUTES and idx - 1 >= 0:
                    reasons.append(f"Chaturthi started {int(round(m_after))} min before moonrise")
                    if (idx - 1) not in opt_indices:
                        opt_indices.insert(0, idx - 1)
                if m_before < BOUNDARY_MINUTES and idx + 1 < len(all_days):
                    reasons.append(f"Chaturthi ends {int(round(m_before))} min after moonrise")
                    if (idx + 1) not in opt_indices:
                        opt_indices.append(idx + 1)

            clusters.append({"primary_idx": idx, "option_indices": opt_indices, "reasons": reasons})

        elif mr_val == 18 and idx + 1 < len(all_days):
            nd = all_days[idx + 1]
            if nd.moonrise_tithi_30 == 20:
                # Chaturthi happened between two moonrises without touching moonrise
                mid_jd = 0.5 * ((day.moonrise_jd or day.sunset_jd) + (nd.moonrise_jd or nd.sunset_jd))
                t_s, t_e = _find_tithi_bounds(mid_jd, 19)
                clusters.append({
                    "primary_idx": idx,
                    "option_indices": [idx, idx + 1],
                    "reasons": [
                        f"Kshaya at moonrise (Krishna Chaturthi active {_fmt_jd_time(t_s, loc.timezone)} to {_fmt_jd_time(t_e, loc.timezone)})"
                    ],
                })

    if not clusters:
        return []

    is_yearly_single = rule.get("frequency", "yearly") == "yearly" and rule.get("month_scope", "all") != "all"
    if is_yearly_single and len(clusters) > 1:
        first = clusters[0]
        combined_opts: list[int] = []
        for c in clusters:
            for oi in c["option_indices"]:
                if oi not in combined_opts:
                    combined_opts.append(oi)
        reasons = list(first["reasons"])
        second_date = all_days[clusters[1]["primary_idx"]].gregorian_date.strftime("%Y-%m-%d")
        reasons.insert(0, f"Occurs {len(clusters)} times; 1st selected, also on {second_date}")
        p_day = all_days[first["primary_idx"]]
        return [
            ComputedOccurrence(
                occurrence_key="1",
                date_str=p_day.gregorian_date.strftime("%Y-%m-%d"),
                has_doubt=True,
                doubt_reason="; ".join(reasons),
                options=[
                    _build_option(
                        all_days[oi],
                        loc,
                        lang,
                        extra=f"Moonrise {all_days[oi].moonrise_ist or 'N/A'}",
                    )
                    for oi in combined_opts
                ],
                panchanga_details=f"Moonrise {p_day.moonrise_ist or 'N/A'} | {format_day_panchanga(p_day, loc, lang)}",
                rule_summary=summarize_rule(rule, lang),
            )
        ]

    occurrences: list[ComputedOccurrence] = []
    for k, c in enumerate(clusters, start=1):
        p_day = all_days[c["primary_idx"]]
        has_doubt = len(c["reasons"]) > 0 or len(c["option_indices"]) > 1
        opts = (
            [
                _build_option(
                    all_days[oi],
                    loc,
                    lang,
                    extra=f"Moonrise {all_days[oi].moonrise_ist or 'N/A'}",
                )
                for oi in c["option_indices"]
            ]
            if has_doubt
            else []
        )
        occurrences.append(
            ComputedOccurrence(
                occurrence_key=str(k),
                date_str=p_day.gregorian_date.strftime("%Y-%m-%d"),
                has_doubt=has_doubt,
                doubt_reason="; ".join(c["reasons"]),
                options=opts,
                panchanga_details=f"Moonrise {p_day.moonrise_ist or 'N/A'} | {format_day_panchanga(p_day, loc, lang)}",
                rule_summary=summarize_rule(rule, lang),
            )
        )
    return occurrences


def resolve_rule_for_month(
    rule: dict[str, Any],
    year: int,
    month: int,
    loc: TempleLocation,
    lang: str = "en",
) -> list[ComputedOccurrence]:
    """Compute all Gregorian dates (yyyy-MM-dd) in (year, month) matching the devotee's pooja rule."""
    cal_type = rule.get("calendar_type", "gregorian_date")
    freq = rule.get("frequency", "yearly")

    # Fast O(1) early exits before computing month ephemeris when Gregorian month cannot match
    if cal_type == "gregorian_date" and freq == "yearly" and int(rule.get("gregorian_month", 1)) != month:
        return []
    if cal_type in ("gregorian_lunar_tithi", "gregorian_nakshatra") and int(rule.get("gregorian_month", 1)) != month:
        return []
    if (
        cal_type in ("weekly", "sankashta_chaturthi")
        and rule.get("month_scope") == "gregorian"
        and int(rule.get("gregorian_month", 1)) != month
    ):
        return []

    all_days, month_days = get_month_days(year, month, loc)
    if not month_days:
        return []

    # 1. Gregorian Date
    if cal_type == "gregorian_date":
        if freq == "yearly" and int(rule.get("gregorian_month", 1)) != month:
            return []
        target_day = int(rule.get("gregorian_day", 1))
        days_in_month = len(month_days)
        if target_day <= days_in_month:
            day_obj = month_days[target_day - 1]
            d_str = day_obj.gregorian_date.strftime("%Y-%m-%d")
            return [
                ComputedOccurrence(
                    occurrence_key="1",
                    date_str=d_str,
                    has_doubt=False,
                    panchanga_details=format_day_panchanga(day_obj, loc, lang),
                    rule_summary=summarize_rule(rule, lang),
                )
            ]
        # Overflow day (e.g. Feb 29 in non-leap year, or 30th in Feb)
        last_day = month_days[-1]
        opts = [
            _build_option(last_day, loc, lang, extra="Last day of month"),
        ]
        if month == 2 and target_day == 29:
            # March 1 option
            mar_1_candidates = [d for d in all_days if d.gregorian_date == date(year, 3, 1)]
            if mar_1_candidates:
                opts.append(_build_option(mar_1_candidates[0], loc, lang, extra="Next day (Mar 1)"))
        opts.append(DateOption(date_str="SKIP", label="Skip this month", details="No pooja in this month"))
        return [
            ComputedOccurrence(
                occurrence_key="1",
                date_str=last_day.gregorian_date.strftime("%Y-%m-%d"),
                has_doubt=True,
                doubt_reason=f"Day {target_day} does not exist in {label_gregorian_month(month, lang)} {year}",
                options=opts,
                panchanga_details=format_day_panchanga(last_day, loc, lang),
                rule_summary=summarize_rule(rule, lang),
            )
        ]

    # 2. Weekly (optionally scoped to lunar/solar/gregorian month)
    if cal_type == "weekly":
        target_wd = int(rule.get("weekday", 0))
        occurrences: list[ComputedOccurrence] = []
        k = 1
        for day in month_days:
            if day.weekday == target_wd and _day_matches_month_filter(day, "weekly", rule):
                occurrences.append(
                    ComputedOccurrence(
                        occurrence_key=str(k),
                        date_str=day.gregorian_date.strftime("%Y-%m-%d"),
                        has_doubt=False,
                        panchanga_details=format_day_panchanga(day, loc, lang),
                        rule_summary=summarize_rule(rule, lang),
                    )
                )
                k += 1
        return occurrences

    # 3. Solar Date (Tedi)
    if cal_type == "solar_date":
        target_tedi = int(rule.get("solar_tedi", 1))
        # month_days starts at index 2 inside padded all_days
        matches = [
            (idx_in_all, d)
            for idx_in_all, d in enumerate(all_days)
            if d.gregorian_date.year == year
            and d.gregorian_date.month == month
            and d.solar_tedi == target_tedi
            and _day_matches_month_filter(d, "solar_date", rule)
        ]
        occurrences = []
        for k, (idx, d) in enumerate(matches, start=1):
            has_doubt = bool(d.solar_boundary_note)
            opts = []
            if has_doubt:
                opt_idxs = [i for i in (idx - 1, idx, idx + 1) if 0 <= i < len(all_days)]
                opts = [_build_option(all_days[i], loc, lang) for i in opt_idxs]
            occurrences.append(
                ComputedOccurrence(
                    occurrence_key=str(k),
                    date_str=d.gregorian_date.strftime("%Y-%m-%d"),
                    has_doubt=has_doubt,
                    doubt_reason=d.solar_boundary_note or "",
                    options=opts,
                    panchanga_details=format_day_panchanga(d, loc, lang),
                    rule_summary=summarize_rule(rule, lang),
                )
            )
        return occurrences

    # 4. Sankashta Hara Chaturthi (Pre-Moonrise Krishna Chaturthi)
    if cal_type == "sankashta_chaturthi":
        return _resolve_sankashta_chaturthi(all_days, year, month, rule, loc, lang)

    # 5. Tithi-based Sunrise rules
    if cal_type in ("lunar_tithi", "solar_lunar_tithi", "gregorian_lunar_tithi"):
        target_tithi_30 = encode_tithi(rule.get("paksha", "shukla"), int(rule.get("tithi", 1)))
        return _resolve_sunrise_element_clusters(
            all_days, year, month, cal_type, rule, loc, lang, is_tithi=True, target_val=target_tithi_30
        )

    # 6. Nakshatra-based Sunrise rules
    if cal_type in ("lunar_nakshatra", "solar_nakshatra", "gregorian_nakshatra"):
        target_nak = int(rule.get("nakshatra", 1))
        return _resolve_sunrise_element_clusters(
            all_days, year, month, cal_type, rule, loc, lang, is_tithi=False, target_val=target_nak
        )

    return []
