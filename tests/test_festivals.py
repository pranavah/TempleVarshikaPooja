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
    assert "Yugaadi Amavasye" in mar_names
    assert "Chandramaana Yugadi" in mar_names
    assert "Sri Ramanuja Jayanti" in mar_names
    assert "Chandramana Sri Rama Navami" in mar_names
    assert "Meena Sankramana" in mar_names
    assert any("Maasa Shivaraatri" in n for n in mar_names)

    apr = get_month_observances(2026, 4, LOC)
    apr_names = _all_names(apr)
    assert "Sri Hanumajjayanti" in apr_names
    assert "Soura Yugadi" in apr_names
    assert "Mesha Sankramana" in apr_names
    assert "Akshaya Trutiya" in apr_names
    assert "Sri Shankara Jayanti" in apr_names
    assert "Sri Narasimha Jayanti" in apr_names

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
    assert gv_dates[0] == vv_date
    assert gv_dates[-1] == ac_date
    assert len(gv_dates) == (date.fromisoformat(ac_date) - date.fromisoformat(vv_date)).days + 1
    assert any(s["name"] == "Sri Ganeshotsavam" for s in sep["spans"])


def test_ashvayuja_kartika_margashira_2026():
    oct_obs = get_month_observances(2026, 10, LOC)
    oct_names = _all_names(oct_obs)
    assert "Mahaalaya Amavasya" in oct_names
    assert "Sharannavaraatri Utsavam" in oct_names
    assert "Sarasvati Pooje" in oct_names
    assert "Durga Ashtami" in oct_names
    assert "Mahaa Navami" in oct_names
    assert "Ayudha Pooje" in oct_names
    assert "Vijaya Dashami" in oct_names
    assert "Vijaya Dashami Utsavam" in oct_names
    assert any(s["name"] == "Sharannavaraatri Utsavam" for s in oct_obs["spans"])
    # Sarasvati Pooje must fall inside Sharannavaraatri dates
    sn_dates = set(_dates_for_badge(oct_obs, "Sharannavaraatri Utsavam"))
    sp_dates = _dates_for_badge(oct_obs, "Sarasvati Pooje")
    assert len(sp_dates) == 1 and sp_dates[0] in sn_dates

    nov = get_month_observances(2026, 11, LOC)
    nov_names = _all_names(nov)
    assert "Neeru Tumbo Habba" in nov_names
    assert "Dhanvantri Trayodashi" in nov_names
    assert "Naraka Chaturdashi" in nov_names
    assert "Mahaabhishekam to Sri Varasiddhi Vinaayaka Swami" in nov_names
    assert "Dhanalakshmi Pooja" in nov_names
    assert "Deepaavali Amavasye" in nov_names
    assert "Bali Paadyami" in nov_names
    assert "Skanda Shashti" in nov_names
    assert "Utthaana Dvaadashi" in nov_names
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
    assert "Sri Hanumadvrata" in dec_names
    assert "Vaikuntha Ekaadashi" in dec_names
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
