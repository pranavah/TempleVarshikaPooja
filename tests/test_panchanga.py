"""Tests for the Ontikoppal (Amavasyanta) Panchanga, Solar, and Gregorian rule engine."""

from __future__ import annotations

from datetime import date, timedelta
import re

from app.panchanga import (
    TempleLocation,
    get_annual_observances_for_confirmation,
    get_day_details,
    get_month_days,
    resolve_rule_for_month,
    validate_published_panchanga_dates,
)

LOC = TempleLocation(
    city="Mysuru",
    latitude=12.2958,
    longitude=76.6394,
    elevation=760.0,
    timezone="Asia/Kolkata",
    ayanamsa="lahiri",
    solar_rule="sunset",
)

YYYY_MM_DD = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def test_gregorian_yearly_and_monthly_with_feb_overflow() -> None:
    rule_jan1 = {
        "calendar_type": "gregorian_date",
        "frequency": "yearly",
        "gregorian_month": 1,
        "gregorian_day": 1,
    }
    res_jan = resolve_rule_for_month(rule_jan1, 2026, 1, LOC)
    assert len(res_jan) == 1
    assert res_jan[0].date_str == "2026-01-01"
    assert not res_jan[0].has_doubt
    assert resolve_rule_for_month(rule_jan1, 2026, 2, LOC) == []

    # 30th of every month: Feb 2026 has only 28 days -> doubt with Feb 28 & Skip options
    rule_30 = {
        "calendar_type": "gregorian_date",
        "frequency": "monthly",
        "gregorian_day": 30,
    }
    res_feb = resolve_rule_for_month(rule_30, 2026, 2, LOC)
    assert len(res_feb) == 1
    assert res_feb[0].has_doubt is True
    assert res_feb[0].date_str == "2026-02-28"
    assert any(opt.date_str == "SKIP" for opt in res_feb[0].options)

    res_jul = resolve_rule_for_month(rule_30, 2026, 7, LOC)
    assert len(res_jul) == 1
    assert res_jul[0].date_str == "2026-07-30"
    assert not res_jul[0].has_doubt


def test_amavasyanta_chaitra_ugadi_and_ramanavami_2026() -> None:
    # Chaitra Shukla Prathama (Ugadi 2026) is 2026-03-19 (Kshaya Prathama: starts 06:53 after sunrise on Mar 19)
    ugadi = resolve_rule_for_month(
        {
            "calendar_type": "lunar_tithi",
            "frequency": "yearly",
            "lunar_month": 1,
            "paksha": "shukla",
            "tithi": 1,
        },
        2026,
        3,
        LOC,
    )
    assert len(ugadi) == 1
    assert ugadi[0].date_str == "2026-03-19"
    assert ugadi[0].has_doubt is True
    assert "Kshaya" in ugadi[0].doubt_reason
    assert [o.date_str for o in ugadi[0].options] == ["2026-03-19", "2026-03-20"]

    # Chaitra Shukla Navami (Rama Navami 2026) is late March 2026
    navami = resolve_rule_for_month(
        {
            "calendar_type": "lunar_tithi",
            "frequency": "yearly",
            "lunar_month": 1,
            "paksha": "shukla",
            "tithi": 9,
        },
        2026,
        3,
        LOC,
    )
    assert len(navami) == 1
    assert YYYY_MM_DD.match(navami[0].date_str or "")
    assert navami[0].date_str in ("2026-03-26", "2026-03-27")


def test_lunar_month_nakshatra_and_adhika_maasa_2026() -> None:
    # Chaitra + Punarvasu Nakshatra (7)
    res = resolve_rule_for_month(
        {
            "calendar_type": "lunar_nakshatra",
            "frequency": "yearly",
            "lunar_month": 1,
            "nakshatra": 7,
        },
        2026,
        3,
        LOC,
    )
    assert len(res) == 1
    assert YYYY_MM_DD.match(res[0].date_str or "")

    # 2026 has Adhika Jyeshtha in May-June; with adhika_preference='nija' only Nija Jyeshtha matches
    nija_rule = {
        "calendar_type": "lunar_tithi",
        "frequency": "yearly",
        "lunar_month": 3,  # Jyeshtha
        "paksha": "shukla",
        "tithi": 11,
        "adhika_preference": "nija",
    }
    may_res = resolve_rule_for_month(nija_rule, 2026, 5, LOC)
    jun_res = resolve_rule_for_month(nija_rule, 2026, 6, LOC)
    # May 2026 Ekadashi in Adhika Jyeshtha should NOT trigger Nija Jyeshtha
    assert len(may_res) == 0
    assert len(jun_res) == 1


def test_gregorian_month_with_two_krishna_chaturthis_selects_first() -> None:
    # Find a Gregorian month in 2026 where Krishna Paksha Chaturthi occurs twice
    rule = {
        "calendar_type": "gregorian_lunar_tithi",
        "frequency": "yearly",
        "gregorian_month": 1,
        "paksha": "krishna",
        "tithi": 4,
    }
    found_double = None
    for m in range(1, 13):
        r = dict(rule, gregorian_month=m)
        res = resolve_rule_for_month(r, 2026, m, LOC)
        if res and "Occurs 2 times" in res[0].doubt_reason:
            found_double = (m, res[0])
            break
    # Note: Even if a given year doesn't double Krishna Chaturthi, check 2025/2026/2027
    if found_double is None:
        for y in (2025, 2027):
            for m in range(1, 13):
                r = dict(rule, gregorian_month=m)
                res = resolve_rule_for_month(r, y, m, LOC)
                if res and "Occurs 2 times" in res[0].doubt_reason:
                    found_double = (m, res[0])
                    break
            if found_double:
                break

    assert found_double is not None
    _, occ = found_double
    assert occ.has_doubt is True
    assert len(occ.options) >= 2
    assert occ.date_str == occ.options[0].date_str  # 1st occurrence selected!


def test_solar_combinations_simha_dhanu() -> None:
    # Simha Maasa (5) Krishna Paksha Chaturthi (August/September 2026)
    simha_chaturthi = resolve_rule_for_month(
        {
            "calendar_type": "solar_lunar_tithi",
            "frequency": "yearly",
            "solar_month": 5,
            "paksha": "krishna",
            "tithi": 4,
        },
        2026,
        8,
        LOC,
    ) + resolve_rule_for_month(
        {
            "calendar_type": "solar_lunar_tithi",
            "frequency": "yearly",
            "solar_month": 5,
            "paksha": "krishna",
            "tithi": 4,
        },
        2026,
        9,
        LOC,
    )
    assert len(simha_chaturthi) == 1
    assert YYYY_MM_DD.match(simha_chaturthi[0].date_str or "")

    # Dhanurmaasa (9) Shukla Paksha Ekadashi (Dec 2026 / Jan 2027)
    dhanu_ekadashi = resolve_rule_for_month(
        {
            "calendar_type": "solar_lunar_tithi",
            "frequency": "yearly",
            "solar_month": 9,
            "paksha": "shukla",
            "tithi": 11,
        },
        2026,
        12,
        LOC,
    )
    assert len(dhanu_ekadashi) == 1
    assert YYYY_MM_DD.match(dhanu_ekadashi[0].date_str or "")

    # Shravana Nakshatra (22) of Simha Maasa (5)
    simha_shravana = resolve_rule_for_month(
        {
            "calendar_type": "solar_nakshatra",
            "frequency": "yearly",
            "solar_month": 5,
            "nakshatra": 22,
        },
        2026,
        8,
        LOC,
    ) + resolve_rule_for_month(
        {
            "calendar_type": "solar_nakshatra",
            "frequency": "yearly",
            "solar_month": 5,
            "nakshatra": 22,
        },
        2026,
        9,
        LOC,
    )
    assert len(simha_shravana) >= 1
    assert YYYY_MM_DD.match(simha_shravana[0].date_str or "")

    # Solar Tedi 1 of Simha Maasa (mid-August)
    simha_tedi_1 = resolve_rule_for_month(
        {
            "calendar_type": "solar_date",
            "frequency": "yearly",
            "solar_month": 5,
            "solar_tedi": 1,
        },
        2026,
        8,
        LOC,
    )
    assert len(simha_tedi_1) == 1
    assert simha_tedi_1[0].date_str.startswith("2026-08-")


def test_weekly_and_kartika_mondays() -> None:
    # Every Saturday in Nov 2026
    sats = resolve_rule_for_month(
        {
            "calendar_type": "weekly",
            "frequency": "weekly",
            "month_scope": "all",
            "weekday": 5,
        },
        2026,
        11,
        LOC,
    )
    assert [s.date_str for s in sats] == ["2026-11-07", "2026-11-14", "2026-11-21", "2026-11-28"]

    # Every Monday of Kartika Maasa (8) in Nov 2026 (Kartika started Nov 10 -> 3 Mondays in Nov, 1 in Dec)
    kartika_mons = resolve_rule_for_month(
        {
            "calendar_type": "weekly",
            "frequency": "weekly",
            "month_scope": "lunar",
            "lunar_month": 8,
            "weekday": 0,
        },
        2026,
        11,
        LOC,
    )
    assert [m.date_str for m in kartika_mons] == ["2026-11-16", "2026-11-23", "2026-11-30"]
    _, nov_days = get_month_days(2026, 11, LOC)
    nov_map = {d.gregorian_date.strftime("%Y-%m-%d"): d for d in nov_days}
    for occ in kartika_mons:
        d = nov_map[occ.date_str]
        assert d.weekday == 0
        assert d.lunar_month == 8


def test_sankashta_chaturthi_moonrise_rule() -> None:
    # Nov 2026: Sankashta Chaturthi falls on 2026-11-27 (Krishna Chaturthi at moonrise),
    # whereas at sunrise 2026-11-28 had Krishna Chaturthi for 10 mins!
    res = resolve_rule_for_month(
        {
            "calendar_type": "sankashta_chaturthi",
            "frequency": "monthly",
            "month_scope": "all",
        },
        2026,
        11,
        LOC,
    )
    assert len(res) == 1
    assert res[0].date_str == "2026-11-27"


def test_nth_weekday_of_lunar_solar_and_every_month() -> None:
    # 1st Saturday and 2nd Saturday of Shravana Maasa (lunar_month=5) in 2026
    # Find all Saturdays of Shravana Maasa across Aug & Sep 2026 to verify exact 1st & 2nd order
    all_shravana_sats = resolve_rule_for_month(
        {
            "calendar_type": "weekly",
            "frequency": "weekly",
            "month_scope": "lunar",
            "lunar_month": 5,
            "weekday": 5,
        },
        2026,
        8,
        LOC,
    ) + resolve_rule_for_month(
        {
            "calendar_type": "weekly",
            "frequency": "weekly",
            "month_scope": "lunar",
            "lunar_month": 5,
            "weekday": 5,
        },
        2026,
        9,
        LOC,
    )
    assert len(all_shravana_sats) >= 4

    sat_1 = resolve_rule_for_month(
        {
            "calendar_type": "weekly",
            "frequency": "yearly",
            "month_scope": "lunar",
            "lunar_month": 5,
            "weekday": 5,
            "weekday_occurrence": 1,
        },
        2026,
        8,
        LOC,
    ) + resolve_rule_for_month(
        {
            "calendar_type": "weekly",
            "frequency": "yearly",
            "month_scope": "lunar",
            "lunar_month": 5,
            "weekday": 5,
            "weekday_occurrence": 1,
        },
        2026,
        9,
        LOC,
    )
    sat_2 = resolve_rule_for_month(
        {
            "calendar_type": "weekly",
            "frequency": "yearly",
            "month_scope": "lunar",
            "lunar_month": 5,
            "weekday": 5,
            "weekday_occurrence": 2,
        },
        2026,
        8,
        LOC,
    ) + resolve_rule_for_month(
        {
            "calendar_type": "weekly",
            "frequency": "yearly",
            "month_scope": "lunar",
            "lunar_month": 5,
            "weekday": 5,
            "weekday_occurrence": 2,
        },
        2026,
        9,
        LOC,
    )
    assert [s.date_str for s in sat_1] == [all_shravana_sats[0].date_str]
    assert [s.date_str for s in sat_2] == [all_shravana_sats[1].date_str]
    assert "1st Saturday" in sat_1[0].rule_summary
    assert "2nd Saturday" in sat_2[0].rule_summary

    # 2nd Saturday of Simha Maasa (solar_month=5) in 2026
    simha_sat_2 = resolve_rule_for_month(
        {
            "calendar_type": "weekly",
            "frequency": "yearly",
            "month_scope": "solar",
            "solar_month": 5,
            "weekday": 5,
            "weekday_occurrence": 2,
        },
        2026,
        8,
        LOC,
    ) + resolve_rule_for_month(
        {
            "calendar_type": "weekly",
            "frequency": "yearly",
            "month_scope": "solar",
            "solar_month": 5,
            "weekday": 5,
            "weekday_occurrence": 2,
        },
        2026,
        9,
        LOC,
    )
    assert len(simha_sat_2) == 1
    assert "2nd Saturday" in simha_sat_2[0].rule_summary

    # 2nd Saturday of every Gregorian month (Nov 2026 -> 2026-11-14)
    every_month_sat2 = resolve_rule_for_month(
        {
            "calendar_type": "weekly",
            "frequency": "monthly",
            "month_scope": "all",
            "weekday": 5,
            "weekday_occurrence": 2,
        },
        2026,
        11,
        LOC,
    )
    assert [s.date_str for s in every_month_sat2] == ["2026-11-14"]

    # 1st Monday of every Lunar month (Nov 2026 -> Kartika started Nov 10 -> 2026-11-16)
    every_lunar_mon1 = resolve_rule_for_month(
        {
            "calendar_type": "weekly",
            "frequency": "monthly",
            "month_scope": "every_lunar",
            "weekday": 0,
            "weekday_occurrence": 1,
        },
        2026,
        11,
        LOC,
    )
    assert [m.date_str for m in every_lunar_mon1] == ["2026-11-16"]


def test_day_details_yoga_karana_kaala_and_muhurtas() -> None:
    # 2026-11-30 is Monday (Mysuru)
    mon = get_day_details(date(2026, 11, 30), LOC, lang="en")
    assert mon is not None
    assert len(mon["yogas"]) >= 1
    assert mon["yogas"][0]["name"] == "Indra"
    assert mon["yogas"][0]["start"] and mon["yogas"][0]["end"]
    assert [k["name"] for k in mon["karanas"]] == ["Vishti (Bhadra)", "Bava"]
    assert mon["rahu_kaala"] == {"start": "07:56", "end": "09:21"}
    assert mon["yamaganda"] == {"start": "10:46", "end": "12:11"}
    assert mon["gulika_kaala"] == {"start": "13:37", "end": "15:02"}
    assert mon["brahmi_muhurta"] == {"start": "04:55", "end": "05:43"}
    assert mon["sumuhurtha"] == {"name": "Abhijit Muhurta", "start": "11:49", "end": "12:34"}
    assert mon["durmuhurthas"] == [
        {"start": "12:34", "end": "13:20"},
        {"start": "14:50", "end": "15:36"},
    ]

    # 2026-12-02 is Wednesday: Abhijit is excluded so Godhuli Muhurta is surfaced
    wed = get_day_details(date(2026, 12, 2), LOC, lang="en")
    assert wed is not None
    assert "Godhuli Muhurta" in wed["sumuhurtha"]["name"]
    assert len(wed["durmuhurthas"]) == 1


def test_weekly_multiple_months_selection() -> None:
    # Last Sunday (weekday=6, weekday_occurrence=-1) of every alternate Gregorian month (Jan, Mar, May, Jul, Sep, Nov)
    rule_greg = {
        "calendar_type": "weekly",
        "frequency": "monthly",
        "month_scope": "gregorian",
        "gregorian_months": [1, 3, 5, 7, 9, 11],
        "weekday": 6,
        "weekday_occurrence": -1,
    }
    found = []
    for m in range(1, 13):
        occs = resolve_rule_for_month(rule_greg, 2026, m, LOC)
        found.extend([o.date_str for o in occs])
    assert found == [
        "2026-01-25",
        "2026-03-29",
        "2026-05-31",
        "2026-07-26",
        "2026-09-27",
        "2026-11-29",
    ]

    # Last Sunday of selected alternate Lunar months (Chaitra=1, Jyeshtha=3, Shravana=5, Ashvayuja=7, Margashira=9, Magha=11)
    rule_lunar = {
        "calendar_type": "weekly",
        "frequency": "monthly",
        "month_scope": "lunar",
        "lunar_months": [1, 3, 5, 7, 9, 11],
        "weekday": 6,
        "weekday_occurrence": -1,
        "adhika_preference": "nija",
    }
    lunar_dates = []
    for m in range(1, 13):
        for o in resolve_rule_for_month(rule_lunar, 2026, m, LOC):
            lunar_dates.append(o.date_str)
            assert date.fromisoformat(o.date_str).weekday() == 6
    # Margashira (9) spans Dec 10, 2026 - Jan 8, 2027 so its last Sunday falls on 2027-01-03
    assert len(lunar_dates) == 5
    jan27_occs = resolve_rule_for_month(rule_lunar, 2027, 1, LOC)
    assert [o.date_str for o in jan27_occs] == ["2027-01-03"]

    # Selected Solar months (Mesha=1, Simha=5, Dhanu=9)
    rule_solar = {
        "calendar_type": "weekly",
        "frequency": "monthly",
        "month_scope": "solar",
        "solar_months": [1, 5, 9],
        "weekday": 6,
        "weekday_occurrence": -1,
    }
    solar_dates = []
    for m in range(1, 13):
        for o in resolve_rule_for_month(rule_solar, 2026, m, LOC):
            solar_dates.append(o.date_str)
            assert date.fromisoformat(o.date_str).weekday() == 6
    assert len(solar_dates) == 3


def test_doubt_options_include_both_previous_and_next_days() -> None:
    # 1) Gregorian Feb 30 overflow: includes Feb 27 (prev), Feb 28 (last), Mar 1 (next), and SKIP
    res_feb = resolve_rule_for_month(
        {
            "calendar_type": "gregorian_date",
            "frequency": "monthly",
            "gregorian_month": 2,
            "gregorian_day": 30,
        },
        2026,
        2,
        LOC,
    )
    assert len(res_feb) == 1
    assert res_feb[0].has_doubt is True
    feb_opt_dates = [o.date_str for o in res_feb[0].options]
    assert "2026-02-27" in feb_opt_dates
    assert "2026-02-28" in feb_opt_dates
    assert "2026-03-01" in feb_opt_dates
    assert "SKIP" in feb_opt_dates

    # 2) Any non-Kshaya Panchanga boundary / vriddhi / adhika doubt includes BOTH prev day and next day
    boundary_checked = 0
    for lm in range(1, 13):
        for paksha in ("shukla", "krishna"):
            for tithi in range(1, 16):
                rule = {
                    "calendar_type": "lunar_tithi",
                    "frequency": "yearly",
                    "lunar_month": lm,
                    "paksha": paksha,
                    "tithi": tithi,
                    "adhika_preference": "nija",
                }
                for m in range(1, 13):
                    for occ in resolve_rule_for_month(rule, 2026, m, LOC):
                        if occ.has_doubt and "Kshaya" not in occ.doubt_reason and occ.date_str:
                            d_cur = date.fromisoformat(occ.date_str)
                            d_prev = (d_cur - timedelta(days=1)).isoformat()
                            d_next = (d_cur + timedelta(days=1)).isoformat()
                            opt_dates = {o.date_str for o in occ.options}
                            assert d_prev in opt_dates, f"Missing prev day {d_prev} for {occ}"
                            assert occ.date_str in opt_dates
                            assert d_next in opt_dates, f"Missing next day {d_next} for {occ}"
                            boundary_checked += 1
                            if boundary_checked >= 10:
                                return
    assert boundary_checked >= 1


def test_samvatsara_gata_kali_and_shalivaahana_shaka() -> None:
    # Before Ugadi 2026 (2026-03-10 -> Phalguna): Vishvavasu (1947 Shaka, 5126 Kali)
    det_before = get_day_details(date(2026, 3, 10), LOC, lang="en")
    assert det_before is not None
    assert det_before["samvatsara"] == "Vishvavasu"
    assert det_before["gata_shalivaahana_shaka"] == 1947
    assert det_before["gata_kali"] == 5126

    # After Ugadi 2026 (2026-12-03 -> Kartika): Parabhava (1948 Shaka, 5127 Kali)
    det_after = get_day_details(date(2026, 12, 3), LOC, lang="en")
    assert det_after is not None
    assert det_after["samvatsara"] == "Parabhava"
    assert det_after["gata_shalivaahana_shaka"] == 1948
    assert det_after["gata_kali"] == 5127

    det_kn = get_day_details(date(2026, 12, 3), LOC, lang="kn")
    assert det_kn is not None
    assert det_kn["samvatsara"] == "ಪರಾಭವ"


def test_annual_observance_candidates_and_published_validation() -> None:
    rows = get_annual_observances_for_confirmation(
        2026, LOC, lang="en", observance_filter="sankashta_chaturthi"
    )
    assert len(rows) >= 12
    nov_sk = next(r for r in rows if r["month"] == 11)
    assert nov_sk["computed_date"] == "2026-11-27"
    assert [c["date_str"] for c in nov_sk["candidates"]] == [
        "2026-11-26",
        "2026-11-27",
        "2026-11-28",
    ]

    # Validate published dates: 1 exact, 1 shifted to next day (+1), 1 shifted to previous day (-1)
    jan_sk = next(r for r in rows if r["month"] == 1)
    feb_sk = next(r for r in rows if r["month"] == 2)
    feb_prev = (date.fromisoformat(feb_sk["computed_date"]) - timedelta(days=1)).isoformat()
    val_res = validate_published_panchanga_dates(
        2026,
        "sankashta_chaturthi",
        [jan_sk["computed_date"], feb_prev, "2026-11-28", "bad-date"],
        LOC,
        lang="en",
    )
    assert [v["status"] for v in val_res] == ["exact", "shifted_prev", "shifted_next", "error"]
    assert val_res[1]["matched"]["computed_date"] == feb_sk["computed_date"]
    assert val_res[2]["matched"]["computed_date"] == "2026-11-27"
