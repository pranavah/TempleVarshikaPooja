"""Tests for Karnataka / Ontikoppal Panchanga festivals, vratas, sankramanas, and Panchanga Explorer rendering."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import AppConfig
from app.db import DatabaseManager
from app.festivals import get_month_observances
from app.main import create_app
from app.panchanga import TempleLocation

LOC = TempleLocation(
    city="Mysuru",
    latitude=12.2958,
    longitude=76.6394,
    elevation=760.0,
    timezone="Asia/Kolkata",
    ayanamsa="lahiri",
    solar_rule="sunset",
)


def _make_client(tmp_path: Path) -> TestClient:
    cfg = AppConfig(
        app_name="Test Festivals App",
        secret_key="test-festivals-secret-key",
        mongodb_uri="mongodb://invalid:27017",
        mongodb_db="test_festivals_db",
        use_mock_fallback=True,
        mock_data_file=tmp_path / "festivals_db.json",
        default_admin_username="admin",
        default_admin_password="secret123",
        default_temple_name="Sri Temple",
        default_temple_name_kn="",
        default_temple_name_sa="",
        default_organization_type="trust",
        default_organization_name="",
        default_temple_address="",
        default_temple_phone="",
        default_temple_email="",
        default_city="Mysuru",
        default_latitude=12.2958,
        default_longitude=76.6394,
        default_elevation=760.0,
        default_timezone="Asia/Kolkata",
        default_ayanamsa="lahiri",
        default_solar_rule="sunset",
    )
    db = DatabaseManager(cfg, force_mock=True)
    app = create_app(config=cfg, db_manager=db)
    return TestClient(app)


def _all_names(obs: dict) -> set[str]:
    names: set[str] = set()
    for badges in obs["day_badges"].values():
        for b in badges:
            names.add(b["name"])
    return names


def _dates_for_badge(obs: dict, badge_name: str) -> list[str]:
    return sorted(
        d_str
        for d_str, badges in obs["day_badges"].items()
        if any(b["name"] == badge_name for b in badges)
    )


def test_spring_and_vaishakha_festivals_2026():
    mar = get_month_observances(2026, 3, LOC)
    mar_names = _all_names(mar)
    assert _dates_for_badge(mar, "Yugaadi Amavasye") == ["2026-03-18"]
    assert _dates_for_badge(mar, "Chandramaana Yugadi") == ["2026-03-19"]
    assert "Sri Ramanuja Jayanti" in mar_names
    assert _dates_for_badge(mar, "Chandramana Sri Rama Navami") == ["2026-03-26"]
    assert "Meena Sankramana" in mar_names
    assert any("Maasa Shivaraatri" in n for n in mar_names)

    apr = get_month_observances(2026, 4, LOC)
    apr_names = _all_names(apr)
    assert _dates_for_badge(apr, "Sri Hanumajjayanti") == ["2026-04-02"]
    assert "Soura Yugadi" in apr_names
    assert "Mesha Sankramana" in apr_names
    assert _dates_for_badge(apr, "Akshaya Trutiya") == ["2026-04-20"]
    assert "Sri Shankara Jayanti" in apr_names
    assert _dates_for_badge(apr, "Sri Narasimha Jayanti") == ["2026-04-30"]

    may = get_month_observances(2026, 5, LOC)
    assert "Shanishvara Jayanti" in _all_names(may)
    assert "Vrishabha Sankramana" in _all_names(may)


def test_ashadha_shravana_bhadrapada_2026():
    jul = get_month_observances(2026, 7, LOC)
    jul_names = _all_names(jul)
    assert "Dakshinaayana Punyakaala" in jul_names
    assert "Karkataka Sankramana" in jul_names
    assert "Prathama Ekadashi" in jul_names
    assert "Guru Purnima" in jul_names

    aug = get_month_observances(2026, 8, LOC)
    aug_names = _all_names(aug)
    assert "Chamundeshwari Janmotsava" in aug_names
    assert "Naagara Panchami" in aug_names
    assert "Varamahalakshmi Vrata" in aug_names
    assert "Rig Upaakarma" in aug_names
    assert "Yajurveda Upaakarma" in aug_names
    assert "Shraavana Somavaara" in aug_names
    assert "Shraavana Shanivaara" in aug_names
    # Every Shraavana Somavaara must fall on Monday; Shanivaara on Saturday
    for d_str in _dates_for_badge(aug, "Shraavana Somavaara"):
        assert date.fromisoformat(d_str).weekday() == 0
    for d_str in _dates_for_badge(aug, "Shraavana Shanivaara"):
        assert date.fromisoformat(d_str).weekday() == 5

    sep = get_month_observances(2026, 9, LOC)
    sep_names = _all_names(sep)
    assert "Sri Krishna Janmashtami" in sep_names
    assert "Sri Krishna Jayanti" in sep_names
    assert "Sri Svarna Gouri Vrata" in sep_names
    assert "Sri Varasiddhi Vinaayaka Vrata" in sep_names
    assert "Rishi Panchami" in sep_names
    assert "Saamaveda Upaakarma" in sep_names
    assert "Vaamana Jayanti" in sep_names
    assert "Ananta Chaturdashi" in sep_names
    assert "Mahaalaya Paksha Aarambha" in sep_names

    # Ganeshotsavam span from Sri Varasiddhi Vinaayaka Vrata to Ananta Chaturdashi inclusive
    gv_dates = _dates_for_badge(sep, "Sri Ganeshotsavam")
    vv_date = _dates_for_badge(sep, "Sri Varasiddhi Vinaayaka Vrata")[0]
    ac_date = _dates_for_badge(sep, "Ananta Chaturdashi")[0]
    assert vv_date == "2026-09-14"
    assert _dates_for_badge(sep, "Rishi Panchami") == ["2026-09-15"]
    assert gv_dates[0] == vv_date
    assert gv_dates[-1] == ac_date
    assert len(gv_dates) == (date.fromisoformat(ac_date) - date.fromisoformat(vv_date)).days + 1
    assert any(s["name"] == "Sri Ganeshotsavam" for s in sep["spans"])


def test_vinayaka_vrata_dharma_nirnaya_sindhu_edge_cases():
    # 2022: Chaturthi starts after Madhyahna on Aug 30, covers full Madhyahna on Aug 31;
    # Ganeshotsavam spans across Aug 31 -> Sep 9 boundary.
    aug22 = get_month_observances(2022, 8, LOC)
    sep22 = get_month_observances(2022, 9, LOC)
    assert _dates_for_badge(aug22, "Sri Varasiddhi Vinaayaka Vrata") == ["2022-08-31"]
    assert _dates_for_badge(aug22, "Sri Ganeshotsavam") == ["2022-08-31"]
    assert _dates_for_badge(sep22, "Sri Ganeshotsavam")[0] == "2022-09-01"
    assert _dates_for_badge(sep22, "Sri Ganeshotsavam")[-1] == "2022-09-09"

    # 2023: Partial Madhyahna on Sep 18 (starts 12:39) vs full Madhyahna on Sep 19 -> Sep 19
    sep23 = get_month_observances(2023, 9, LOC)
    assert _dates_for_badge(sep23, "Sri Varasiddhi Vinaayaka Vrata") == ["2023-09-19"]

    # 2024, 2025, 2027 standard Madhyahna cases
    assert _dates_for_badge(get_month_observances(2024, 9, LOC), "Sri Varasiddhi Vinaayaka Vrata") == ["2024-09-07"]
    assert _dates_for_badge(get_month_observances(2025, 8, LOC), "Sri Varasiddhi Vinaayaka Vrata") == ["2025-08-27"]
    assert _dates_for_badge(get_month_observances(2027, 9, LOC), "Sri Varasiddhi Vinaayaka Vrata") == ["2027-09-04"]

    # 2032: Sunrise Chaturthi on Sep 9 ends before Madhyahna (10:51); full Madhyahna is on Sep 8 -> Sep 8
    sep32 = get_month_observances(2032, 9, LOC)
    assert _dates_for_badge(sep32, "Sri Varasiddhi Vinaayaka Vrata") == ["2032-09-08"]


def test_ashvayuja_kartika_margashira_2026():
    oct_obs = get_month_observances(2026, 10, LOC)
    oct_names = _all_names(oct_obs)
    assert "Mahaalaya Amavasya" in oct_names
    assert "Sharannavaraatri Utsavam" in oct_names
    assert _dates_for_badge(oct_obs, "Sarasvati Pooje") == ["2026-10-17"]
    assert _dates_for_badge(oct_obs, "Durga Ashtami") == ["2026-10-19"]
    assert _dates_for_badge(oct_obs, "Mahaa Navami") == ["2026-10-20"]
    assert _dates_for_badge(oct_obs, "Ayudha Pooje") == ["2026-10-20"]
    assert _dates_for_badge(oct_obs, "Vijaya Dashami") == ["2026-10-21"]
    assert _dates_for_badge(oct_obs, "Vijaya Dashami Utsavam") == ["2026-10-21"]
    assert any(s["name"] == "Sharannavaraatri Utsavam" for s in oct_obs["spans"])
    # Sarasvati Pooje must fall inside Sharannavaraatri dates
    sn_dates = set(_dates_for_badge(oct_obs, "Sharannavaraatri Utsavam"))
    sp_dates = _dates_for_badge(oct_obs, "Sarasvati Pooje")
    assert len(sp_dates) == 1 and sp_dates[0] in sn_dates

    nov = get_month_observances(2026, 11, LOC)
    nov_names = _all_names(nov)
    assert _dates_for_badge(nov, "Dhanvantri Trayodashi") == ["2026-11-06"]
    assert _dates_for_badge(nov, "Neeru Tumbo Habba") == ["2026-11-07"]
    assert _dates_for_badge(nov, "Naraka Chaturdashi") == ["2026-11-08"]
    assert "Mahaabhishekam to Sri Varasiddhi Vinaayaka Swami" in nov_names
    assert _dates_for_badge(nov, "Dhanalakshmi Pooja") == ["2026-11-08"]
    assert _dates_for_badge(nov, "Deepaavali Amavasye") == ["2026-11-08"]
    assert _dates_for_badge(nov, "Bali Paadyami") == ["2026-11-10"]
    assert "Skanda Shashti" in nov_names
    assert _dates_for_badge(nov, "Utthaana Dvaadashi") == ["2026-11-21"]
    assert "Kaartika Somavaara" in nov_names
    # Last Monday of Kartika 2026 falls in Dec, so Nov 30 must NOT be Kone Kaartika Somavaara
    assert "Kone Kaartika Somavaara" not in nov_names

    dec = get_month_observances(2026, 12, LOC)
    dec_names = _all_names(dec)
    assert "Kaartika Somavaara" in dec_names
    assert "Kone Kaartika Somavaara" in dec_names
    kone_dates = _dates_for_badge(dec, "Kone Kaartika Somavaara")
    assert len(kone_dates) == 1
    assert date.fromisoformat(kone_dates[0]).weekday() == 0

    assert "Dhanurmaasa" in dec_names
    assert "Dhanurmaasa Praarambha" in dec_names
    assert "Dhanu Sankramana" in dec_names
    assert "Kumaara Shashti" in dec_names
    assert _dates_for_badge(dec, "Vaikuntha Ekaadashi") == ["2026-12-20"]
    assert _dates_for_badge(dec, "Sri Hanumadvrata") == ["2026-12-22"]
    assert any(s["name"] == "Dhanurmaasa" for s in dec["spans"])


def test_makara_sankramana_pushya_magha_2027():
    jan = get_month_observances(2027, 1, LOC)
    jan_names = _all_names(jan)
    assert "Dhanurmaasa" in jan_names
    assert "Dhanurmaasa Poojaa Samaapti" in jan_names
    assert "Bhogi Habba" in jan_names
    assert "Makara Sankramana" in jan_names
    assert "Uttaraayana Punyakaala" in jan_names
    assert "Sri Thyagaraja Aaraadhana" in jan_names

    # Bhogi Habba is the day right before Makara Sankramana
    bhogi_date = date.fromisoformat(_dates_for_badge(jan, "Bhogi Habba")[0])
    makara_date = date.fromisoformat(_dates_for_badge(jan, "Makara Sankramana")[0])
    assert (makara_date - bhogi_date).days == 1

    feb = get_month_observances(2027, 2, LOC)
    feb_names = _all_names(feb)
    assert "Sri Panchami" in feb_names
    assert "Pratisthaapana Varshikotsava" in feb_names
    assert _dates_for_badge(feb, "Sri Panchami") == _dates_for_badge(
        feb, "Pratisthaapana Varshikotsava"
    )
    assert "Ratha Saptami" in feb_names

    mar = get_month_observances(2027, 3, LOC)
    mar_names = _all_names(mar)
    assert "Mahaa Shivaraatri" in mar_names
    assert "Meena Sankramana" in mar_names

    apr_2027 = get_month_observances(2027, 4, LOC)
    apr_2027_names = _all_names(apr_2027)
    assert "Yugaadi Amavasye" in apr_2027_names
    assert "Chandramaana Yugadi" in apr_2027_names


def test_panchanga_explorer_route_renders_observances(tmp_path: Path):
    client = _make_client(tmp_path)
    # Log in as default admin
    resp = client.post(
        "/login",
        data={"username": "admin", "password": "secret123"},
        follow_redirects=False,
    )
    assert resp.status_code == 303

    r_sep = client.get("/panchanga?year=2026&month=9")
    assert r_sep.status_code == 200
    assert "Sri Ganeshotsavam" in r_sep.text
    assert "Sri Varasiddhi Vinaayaka Vrata" in r_sep.text
    assert "Ananta Chaturdashi" in r_sep.text
    assert "Festivals, Vratas, Sankramanas" in r_sep.text

    r_nov = client.get("/panchanga?year=2026&month=11")
    assert r_nov.status_code == 200
    assert "Mahaabhishekam to Sri Varasiddhi Vinaayaka Swami" in r_nov.text
    assert "Neeru Tumbo Habba" in r_nov.text
    assert "Kaartika Somavaara" in r_nov.text


def test_devotee_entry_on_specific_festival_day(tmp_path: Path):
    client = _make_client(tmp_path)
    resp = client.post(
        "/login",
        data={"username": "admin", "password": "secret123"},
        follow_redirects=False,
    )
    assert resp.status_code == 303

    # Form page includes festival calendar_type and festival_key options
    form_page = client.get("/devotees/new")
    assert form_page.status_code == 200
    assert 'value="festival"' in form_page.text
    assert 'id="festival_key"' in form_page.text
    assert "Sri Varasiddhi Vinaayaka Vrata" in form_page.text

    # Invalid festival_key fails validation cleanly
    bad = client.post(
        "/devotees/new",
        data={
            "name": "Bad Festival",
            "calendar_type": "festival",
            "festival_key": "not_a_real_festival",
        },
    )
    assert bad.status_code == 400

    # Register pooja on Sri Varasiddhi Vinaayaka Vrata
    created = client.post(
        "/devotees/new",
        data={
            "name": "Ganesha Seva Devotee",
            "preferred_language": "kn",
            "pooja_category": "varshika",
            "pooja_name": "",
            "active": "true",
            "calendar_type": "festival",
            "festival_key": "sri_varasiddhi_vinaayaka_vrata",
        },
        follow_redirects=False,
    )
    assert created.status_code == 303

    # Verify edit form preserves festival_key and list shows summary
    devs = client.get("/devotees?q=Ganesha+Seva+Devotee")
    assert devs.status_code == 200
    assert "Festival Day: Sri Varasiddhi Vinaayaka Vrata" in devs.text

    # Monthly report for Sept 2026 resolves to exact Dharma Sindhu date (2026-09-14)
    rep_sep = client.get("/reports?year=2026&month=9")
    assert rep_sep.status_code == 200
    assert "Ganesha Seva Devotee" in rep_sep.text
    assert "2026-09-14" in rep_sep.text

    # Live preview API resolves using prepared festival engine
    prev_vv = client.get(
        "/api/preview-rule?year=2026&calendar_type=festival&festival_key=sri_varasiddhi_vinaayaka_vrata"
    )
    assert prev_vv.status_code == 200
    assert [o["date"] for o in prev_vv.json()["occurrences"]] == ["2026-09-14"]

    prev_rn = client.get(
        "/api/preview-rule?year=2026&calendar_type=festival&festival_key=chandramana_sri_rama_navami"
    )
    assert prev_rn.status_code == 200
    assert [o["date"] for o in prev_rn.json()["occurrences"]] == ["2026-03-26"]

    prev_ms = client.get(
        "/api/preview-rule?year=2026&calendar_type=festival&festival_key=maasa_shivaraatri"
    )
    assert prev_ms.status_code == 200
    # 2026 has 11 Maasa Shivaraatris (including Adhika Jyeshtha on Jun 13) + 1 Mahaa Shivaraatri (Feb 15)
    assert len(prev_ms.json()["occurrences"]) == 11

    prev_maha = client.get(
        "/api/preview-rule?year=2026&calendar_type=festival&festival_key=mahaa_shivaraatri"
    )
    assert prev_maha.status_code == 200
    assert [o["date"] for o in prev_maha.json()["occurrences"]] == ["2026-02-15"]

    prev_ks = client.get(
        "/api/preview-rule?year=2026&calendar_type=festival&festival_key=kone_kaartika_somavaara"
    )
    assert prev_ks.status_code == 200
    assert [o["date"] for o in prev_ks.json()["occurrences"]] == ["2026-12-07"]


def test_mahaganapati_sahasra_modaka_homa_sunday_rule(tmp_path: Path):
    # 2026: Vrata 2026-09-14 (Mon) .. Ananta 2026-09-25 (Fri) -> Sunday 2026-09-20
    sep26 = get_month_observances(2026, 9, LOC)
    assert _dates_for_badge(sep26, "Mahaganapati Sahasra Modaka Homa") == ["2026-09-20"]

    # 2021: Ananta Chaturdashi falls on Sunday (2021-09-19); Homa falls before it on 2021-09-12
    sep21 = get_month_observances(2021, 9, LOC)
    assert _dates_for_badge(sep21, "Mahaganapati Sahasra Modaka Homa") == ["2021-09-12"]

    # 2022: Crosses month boundary (Vrata Aug 31 .. Ananta Sep 9) -> Sunday Sep 4
    aug22 = get_month_observances(2022, 8, LOC)
    sep22 = get_month_observances(2022, 9, LOC)
    assert _dates_for_badge(aug22, "Mahaganapati Sahasra Modaka Homa") == []
    assert _dates_for_badge(sep22, "Mahaganapati Sahasra Modaka Homa") == ["2022-09-04"]

    # 2030: Vrata falls on Sunday (2030-09-01); Homa is Sunday strictly between (2030-09-08)
    sep30 = get_month_observances(2030, 9, LOC)
    assert _dates_for_badge(sep30, "Mahaganapati Sahasra Modaka Homa") == ["2030-09-08"]

    # Register devotee via UI form & verify Panchanga Explorer and /api/preview-rule
    client = _make_client(tmp_path)
    client.post("/login", data={"username": "admin", "password": "secret123"}, follow_redirects=False)
    r_panch = client.get("/panchanga?year=2026&month=9")
    assert "Mahaganapati Sahasra Modaka Homa" in r_panch.text

    prev = client.get(
        "/api/preview-rule?year=2026&calendar_type=festival&festival_key=mahaganapati_sahasra_modaka_homa"
    )
    assert prev.status_code == 200
    assert [o["date"] for o in prev.json()["occurrences"]] == ["2026-09-20"]
