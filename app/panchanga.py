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
    label_karana,
    label_lunar_month,
    label_nakshatra,
    label_paksha,
    label_samvatsara,
    label_solar_month,
    label_tithi,
    label_weekday,
    label_yoga,
    t,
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
    # At sunset (for Pradosha & Evening Satyanarayana Purnima):
    sunset_tithi_30: int = 1
    sunset_paksha: str = "shukla"
    sunset_tithi_15: int = 1
    sunset_tithi_start_jd: float = 0.0
    sunset_tithi_end_jd: float = 0.0
    sunset_lunar_month: int = 1
    sunset_is_adhika: bool = False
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
    override_computed_date: str = ""
    confirmed_by_admin: str = ""
    confirmed_note: str = ""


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


def _yoga_angle_and_speed(jd: float) -> tuple[float, float]:
    m_lon, m_spd = _moon_lon_and_speed(jd)
    s_lon, s_spd = _sun_lon_and_speed(jd)
    return (m_lon + s_lon) % 360.0, m_spd + s_spd


def _find_yoga_bounds(jd: float, yoga_num: int, known_start: float | None = None) -> tuple[float, float]:
    """Find exact start and end Julian Days for the Nithya Yoga (1..27) around jd."""
    span = 360.0 / 27.0
    start_deg = ((yoga_num - 1) * span) % 360.0
    end_deg = (yoga_num * span) % 360.0
    y_start = known_start if known_start is not None else _find_crossing_newton(_yoga_angle_and_speed, jd, start_deg)
    y_end = _find_crossing_newton(_yoga_angle_and_speed, jd, end_deg)
    return y_start, y_end


def _karana_id_from_60(k60: int) -> int:
    """Map half-tithi index (0..59) to Karana ID (1..11)."""
    k60_mod = k60 % 60
    if k60_mod == 0:
        return 11  # Kimstughna
    if k60_mod <= 56:
        return ((k60_mod - 1) % 7) + 1
    if k60_mod == 57:
        return 8  # Shakuni
    if k60_mod == 58:
        return 9  # Chatushpada
    return 10  # Nagava


def _find_karana_bounds(jd: float, k60: int, known_start: float | None = None) -> tuple[float, float]:
    """Find exact start and end Julian Days for the half-tithi Karana around jd."""
    start_deg = (k60 * 6.0) % 360.0
    end_deg = ((k60 + 1) * 6.0) % 360.0
    k_start = known_start if known_start is not None else _find_crossing_newton(_tithi_angle_and_speed, jd, start_deg)
    k_end = _find_crossing_newton(_tithi_angle_and_speed, jd, end_deg)
    return k_start, k_end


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

            # At Sunset (for Pradosha & Evening Purnima Satyanarayana Pooja)
            if prev_t is not None and prev_t[0] <= ss_jd < prev_t[1]:
                ss_t_start, ss_t_end, ss_tithi_30 = prev_t
            else:
                ss_ang = _tithi_angle(ss_jd)
                ss_tithi_30 = min(30, int(ss_ang // 12.0) + 1)
                known_ts = prev_t[1] if (prev_t is not None and _is_prev_tithi(prev_t[2], ss_tithi_30)) else None
                ss_t_start, ss_t_end = _find_tithi_bounds(ss_jd, ss_tithi_30, known_start=known_ts)
                prev_t = (ss_t_start, ss_t_end, ss_tithi_30)
            ss_paksha, ss_tithi_15 = _decode_tithi(ss_tithi_30)
            ss_lunar_month, ss_is_adhika = _lookup_lunar_cycle(ss_jd, cycle_starts, cycles)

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
                    sunset_tithi_30=ss_tithi_30,
                    sunset_paksha=ss_paksha,
                    sunset_tithi_15=ss_tithi_15,
                    sunset_tithi_start_jd=ss_t_start,
                    sunset_tithi_end_jd=ss_t_end,
                    sunset_lunar_month=ss_lunar_month,
                    sunset_is_adhika=ss_is_adhika,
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


def _target_months_for_scope(rule: dict[str, Any], scope: str) -> set[int]:
    """Return target month ints (1..12) for `scope`, supporting multi-month lists or single fallback."""
    if scope == "lunar":
        multi = rule.get("lunar_months") or []
        if multi:
            return {int(m) for m in multi}
        val = rule.get("lunar_month")
        return {int(val)} if val is not None else {1}
    if scope == "solar":
        multi = rule.get("solar_months") or []
        if multi:
            return {int(m) for m in multi}
        val = rule.get("solar_month")
        return {int(val)} if val is not None else {1}
    if scope == "gregorian":
        multi = rule.get("gregorian_months") or []
        if multi:
            return {int(m) for m in multi}
        val = rule.get("gregorian_month")
        return {int(val)} if val is not None else {1}
    return set()


def summarize_rule(
    rule: dict[str, Any],
    lang: str = "en",
    custom_festivals: list[dict[str, Any]] | None = None,
) -> str:
    """Human-readable summary of a devotee's pooja schedule rule."""
    cal = rule.get("calendar_type", "gregorian_date")
    freq = rule.get("frequency", "yearly")
    scope = rule.get("month_scope", "all")

    def month_scope_label() -> str:
        if scope == "lunar":
            lms = sorted(_target_months_for_scope(rule, "lunar"))
            return ", ".join(label_lunar_month(m, lang) for m in lms)
        if scope == "solar":
            sms = sorted(_target_months_for_scope(rule, "solar"))
            return ", ".join(label_solar_month(m, lang) for m in sms)
        if scope == "gregorian":
            gms = sorted(_target_months_for_scope(rule, "gregorian"))
            return ", ".join(label_gregorian_month(m, lang) for m in gms)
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

    if cal == "satyanarayana_purnima":
        if freq == "yearly" and scope == "lunar":
            return f"Satyanarayana Pooja — {label_lunar_month(int(rule.get('lunar_month', 1)), lang)} Purnima"
        return "Satyanarayana Pooja (Monthly Purnima)"

    if cal == "pradosha_pooja":
        p_paksha = rule.get("pradosha_paksha", "both")
        pk_text = "Shukla & Krishna" if p_paksha == "both" else label_paksha(p_paksha, lang)
        if rule.get("pradosha_mode") == "selected_dates":
            cnt = len(rule.get("selected_dates") or [])
            return f"Pradosha Pooja — Shiva Panchayatana ({cnt} selected dates)"
        return f"Pradosha Pooja — Shiva Panchayatana ({pk_text}, Fortnightly)"

    if cal == "weekly":
        wd = label_weekday(int(rule.get("weekday", 0)), lang)
        wd_occ = rule.get("weekday_occurrence")
        occ_labels = {1: "1st", 2: "2nd", 3: "3rd", 4: "4th", 5: "5th", -1: "Last"}
        if wd_occ is not None and int(wd_occ) in occ_labels:
            ord_str = occ_labels[int(wd_occ)]
            if scope == "all":
                return f"{ord_str} {wd} of Every Month"
            if scope == "every_lunar":
                return f"{ord_str} {wd} of Every Lunar Month"
            if scope == "every_solar":
                return f"{ord_str} {wd} of Every Solar Month"
            return f"{ord_str} {wd} of {month_scope_label()}"
        if scope == "all":
            return f"Every {wd}"
        if scope == "every_lunar":
            return f"Every {wd} (All Lunar Months)"
        if scope == "every_solar":
            return f"Every {wd} (All Solar Months)"
        return f"Every {wd} in {month_scope_label()}"

    if cal == "festival":
        from app.festivals import get_festival_label

        f_key = str(rule.get("festival_key") or "")
        lbl = get_festival_label(f_key, custom_festivals=custom_festivals)
        if lbl == f_key and rule.get("festival_label"):
            lbl = str(rule["festival_label"])
        return f"Festival Day: {lbl}"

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
            target_lms = _target_months_for_scope(rule, "lunar")
            return any(lunar_matches(lm) for lm in target_lms)
        if scope == "solar":
            return day.solar_month in _target_months_for_scope(rule, "solar")
        if scope == "gregorian":
            return day.gregorian_date.month in _target_months_for_scope(rule, "gregorian")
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


def _expand_doubt_option_indices(
    option_indices: list[int],
    primary_idx: int,
    total_len: int,
    *,
    is_kshaya: bool = False,
    preserve_primary_first: bool = False,
) -> list[int]:
    """Ensure non-Kshaya doubt options include both previous and next days."""
    indices = list(option_indices)
    if not is_kshaya:
        for adj in (primary_idx - 1, primary_idx, primary_idx + 1):
            if 0 <= adj < total_len and adj not in indices:
                indices.append(adj)
    indices = sorted({i for i in indices if 0 <= i < total_len})
    if preserve_primary_first and primary_idx in indices:
        indices.remove(primary_idx)
        indices.insert(0, primary_idx)
    return indices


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
            expanded = _expand_doubt_option_indices(
                c["option_indices"],
                c["primary_idx"],
                len(all_days),
                is_kshaya=bool(c.get("kshaya")),
            )
            for oi in expanded:
                if oi not in combined_option_indices:
                    combined_option_indices.append(oi)
        if first["primary_idx"] in combined_option_indices:
            combined_option_indices.remove(first["primary_idx"])
        combined_option_indices.insert(0, first["primary_idx"])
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
        opt_indices = (
            _expand_doubt_option_indices(
                c["option_indices"],
                c["primary_idx"],
                len(all_days),
                is_kshaya=bool(c.get("kshaya")),
            )
            if has_doubt
            else []
        )
        opts = [_build_option(all_days[oi], loc, lang) for oi in opt_indices] if has_doubt else []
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

            clusters.append({"primary_idx": idx, "option_indices": opt_indices, "reasons": reasons, "kshaya": False})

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
                    "kshaya": True,
                })

    if not clusters:
        return []

    is_yearly_single = rule.get("frequency", "yearly") == "yearly" and rule.get("month_scope", "all") != "all"
    if is_yearly_single and len(clusters) > 1:
        first = clusters[0]
        combined_opts: list[int] = []
        for c in clusters:
            expanded = _expand_doubt_option_indices(
                c["option_indices"],
                c["primary_idx"],
                len(all_days),
                is_kshaya=bool(c.get("kshaya")),
            )
            for oi in expanded:
                if oi not in combined_opts:
                    combined_opts.append(oi)
        if first["primary_idx"] in combined_opts:
            combined_opts.remove(first["primary_idx"])
        combined_opts.insert(0, first["primary_idx"])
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
        opt_indices = (
            _expand_doubt_option_indices(
                c["option_indices"],
                c["primary_idx"],
                len(all_days),
                is_kshaya=bool(c.get("kshaya")),
            )
            if has_doubt
            else []
        )
        opts = (
            [
                _build_option(
                    all_days[oi],
                    loc,
                    lang,
                    extra=f"Moonrise {all_days[oi].moonrise_ist or 'N/A'}",
                )
                for oi in opt_indices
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


def _pradosha_special_tag(day: DayPanchanga) -> str:
    if day.weekday == 5:
        return "Shani Pradosha"
    if day.weekday == 0:
        return "Soma Pradosha"
    if day.weekday == 1:
        return "Bhauma Pradosha"
    return "Pradosha"


def _resolve_purnima_satyanarayana(
    all_days: list[DayPanchanga],
    target_year: int,
    target_month: int,
    rule: dict[str, Any],
    loc: TempleLocation,
    lang: str,
) -> list[ComputedOccurrence]:
    """Satyanarayana Pooja: Monthly Lunar Purnima (prefers evening/sunset Purnima, flags Sunrise vs Sunset split)."""
    target_indices = [
        i
        for i, d in enumerate(all_days)
        if d.gregorian_date.year == target_year and d.gregorian_date.month == target_month
    ]
    if not target_indices:
        return []

    scope = rule.get("month_scope", "all")
    freq = rule.get("frequency", "monthly")
    target_lm = rule.get("lunar_month")

    def _matches_scope(d: DayPanchanga) -> bool:
        if freq == "yearly" and scope == "lunar" and target_lm:
            return d.lunar_month == int(target_lm) and not d.is_adhika_month
        return True

    # Find clusters of days touching Purnima (sunset_tithi_30 == 15 or sunrise tithi_30 == 15)
    clusters: list[dict[str, Any]] = []
    used: set[int] = set()
    for idx in target_indices:
        if idx in used:
            continue
        day = all_days[idx]
        if not _matches_scope(day):
            continue
        touches_purnima = (day.sunset_tithi_30 == 15) or (day.tithi_30 == 15)
        if touches_purnima:
            group = [idx]
            used.add(idx)
            nxt = idx + 1
            while nxt < len(all_days):
                nd = all_days[nxt]
                if (nd.sunset_tithi_30 == 15 or nd.tithi_30 == 15) and _matches_scope(nd):
                    group.append(nxt)
                    used.add(nxt)
                    nxt += 1
                else:
                    break

            # Prefer the day where Purnima prevails at Sunset (evening Satyanarayana Pooja)
            sunset_matches = [gi for gi in group if all_days[gi].sunset_tithi_30 == 15]
            primary_idx = sunset_matches[0] if sunset_matches else group[0]
            reasons: list[str] = []
            if len(group) > 1:
                reasons.append("Purnima spans Evening (Sunset) on 1st day and Sunrise on 2nd day")
            else:
                p_d = all_days[primary_idx]
                mins_after_ss_start = (p_d.sunset_jd - p_d.sunset_tithi_start_jd) * 1440.0
                mins_before_ss_end = (p_d.sunset_tithi_end_jd - p_d.sunset_jd) * 1440.0
                if p_d.sunset_tithi_30 == 15 and (0 <= mins_after_ss_start < BOUNDARY_MINUTES or 0 <= mins_before_ss_end < BOUNDARY_MINUTES):
                    reasons.append("Purnima transitions near Sunset")
            clusters.append({
                "primary_idx": primary_idx,
                "option_indices": group,
                "reasons": reasons,
                "kshaya": False,
            })
        elif day.tithi_30 == 14 and idx + 1 < len(all_days) and all_days[idx + 1].tithi_30 == 16:
            # Rare Kshaya Purnima
            mid_jd = 0.5 * (day.sunrise_jd + all_days[idx + 1].sunrise_jd)
            t_s, t_e = _find_tithi_bounds(mid_jd, 15)
            clusters.append({
                "primary_idx": idx,
                "option_indices": [idx, idx + 1],
                "reasons": [
                    f"Kshaya Purnima ({_fmt_jd_time(t_s, loc.timezone)} to {_fmt_jd_time(t_e, loc.timezone)})"
                ],
                "kshaya": True,
            })

    occurrences: list[ComputedOccurrence] = []
    for k, c in enumerate(clusters, start=1):
        p_day = all_days[c["primary_idx"]]
        has_doubt = len(c["reasons"]) > 0 or len(c["option_indices"]) > 1
        opt_indices = (
            _expand_doubt_option_indices(
                c["option_indices"],
                c["primary_idx"],
                len(all_days),
                is_kshaya=bool(c.get("kshaya")),
            )
            if has_doubt
            else []
        )
        opts = (
            [
                _build_option(
                    all_days[oi],
                    loc,
                    lang,
                    extra=f"Sunset {all_days[oi].sunset_ist} ({label_tithi(all_days[oi].sunset_paksha, all_days[oi].sunset_tithi_15, lang)})",
                )
                for oi in opt_indices
            ]
            if has_doubt
            else []
        )
        p_end_str = _fmt_jd_time(p_day.sunset_tithi_end_jd if p_day.sunset_tithi_30 == 15 else p_day.tithi_end_jd, loc.timezone)
        occurrences.append(
            ComputedOccurrence(
                occurrence_key=str(k),
                date_str=p_day.gregorian_date.strftime("%Y-%m-%d"),
                has_doubt=has_doubt,
                doubt_reason="; ".join(c["reasons"]),
                options=opts,
                panchanga_details=(
                    f"Sunset {p_day.sunset_ist} | Purnima ends {p_end_str} | "
                    f"{format_day_panchanga(p_day, loc, lang)}"
                ),
                rule_summary=summarize_rule(rule, lang),
            )
        )
    return occurrences


def _resolve_pradosha_pooja(
    all_days: list[DayPanchanga],
    target_year: int,
    target_month: int,
    rule: dict[str, Any],
    loc: TempleLocation,
    lang: str,
) -> list[ComputedOccurrence]:
    """Pradosha Pooja: Fortnightly Evening Trayodashi (Sunset / Pradosha Kaala) for Shiva Panchayatana."""
    mode = rule.get("pradosha_mode", "recurring")
    selected_dates = set(rule.get("selected_dates") or [])
    day_by_str = {
        d.gregorian_date.strftime("%Y-%m-%d"): d
        for d in all_days
        if d.gregorian_date.year == target_year and d.gregorian_date.month == target_month
    }

    if mode == "selected_dates" and selected_dates:
        occurrences: list[ComputedOccurrence] = []
        matched_strs = sorted(ds for ds in selected_dates if ds in day_by_str)
        for k, ds in enumerate(matched_strs, start=1):
            d = day_by_str[ds]
            tag = _pradosha_special_tag(d)
            pk = label_paksha(d.sunset_paksha, lang)
            t_end_str = _fmt_jd_time(d.sunset_tithi_end_jd, loc.timezone)
            occurrences.append(
                ComputedOccurrence(
                    occurrence_key=str(k),
                    date_str=ds,
                    has_doubt=False,
                    panchanga_details=f"{tag} ({pk}) | Sunset {d.sunset_ist} | Tithi ends {t_end_str} | {format_day_panchanga(d, loc, lang)}",
                    rule_summary=summarize_rule(rule, lang),
                )
            )
        return occurrences

    p_paksha = rule.get("pradosha_paksha", "both")
    if p_paksha == "shukla":
        target_tithis = {13}
    elif p_paksha == "krishna":
        target_tithis = {28}
    else:
        target_tithis = {13, 28}

    target_indices = [
        i
        for i, d in enumerate(all_days)
        if d.gregorian_date.year == target_year and d.gregorian_date.month == target_month
    ]
    if not target_indices:
        return []

    pradosha_window_days = 72.0 / 1440.0
    clusters: list[dict[str, Any]] = []
    used: set[int] = set()

    for idx in target_indices:
        if idx in used:
            continue
        day = all_days[idx]
        if not _day_matches_month_filter(day, "pradosha_pooja", rule):
            continue

        at_sunset = day.sunset_tithi_30 in target_tithis
        enters_pradosha = (
            (day.sunset_tithi_30 + 1) in target_tithis
            and day.sunset_tithi_end_jd <= day.sunset_jd + pradosha_window_days
        )

        if at_sunset or enters_pradosha:
            group = [idx]
            used.add(idx)
            nxt = idx + 1
            while nxt < len(all_days):
                nd = all_days[nxt]
                if nd.sunset_tithi_30 == day.sunset_tithi_30 and nd.sunset_tithi_30 in target_tithis:
                    group.append(nxt)
                    used.add(nxt)
                    nxt += 1
                else:
                    break

            reasons: list[str] = []
            opt_indices = list(group)
            if len(group) > 1:
                reasons.append("Trayodashi prevails at Sunset on two consecutive evenings")
            elif enters_pradosha and idx + 1 < len(all_days):
                mins_after = int(round((day.sunset_tithi_end_jd - day.sunset_jd) * 1440.0))
                reasons.append(f"Trayodashi enters Pradosha Kaala {mins_after} min after Sunset")
                if all_days[idx + 1].sunset_tithi_30 in target_tithis and (idx + 1) not in opt_indices:
                    opt_indices.append(idx + 1)
            elif at_sunset:
                m_after = (day.sunset_jd - day.sunset_tithi_start_jd) * 1440.0
                m_before = (day.sunset_tithi_end_jd - day.sunset_jd) * 1440.0
                if 0 <= m_after < BOUNDARY_MINUTES and idx - 1 >= 0:
                    reasons.append(f"Trayodashi started {int(round(m_after))} min before Sunset")
                    if (idx - 1) not in opt_indices:
                        opt_indices.insert(0, idx - 1)
                if 0 <= m_before < BOUNDARY_MINUTES and idx + 1 < len(all_days):
                    reasons.append(f"Trayodashi ends {int(round(m_before))} min after Sunset")
                    if (idx + 1) not in opt_indices:
                        opt_indices.append(idx + 1)

            clusters.append({
                "primary_idx": idx,
                "option_indices": opt_indices,
                "reasons": reasons,
            })

    occurrences = []
    for k, c in enumerate(clusters, start=1):
        p_day = all_days[c["primary_idx"]]
        has_doubt = len(c["reasons"]) > 0 or len(c["option_indices"]) > 1
        opt_indices = (
            _expand_doubt_option_indices(
                c["option_indices"],
                c["primary_idx"],
                len(all_days),
                is_kshaya=False,
            )
            if has_doubt
            else []
        )
        opts = (
            [
                _build_option(
                    all_days[oi],
                    loc,
                    lang,
                    extra=f"Sunset {all_days[oi].sunset_ist} ({label_paksha(all_days[oi].sunset_paksha, lang)} {label_tithi(all_days[oi].sunset_paksha, all_days[oi].sunset_tithi_15, lang)})",
                )
                for oi in opt_indices
            ]
            if has_doubt
            else []
        )
        tag = _pradosha_special_tag(p_day)
        pk = label_paksha(p_day.sunset_paksha, lang)
        t_end_str = _fmt_jd_time(p_day.sunset_tithi_end_jd, loc.timezone)
        occurrences.append(
            ComputedOccurrence(
                occurrence_key=str(k),
                date_str=p_day.gregorian_date.strftime("%Y-%m-%d"),
                has_doubt=has_doubt,
                doubt_reason="; ".join(c["reasons"]),
                options=opts,
                panchanga_details=f"{tag} ({pk}) | Sunset {p_day.sunset_ist} | Trayodashi ends {t_end_str} | {format_day_panchanga(p_day, loc, lang)}",
                rule_summary=summarize_rule(rule, lang),
            )
        )
    return occurrences


def get_month_temple_festivals(
    year: int,
    month: int,
    loc: TempleLocation,
    lang: str = "en",
    observance_overrides: dict[tuple[str, str], dict[str, Any]] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Return Pradosha, Satyanarayana Purnima, and Sankashta Hara Chaturthi dates for (year, month)."""
    all_days, _ = get_month_days(year, month, loc)
    day_map = {d.gregorian_date.strftime("%Y-%m-%d"): d for d in all_days}

    pradosha_occs = resolve_rule_for_month(
        {"calendar_type": "pradosha_pooja", "frequency": "fortnightly", "pradosha_paksha": "both"},
        year,
        month,
        loc,
        lang=lang,
        observance_overrides=observance_overrides,
    )
    purnima_occs = resolve_rule_for_month(
        {"calendar_type": "satyanarayana_purnima", "frequency": "monthly"},
        year,
        month,
        loc,
        lang=lang,
        observance_overrides=observance_overrides,
    )
    sankashta_occs = resolve_rule_for_month(
        {"calendar_type": "sankashta_chaturthi", "frequency": "monthly", "month_scope": "all"},
        year,
        month,
        loc,
        lang=lang,
        observance_overrides=observance_overrides,
    )

    pradoshas = []
    for occ in pradosha_occs:
        d = day_map.get(occ.date_str or "")
        pradoshas.append({
            "date_str": occ.date_str,
            "weekday": label_weekday(d.weekday, lang) if d else "",
            "tag": _pradosha_special_tag(d) if d else "Pradosha",
            "paksha": label_paksha(d.sunset_paksha, lang) if d else "",
            "sunset_ist": d.sunset_ist if d else "",
            "lunar_month": label_lunar_month(d.sunset_lunar_month, lang) if d else "",
            "has_doubt": occ.has_doubt,
            "doubt_reason": occ.doubt_reason,
            "confirmed_by_admin": bool(occ.override_computed_date),
        })

    purnimas = []
    for occ in purnima_occs:
        d = day_map.get(occ.date_str or "")
        purnimas.append({
            "date_str": occ.date_str,
            "weekday": label_weekday(d.weekday, lang) if d else "",
            "lunar_month": label_lunar_month(d.sunset_lunar_month if d and d.sunset_tithi_30 == 15 else (d.lunar_month if d else 1), lang),
            "sunset_ist": d.sunset_ist if d else "",
            "has_doubt": occ.has_doubt,
            "doubt_reason": occ.doubt_reason,
            "confirmed_by_admin": bool(occ.override_computed_date),
        })

    sankashtas = []
    for occ in sankashta_occs:
        d = day_map.get(occ.date_str or "")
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
            "date_str": occ.date_str,
            "weekday": s_weekday,
            "lunar_month": label_lunar_month(mr_lm, lang),
            "moonrise_ist": s_moonrise,
            "has_doubt": occ.has_doubt,
            "doubt_reason": occ.doubt_reason,
            "confirmed_by_admin": bool(occ.override_computed_date),
        })

    return {
        "pradoshas": pradoshas,
        "purnimas": purnimas,
        "sankashtas": sankashtas,
    }


def get_upcoming_pradoshas(
    start_date: date,
    months_ahead: int,
    paksha: str,
    loc: TempleLocation,
    lang: str = "en",
) -> list[dict[str, Any]]:
    """List upcoming Pradosha Pooja dates across months_ahead months from start_date."""
    items: list[dict[str, Any]] = []
    start_str = start_date.strftime("%Y-%m-%d")
    y, m = start_date.year, start_date.month
    for _ in range(months_ahead + 1):
        all_days, _ = get_month_days(y, m, loc)
        day_map = {d.gregorian_date.strftime("%Y-%m-%d"): d for d in all_days}
        occs = resolve_rule_for_month(
            {"calendar_type": "pradosha_pooja", "frequency": "fortnightly", "pradosha_paksha": paksha},
            y,
            m,
            loc,
            lang=lang,
        )
        for occ in occs:
            if not occ.date_str or occ.date_str < start_str:
                continue
            d = day_map.get(occ.date_str)
            items.append({
                "date_str": occ.date_str,
                "weekday": label_weekday(d.weekday, lang) if d else "",
                "tag": _pradosha_special_tag(d) if d else "Pradosha",
                "paksha": label_paksha(d.sunset_paksha, lang) if d else "",
                "lunar_month": label_lunar_month(d.sunset_lunar_month, lang) if d else "",
                "sunset_ist": d.sunset_ist if d else "",
                "label": f"{occ.date_str} — {_pradosha_special_tag(d) if d else 'Pradosha'} ({label_lunar_month(d.sunset_lunar_month, lang) if d else ''} {label_paksha(d.sunset_paksha, lang) if d else ''}, Sunset {d.sunset_ist if d else ''})",
            })
        m += 1
        if m > 12:
            m = 1
            y += 1
    return items


def _resolve_nth_weekday(
    month_days: list[DayPanchanga],
    year: int,
    month: int,
    rule: dict[str, Any],
    loc: TempleLocation,
    lang: str,
) -> list[ComputedOccurrence]:
    """Resolve Nth weekday (1st..5th or Last/-1) in Gregorian, Lunar, or Solar months."""
    target_wd = int(rule.get("weekday", 0))
    nth = int(rule["weekday_occurrence"])
    scope = rule.get("month_scope", "all")

    def _pick_nth(wd_days: list[DayPanchanga]) -> DayPanchanga | None:
        if not wd_days:
            return None
        if nth == -1:
            return wd_days[-1]
        if 1 <= nth <= len(wd_days):
            return wd_days[nth - 1]
        return None

    def _to_occ(idx_num: int, d: DayPanchanga, extra_doubt: str = "") -> ComputedOccurrence:
        return ComputedOccurrence(
            occurrence_key=str(idx_num),
            date_str=d.gregorian_date.strftime("%Y-%m-%d"),
            has_doubt=bool(extra_doubt),
            doubt_reason=extra_doubt,
            panchanga_details=format_day_panchanga(d, loc, lang),
            rule_summary=summarize_rule(rule, lang),
        )

    if scope in ("all", "gregorian"):
        if scope == "gregorian" and month not in _target_months_for_scope(rule, "gregorian"):
            return []
        wd_days = [d for d in month_days if d.weekday == target_wd]
        chosen = _pick_nth(wd_days)
        if not chosen:
            return []
        return [_to_occ(1, chosen)]

    # For Lunar or Solar months, gather prev + current + next month so months starting in an adjacent
    # Gregorian month are counted accurately from day 1 of that Lunar/Solar month!
    prev_y, prev_m = (year - 1, 12) if month == 1 else (year, month - 1)
    next_y, next_m = (year + 1, 1) if month == 12 else (year, month + 1)
    _, prev_days = get_month_days(prev_y, prev_m, loc)
    _, next_days = get_month_days(next_y, next_m, loc)

    window_map: dict[date, DayPanchanga] = {}
    for d in prev_days + month_days + next_days:
        window_map[d.gregorian_date] = d
    window_days = [window_map[k] for k in sorted(window_map)]

    occurrences: list[ComputedOccurrence] = []
    k = 1
    seen_dates: set[date] = set()

    if scope in ("lunar", "every_lunar"):
        adhika_pref = rule.get("adhika_preference", "nija")
        target_lms = _target_months_for_scope(rule, "lunar")
        runs: list[list[DayPanchanga]] = []
        for d in window_days:
            if not runs:
                runs.append([d])
                continue
            prev_d = runs[-1][-1]
            same_run = (
                d.lunar_month == prev_d.lunar_month
                and d.is_adhika_month == prev_d.is_adhika_month
                and (d.gregorian_date - prev_d.gregorian_date).days == 1
            )
            if same_run:
                runs[-1].append(d)
            else:
                runs.append([d])

        for run in runs:
            lm = run[0].lunar_month
            is_adh = run[0].is_adhika_month
            if scope == "lunar" and lm not in target_lms:
                continue
            if is_adh and adhika_pref == "nija":
                continue
            if not is_adh and adhika_pref == "adhika":
                continue
            chosen = _pick_nth([d for d in run if d.weekday == target_wd])
            if chosen and chosen.gregorian_date.year == year and chosen.gregorian_date.month == month:
                if chosen.gregorian_date not in seen_dates:
                    seen_dates.add(chosen.gregorian_date)
                    doubt = "Occurs during Adhika Maasa" if (is_adh and adhika_pref == "ask") else ""
                    occurrences.append(_to_occ(k, chosen, extra_doubt=doubt))
                    k += 1
        return occurrences

    if scope in ("solar", "every_solar"):
        target_sms = _target_months_for_scope(rule, "solar")
        runs = []
        for d in window_days:
            if not runs:
                runs.append([d])
                continue
            prev_d = runs[-1][-1]
            same_run = (
                d.solar_month == prev_d.solar_month
                and d.solar_tedi > prev_d.solar_tedi
                and (d.gregorian_date - prev_d.gregorian_date).days == 1
            )
            if same_run:
                runs[-1].append(d)
            else:
                runs.append([d])

        for run in runs:
            sm = run[0].solar_month
            if scope == "solar" and sm not in target_sms:
                continue
            chosen = _pick_nth([d for d in run if d.weekday == target_wd])
            if chosen and chosen.gregorian_date.year == year and chosen.gregorian_date.month == month:
                if chosen.gregorian_date not in seen_dates:
                    seen_dates.add(chosen.gregorian_date)
                    occurrences.append(_to_occ(k, chosen))
                    k += 1
        return occurrences

    return []


_CONFIRMABLE_OBSERVANCE_TYPES = (
    "sankashta_chaturthi",
    "satyanarayana_purnima",
    "pradosha_pooja",
)


def _apply_observance_overrides(
    raw_occs: list[ComputedOccurrence],
    rule: dict[str, Any],
    year: int,
    month: int,
    loc: TempleLocation,
    lang: str,
    observance_overrides: dict[tuple[str, str], dict[str, Any]],
) -> list[ComputedOccurrence]:
    cal_type = rule.get("calendar_type", "")
    month_prefix = f"{year:04d}-{month:02d}-"
    result: list[ComputedOccurrence] = []
    seen_computed: set[str] = set()

    for occ in raw_occs:
        c_date = occ.date_str or ""
        seen_computed.add(c_date)
        ovr = observance_overrides.get((cal_type, c_date))
        if ovr:
            conf_date = str(ovr.get("confirmed_date") or c_date)
            if not conf_date.startswith(month_prefix):
                # Shifted across month boundary into an adjacent month; skip here
                continue
            conf_d_obj = None
            try:
                conf_dt = date.fromisoformat(conf_date)
                _, conf_mdays = get_month_days(conf_dt.year, conf_dt.month, loc)
                conf_d_obj = next((x for x in conf_mdays if x.gregorian_date == conf_dt), None)
            except ValueError:
                conf_d_obj = None
            result.append(
                ComputedOccurrence(
                    occurrence_key=occ.occurrence_key,
                    date_str=conf_date,
                    has_doubt=False,
                    doubt_reason="",
                    options=occ.options,
                    panchanga_details=format_day_panchanga(conf_d_obj, loc, lang) if conf_d_obj else occ.panchanga_details,
                    rule_summary=occ.rule_summary,
                    is_skipped=occ.is_skipped,
                    override_computed_date=c_date,
                    confirmed_by_admin=str(ovr.get("confirmed_by") or "admin"),
                    confirmed_note=str(ovr.get("note") or "Confirmed per Published Panchanga"),
                )
            )
        else:
            result.append(occ)

    # Check if an occurrence computed in an adjacent month was shifted into (year, month)
    adj_months: set[tuple[int, int]] = set()
    for (o_type, _c_date), ovr in observance_overrides.items():
        if o_type != cal_type:
            continue
        conf_date = str(ovr.get("confirmed_date") or "")
        if conf_date.startswith(month_prefix):
            src_y = int(ovr.get("year", year))
            src_m = int(ovr.get("month", month))
            if (src_y, src_m) != (year, month):
                adj_months.add((src_y, src_m))

    for src_y, src_m in sorted(adj_months):
        src_occs = _resolve_raw_rule_for_month(rule, src_y, src_m, loc, lang=lang)
        for occ in src_occs:
            c_date = occ.date_str or ""
            if c_date in seen_computed:
                continue
            ovr = observance_overrides.get((cal_type, c_date))
            if not ovr:
                continue
            conf_date = str(ovr.get("confirmed_date") or "")
            if not conf_date.startswith(month_prefix):
                continue
            conf_d_obj = None
            try:
                conf_dt = date.fromisoformat(conf_date)
                _, conf_mdays = get_month_days(conf_dt.year, conf_dt.month, loc)
                conf_d_obj = next((x for x in conf_mdays if x.gregorian_date == conf_dt), None)
            except ValueError:
                conf_d_obj = None
            result.append(
                ComputedOccurrence(
                    occurrence_key=str(len(result) + 1),
                    date_str=conf_date,
                    has_doubt=False,
                    doubt_reason="",
                    options=occ.options,
                    panchanga_details=format_day_panchanga(conf_d_obj, loc, lang) if conf_d_obj else occ.panchanga_details,
                    rule_summary=occ.rule_summary,
                    is_skipped=occ.is_skipped,
                    override_computed_date=c_date,
                    confirmed_by_admin=str(ovr.get("confirmed_by") or "admin"),
                    confirmed_note=str(ovr.get("note") or "Confirmed per Published Panchanga"),
                )
            )

    result.sort(key=lambda o: o.date_str or "9999-99-99")
    for idx, occ in enumerate(result, start=1):
        occ.occurrence_key = str(idx)
    return result


def resolve_rule_for_month(
    rule: dict[str, Any],
    year: int,
    month: int,
    loc: TempleLocation,
    lang: str = "en",
    custom_festivals: list[dict[str, Any]] | None = None,
    disabled_festivals: list[str] | None = None,
    observance_overrides: dict[tuple[str, str], dict[str, Any]] | None = None,
) -> list[ComputedOccurrence]:
    """Compute all Gregorian dates (yyyy-MM-dd) in (year, month) matching the devotee's pooja rule."""
    raw_occs = _resolve_raw_rule_for_month(
        rule,
        year,
        month,
        loc,
        lang=lang,
        custom_festivals=custom_festivals,
        disabled_festivals=disabled_festivals,
    )
    cal_type = rule.get("calendar_type", "gregorian_date")
    if (
        observance_overrides
        and cal_type in _CONFIRMABLE_OBSERVANCE_TYPES
        and not (cal_type == "pradosha_pooja" and rule.get("pradosha_mode") == "selected_dates")
    ):
        return _apply_observance_overrides(
            raw_occs,
            rule,
            year,
            month,
            loc,
            lang,
            observance_overrides,
        )
    return raw_occs


def _resolve_raw_rule_for_month(
    rule: dict[str, Any],
    year: int,
    month: int,
    loc: TempleLocation,
    lang: str = "en",
    custom_festivals: list[dict[str, Any]] | None = None,
    disabled_festivals: list[str] | None = None,
) -> list[ComputedOccurrence]:
    """Raw astronomical computation for (year, month) before annual observance overrides."""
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
        and month not in _target_months_for_scope(rule, "gregorian")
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
        last_idx = next(
            (i for i, d in enumerate(all_days) if d.gregorian_date == last_day.gregorian_date),
            None,
        )
        opts: list[DateOption] = []
        if last_idx is not None and last_idx - 1 >= 0:
            opts.append(_build_option(all_days[last_idx - 1], loc, lang, extra="Previous day"))
        opts.append(_build_option(last_day, loc, lang, extra="Last day of month"))
        if last_idx is not None and last_idx + 1 < len(all_days):
            next_d = all_days[last_idx + 1]
            next_lbl = next_d.gregorian_date.strftime("%b %d").replace(" 0", " ")
            opts.append(_build_option(next_d, loc, lang, extra=f"Next day ({next_lbl})"))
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

    # 2. Weekly or Nth Weekday (optionally scoped to lunar/solar/gregorian month)
    if cal_type == "weekly":
        if rule.get("weekday_occurrence") is not None:
            return _resolve_nth_weekday(month_days, year, month, rule, loc, lang)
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

    # 4b. Satyanarayana Pooja (Monthly Lunar Purnima)
    if cal_type == "satyanarayana_purnima":
        return _resolve_purnima_satyanarayana(all_days, year, month, rule, loc, lang)

    # 4c. Pradosha Pooja (Evening Trayodashi for Shiva Panchayatana Sannidhi)
    if cal_type == "pradosha_pooja":
        return _resolve_pradosha_pooja(all_days, year, month, rule, loc, lang)

    # 4d. Specific Festival Day (delegates to Dharma Sindhu / Nirnaya Sindhu festival engine)
    if cal_type == "festival":
        from app.festivals import resolve_festival_dates_for_month

        f_key = str(rule.get("festival_key") or "").strip()
        matched_dates = resolve_festival_dates_for_month(
            f_key,
            year,
            month,
            loc,
            custom_festivals=custom_festivals,
            disabled_festivals=disabled_festivals,
        )
        day_map = {d.gregorian_date.strftime("%Y-%m-%d"): d for d in month_days}
        occurrences = []
        for k, d_str in enumerate(matched_dates, start=1):
            d_obj = day_map.get(d_str)
            occurrences.append(
                ComputedOccurrence(
                    occurrence_key=str(k),
                    date_str=d_str,
                    has_doubt=False,
                    panchanga_details=format_day_panchanga(d_obj, loc, lang) if d_obj else "",
                    rule_summary=summarize_rule(rule, lang, custom_festivals=custom_festivals),
                )
            )
        return occurrences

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


# 8-segment daytime Kaala tables (weekday: 0=Mon .. 6=Sun)
_RAHU_SEG = {0: 2, 1: 7, 2: 5, 3: 6, 4: 4, 5: 3, 6: 8}
_YAMAGANDA_SEG = {0: 4, 1: 3, 2: 2, 3: 1, 4: 7, 5: 6, 6: 5}
_GULIKA_SEG = {0: 6, 1: 5, 2: 4, 3: 3, 4: 2, 5: 1, 6: 7}

# 15-muhurta daytime Durmuhurtha table (inclusive 1-based Muhurta indices from Sunrise)
_DURMUHURTHA_SLOTS: dict[int, list[tuple[int, int]]] = {
    0: [(9, 9), (12, 12)],  # Monday
    1: [(4, 4)],            # Tuesday
    2: [(8, 8)],            # Wednesday
    3: [(6, 6), (12, 12)],  # Thursday
    4: [(4, 4), (12, 12)],  # Friday
    5: [(1, 2)],            # Saturday (1st & 2nd)
    6: [(14, 14)],          # Sunday
}


def _fmt_rel_jd(jd: float, ref_date: date, tz: ZoneInfo) -> str:
    dt = _jd_to_local_dt(jd, tz)
    if dt.date() == ref_date:
        return dt.strftime("%H:%M")
    return dt.strftime("%d %b %H:%M")


def get_day_details(d: date, loc: TempleLocation, lang: str = "en") -> dict[str, Any] | None:
    """Compute Yoga, Karana, Rahu Kaala, Yamaganda, Gulika Kaala, Brahmi Muhurta,
    Sumuhurtha, and Durmuhurtha (with start and end times) for a Gregorian date."""
    _, month_days = get_month_days(d.year, d.month, loc)
    day = next((x for x in month_days if x.gregorian_date == d), None)
    if day is None:
        return None

    tz = ZoneInfo(loc.timezone)
    sr = day.sunrise_jd
    ss = day.sunset_jd
    day_len = ss - sr
    octant = day_len / 8.0
    muhurta = day_len / 15.0
    day_end_jd = _dt_to_jd(datetime(d.year, d.month, d.day, 23, 59, 59, tzinfo=tz))

    def _seg_bounds(seg: int) -> dict[str, str]:
        s_jd = sr + (seg - 1) * octant
        e_jd = sr + seg * octant
        return {"start": _fmt_rel_jd(s_jd, d, tz), "end": _fmt_rel_jd(e_jd, d, tz)}

    with _SWE_LOCK:
        _set_ayanamsa(loc.ayanamsa)

        # Yogas overlapping daytime / civil date starting from Sunrise Yoga
        yogas: list[dict[str, str]] = []
        y_ang, _ = _yoga_angle_and_speed(sr)
        y_idx = int(y_ang // (360.0 / 27.0)) + 1
        y_start, y_end = _find_yoga_bounds(sr, y_idx)
        yogas.append({
            "name": label_yoga(y_idx, lang),
            "start": _fmt_rel_jd(y_start, d, tz),
            "end": _fmt_rel_jd(y_end, d, tz),
        })
        if y_end < day_end_jd:
            next_y_idx = 1 if y_idx == 27 else y_idx + 1
            _, ny_end = _find_yoga_bounds(y_end + 0.01, next_y_idx, known_start=y_end)
            yogas.append({
                "name": label_yoga(next_y_idx, lang),
                "start": _fmt_rel_jd(y_end, d, tz),
                "end": _fmt_rel_jd(ny_end, d, tz),
            })

        # Karanas starting from Sunrise through end of civil date
        karanas: list[dict[str, str]] = []
        k60 = int(_tithi_angle(sr) // 6.0) % 60
        k_start, k_end = _find_karana_bounds(sr, k60)
        karanas.append({
            "name": label_karana(_karana_id_from_60(k60), lang),
            "start": _fmt_rel_jd(k_start, d, tz),
            "end": _fmt_rel_jd(k_end, d, tz),
        })
        cur_k60, cur_end = k60, k_end
        while cur_end < day_end_jd and len(karanas) < 3:
            cur_k60 = (cur_k60 + 1) % 60
            _, nk_end = _find_karana_bounds(cur_end + 0.005, cur_k60, known_start=cur_end)
            karanas.append({
                "name": label_karana(_karana_id_from_60(cur_k60), lang),
                "start": _fmt_rel_jd(cur_end, d, tz),
                "end": _fmt_rel_jd(nk_end, d, tz),
            })
            cur_end = nk_end

    # Rahu Kaala, Yamaganda, Gulika Kaala
    rahu_kaala = _seg_bounds(_RAHU_SEG[day.weekday])
    yamaganda = _seg_bounds(_YAMAGANDA_SEG[day.weekday])
    gulika_kaala = _seg_bounds(_GULIKA_SEG[day.weekday])

    # Brahmi Muhurta (96 min to 48 min before local sunrise)
    brahmi_muhurta = {
        "start": _fmt_rel_jd(sr - 96.0 / 1440.0, d, tz),
        "end": _fmt_rel_jd(sr - 48.0 / 1440.0, d, tz),
    }

    # Sumuhurtha: Abhijit Muhurta (8th of 15 daytime muhurtas; on Wed Abhijit coincides
    # with Durmuhurtha so Godhuli Muhurta around sunset is surfaced instead)
    if day.weekday == 2:
        sumuhurtha = {
            "name": "Godhuli Muhurta (Wed Abhijit N/A)",
            "start": _fmt_rel_jd(ss - 12.0 / 1440.0, d, tz),
            "end": _fmt_rel_jd(ss + 12.0 / 1440.0, d, tz),
        }
    else:
        sumuhurtha = {
            "name": "Abhijit Muhurta",
            "start": _fmt_rel_jd(sr + 7.0 * muhurta, d, tz),
            "end": _fmt_rel_jd(sr + 8.0 * muhurta, d, tz),
        }

    # Durmuhurtha
    durmuhurthas = [
        {
            "start": _fmt_rel_jd(sr + (m_start - 1) * muhurta, d, tz),
            "end": _fmt_rel_jd(sr + m_end * muhurta, d, tz),
        }
        for m_start, m_end in _DURMUHURTHA_SLOTS[day.weekday]
    ]

    # Ontikoppal Chandramaana Year, Samvatsara, Gata Kali, Gata Shalivaahana Shaka
    # Before Ugadi (Jan..Apr while lunar month is Pushya/Magha/Phalguna >= 10),
    # the Hindu year started in Gregorian year - 1.
    hindu_year_start = (
        d.year - 1 if (d.month <= 4 and day.lunar_month >= 10) else d.year
    )
    gata_shaka = hindu_year_start - 78
    gata_kali = hindu_year_start + 3101
    samvatsara = label_samvatsara((gata_shaka + 11) % 60, lang)

    return {
        "yogas": yogas,
        "karanas": karanas,
        "rahu_kaala": rahu_kaala,
        "yamaganda": yamaganda,
        "gulika_kaala": gulika_kaala,
        "brahmi_muhurta": brahmi_muhurta,
        "sumuhurtha": sumuhurtha,
        "durmuhurthas": durmuhurthas,
        "samvatsara": samvatsara,
        "gata_kali": gata_kali,
        "gata_shalivaahana_shaka": gata_shaka,
    }


OBSERVANCE_DISPLAY_NAMES = {
    "sankashta_chaturthi": "Sankashta Hara Chaturthi",
    "satyanarayana_purnima": "Satyanarayana Pooja (Pournami)",
    "pradosha_pooja": "Pradosha Pooja",
}


def _candidate_detail_text(obs_type: str, day_obj: DayPanchanga, lang: str) -> str:
    if obs_type == "sankashta_chaturthi":
        mr_t = (
            label_tithi(day_obj.moonrise_paksha or day_obj.paksha, day_obj.moonrise_tithi_15, lang)
            if day_obj.moonrise_tithi_15
            else "-"
        )
        mr_pk = label_paksha(day_obj.moonrise_paksha or day_obj.paksha, lang)
        mr_str = day_obj.moonrise_ist or "N/A"
        end_t = (
            _fmt_jd_time(day_obj.moonrise_tithi_end_jd, "Asia/Kolkata")
            if day_obj.moonrise_tithi_end_jd
            else ""
        )
        return f"Moonrise {mr_str} | {mr_pk} {mr_t}" + (f" (ends {end_t})" if end_t else "")
    ss_t = label_tithi(day_obj.sunset_paksha, day_obj.sunset_tithi_15, lang)
    ss_pk = label_paksha(day_obj.sunset_paksha, lang)
    return f"Sunset {day_obj.sunset_ist} | {ss_pk} {ss_t}"


def get_annual_observances_for_confirmation(
    year: int,
    loc: TempleLocation,
    lang: str = "en",
    observance_filter: str = "",
) -> list[dict[str, Any]]:
    """Compute all yearly Sankashta, Satyanarayana Purnima, and Pradosha dates with +/-1 day candidates."""
    obs_types = (
        [observance_filter]
        if observance_filter in OBSERVANCE_DISPLAY_NAMES
        else list(_CONFIRMABLE_OBSERVANCE_TYPES)
    )
    rules_map = {
        "sankashta_chaturthi": {"calendar_type": "sankashta_chaturthi", "frequency": "monthly", "month_scope": "all"},
        "satyanarayana_purnima": {"calendar_type": "satyanarayana_purnima", "frequency": "monthly"},
        "pradosha_pooja": {"calendar_type": "pradosha_pooja", "frequency": "fortnightly", "pradosha_paksha": "both"},
    }
    rows: list[dict[str, Any]] = []
    for month in range(1, 13):
        all_days, _ = get_month_days(year, month, loc)
        day_idx_map = {d.gregorian_date: idx for idx, d in enumerate(all_days)}
        for obs_type in obs_types:
            occs = _resolve_raw_rule_for_month(rules_map[obs_type], year, month, loc, lang=lang)
            for occ in occs:
                if not occ.date_str:
                    continue
                comp_dt = date.fromisoformat(occ.date_str)
                idx = day_idx_map.get(comp_dt)
                candidates: list[dict[str, str]] = []
                if idx is not None:
                    for tag, offset in (("Previous Day", -1), ("Calculated", 0), ("Next Day", 1)):
                        ci = idx + offset
                        if 0 <= ci < len(all_days):
                            c_day = all_days[ci]
                            ds = c_day.gregorian_date.strftime("%Y-%m-%d")
                            wd = label_weekday(c_day.weekday, lang)
                            candidates.append({
                                "role": tag,
                                "date_str": ds,
                                "label": f"{tag}: {ds} ({wd}) — {_candidate_detail_text(obs_type, c_day, lang)}",
                            })
                rows.append({
                    "observance_type": obs_type,
                    "observance_label": OBSERVANCE_DISPLAY_NAMES[obs_type],
                    "year": year,
                    "month": month,
                    "month_label": label_gregorian_month(month, lang),
                    "occurrence_key": occ.occurrence_key,
                    "computed_date": occ.date_str,
                    "panchanga_details": occ.panchanga_details,
                    "has_doubt": occ.has_doubt,
                    "doubt_reason": occ.doubt_reason,
                    "candidates": candidates,
                })
    rows.sort(key=lambda r: (r["computed_date"], r["observance_type"]))
    return rows


def validate_published_panchanga_dates(
    year: int,
    observance_type: str,
    raw_dates: list[str],
    loc: TempleLocation,
    lang: str = "en",
) -> list[dict[str, Any]]:
    """Validate admin-entered Published Panchanga dates against calculated yearly occurrences."""
    if observance_type not in OBSERVANCE_DISPLAY_NAMES:
        raise ValueError(f"Unsupported observance type: {observance_type}")

    annual_rows = get_annual_observances_for_confirmation(
        year, loc, lang=lang, observance_filter=observance_type
    )
    results: list[dict[str, Any]] = []
    expected_tithi_30 = {
        "sankashta_chaturthi": {19},
        "satyanarayana_purnima": {15},
        "pradosha_pooja": {13, 28},
    }[observance_type]

    for raw in raw_dates:
        token = raw.strip()
        if not token:
            continue
        try:
            pub_dt = datetime.strptime(token, "%Y-%m-%d").date()
        except ValueError:
            results.append({
                "published_date": token,
                "status": "error",
                "status_label": "Invalid Date Format",
                "message": "Expected YYYY-MM-DD date format.",
                "matched": None,
            })
            continue

        if pub_dt.year != year:
            results.append({
                "published_date": token,
                "status": "error",
                "status_label": "Year Mismatch",
                "message": f"Date belongs to {pub_dt.year}, expected {year}.",
                "matched": None,
            })
            continue

        # Check astronomical Panchanga on the published date
        _, pub_mdays = get_month_days(pub_dt.year, pub_dt.month, loc)
        pub_day = next((x for x in pub_mdays if x.gregorian_date == pub_dt), None)
        astro_note = ""
        if pub_day is not None:
            touches_target = (
                pub_day.tithi_30 in expected_tithi_30
                or pub_day.sunset_tithi_30 in expected_tithi_30
                or (pub_day.moonrise_tithi_30 in expected_tithi_30 if pub_day.moonrise_tithi_30 else False)
            )
            astro_note = (
                f"Verified: target tithi touches {token} ({_candidate_detail_text(observance_type, pub_day, lang)})"
                if touches_target
                else f"Note: target tithi does not touch {token} at sunrise/sunset/moonrise ({_candidate_detail_text(observance_type, pub_day, lang)})"
            )

        # Find nearest calculated occurrence in annual_rows
        best_row = min(
            annual_rows,
            key=lambda r: abs((pub_dt - date.fromisoformat(r["computed_date"])).days),
            default=None,
        )
        if best_row is None:
            results.append({
                "published_date": token,
                "status": "error",
                "status_label": "No Occurrence",
                "message": "No calculated occurrence found in selected year.",
                "matched": None,
            })
            continue

        diff = (pub_dt - date.fromisoformat(best_row["computed_date"])).days
        if diff == 0:
            status = "exact"
            status_label = "Exact Match"
            msg = f"Matches calculated date {best_row['computed_date']}. {astro_note}"
        elif diff == -1:
            status = "shifted_prev"
            status_label = "Previous Day (-1 day)"
            msg = f"1 day earlier than calculated {best_row['computed_date']} (alternate Nirnaya Paddhati). {astro_note}"
        elif diff == 1:
            status = "shifted_next"
            status_label = "Next Day (+1 day)"
            msg = f"1 day later than calculated {best_row['computed_date']} (alternate Nirnaya Paddhati). {astro_note}"
        else:
            status = "warning"
            status_label = f"Mismatch ({diff:+d} days)"
            msg = f"{abs(diff)} days away from nearest calculated {best_row['computed_date']}. {astro_note}"

        results.append({
            "published_date": token,
            "status": status,
            "status_label": status_label,
            "message": msg.strip(),
            "matched": best_row,
            "diff_days": diff,
        })

    return results


def _samvatsara_for_day(day_obj: DayPanchanga, lang: str) -> str:
    d = day_obj.gregorian_date
    hindu_year_start = d.year - 1 if (d.month <= 4 and day_obj.lunar_month >= 10) else d.year
    gata_shaka = hindu_year_start - 78
    return label_samvatsara((gata_shaka + 11) % 60, lang)


def _moonrise_lunar_month_label(day_obj: DayPanchanga, lang: str) -> str:
    lm = day_obj.moonrise_lunar_month if day_obj.moonrise_lunar_month is not None else day_obj.lunar_month
    is_adh = day_obj.moonrise_is_adhika if day_obj.moonrise_lunar_month is not None else day_obj.is_adhika_month
    lbl = label_lunar_month(lm, lang)
    if is_adh:
        return f"{t('adhika_prefix', lang)} {lbl}"
    return lbl


def get_sankashta_report_header(
    year: int,
    month: int,
    loc: TempleLocation,
    lang: str = "en",
    observance_overrides: dict[tuple[str, str], dict[str, Any]] | None = None,
    override_current_date: str = "",
) -> dict[str, Any] | None:
    """Build Sankashta Hara Chaturthi report header Panchanga info using the effective
    confirmed (if set) or default calculated date, plus the next Chandramaana month's
    Sankashta Hara Chaturthi date, moonrise, and weekday."""
    sk_rule = {"calendar_type": "sankashta_chaturthi", "frequency": "monthly", "month_scope": "all"}
    cur_occs = resolve_rule_for_month(
        sk_rule,
        year,
        month,
        loc,
        lang=lang,
        observance_overrides=observance_overrides,
    )

    cur_date_str = ""
    if override_current_date and override_current_date != "SKIP":
        try:
            datetime.strptime(override_current_date, "%Y-%m-%d")
            cur_date_str = override_current_date
        except ValueError:
            cur_date_str = ""

    if not cur_date_str and cur_occs and cur_occs[0].date_str:
        cur_date_str = cur_occs[0].date_str
    if not cur_date_str:
        return None

    cur_computed_ref = (
        (cur_occs[0].override_computed_date or cur_occs[0].date_str)
        if cur_occs
        else cur_date_str
    )

    cur_dt = date.fromisoformat(cur_date_str)
    _, cur_mdays = get_month_days(cur_dt.year, cur_dt.month, loc)
    cur_day = next((x for x in cur_mdays if x.gregorian_date == cur_dt), None)
    if cur_day is None:
        return None

    samvatsara = _samvatsara_for_day(cur_day, lang)
    chandramaana_month = _moonrise_lunar_month_label(cur_day, lang)
    moonrise_ist = cur_day.moonrise_ist or t("no_moonrise_label", lang)
    weekday = label_weekday(cur_day.weekday, lang)

    # Locate next Chandramaana month's Sankashta Hara Chaturthi (scanning up to +3 Gregorian months)
    next_info: dict[str, str] = {}
    for offset in range(0, 4):
        m_total = (year * 12 + (month - 1)) + offset
        ny = m_total // 12
        nm = (m_total % 12) + 1
        next_occs = resolve_rule_for_month(
            sk_rule,
            ny,
            nm,
            loc,
            lang=lang,
            observance_overrides=observance_overrides,
        )
        for n_occ in next_occs:
            nd_str = n_occ.date_str or ""
            n_comp_ref = n_occ.override_computed_date or nd_str
            if not nd_str or nd_str <= cur_date_str or n_comp_ref == cur_computed_ref:
                continue
            n_dt = date.fromisoformat(nd_str)
            _, n_mdays = get_month_days(n_dt.year, n_dt.month, loc)
            n_day = next((x for x in n_mdays if x.gregorian_date == n_dt), None)
            if n_day is None:
                continue
            next_info = {
                "next_date_str": nd_str,
                "next_chandramaana_month": _moonrise_lunar_month_label(n_day, lang),
                "next_moonrise_ist": n_day.moonrise_ist or t("no_moonrise_label", lang),
                "next_weekday": label_weekday(n_day.weekday, lang),
            }
            break
        if next_info:
            break

    return {
        "samvatsara": samvatsara,
        "chandramaana_month": chandramaana_month,
        "date_str": cur_date_str,
        "moonrise_ist": moonrise_ist,
        "weekday": weekday,
        **next_info,
    }
