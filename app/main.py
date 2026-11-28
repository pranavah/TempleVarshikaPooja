"""FastAPI web application for Temple Varshika & Shashvata Pooja Management."""

from __future__ import annotations

import csv
import io
from datetime import date, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from fastapi import FastAPI, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.auth import (
    SESSION_COOKIE_NAME,
    create_session_token,
    get_current_admin,
    verify_password,
)
from app.config import AppConfig, get_config
from app.db import DatabaseManager
from app.i18n import (
    CALENDAR_TYPES,
    DEVOTEE_PREFERRED_LANGUAGES,
    GREGORIAN_MONTHS,
    LANGUAGE_NAMES,
    LUNAR_MONTHS,
    NAKSHATRAS,
    ORGANIZATION_TYPES,
    PAKSHAS,
    SOLAR_MONTHS,
    SUPPORTED_LANGUAGES,
    TITHIS,
    WEEKDAYS,
    label_gregorian_month,
    label_lunar_month,
    label_nakshatra,
    label_organization_type,
    label_paksha,
    label_solar_month,
    label_tithi,
    label_weekday,
    t,
)
from app.models import build_devotee_doc_from_form
from app.panchanga import (
    compute_month_days_cached,
    get_month_days,
    resolve_rule_for_month,
    summarize_rule,
)
from app.report import generate_monthly_report, location_from_settings

APP_DIR = Path(__file__).resolve().parent

CITY_PRESETS = [
    {"name": "Mysuru (Ontikoppal Panchanga)", "lat": 12.2958, "lon": 76.6394, "elev": 760.0, "tz": "Asia/Kolkata"},
    {"name": "Bengaluru", "lat": 12.9716, "lon": 77.5946, "elev": 920.0, "tz": "Asia/Kolkata"},
    {"name": "Udupi", "lat": 13.3409, "lon": 74.7421, "elev": 39.0, "tz": "Asia/Kolkata"},
    {"name": "Sringeri", "lat": 13.4198, "lon": 75.2567, "elev": 672.0, "tz": "Asia/Kolkata"},
    {"name": "Mangaluru", "lat": 12.9141, "lon": 74.8560, "elev": 22.0, "tz": "Asia/Kolkata"},
    {"name": "Hubballi-Dharwad", "lat": 15.3647, "lon": 75.1240, "elev": 640.0, "tz": "Asia/Kolkata"},
    {"name": "Varanasi (Kashi)", "lat": 25.3176, "lon": 82.9739, "elev": 81.0, "tz": "Asia/Kolkata"},
    {"name": "Tirupati", "lat": 13.6288, "lon": 79.4192, "elev": 162.0, "tz": "Asia/Kolkata"},
    {"name": "Chennai", "lat": 13.0827, "lon": 80.2707, "elev": 6.0, "tz": "Asia/Kolkata"},
]


def create_app(
    config: AppConfig | None = None,
    db_manager: DatabaseManager | None = None,
) -> FastAPI:
    cfg = config or get_config()
    db = db_manager or DatabaseManager(cfg)

    app = FastAPI(title=cfg.app_name)
    app.mount("/static", StaticFiles(directory=str(APP_DIR / "static")), name="static")
    templates = Jinja2Templates(directory=str(APP_DIR / "templates"))

    app.state.cfg = cfg
    app.state.db = db

    def get_lang(request: Request) -> str:
        ql = request.query_params.get("lang")
        if ql in SUPPORTED_LANGUAGES:
            return ql
        cl = request.cookies.get("tvp_lang")
        if cl in SUPPORTED_LANGUAGES:
            return cl
        settings = db.get_settings()
        dl = settings.get("default_ui_lang", "en")
        return dl if dl in SUPPORTED_LANGUAGES else "en"

    def _resolve_temple_display_name(settings: dict[str, Any], lang: str) -> str:
        candidates = [
            settings.get(f"temple_name_{lang}", ""),
            settings.get("temple_name_en", ""),
            settings.get("temple_name", ""),
            settings.get("temple_name_kn", ""),
            settings.get("temple_name_sa", ""),
        ]
        for c in candidates:
            if c and str(c).strip():
                return str(c).strip()
        return "Sri Temple Trust"

    def base_ctx(request: Request, active_page: str = "") -> dict[str, Any]:
        lang = get_lang(request)
        admin = get_current_admin(request, cfg.secret_key)
        settings = db.get_settings()
        temple_display_name = _resolve_temple_display_name(settings, lang)
        org_type = settings.get("organization_type", "trust")
        org_type_label = label_organization_type(org_type, lang) if org_type else ""
        org_name = str(settings.get("organization_name", "")).strip()
        temple_org_label = f"{org_name} ({org_type_label})" if org_name and org_type_label else (org_name or org_type_label)
        return {
            "request": request,
            "lang": lang,
            "t": lambda key: t(key, lang),
            "language_names": LANGUAGE_NAMES,
            "supported_languages": SUPPORTED_LANGUAGES,
            "admin": admin,
            "settings": settings,
            "temple_display_name": temple_display_name,
            "temple_org_label": temple_org_label,
            "organization_types": [
                {"value": k, "label": labels.get(lang, labels["en"])}
                for k, labels in ORGANIZATION_TYPES
            ],
            "db_mode": db.mode_label,
            "active_page": active_page,
            "calendar_types": [
                {"value": k, "label": labels.get(lang, labels["en"])}
                for k, labels in CALENDAR_TYPES
            ],
            "lunar_months": [
                {"value": k, "label": v.get(lang, v["en"])} for k, v in LUNAR_MONTHS.items()
            ],
            "solar_months": [
                {"value": k, "label": v.get(lang, v["en"])} for k, v in SOLAR_MONTHS.items()
            ],
            "gregorian_months": [
                {"value": k, "label": v.get(lang, v["en"])} for k, v in GREGORIAN_MONTHS.items()
            ],
            "pakshas": [
                {"value": k, "label": v.get(lang, v["en"])} for k, v in PAKSHAS.items()
            ],
            "tithis": [
                {"value": k, "label": v.get(lang, v["en"])} for k, v in TITHIS.items()
            ],
            "nakshatras": [
                {"value": k, "label": v.get(lang, v["en"])} for k, v in NAKSHATRAS.items()
            ],
            "weekdays": [
                {"value": k, "label": v.get(lang, v["en"])} for k, v in WEEKDAYS.items()
            ],
            "devotee_languages": DEVOTEE_PREFERRED_LANGUAGES,
            "label_lunar_month": lambda m: label_lunar_month(m, lang),
            "label_solar_month": lambda m: label_solar_month(m, lang),
            "label_gregorian_month": lambda m: label_gregorian_month(m, lang),
            "label_tithi": lambda p, ti: label_tithi(p, ti, lang),
            "label_nakshatra": lambda n: label_nakshatra(n, lang),
            "label_paksha": lambda p: label_paksha(p, lang),
            "label_weekday": lambda w: label_weekday(w, lang),
        }

    def require_admin_or_redirect(request: Request) -> dict[str, Any] | RedirectResponse:
        admin = get_current_admin(request, cfg.secret_key)
        if not admin:
            next_url = str(request.url.path)
            if request.url.query:
                next_url += f"?{request.url.query}"
            return RedirectResponse(url=f"/login?{urlencode({'next': next_url})}", status_code=303)
        return admin

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "db_mode": db.mode_label}

    @app.get("/set-lang/{lang_code}")
    def set_language(lang_code: str, request: Request, next: str = "/") -> RedirectResponse:
        target = next if next.startswith("/") else "/"
        resp = RedirectResponse(url=target, status_code=303)
        if lang_code in SUPPORTED_LANGUAGES:
            resp.set_cookie("tvp_lang", lang_code, max_age=365 * 24 * 3600, samesite="lax")
        return resp

    # --- Auth ---
    @app.get("/login", response_class=HTMLResponse)
    def login_page(request: Request, next: str = "/") -> HTMLResponse:
        ctx = base_ctx(request, "login")
        ctx["next_url"] = next if next.startswith("/") else "/"
        ctx["error"] = ""
        return templates.TemplateResponse(request, "login.html", ctx)

    @app.post("/login", response_class=HTMLResponse)
    def login_submit(
        request: Request,
        username: str = Form(...),
        password: str = Form(...),
        next_url: str = Form("/"),
    ) -> Any:
        admin_doc = db.get_admin_by_username(username.strip())
        if not admin_doc or not verify_password(password, admin_doc.get("password_hash", "")):
            ctx = base_ctx(request, "login")
            ctx["next_url"] = next_url if next_url.startswith("/") else "/"
            ctx["error"] = "Invalid username or password."
            return templates.TemplateResponse(request, "login.html", ctx, status_code=401)

        token = create_session_token(
            admin_doc["username"],
            admin_doc.get("display_name", admin_doc["username"]),
            cfg.secret_key,
        )
        target = next_url if next_url.startswith("/") else "/"
        resp = RedirectResponse(url=target, status_code=303)
        resp.set_cookie(
            SESSION_COOKIE_NAME,
            token,
            httponly=True,
            samesite="lax",
            max_age=12 * 3600,
        )
        return resp

    @app.get("/logout")
    @app.post("/logout")
    def logout() -> RedirectResponse:
        resp = RedirectResponse(url="/", status_code=303)
        resp.delete_cookie(SESSION_COOKIE_NAME)
        return resp

    # --- Dashboard ---
    @app.get("/", response_class=HTMLResponse)
    def dashboard(request: Request) -> HTMLResponse:
        ctx = base_ctx(request, "dashboard")
        today = date.today()
        report = generate_monthly_report(db, today.year, today.month, lang=ctx["lang"])
        all_devotees = db.list_devotees()
        loc = report["location"]
        _, month_days = get_month_days(today.year, today.month, loc)
        today_panchanga = next((d for d in month_days if d.gregorian_date == today), None)

        ctx.update({
            "today": today,
            "today_str": today.strftime("%Y-%m-%d"),
            "today_panchanga": today_panchanga,
            "report": report,
            "total_devotees": len(all_devotees),
            "active_devotees": sum(1 for d in all_devotees if d.get("active", True)),
        })
        return templates.TemplateResponse(request, "dashboard.html", ctx)

    # --- Devotee List & Entry ---
    @app.get("/devotees", response_class=HTMLResponse)
    def devotees_list(
        request: Request,
        q: str = "",
        calendar_type: str = "",
        msg: str = "",
    ) -> HTMLResponse:
        ctx = base_ctx(request, "devotees")
        items = db.list_devotees(search=q, calendar_type=calendar_type)
        for item in items:
            item["rule_summary"] = summarize_rule(item.get("schedule", {}), ctx["lang"])
        ctx.update({
            "devotees": items,
            "q": q,
            "selected_cal_type": calendar_type,
            "msg": msg,
        })
        return templates.TemplateResponse(request, "devotees.html", ctx)

    @app.get("/devotees/new", response_class=HTMLResponse)
    def devotee_new_form(request: Request) -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth
        ctx = base_ctx(request, "register")
        ctx["devotee"] = {
            "preferred_language": "kn",
            "pooja_category": "shashvata",
            "pooja_name": "Shashvata Pooja",
            "active": True,
            "schedule": {
                "calendar_type": "lunar_tithi",
                "frequency": "yearly",
                "month_scope": "lunar",
                "lunar_month": 1,
                "solar_month": 1,
                "gregorian_month": date.today().month,
                "gregorian_day": 1,
                "solar_tedi": 1,
                "paksha": "shukla",
                "tithi": 9,
                "nakshatra": 7,
                "weekday": 5,
                "adhika_preference": "nija",
            },
        }
        ctx["is_edit"] = False
        ctx["preview_year"] = date.today().year
        return templates.TemplateResponse(request, "devotee_form.html", ctx)

    @app.post("/devotees/new", response_class=HTMLResponse)
    async def devotee_new_submit(request: Request) -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth
        form = dict(await request.form())
        try:
            doc = build_devotee_doc_from_form(form)
        except Exception as exc:
            ctx = base_ctx(request, "register")
            ctx["devotee"] = form
            ctx["is_edit"] = False
            ctx["error"] = f"Validation error: {exc}"
            ctx["preview_year"] = date.today().year
            return templates.TemplateResponse(request, "devotee_form.html", ctx, status_code=400)

        db.create_devotee(doc)
        return RedirectResponse(url="/devotees?msg=created", status_code=303)

    @app.get("/devotees/{devotee_id}/edit", response_class=HTMLResponse)
    def devotee_edit_form(request: Request, devotee_id: str) -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth
        dev = db.get_devotee(devotee_id)
        if not dev:
            raise HTTPException(status_code=404, detail="Devotee not found")
        ctx = base_ctx(request, "devotees")
        ctx["devotee"] = dev
        ctx["is_edit"] = True
        ctx["preview_year"] = date.today().year
        return templates.TemplateResponse(request, "devotee_form.html", ctx)

    @app.post("/devotees/{devotee_id}/edit", response_class=HTMLResponse)
    async def devotee_edit_submit(request: Request, devotee_id: str) -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth
        form = dict(await request.form())
        try:
            doc = build_devotee_doc_from_form(form)
        except Exception as exc:
            ctx = base_ctx(request, "devotees")
            ctx["devotee"] = {"id": devotee_id, **form}
            ctx["is_edit"] = True
            ctx["error"] = f"Validation error: {exc}"
            ctx["preview_year"] = date.today().year
            return templates.TemplateResponse(request, "devotee_form.html", ctx, status_code=400)

        if not db.update_devotee(devotee_id, doc):
            raise HTTPException(status_code=404, detail="Devotee not found")
        return RedirectResponse(url="/devotees?msg=updated", status_code=303)

    @app.post("/devotees/{devotee_id}/delete")
    def devotee_delete(request: Request, devotee_id: str) -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth
        db.delete_devotee(devotee_id)
        return RedirectResponse(url="/devotees?msg=deleted", status_code=303)

    # --- Live Rule Preview API ---
    @app.get("/api/preview-rule")
    def preview_rule(
        request: Request,
        year: int = Query(default=date.today().year, ge=1900, le=2150),
        calendar_type: str = "lunar_tithi",
        frequency: str = "yearly",
        month_scope: str = "all",
        lunar_month: int | None = None,
        solar_month: int | None = None,
        gregorian_month: int | None = None,
        gregorian_day: int | None = None,
        solar_tedi: int | None = None,
        paksha: str | None = None,
        tithi: int | None = None,
        nakshatra: int | None = None,
        weekday: int | None = None,
        adhika_preference: str = "nija",
    ) -> JSONResponse:
        lang = get_lang(request)
        loc = location_from_settings(db.get_settings())
        rule = {
            "calendar_type": calendar_type,
            "frequency": frequency,
            "month_scope": month_scope,
            "lunar_month": lunar_month,
            "solar_month": solar_month,
            "gregorian_month": gregorian_month,
            "gregorian_day": gregorian_day,
            "solar_tedi": solar_tedi,
            "paksha": paksha,
            "tithi": tithi,
            "nakshatra": nakshatra,
            "weekday": weekday,
            "adhika_preference": adhika_preference,
        }
        all_occurrences: list[dict[str, Any]] = []
        for m in range(1, 13):
            occs = resolve_rule_for_month(rule, year, m, loc, lang=lang)
            for occ in occs:
                all_occurrences.append({
                    "month": m,
                    "date": occ.date_str,
                    "has_doubt": occ.has_doubt,
                    "doubt_reason": occ.doubt_reason,
                    "panchanga_details": occ.panchanga_details,
                    "options": [
                        {"date": o.date_str, "label": o.label, "details": o.details}
                        for o in occ.options
                    ],
                })
        return JSONResponse({
            "year": year,
            "rule_summary": summarize_rule(rule, lang),
            "occurrences": all_occurrences,
        })

    # --- Month-wise Report Generator ---
    @app.get("/reports", response_class=HTMLResponse)
    def reports_page(
        request: Request,
        year: int = Query(default=date.today().year, ge=1900, le=2150),
        month: int = Query(default=date.today().month, ge=1, le=12),
        only_doubts: bool = False,
        calendar_type: str = "",
        msg: str = "",
    ) -> HTMLResponse:
        ctx = base_ctx(request, "reports")
        report = generate_monthly_report(
            db,
            year,
            month,
            lang=ctx["lang"],
            only_doubts=only_doubts,
            calendar_filter=calendar_type,
        )
        ctx.update({
            "report": report,
            "selected_year": year,
            "selected_month": month,
            "only_doubts": only_doubts,
            "selected_cal_type": calendar_type,
            "msg": msg,
        })
        return templates.TemplateResponse(request, "reports.html", ctx)

    @app.post("/reports/resolve")
    def report_resolve_doubt(
        request: Request,
        devotee_id: str = Form(...),
        year: int = Form(...),
        month: int = Form(...),
        occurrence_key: str = Form("1"),
        selected_date: str = Form(...),
        custom_date: str = Form(""),
        action: str = Form("save"),
        note: str = Form(""),
    ) -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth

        if action == "clear":
            db.clear_date_override(devotee_id, year, month, occurrence_key)
            return RedirectResponse(
                url=f"/reports?year={year}&month={month}&msg=cleared", status_code=303
            )

        final_val = custom_date.strip() if selected_date == "CUSTOM" and custom_date.strip() else selected_date.strip()
        if final_val != "SKIP":
            # Validate yyyy-MM-dd format
            datetime.strptime(final_val, "%Y-%m-%d")

        db.set_date_override(
            devotee_id=devotee_id,
            year=year,
            month=month,
            occurrence_key=occurrence_key,
            selected_date=final_val,
            resolved_by=auth.get("u", "admin"),
            note=note.strip(),
        )
        return RedirectResponse(
            url=f"/reports?year={year}&month={month}&msg=resolved", status_code=303
        )

    @app.get("/reports/export.csv")
    def report_export_csv(
        request: Request,
        year: int = Query(default=date.today().year, ge=1900, le=2150),
        month: int = Query(default=date.today().month, ge=1, le=12),
        calendar_type: str = "",
    ) -> StreamingResponse:
        lang = get_lang(request)
        report = generate_monthly_report(db, year, month, lang=lang, calendar_filter=calendar_type)

        buf = io.StringIO()
        buf.write("\ufeff")  # UTF-8 BOM for Excel Indian-language compatibility
        writer = csv.writer(buf)
        writer.writerow([
            "Pooja Date (yyyy-MM-dd)",
            "Devotee Name",
            "Gotra",
            "Janma Nakshatra",
            "Phone",
            "Preferred Language",
            "Pooja Category",
            "Pooja Name",
            "Calendar Rule",
            "Status",
            "Doubt / Note",
            "Panchanga Details",
            "Sankalpa Notes",
        ])
        for row in report["rows"]:
            status = "Admin Confirmed" if row["is_resolved"] else ("Needs Decision" if row["needs_decision"] else "Confirmed")
            writer.writerow([
                row["final_date"],
                row["devotee_name"],
                row["gotra"],
                row["janma_nakshatra"],
                row["phone"],
                row["preferred_language"],
                row["pooja_category"],
                row["pooja_name"],
                row["rule_summary"],
                status,
                row["doubt_reason"],
                row["panchanga_details"],
                row["sankalpa_notes"],
            ])

        filename = f"varshika_pooja_report_{year}_{month:02d}.csv"
        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    # --- Panchanga Explorer ---
    @app.get("/panchanga", response_class=HTMLResponse)
    def panchanga_explorer(
        request: Request,
        year: int = Query(default=date.today().year, ge=1900, le=2150),
        month: int = Query(default=date.today().month, ge=1, le=12),
    ) -> HTMLResponse:
        ctx = base_ctx(request, "explorer")
        loc = location_from_settings(ctx["settings"])
        _, month_days = get_month_days(year, month, loc)
        ctx.update({
            "selected_year": year,
            "selected_month": month,
            "month_days": month_days,
            "location": loc,
        })
        return templates.TemplateResponse(request, "panchanga_explorer.html", ctx)

    # --- Temple Settings ---
    @app.get("/settings", response_class=HTMLResponse)
    def settings_page(request: Request, msg: str = "") -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth
        ctx = base_ctx(request, "settings")
        ctx["presets"] = CITY_PRESETS
        ctx["msg"] = msg
        return templates.TemplateResponse(request, "settings.html", ctx)

    @app.post("/settings")
    def settings_submit(
        request: Request,
        temple_name_en: str = Form(""),
        temple_name_kn: str = Form(""),
        temple_name_sa: str = Form(""),
        temple_name: str = Form(""),
        organization_type: str = Form("trust"),
        organization_name: str = Form(""),
        temple_address: str = Form(""),
        temple_phone: str = Form(""),
        temple_email: str = Form(""),
        city: str = Form(...),
        latitude: float = Form(...),
        longitude: float = Form(...),
        elevation: float = Form(0.0),
        timezone: str = Form("Asia/Kolkata"),
        ayanamsa: str = Form("lahiri"),
        solar_rule: str = Form("sunset"),
        default_ui_lang: str = Form("en"),
    ) -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth

        en_name = (
            temple_name_en.strip()
            or temple_name.strip()
            or temple_name_kn.strip()
            or temple_name_sa.strip()
            or "Sri Temple Trust"
        )
        db.update_settings({
            "temple_name": en_name,
            "temple_name_en": temple_name_en.strip() or temple_name.strip(),
            "temple_name_kn": temple_name_kn.strip(),
            "temple_name_sa": temple_name_sa.strip(),
            "organization_type": organization_type.strip() or "trust",
            "organization_name": organization_name.strip(),
            "temple_address": temple_address.strip(),
            "temple_phone": temple_phone.strip(),
            "temple_email": temple_email.strip(),
            "city": city.strip(),
            "latitude": latitude,
            "longitude": longitude,
            "elevation": elevation,
            "timezone": timezone.strip(),
            "ayanamsa": ayanamsa,
            "solar_rule": solar_rule,
            "default_ui_lang": default_ui_lang if default_ui_lang in SUPPORTED_LANGUAGES else "en",
        })
        compute_month_days_cached.cache_clear()
        return RedirectResponse(url="/settings?msg=saved", status_code=303)

    return app


app = create_app()
