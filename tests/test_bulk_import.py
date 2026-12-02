"""Tests for Excel (.xlsx with dropdowns) & CSV templates and bulk devotee import."""

from __future__ import annotations

import io
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook
from openpyxl.utils import get_column_letter

from app.bulk_import import (
    DROPDOWN_OPTIONS,
    TEMPLATE_COLUMNS,
    generate_csv_template,
    generate_xlsx_template,
    parse_bulk_csv,
    parse_bulk_upload,
)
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


def test_xlsx_template_has_dropdown_validations_and_roundtrips() -> None:
    xlsx_bytes = generate_xlsx_template(include_samples=True)
    wb = load_workbook(io.BytesIO(xlsx_bytes))
    assert "Devotees" in wb.sheetnames
    assert "DropdownLists" in wb.sheetnames
    assert wb["DropdownLists"].sheet_state == "hidden"

    ws = wb["Devotees"]
    dvs = ws.data_validations.dataValidation
    validated_cols: set[str] = set()
    for dv in dvs:
        assert dv.type == "list"
        assert dv.showDropDown is False  # Excel shows dropdown arrow when showDropDown=False
        for cr in dv.sqref.ranges:
            validated_cols.add(get_column_letter(cr.min_col))

    for col_name in DROPDOWN_OPTIONS:
        col_letter = get_column_letter(TEMPLATE_COLUMNS.index(col_name) + 1)
        assert col_letter in validated_cols, f"Missing dropdown validation for {col_name}"
    wb.close()

    parsed = parse_bulk_upload(xlsx_bytes, filename="devotee_import_template.xlsx")
    assert parsed.total_rows == 5
    assert len(parsed.valid_docs) == 5
    assert parsed.errors == []
    assert parsed.valid_docs[0]["name"] == "ಶ್ರೀ ರಾಘವೇಂದ್ರ ರಾವ್"
    assert parsed.valid_docs[0]["schedule"]["lunar_month"] == 1
    assert parsed.valid_docs[0]["schedule"]["tithi"] == 9
    assert parsed.valid_docs[1]["schedule"]["gregorian_month"] == 7
    assert parsed.valid_docs[1]["schedule"]["gregorian_day"] == 15
    assert parsed.valid_docs[3]["schedule"]["solar_month"] == 5
    assert parsed.valid_docs[3]["schedule"]["tithi"] == 4
    assert parsed.valid_docs[4]["schedule"]["weekday"] == 0


def test_csv_template_roundtrip_and_tolerant_names() -> None:
    csv_text = generate_csv_template(include_samples=True)
    assert csv_text.startswith("\ufeffname,")
    parsed = parse_bulk_csv(csv_text.encode("utf-8"))
    assert parsed.total_rows == 5
    assert len(parsed.valid_docs) == 5
    assert parsed.errors == []


def test_bulk_import_routes_xlsx_dry_run_errors_and_dedup(tmp_path: Path) -> None:
    client = _make_client(tmp_path)

    # Excel template download works cleanly
    xlsx_resp = client.get("/devotees/import/template.xlsx")
    assert xlsx_resp.status_code == 200
    assert "spreadsheetml.sheet" in xlsx_resp.headers["content-type"]
    assert "devotee_import_template.xlsx" in xlsx_resp.headers["content-disposition"]

    # Auth required for /devotees/import
    unauth = client.get("/devotees/import", follow_redirects=False)
    assert unauth.status_code == 303
    assert "/login" in unauth.headers["location"]

    # Login as admin
    assert client.post("/login", data={"username": "admin", "password": "secret123"}, follow_redirects=False).status_code == 303

    # Build an .xlsx workbook with 2 valid rows (including Kannada & Purnima) + 1 invalid row
    wb = Workbook()
    ws = wb.active
    ws.title = "Devotees"
    ws.append([
        "name", "gotra", "phone", "preferred_language", "calendar_type",
        "frequency", "lunar_month", "paksha", "tithi", "gregorian_month", "gregorian_day",
    ])
    ws.append(["ಶ್ರೀ ಹರೀಶ್", "ಕಾಶ್ಯಪ", 9900011111, "kn", "lunar_tithi", "yearly", "Kartika", "", "Purnima", "", ""])
    ws.append(["Deepak Rao", "Vasishta", "9900022222", "en", "gregorian_date", "yearly", "", "", "", "October", 30])
    ws.append(["", "Kashyapa", "9900033333", "en", "gregorian_date", "yearly", "", "", "", "May", 10])
    buf = io.BytesIO()
    wb.save(buf)
    xlsx_payload = buf.getvalue()

    # 1. Dry-run preview does not insert into DB
    dry_resp = client.post(
        "/devotees/import",
        files={
            "upload_file": (
                "devotees.xlsx",
                xlsx_payload,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        data={"skip_duplicates": "true", "dry_run": "true"},
    )
    assert dry_resp.status_code == 200
    assert "Valid Rows Ready" in dry_resp.text
    assert "name is required" in dry_resp.text
    assert len(client.app.state.db.list_devotees()) == 0

    # 2. Real import saves 2 valid rows and reports 1 error
    imp_resp = client.post(
        "/devotees/import",
        files={
            "upload_file": (
                "devotees.xlsx",
                xlsx_payload,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        data={"skip_duplicates": "true", "dry_run": ""},
    )
    assert imp_resp.status_code == 200
    assert "Successfully imported" in imp_resp.text
    devs = client.app.state.db.list_devotees()
    assert len(devs) == 2

    # 3. Re-uploading with skip_duplicates skips both existing rows AND displays them
    reimp_resp = client.post(
        "/devotees/import",
        files={
            "upload_file": (
                "devotees.xlsx",
                xlsx_payload,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        data={"skip_duplicates": "true", "dry_run": ""},
    )
    assert reimp_resp.status_code == 200
    assert len(client.app.state.db.list_devotees()) == 2
    assert "Skipped Duplicate Rows (2)" in reimp_resp.text
    assert "ಶ್ರೀ ಹರೀಶ್" in reimp_resp.text
    assert "Deepak Rao" in reimp_resp.text
    assert "Matches existing registration in database" in reimp_resp.text

    # 4. Extract skipped doc JSON payloads and force-import 1 of them via /devotees/import/force
    import html as html_lib
    import re as re_mod

    payload_matches = re_mod.findall(r'name="force_docs"\s+value="([^"]+)"', reimp_resp.text)
    assert len(payload_matches) == 2
    first_forced_json = html_lib.unescape(payload_matches[0])

    force_resp = client.post(
        "/devotees/import/force",
        data={"force_docs": [first_forced_json]},
    )
    assert force_resp.status_code == 200
    assert "Force-imported" in force_resp.text
    assert len(client.app.state.db.list_devotees()) == 3

    # Invalid force payload is rejected cleanly
    bad_force = client.post("/devotees/import/force", data={"force_docs": ["{not-valid-json"]})
    assert bad_force.status_code == 400

    # 5. Re-uploading with force_import=true overrides skip_duplicates and imports both valid rows
    force_upload_resp = client.post(
        "/devotees/import",
        files={
            "upload_file": (
                "devotees.xlsx",
                xlsx_payload,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        data={"skip_duplicates": "true", "force_import": "true", "dry_run": ""},
    )
    assert force_upload_resp.status_code == 200
    assert len(client.app.state.db.list_devotees()) == 5

    # 6. Also verify intra-file duplicate detection populates BulkSkippedRow reason cleanly
    dup_csv = (
        "name,phone,calendar_type,lunar_month,paksha,tithi\n"
        "Same Person,9000011111,lunar_tithi,Chaitra,shukla,Prathama\n"
        "Same Person,9000011111,lunar_tithi,Chaitra,shukla,Prathama\n"
    ).encode("utf-8")
    dup_parsed = parse_bulk_upload(dup_csv, filename="dup.csv", skip_duplicates=True)
    assert len(dup_parsed.valid_docs) == 1
    assert len(dup_parsed.skipped_rows) == 1
    assert dup_parsed.skipped_rows[0].row_num == 3
    assert "earlier row #2" in dup_parsed.skipped_rows[0].reason
