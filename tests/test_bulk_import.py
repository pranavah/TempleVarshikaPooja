"""Tests for CSV template download and bulk devotee CSV import."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.bulk_import import generate_csv_template, parse_bulk_csv
from app.config import AppConfig
from app.db import DatabaseManager
from app.main import create_app


def _make_client(tmp_path: Path) -> TestClient:
    cfg = AppConfig(
        app_name="Test Bulk App",
        secret_key="test-secret-bulk-key",
        mongodb_uri="mongodb://invalid:27017",
        mongodb_db="test_bulk_db",
        use_mock_fallback=True,
        mock_data_file=tmp_path / "bulk_db.json",
        default_admin_username="admin",
        default_admin_password="secret123",
        default_temple_name="Sri Test Temple",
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


def test_csv_template_roundtrip_and_tolerant_names() -> None:
    csv_text = generate_csv_template(include_samples=True)
    assert csv_text.startswith("\ufeffname,")
    parsed = parse_bulk_csv(csv_text.encode("utf-8"))
    assert parsed.total_rows == 5
    assert len(parsed.valid_docs) == 5
    assert parsed.errors == []

    # Check tolerant parsing: Chaitra + Shukla + Navami -> 1, 'shukla', 9
    first = parsed.valid_docs[0]["schedule"]
    assert first["calendar_type"] == "lunar_tithi"
    assert first["lunar_month"] == 1
    assert first["paksha"] == "shukla"
    assert first["tithi"] == 9

    # Check Simha + Krishna + 4
    fourth = parsed.valid_docs[3]["schedule"]
    assert fourth["solar_month"] == 5
    assert fourth["paksha"] == "krishna"
    assert fourth["tithi"] == 4

    # Check Kartika + Monday
    fifth = parsed.valid_docs[4]["schedule"]
    assert fifth["lunar_month"] == 8
    assert fifth["weekday"] == 0


def test_bulk_import_routes_dry_run_errors_and_dedup(tmp_path: Path) -> None:
    client = _make_client(tmp_path)

    # Template download works cleanly
    tpl_resp = client.get("/devotees/import/template.csv")
    assert tpl_resp.status_code == 200
    assert "text/csv" in tpl_resp.headers["content-type"]
    assert "devotee_import_template.csv" in tpl_resp.headers["content-disposition"]

    # Auth required for /devotees/import
    unauth = client.get("/devotees/import", follow_redirects=False)
    assert unauth.status_code == 303
    assert "/login" in unauth.headers["location"]

    # Login as admin
    assert client.post("/login", data={"username": "admin", "password": "secret123"}, follow_redirects=False).status_code == 303

    # Upload CSV with 2 valid rows (including Purnima/Amavasya auto-paksha and Kannada) + 1 invalid row
    csv_payload = (
        "\ufeffname,gotra,phone,preferred_language,calendar_type,frequency,lunar_month,paksha,tithi,gregorian_month,gregorian_day\n"
        "ಶ್ರೀ ಹರೀಶ್,ಕಾಶ್ಯಪ,9900011111,kn,lunar_tithi,yearly,Kartika,,Purnima,,\n"
        "Deepak Rao,Vasishta,9900022222,en,gregorian_date,yearly,,,,10,30\n"
        ",Kashyapa,9900033333,en,gregorian_date,yearly,,,,5,10\n"
    ).encode("utf-8")

    # 1. Dry-run preview does not insert into DB
    dry_resp = client.post(
        "/devotees/import",
        files={"csv_file": ("devotees.csv", csv_payload, "text/csv")},
        data={"skip_duplicates": "true", "dry_run": "true"},
    )
    assert dry_resp.status_code == 200
    assert "Valid Rows Ready" in dry_resp.text
    assert "name is required" in dry_resp.text
    assert len(client.app.state.db.list_devotees()) == 0

    # 2. Real import saves 2 valid rows and reports 1 error
    imp_resp = client.post(
        "/devotees/import",
        files={"csv_file": ("devotees.csv", csv_payload, "text/csv")},
        data={"skip_duplicates": "true", "dry_run": ""},
    )
    assert imp_resp.status_code == 200
    assert "Successfully imported" in imp_resp.text
    devs = client.app.state.db.list_devotees()
    assert len(devs) == 2

    # 3. Re-uploading with skip_duplicates skips both existing rows
    reimp_resp = client.post(
        "/devotees/import",
        files={"csv_file": ("devotees.csv", csv_payload, "text/csv")},
        data={"skip_duplicates": "true", "dry_run": ""},
    )
    assert reimp_resp.status_code == 200
    assert len(client.app.state.db.list_devotees()) == 2
