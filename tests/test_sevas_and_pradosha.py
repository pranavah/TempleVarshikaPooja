"""Tests for Satyanarayana Purnima, Advance 3-24mo Seva Receipts/End Dates, and Pradosha Pooja."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import AppConfig
from app.db import DatabaseManager
from app.main import create_app
from app.models import compute_seva_end_date
from app.panchanga import (
    TempleLocation,
    get_month_temple_festivals,
    get_upcoming_pradoshas,
    resolve_rule_for_month,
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


def _make_client(tmp_path: Path) -> TestClient:
    cfg = AppConfig(
        app_name="Test Seva App",
        secret_key="test-seva-secret-key",
        mongodb_uri="mongodb://invalid:27017",
        mongodb_db="test_seva_db",
        use_mock_fallback=True,
        mock_data_file=tmp_path / "seva_db.json",
        default_admin_username="admin",
        default_admin_password="secret123",
        default_temple_name="Sri Shiva Temple",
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


def test_satyanarayana_purnima_and_pradosha_panchanga() -> None:
    # Satyanarayana Purnima in Oct, Nov, Dec 2026
    for m in (10, 11, 12):
        res = resolve_rule_for_month(
            {"calendar_type": "satyanarayana_purnima", "frequency": "monthly"},
            2026,
            m,
            LOC,
        )
        assert len(res) == 1
        assert res[0].date_str.startswith(f"2026-{m:02d}-")

    # Pradosha Pooja occurs twice in Nov 2026 (Shukla & Krishna)
    both = resolve_rule_for_month(
        {"calendar_type": "pradosha_pooja", "frequency": "fortnightly", "pradosha_paksha": "both"},
        2026,
        11,
        LOC,
    )
    assert len(both) == 2

    shukla = resolve_rule_for_month(
        {"calendar_type": "pradosha_pooja", "frequency": "fortnightly", "pradosha_paksha": "shukla"},
        2026,
        11,
        LOC,
    )
    krishna = resolve_rule_for_month(
        {"calendar_type": "pradosha_pooja", "frequency": "fortnightly", "pradosha_paksha": "krishna"},
        2026,
        11,
        LOC,
    )
    assert len(shukla) == 1
    assert len(krishna) == 1
    assert {shukla[0].date_str, krishna[0].date_str} == {b.date_str for b in both}

    festivals = get_month_temple_festivals(2026, 11, LOC)
    assert len(festivals["pradoshas"]) == 2
    assert len(festivals["purnimas"]) == 1
    assert len(festivals["sankashtas"]) == 1


def test_compute_seva_end_date() -> None:
    assert compute_seva_end_date("2026-10-01", 3) == "2026-12-31"
    assert compute_seva_end_date("2026-11-01", 12) == "2027-10-31"
    assert compute_seva_end_date("2026-01-31", 1) == "2026-02-27"


def test_advance_seva_receipts_and_multi_pradosha_registration(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    assert client.post("/login", data={"username": "admin", "password": "secret123"}, follow_redirects=False).status_code == 303

    # 1. Register Satyanarayana Pooja for 3 months (Oct-Dec 2026) with Receipt #
    r1 = client.post(
        "/devotees/new",
        data={
            "name": "Sri Satish Kulkarni",
            "gotra": "Bharadwaja",
            "phone": "9845098450",
            "preferred_language": "kn",
            "pooja_category": "masika",
            "pooja_name": "Satyanarayana Pooja",
            "receipt_number": "RCPT-SAT-001",
            "seva_start_date": "2026-10-01",
            "seva_duration_months": "3",
            "active": "true",
            "calendar_type": "satyanarayana_purnima",
            "frequency": "monthly",
        },
        follow_redirects=False,
    )
    assert r1.status_code == 303

    # 2. Register Sankashta Chaturthi for 3 months (Oct-Dec 2026) with Receipt #
    r2 = client.post(
        "/devotees/new",
        data={
            "name": "Smt Suma Rao",
            "phone": "9845011122",
            "preferred_language": "kn",
            "pooja_category": "masika",
            "pooja_name": "Sankashta Chaturthi",
            "receipt_number": "RCPT-SAN-002",
            "seva_start_date": "2026-10-01",
            "seva_duration_months": "3",
            "active": "true",
            "calendar_type": "sankashta_chaturthi",
            "frequency": "monthly",
            "month_scope": "all",
        },
        follow_redirects=False,
    )
    assert r2.status_code == 303

    # Verify auto-computed seva_end_date = 2026-12-31
    devs = client.app.state.db.list_devotees()
    assert len(devs) == 2
    for d in devs:
        assert d["seva_end_date"] == "2026-12-31"

    # Active in Nov 2026 report with receipt numbers
    nov_rep = client.get("/reports?year=2026&month=11")
    assert nov_rep.status_code == 200
    assert "RCPT-SAT-001" in nov_rep.text
    assert "RCPT-SAN-002" in nov_rep.text
    assert "2026-11-27" in nov_rep.text

    # Automatically excluded in Jan 2027 report because seva_end_date is 2026-12-31
    jan27_rep = client.get("/reports?year=2027&month=1")
    assert jan27_rep.status_code == 200
    assert "RCPT-SAT-001" not in jan27_rep.text
    assert "RCPT-SAN-002" not in jan27_rep.text

    # 3. Upcoming Pradoshas API + Multi-select Pradosha registration for Shiva Panchayatana Sannidhi
    up_resp = client.get("/api/upcoming-pradoshas?start_date=2026-11-01&months=3&pradosha_paksha=both")
    assert up_resp.status_code == 200
    pradosha_list = up_resp.json()["pradoshas"]
    assert len(pradosha_list) >= 6

    chosen_dates = [pradosha_list[0]["date_str"], pradosha_list[2]["date_str"], pradosha_list[4]["date_str"]]
    r3 = client.post(
        "/devotees/new",
        data={
            "name": "Sri Maheshwar Bhat",
            "gotra": "Kashyapa",
            "phone": "9900123456",
            "preferred_language": "kn",
            "pooja_category": "pradosha",
            "pooja_name": "Shiva Panchayatana Pradosha",
            "receipt_number": "RCPT-PRD-003",
            "active": "true",
            "calendar_type": "pradosha_pooja",
            "frequency": "fortnightly",
            "pradosha_paksha": "both",
            "pradosha_mode": "selected_dates",
            "selected_dates": chosen_dates,
        },
        follow_redirects=False,
    )
    assert r3.status_code == 303

    # Verify only chosen_dates in Nov 2026 appear in Nov 2026 report
    nov_rep2 = client.get("/reports?year=2026&month=11")
    assert "RCPT-PRD-003" in nov_rep2.text
    assert chosen_dates[0] in nov_rep2.text

    # Verify Panchanga Explorer & Dashboard show Pradosha, Satyanarayana Purnima, and Sankashta dates
    exp_resp = client.get("/panchanga?year=2026&month=11")
    assert exp_resp.status_code == 200
    assert "Pradosha Pooja" in exp_resp.text
    assert "Satyanarayana Pooja" in exp_resp.text
    assert "Sankashta Hara Chaturthi" in exp_resp.text

    dash_resp = client.get("/")
    assert dash_resp.status_code == 200
    assert "Key Temple Pooja Dates" in dash_resp.text
