"""FastAPI web application for Temple Varshika & Shashvata Pooja Management."""

from __future__ import annotations

import csv
import io
import json
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlencode, urlparse

import httpx
from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.auth import (
    OAUTH_STATE_COOKIE_NAME,
    OAUTH_STATE_TTL_SECONDS,
    SESSION_COOKIE_NAME,
    SESSION_TTL_SECONDS,
    LoginRateLimiter,
    create_oauth_state_token,
    create_session_token,
    decrypt_backup_bytes,
    decrypt_secret,
    encrypt_backup_bytes,
    encrypt_secret,
    get_current_admin,
    hash_password,
    validate_password_strength,
    verify_oauth_state_token,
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
    POOJA_CATEGORIES,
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
from app.bulk_import import devotee_dedup_key, generate_csv_template, generate_xlsx_template, parse_bulk_upload
from app.email_service import (
    build_monthly_report_email,
    build_test_email,
    email_settings_from_app,
    parse_recipients,
    send_email_message,
)
from app.festivals import (
    KALA_OPTIONS,
    build_festival_catalog,
    get_month_observances,
    normalize_custom_festival,
    resolve_festival_key,
)
from app.models import DevoteePayload, build_devotee_doc_from_form, build_seva_extension_update
from app.panchanga import (
    OBSERVANCE_DISPLAY_NAMES,
    compute_month_days_cached,
    get_annual_observances_for_confirmation,
    get_day_details,
    get_month_days,
    get_month_temple_festivals,
    get_upcoming_pradoshas,
    resolve_rule_for_month,
    summarize_rule,
    validate_published_panchanga_dates,
)
from app.report import generate_monthly_report, generate_report_csv, location_from_settings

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
    app.state.rate_limiter = LoginRateLimiter(max_attempts=5, window_seconds=900)
    app.state.http_client_factory = lambda: httpx.AsyncClient(timeout=15.0)
    app.state.email_sender = send_email_message

    @app.middleware("http")
    async def security_headers_middleware(request: Request, call_next: Any) -> Any:
        # Same-origin CSRF check on state-changing requests when browser sends Origin
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            origin = request.headers.get("origin")
            host = request.headers.get("host")
            if origin and host:
                parsed_origin = urlparse(origin)
                if parsed_origin.netloc and parsed_origin.netloc.lower() != host.lower():
                    return HTMLResponse("Forbidden: cross-origin POST rejected.", status_code=403)

        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if request.url.path.startswith(("/login", "/account", "/settings", "/auth/")):
            response.headers["Cache-Control"] = "no-store"
        return response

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

    def _get_verified_admin(request: Request) -> dict[str, Any] | None:
        payload = get_current_admin(request, cfg.secret_key)
        if not payload:
            return None
        admin_doc = db.get_admin_by_username(str(payload.get("u", "")))
        if not admin_doc:
            return None
        if int(admin_doc.get("token_version", 1)) != int(payload.get("tv", 1)):
            return None
        return payload

    def _cookie_is_secure(request: Request) -> bool:
        return cfg.cookie_secure or request.url.scheme == "https"

    def _set_admin_session_cookie(resp: Any, request: Request, admin_doc: dict[str, Any], provider: str) -> None:
        token = create_session_token(
            admin_doc["username"],
            admin_doc.get("display_name", admin_doc["username"]),
            cfg.secret_key,
            token_version=int(admin_doc.get("token_version", 1)),
            provider=provider,
        )
        resp.set_cookie(
            SESSION_COOKIE_NAME,
            token,
            httponly=True,
            secure=_cookie_is_secure(request),
            samesite="lax",
            max_age=SESSION_TTL_SECONDS,
        )

    def _get_oauth_config() -> dict[str, Any]:
        settings = db.get_settings()
        google_cid = str(settings.get("google_client_id", "") or cfg.google_client_id).strip()
        google_sec = decrypt_secret(
            str(settings.get("google_client_secret_enc", "")), cfg.secret_key
        ) or cfg.google_client_secret
        zoho_cid = str(settings.get("zoho_client_id", "") or cfg.zoho_client_id).strip()
        zoho_sec = decrypt_secret(
            str(settings.get("zoho_client_secret_enc", "")), cfg.secret_key
        ) or cfg.zoho_client_secret
        zoho_domain = str(settings.get("zoho_accounts_domain", "") or cfg.zoho_accounts_domain).strip().rstrip("/")
        if not zoho_domain.startswith("https://"):
            zoho_domain = "https://accounts.zoho.in"

        google_enabled = bool(settings.get("google_enabled", bool(google_cid and google_sec)))
        zoho_enabled = bool(settings.get("zoho_enabled", bool(zoho_cid and zoho_sec)))
        allowed_raw = str(settings.get("oauth_allowed_emails", "") or cfg.oauth_allowed_emails)
        allowed_emails = {
            e.strip().lower() for e in allowed_raw.split(",") if e.strip()
        }
        return {
            "google_enabled": google_enabled,
            "google_client_id": google_cid,
            "google_client_secret": google_sec,
            "google_has_secret": bool(google_sec),
            "google_ready": bool(google_enabled and google_cid and google_sec),
            "zoho_enabled": zoho_enabled,
            "zoho_client_id": zoho_cid,
            "zoho_client_secret": zoho_sec,
            "zoho_has_secret": bool(zoho_sec),
            "zoho_accounts_domain": zoho_domain,
            "zoho_ready": bool(zoho_enabled and zoho_cid and zoho_sec),
            "allowed_emails": allowed_emails,
        }

    def _is_oauth_email_authorized(email: str, oauth_cfg: dict[str, Any]) -> bool:
        norm = email.strip().lower()
        if not norm:
            return False
        if norm in oauth_cfg["allowed_emails"]:
            return True
        if db.get_admin_by_email(norm) is not None:
            return True
        return False

    def base_ctx(request: Request, active_page: str = "") -> dict[str, Any]:
        lang = get_lang(request)
        admin = _get_verified_admin(request)
        settings = db.get_settings()
        temple_display_name = _resolve_temple_display_name(settings, lang)
        org_type = settings.get("organization_type", "trust")
        org_type_label = label_organization_type(org_type, lang) if org_type else ""
        org_name = str(settings.get("organization_name", "")).strip()
        temple_org_label = f"{org_name} ({org_type_label})" if org_name and org_type_label else (org_name or org_type_label)
        disabled_calendars = set(settings.get("disabled_calendars") or [])
        disabled_festivals = set(settings.get("disabled_festivals") or [])
        custom_festivals = list(settings.get("custom_festivals") or [])
        all_calendars_status = [
            {
                "value": k,
                "label": labels.get(lang, labels["en"]),
                "enabled": k not in disabled_calendars,
            }
            for k, labels in CALENDAR_TYPES
        ]
        enabled_calendar_types = [
            {"value": c["value"], "label": c["label"]}
            for c in all_calendars_status
            if c["enabled"]
        ]
        active_festivals, all_festivals_status = build_festival_catalog(
            custom_festivals, disabled_festivals
        )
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
            "pooja_categories": [
                {"value": k, "label": labels.get(lang, labels["en"])}
                for k, labels in POOJA_CATEGORIES
            ],
            "db_mode": db.mode_label,
            "active_page": active_page,
            "calendar_types": [
                {"value": c["value"], "label": c["label"]}
                for c in all_calendars_status
            ],
            "enabled_calendar_types": enabled_calendar_types,
            "all_calendars_status": all_calendars_status,
            "all_festivals_status": all_festivals_status,
            "disabled_calendars": sorted(disabled_calendars),
            "disabled_festivals": sorted(disabled_festivals),
            "custom_festivals": custom_festivals,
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
            "festivals_list": active_festivals,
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
        admin = _get_verified_admin(request)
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
    def login_page(request: Request, next: str = "/", error: str = "") -> HTMLResponse:
        oauth_cfg = _get_oauth_config()
        ctx = base_ctx(request, "login")
        ctx["next_url"] = next if next.startswith("/") else "/"
        ctx["error"] = error
        ctx["google_sso_ready"] = oauth_cfg["google_ready"]
        ctx["zoho_sso_ready"] = oauth_cfg["zoho_ready"]
        return templates.TemplateResponse(request, "login.html", ctx)

    @app.post("/login", response_class=HTMLResponse)
    def login_submit(
        request: Request,
        username: str = Form(...),
        password: str = Form(...),
        next_url: str = Form("/"),
    ) -> Any:
        ident = username.strip()
        client_ip = request.client.host if request.client else "unknown"
        rl_key = f"{client_ip}:{ident.lower()}"
        oauth_cfg = _get_oauth_config()

        blocked, retry_after = app.state.rate_limiter.is_blocked(rl_key)
        if blocked:
            ctx = base_ctx(request, "login")
            ctx["next_url"] = next_url if next_url.startswith("/") else "/"
            ctx["error"] = f"Too many failed login attempts. Try again in {retry_after} seconds."
            ctx["google_sso_ready"] = oauth_cfg["google_ready"]
            ctx["zoho_sso_ready"] = oauth_cfg["zoho_ready"]
            return templates.TemplateResponse(request, "login.html", ctx, status_code=429)

        admin_doc = db.get_admin_by_username(ident) or db.get_admin_by_email(ident)
        if not admin_doc or not admin_doc.get("password_hash") or not verify_password(
            password, admin_doc.get("password_hash", "")
        ):
            app.state.rate_limiter.record_failure(rl_key)
            ctx = base_ctx(request, "login")
            ctx["next_url"] = next_url if next_url.startswith("/") else "/"
            ctx["error"] = "Invalid username or password."
            ctx["google_sso_ready"] = oauth_cfg["google_ready"]
            ctx["zoho_sso_ready"] = oauth_cfg["zoho_ready"]
            return templates.TemplateResponse(request, "login.html", ctx, status_code=401)

        app.state.rate_limiter.reset(rl_key)
        target = next_url if next_url.startswith("/") else "/"
        resp = RedirectResponse(url=target, status_code=303)
        _set_admin_session_cookie(resp, request, admin_doc, provider="local")
        return resp

    @app.get("/logout")
    @app.post("/logout")
    def logout() -> RedirectResponse:
        resp = RedirectResponse(url="/", status_code=303)
        resp.delete_cookie(SESSION_COOKIE_NAME)
        return resp

    # --- OAuth2 SSO (Google & Zoho) ---
    @app.get("/auth/google/login")
    def auth_google_login(request: Request, next: str = "/") -> RedirectResponse:
        oauth_cfg = _get_oauth_config()
        if not oauth_cfg["google_ready"]:
            return RedirectResponse(url="/login?error=Google+Sign-In+is+not+configured", status_code=303)
        nonce, state_cookie = create_oauth_state_token("google", next, cfg.secret_key)
        callback_url = str(request.url_for("auth_google_callback"))
        params = urlencode({
            "client_id": oauth_cfg["google_client_id"],
            "redirect_uri": callback_url,
            "response_type": "code",
            "scope": "openid email profile",
            "state": nonce,
            "prompt": "select_account",
        })
        resp = RedirectResponse(url=f"https://accounts.google.com/o/oauth2/v2/auth?{params}", status_code=302)
        resp.set_cookie(
            OAUTH_STATE_COOKIE_NAME,
            state_cookie,
            httponly=True,
            secure=_cookie_is_secure(request),
            samesite="lax",
            max_age=OAUTH_STATE_TTL_SECONDS,
        )
        return resp

    @app.get("/auth/google/callback")
    async def auth_google_callback(
        request: Request,
        code: str = "",
        state: str = "",
        error: str = "",
    ) -> RedirectResponse:
        if error or not code:
            return RedirectResponse(url=f"/login?{urlencode({'error': error or 'Google sign-in cancelled'})}", status_code=303)
        state_payload = verify_oauth_state_token(
            request.cookies.get(OAUTH_STATE_COOKIE_NAME), state, "google", cfg.secret_key
        )
        if not state_payload:
            return RedirectResponse(url="/login?error=Invalid+or+expired+OAuth+state", status_code=303)

        oauth_cfg = _get_oauth_config()
        if not oauth_cfg["google_ready"]:
            return RedirectResponse(url="/login?error=Google+Sign-In+is+not+configured", status_code=303)

        callback_url = str(request.url_for("auth_google_callback"))
        async with app.state.http_client_factory() as client:
            tok_resp = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "code": code,
                    "client_id": oauth_cfg["google_client_id"],
                    "client_secret": oauth_cfg["google_client_secret"],
                    "redirect_uri": callback_url,
                    "grant_type": "authorization_code",
                },
            )
            if tok_resp.status_code != 200:
                return RedirectResponse(url="/login?error=Google+token+exchange+failed", status_code=303)
            access_token = tok_resp.json().get("access_token", "")
            user_resp = await client.get(
                "https://openidconnect.googleapis.com/v1/userinfo",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if user_resp.status_code != 200:
                return RedirectResponse(url="/login?error=Failed+to+fetch+Google+profile", status_code=303)
            userinfo = user_resp.json()

        email = str(userinfo.get("email", "")).strip().lower()
        if not userinfo.get("email_verified", False) or not _is_oauth_email_authorized(email, oauth_cfg):
            return RedirectResponse(
                url="/login?error=This+Google+account+is+not+authorized+as+an+administrator",
                status_code=303,
            )

        admin_doc = db.upsert_oauth_admin(
            email=email,
            display_name=str(userinfo.get("name", email)),
            provider="google",
        )
        resp = RedirectResponse(url=state_payload.get("next", "/"), status_code=303)
        resp.delete_cookie(OAUTH_STATE_COOKIE_NAME)
        _set_admin_session_cookie(resp, request, admin_doc, provider="google")
        return resp

    @app.get("/auth/zoho/login")
    def auth_zoho_login(request: Request, next: str = "/") -> RedirectResponse:
        oauth_cfg = _get_oauth_config()
        if not oauth_cfg["zoho_ready"]:
            return RedirectResponse(url="/login?error=Zoho+Sign-In+is+not+configured", status_code=303)
        nonce, state_cookie = create_oauth_state_token("zoho", next, cfg.secret_key)
        callback_url = str(request.url_for("auth_zoho_callback"))
        params = urlencode({
            "client_id": oauth_cfg["zoho_client_id"],
            "redirect_uri": callback_url,
            "response_type": "code",
            "scope": "AaaServer.profile.READ",
            "access_type": "online",
            "state": nonce,
        })
        resp = RedirectResponse(
            url=f"{oauth_cfg['zoho_accounts_domain']}/oauth/v2/auth?{params}",
            status_code=302,
        )
        resp.set_cookie(
            OAUTH_STATE_COOKIE_NAME,
            state_cookie,
            httponly=True,
            secure=_cookie_is_secure(request),
            samesite="lax",
            max_age=OAUTH_STATE_TTL_SECONDS,
        )
        return resp

    @app.get("/auth/zoho/callback")
    async def auth_zoho_callback(
        request: Request,
        code: str = "",
        state: str = "",
        error: str = "",
    ) -> RedirectResponse:
        if error or not code:
            return RedirectResponse(url=f"/login?{urlencode({'error': error or 'Zoho sign-in cancelled'})}", status_code=303)
        state_payload = verify_oauth_state_token(
            request.cookies.get(OAUTH_STATE_COOKIE_NAME), state, "zoho", cfg.secret_key
        )
        if not state_payload:
            return RedirectResponse(url="/login?error=Invalid+or+expired+OAuth+state", status_code=303)

        oauth_cfg = _get_oauth_config()
        if not oauth_cfg["zoho_ready"]:
            return RedirectResponse(url="/login?error=Zoho+Sign-In+is+not+configured", status_code=303)

        callback_url = str(request.url_for("auth_zoho_callback"))
        domain = oauth_cfg["zoho_accounts_domain"]
        async with app.state.http_client_factory() as client:
            tok_resp = await client.post(
                f"{domain}/oauth/v2/token",
                data={
                    "code": code,
                    "client_id": oauth_cfg["zoho_client_id"],
                    "client_secret": oauth_cfg["zoho_client_secret"],
                    "redirect_uri": callback_url,
                    "grant_type": "authorization_code",
                },
            )
            if tok_resp.status_code != 200:
                return RedirectResponse(url="/login?error=Zoho+token+exchange+failed", status_code=303)
            access_token = tok_resp.json().get("access_token", "")
            if not access_token:
                return RedirectResponse(url="/login?error=Zoho+access+token+missing", status_code=303)
            user_resp = await client.get(
                f"{domain}/oauth/user/info",
                headers={"Authorization": f"Zoho-oauthtoken {access_token}"},
            )
            if user_resp.status_code != 200:
                return RedirectResponse(url="/login?error=Failed+to+fetch+Zoho+profile", status_code=303)
            userinfo = user_resp.json()

        email = str(userinfo.get("Email", "") or userinfo.get("email", "")).strip().lower()
        display_name = (
            str(userinfo.get("Display_Name", "")).strip()
            or f"{userinfo.get('First_Name', '')} {userinfo.get('Last_Name', '')}".strip()
            or email
        )
        if not _is_oauth_email_authorized(email, oauth_cfg):
            return RedirectResponse(
                url="/login?error=This+Zoho+account+is+not+authorized+as+an+administrator",
                status_code=303,
            )

        admin_doc = db.upsert_oauth_admin(email=email, display_name=display_name, provider="zoho")
        resp = RedirectResponse(url=state_payload.get("next", "/"), status_code=303)
        resp.delete_cookie(OAUTH_STATE_COOKIE_NAME)
        _set_admin_session_cookie(resp, request, admin_doc, provider="zoho")
        return resp

    # --- Admin Account & Security ---
    def _account_ctx(request: Request, admin: dict[str, Any], msg: str = "", error: str = "") -> dict[str, Any]:
        ctx = base_ctx(request, "account")
        admin_doc = db.get_admin_by_username(admin["u"]) or {}
        ctx.update({
            "msg": msg,
            "error": error,
            "admin_doc": admin_doc,
            "has_local_password": bool(admin_doc.get("password_hash")),
            "oauth_cfg": _get_oauth_config(),
            "google_callback_url": str(request.url_for("auth_google_callback")),
            "zoho_callback_url": str(request.url_for("auth_zoho_callback")),
        })
        return ctx

    @app.get("/account", response_class=HTMLResponse)
    def account_page(request: Request, msg: str = "", error: str = "") -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth
        return templates.TemplateResponse(request, "account.html", _account_ctx(request, auth, msg=msg, error=error))

    @app.post("/account/password", response_class=HTMLResponse)
    def account_update_password(
        request: Request,
        current_password: str = Form(""),
        new_password: str = Form(...),
        confirm_password: str = Form(...),
    ) -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth
        admin_doc = db.get_admin_by_username(auth["u"])
        if not admin_doc:
            return RedirectResponse(url="/login", status_code=303)

        existing_hash = admin_doc.get("password_hash", "")
        if existing_hash and not verify_password(current_password, existing_hash):
            return templates.TemplateResponse(
                request,
                "account.html",
                _account_ctx(request, auth, error="Current password is incorrect."),
                status_code=400,
            )

        if new_password != confirm_password:
            return templates.TemplateResponse(
                request,
                "account.html",
                _account_ctx(request, auth, error="New password and confirmation do not match."),
                status_code=400,
            )

        policy_err = validate_password_strength(new_password)
        if policy_err:
            return templates.TemplateResponse(
                request,
                "account.html",
                _account_ctx(request, auth, error=policy_err),
                status_code=400,
            )

        if existing_hash and verify_password(new_password, existing_hash):
            return templates.TemplateResponse(
                request,
                "account.html",
                _account_ctx(request, auth, error="New password must differ from the current password."),
                status_code=400,
            )

        new_hash = hash_password(new_password)
        db.update_admin_password(auth["u"], new_hash)
        updated_doc = db.get_admin_by_username(auth["u"]) or admin_doc
        resp = RedirectResponse(url="/account?msg=password_updated", status_code=303)
        _set_admin_session_cookie(resp, request, updated_doc, provider=auth.get("prov", "local"))
        return resp

    @app.post("/account/oauth")
    def account_update_oauth(
        request: Request,
        display_name: str = Form(""),
        admin_email: str = Form(""),
        oauth_allowed_emails: str = Form(""),
        google_enabled: str = Form(""),
        google_client_id: str = Form(""),
        google_client_secret: str = Form(""),
        zoho_enabled: str = Form(""),
        zoho_accounts_domain: str = Form("https://accounts.zoho.in"),
        zoho_client_id: str = Form(""),
        zoho_client_secret: str = Form(""),
    ) -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth

        db.update_admin_profile(auth["u"], display_name, admin_email)

        updates: dict[str, Any] = {
            "oauth_allowed_emails": oauth_allowed_emails.strip(),
            "google_enabled": google_enabled.lower() in {"1", "true", "on", "yes"},
            "google_client_id": google_client_id.strip(),
            "zoho_enabled": zoho_enabled.lower() in {"1", "true", "on", "yes"},
            "zoho_accounts_domain": zoho_accounts_domain.strip() or "https://accounts.zoho.in",
            "zoho_client_id": zoho_client_id.strip(),
        }
        if google_client_secret.strip():
            updates["google_client_secret_enc"] = encrypt_secret(
                google_client_secret.strip(), cfg.secret_key
            )
        if zoho_client_secret.strip():
            updates["zoho_client_secret_enc"] = encrypt_secret(
                zoho_client_secret.strip(), cfg.secret_key
            )
        db.update_settings(updates)
        return RedirectResponse(url="/account?msg=oauth_saved", status_code=303)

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
            "today_details": get_day_details(today, loc, lang=ctx["lang"]),
            "festivals": get_month_temple_festivals(
                today.year,
                today.month,
                loc,
                lang=ctx["lang"],
                observance_overrides=db.get_observance_overrides_by_computed(),
            ),
            "report": report,
            "total_devotees": len(all_devotees),
            "active_devotees": sum(1 for d in all_devotees if d.get("active", True)),
        })
        return templates.TemplateResponse(request, "dashboard.html", ctx)

    def _apply_edit_form_options(ctx: dict[str, Any], existing_dev: dict[str, Any] | None) -> None:
        form_cals = list(ctx["enabled_calendar_types"])
        form_fests = list(ctx["festivals_list"])
        if existing_dev:
            sched = existing_dev.get("schedule") or {}
            ex_cal = str(sched.get("calendar_type", "")).strip()
            if ex_cal and ex_cal not in {c["value"] for c in form_cals}:
                orig_label = next(
                    (c["label"] for c in ctx["all_calendars_status"] if c["value"] == ex_cal),
                    ex_cal,
                )
                form_cals.append({"value": ex_cal, "label": f"{orig_label} (Disabled)"})
            ex_fkey = str(sched.get("festival_key", "")).strip()
            if ex_fkey and ex_fkey not in {f["key"] for f in form_fests}:
                match_f = next(
                    (dict(f) for f in ctx["all_festivals_status"] if f["key"] == ex_fkey),
                    None,
                )
                if match_f:
                    match_f["label"] = f"{match_f['label']} (Disabled)"
                    form_fests.append(match_f)
        ctx["form_calendar_types"] = form_cals
        ctx["festivals_list"] = form_fests

    def _validate_enabled_rule_choices(
        form: dict[str, Any],
        settings_doc: dict[str, Any],
        existing_sched: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        disabled_cals = set(settings_doc.get("disabled_calendars") or [])
        disabled_fests = set(settings_doc.get("disabled_festivals") or [])
        custom_fests = list(settings_doc.get("custom_festivals") or [])
        cal_val = str(form.get("calendar_type", "")).strip()
        ex_cal = str((existing_sched or {}).get("calendar_type", "")).strip()
        if cal_val in disabled_cals and cal_val != ex_cal:
            raise ValueError("Selected calendar type is currently disabled by admin.")
        if cal_val == "festival":
            fkey = resolve_festival_key(form.get("festival_key"), custom_festivals=custom_fests)
            ex_fkey = str((existing_sched or {}).get("festival_key", "")).strip()
            if not fkey:
                raise ValueError("Selected festival is not recognized.")
            if fkey in disabled_fests and fkey != ex_fkey:
                raise ValueError("Selected festival is currently disabled by admin.")
        return custom_fests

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
            item["rule_summary"] = summarize_rule(
                item.get("schedule", {}),
                ctx["lang"],
                custom_festivals=ctx["custom_festivals"],
            )
        ctx.update({
            "devotees": items,
            "q": q,
            "selected_cal_type": calendar_type,
            "msg": msg,
        })
        return templates.TemplateResponse(request, "devotees.html", ctx)

    # --- Bulk Excel (.xlsx) / CSV Template & Import ---
    @app.get("/devotees/import/template.xlsx")
    def devotee_xlsx_template(samples: bool = True) -> StreamingResponse:
        xlsx_bytes = generate_xlsx_template(include_samples=samples)
        filename = "devotee_import_template.xlsx" if samples else "devotee_import_headers.xlsx"
        return StreamingResponse(
            iter([xlsx_bytes]),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.get("/devotees/import/template.csv")
    def devotee_csv_template(samples: bool = True) -> StreamingResponse:
        csv_content = generate_csv_template(include_samples=samples)
        filename = "devotee_import_template.csv" if samples else "devotee_import_headers.csv"
        return StreamingResponse(
            iter([csv_content]),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.get("/devotees/import", response_class=HTMLResponse)
    def devotee_bulk_import_page(request: Request) -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth
        ctx = base_ctx(request, "devotees")
        ctx.update({
            "result": None,
            "preview_rows": [],
            "skipped_preview_rows": [],
            "inserted_count": 0,
            "forced_inserted_count": 0,
            "skip_duplicates": True,
            "force_import": False,
            "dry_run": False,
        })
        return templates.TemplateResponse(request, "bulk_import.html", ctx)

    @app.post("/devotees/import", response_class=HTMLResponse)
    async def devotee_bulk_import_submit(
        request: Request,
        upload_file: UploadFile | None = File(default=None),
        csv_file: UploadFile | None = File(default=None),
        skip_duplicates: str = Form(""),
        force_import: str = Form(""),
        dry_run: str = Form(""),
    ) -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth

        target_file = upload_file or csv_file
        if target_file is None:
            raise HTTPException(status_code=400, detail="Please upload an .xlsx or .csv file.")

        is_force = force_import.lower() in {"1", "true", "on", "yes"}
        skip_dups = (not is_force) and (skip_duplicates.lower() in {"1", "true", "on", "yes"})
        is_dry_run = dry_run.lower() in {"1", "true", "on", "yes"}
        raw_bytes = await target_file.read()

        existing_keys = set()
        if skip_dups:
            existing_keys = {
                devotee_dedup_key(d)
                for d in db.list_devotees(sort_by_created=False)
            }

        result = parse_bulk_upload(
            raw_bytes,
            filename=target_file.filename or "",
            existing_keys=existing_keys,
            skip_duplicates=skip_dups,
        )

        inserted_count = 0
        if not is_dry_run and result.valid_docs:
            inserted_count = db.create_devotees_bulk(result.valid_docs)

        ctx = base_ctx(request, "devotees")
        preview_rows = [
            {
                "row_num": row_num,
                "doc": doc,
                "rule_summary": summarize_rule(doc.get("schedule", {}), ctx["lang"], custom_festivals=ctx["custom_festivals"]),
            }
            for row_num, doc in zip(result.row_numbers, result.valid_docs)
        ]
        skipped_preview_rows = [
            {
                "row_num": sr.row_num,
                "name": sr.name,
                "phone": sr.phone,
                "pooja_name": sr.pooja_name,
                "calendar_type": sr.calendar_type,
                "reason": sr.reason,
                "doc": sr.doc,
                "doc_json": json.dumps(sr.doc, ensure_ascii=False),
                "rule_summary": summarize_rule(sr.doc.get("schedule", {}), ctx["lang"], custom_festivals=ctx["custom_festivals"]),
            }
            for sr in result.skipped_rows
        ]
        ctx.update({
            "result": result,
            "preview_rows": preview_rows,
            "skipped_preview_rows": skipped_preview_rows,
            "inserted_count": inserted_count,
            "forced_inserted_count": 0,
            "skip_duplicates": skip_dups,
            "force_import": is_force,
            "dry_run": is_dry_run,
        })
        return templates.TemplateResponse(request, "bulk_import.html", ctx)

    @app.post("/devotees/import/force", response_class=HTMLResponse)
    async def devotee_bulk_force_import(request: Request) -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth

        form_data = await request.form()
        raw_docs = form_data.getlist("force_docs")
        valid_forced: list[dict[str, Any]] = []
        for raw_item in raw_docs:
            try:
                loaded = json.loads(str(raw_item))
                validated = DevoteePayload.model_validate(loaded).model_dump()
                valid_forced.append(validated)
            except Exception as exc:
                raise HTTPException(status_code=400, detail=f"Invalid skipped row payload: {exc}")

        forced_count = db.create_devotees_bulk(valid_forced) if valid_forced else 0
        ctx = base_ctx(request, "devotees")
        preview_rows = [
            {
                "row_num": idx,
                "doc": doc,
                "rule_summary": summarize_rule(doc.get("schedule", {}), ctx["lang"], custom_festivals=ctx["custom_festivals"]),
            }
            for idx, doc in enumerate(valid_forced, start=1)
        ]
        ctx.update({
            "result": None,
            "preview_rows": preview_rows,
            "skipped_preview_rows": [],
            "inserted_count": 0,
            "forced_inserted_count": forced_count,
            "skip_duplicates": True,
            "force_import": False,
            "dry_run": False,
        })
        return templates.TemplateResponse(request, "bulk_import.html", ctx)

    @app.get("/devotees/new", response_class=HTMLResponse)
    def devotee_new_form(request: Request) -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth
        ctx = base_ctx(request, "register")
        enabled_cals = ctx["enabled_calendar_types"]
        enabled_cal_ids = {c["value"] for c in enabled_cals}
        default_cal = (
            "lunar_tithi"
            if ("lunar_tithi" in enabled_cal_ids or not enabled_cals)
            else enabled_cals[0]["value"]
        )
        default_fest = (
            ctx["festivals_list"][0]["key"]
            if ctx["festivals_list"]
            else "chandramaana_yugadi"
        )
        ctx["form_calendar_types"] = enabled_cals
        ctx["devotee"] = {
            "preferred_language": "kn",
            "pooja_category": "shashvata",
            "pooja_name": "Shashvata Pooja",
            "active": True,
            "schedule": {
                "calendar_type": default_cal,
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
                "festival_key": default_fest,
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
        form_data = await request.form()
        form = dict(form_data)
        form["selected_dates"] = form_data.getlist("selected_dates")
        form["lunar_months"] = form_data.getlist("lunar_months")
        form["solar_months"] = form_data.getlist("solar_months")
        form["gregorian_months"] = form_data.getlist("gregorian_months")
        settings_now = db.get_settings()
        try:
            custom_fests = _validate_enabled_rule_choices(form, settings_now)
            doc = build_devotee_doc_from_form(form, custom_festivals=custom_fests)
        except Exception as exc:
            ctx = base_ctx(request, "register")
            ctx["form_calendar_types"] = ctx["enabled_calendar_types"]
            ctx["devotee"] = form
            ctx["is_edit"] = False
            ctx["error"] = f"Validation error: {exc}"
            ctx["preview_year"] = date.today().year
            return templates.TemplateResponse(request, "devotee_form.html", ctx, status_code=400)

        db.create_devotee(doc)
        return RedirectResponse(url="/devotees?msg=created", status_code=303)

    def _build_devotee_nav_url(
        base_path: str,
        q: str = "",
        calendar_type: str = "",
        msg: str = "",
    ) -> str:
        params: dict[str, str] = {}
        if msg:
            params["msg"] = msg
        if q:
            params["q"] = q
        if calendar_type:
            params["calendar_type"] = calendar_type
        return f"{base_path}?{urlencode(params)}" if params else base_path

    def _get_adjacent_devotees(
        devotee_id: str,
        q: str = "",
        calendar_type: str = "",
    ) -> tuple[dict[str, str] | None, dict[str, str] | None, tuple[int, int] | None, str, str]:
        items = db.list_devotees(search=q, calendar_type=calendar_type)
        idx = next((i for i, d in enumerate(items) if d.get("id") == devotee_id), None)
        used_q, used_cal = q, calendar_type
        if idx is None and (q or calendar_type):
            items = db.list_devotees()
            idx = next((i for i, d in enumerate(items) if d.get("id") == devotee_id), None)
            used_q, used_cal = "", ""
        if idx is None:
            return None, None, None, used_q, used_cal

        prev_info: dict[str, str] | None = None
        next_info: dict[str, str] | None = None
        if idx > 0:
            p = items[idx - 1]
            prev_info = {
                "id": p["id"],
                "name": str(p.get("name", "")),
                "url": _build_devotee_nav_url(f"/devotees/{p['id']}/edit", used_q, used_cal),
            }
        if idx < len(items) - 1:
            n = items[idx + 1]
            next_info = {
                "id": n["id"],
                "name": str(n.get("name", "")),
                "url": _build_devotee_nav_url(f"/devotees/{n['id']}/edit", used_q, used_cal),
            }
        return prev_info, next_info, (idx + 1, len(items)), used_q, used_cal

    @app.get("/devotees/edit")
    def devotee_edit_index(request: Request) -> RedirectResponse:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth
        return RedirectResponse(url="/devotees", status_code=303)

    @app.get("/devotees/{devotee_id}/edit", response_class=HTMLResponse)
    def devotee_edit_form(
        request: Request,
        devotee_id: str,
        q: str = "",
        calendar_type: str = "",
        msg: str = "",
        next: str = "",
    ) -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth
        dev = db.get_devotee(devotee_id)
        if not dev:
            raise HTTPException(status_code=404, detail="Devotee not found")
        return_to = next if (next.startswith("/") and not next.startswith("//")) else ""
        prev_info, next_info, edit_pos, used_q, used_cal = _get_adjacent_devotees(
            devotee_id, q=q, calendar_type=calendar_type
        )
        ctx = base_ctx(request, "devotees")
        _apply_edit_form_options(ctx, dev)
        ctx["devotee"] = dev
        ctx["is_edit"] = True
        ctx["preview_year"] = date.today().year
        ctx["prev_devotee"] = prev_info
        ctx["next_devotee"] = next_info
        ctx["edit_position"] = edit_pos
        ctx["list_q"] = used_q
        ctx["list_cal_type"] = used_cal
        ctx["return_to"] = return_to
        ctx["list_back_url"] = return_to or _build_devotee_nav_url("/devotees", used_q, used_cal)
        ctx["msg"] = msg
        return templates.TemplateResponse(request, "devotee_form.html", ctx)

    @app.post("/devotees/{devotee_id}/edit", response_class=HTMLResponse)
    async def devotee_edit_submit(request: Request, devotee_id: str) -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth
        existing_dev = db.get_devotee(devotee_id)
        if not existing_dev:
            raise HTTPException(status_code=404, detail="Devotee not found")
        form_data = await request.form()
        form = dict(form_data)
        form["selected_dates"] = form_data.getlist("selected_dates")
        form["lunar_months"] = form_data.getlist("lunar_months")
        form["solar_months"] = form_data.getlist("solar_months")
        form["gregorian_months"] = form_data.getlist("gregorian_months")
        nav_action = str(form.get("nav_action", "save")).strip().lower()
        list_q = str(form.get("_list_q", ""))
        list_cal_type = str(form.get("_list_cal_type", ""))
        raw_return = str(form.get("_return_to", ""))
        return_to = raw_return if (raw_return.startswith("/") and not raw_return.startswith("//")) else ""
        prev_info, next_info, edit_pos, used_q, used_cal = _get_adjacent_devotees(
            devotee_id, q=list_q, calendar_type=list_cal_type
        )
        settings_now = db.get_settings()
        try:
            custom_fests = _validate_enabled_rule_choices(
                form, settings_now, existing_sched=existing_dev.get("schedule")
            )
            doc = build_devotee_doc_from_form(form, custom_festivals=custom_fests)
        except Exception as exc:
            ctx = base_ctx(request, "devotees")
            _apply_edit_form_options(ctx, existing_dev)
            ctx["devotee"] = {"id": devotee_id, **form}
            ctx["is_edit"] = True
            ctx["error"] = f"Validation error: {exc}"
            ctx["preview_year"] = date.today().year
            ctx["prev_devotee"] = prev_info
            ctx["next_devotee"] = next_info
            ctx["edit_position"] = edit_pos
            ctx["list_q"] = used_q
            ctx["list_cal_type"] = used_cal
            ctx["return_to"] = return_to
            ctx["list_back_url"] = return_to or _build_devotee_nav_url("/devotees", used_q, used_cal)
            ctx["msg"] = ""
            return templates.TemplateResponse(request, "devotee_form.html", ctx, status_code=400)

        if not db.update_devotee(devotee_id, doc):
            raise HTTPException(status_code=404, detail="Devotee not found")

        if nav_action == "save_next" and next_info:
            target_url = _build_devotee_nav_url(
                f"/devotees/{next_info['id']}/edit", used_q, used_cal, msg="updated"
            )
            return RedirectResponse(url=target_url, status_code=303)
        if nav_action == "save_prev" and prev_info:
            target_url = _build_devotee_nav_url(
                f"/devotees/{prev_info['id']}/edit", used_q, used_cal, msg="updated"
            )
            return RedirectResponse(url=target_url, status_code=303)

        if return_to:
            return RedirectResponse(url=return_to, status_code=303)
        target_url = _build_devotee_nav_url("/devotees", used_q, used_cal, msg="updated")
        return RedirectResponse(url=target_url, status_code=303)

    @app.post("/devotees/{devotee_id}/delete")
    def devotee_delete(request: Request, devotee_id: str) -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth
        db.delete_devotee(devotee_id)
        return RedirectResponse(url="/devotees?msg=deleted", status_code=303)

    # --- Live Rule Preview & Upcoming Pradosha APIs ---
    @app.get("/api/upcoming-pradoshas")
    def upcoming_pradoshas_api(
        request: Request,
        start_date: str = "",
        months: int = Query(default=12, ge=1, le=24),
        pradosha_paksha: str = "both",
    ) -> JSONResponse:
        lang = get_lang(request)
        loc = location_from_settings(db.get_settings())
        try:
            s_dt = datetime.strptime(start_date.strip(), "%Y-%m-%d").date() if start_date.strip() else date.today()
        except ValueError:
            s_dt = date.today()
        items = get_upcoming_pradoshas(s_dt, months, pradosha_paksha, loc, lang=lang)
        return JSONResponse({"pradoshas": items})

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
        weekday_occurrence: int | None = None,
        adhika_preference: str = "nija",
        pradosha_paksha: str = "both",
        pradosha_mode: str = "recurring",
        selected_dates: str = "",
        festival_key: str = "",
        lunar_months: str = "",
        solar_months: str = "",
        gregorian_months: str = "",
    ) -> JSONResponse:
        lang = get_lang(request)
        loc = location_from_settings(db.get_settings())
        sel_list = [x.strip() for x in selected_dates.split(",") if x.strip()]
        is_weekly = calendar_type == "weekly"
        lm_list = (
            [int(x.strip()) for x in lunar_months.split(",") if x.strip().isdigit()]
            if is_weekly and month_scope == "lunar"
            else []
        )
        sm_list = (
            [int(x.strip()) for x in solar_months.split(",") if x.strip().isdigit()]
            if is_weekly and month_scope == "solar"
            else []
        )
        gm_list = (
            [int(x.strip()) for x in gregorian_months.split(",") if x.strip().isdigit()]
            if is_weekly and month_scope == "gregorian"
            else []
        )
        rule = {
            "calendar_type": calendar_type,
            "frequency": frequency,
            "month_scope": month_scope,
            "lunar_month": lm_list[0] if lm_list else lunar_month,
            "solar_month": sm_list[0] if sm_list else solar_month,
            "gregorian_month": gm_list[0] if gm_list else gregorian_month,
            "lunar_months": lm_list,
            "solar_months": sm_list,
            "gregorian_months": gm_list,
            "gregorian_day": gregorian_day,
            "solar_tedi": solar_tedi,
            "paksha": paksha,
            "tithi": tithi,
            "nakshatra": nakshatra,
            "weekday": weekday,
            "weekday_occurrence": weekday_occurrence,
            "adhika_preference": adhika_preference,
            "pradosha_paksha": pradosha_paksha,
            "pradosha_mode": pradosha_mode,
            "selected_dates": sel_list,
            "festival_key": festival_key,
        }
        s_doc = db.get_settings()
        custom_fests = s_doc.get("custom_festivals") or []
        disabled_fests = s_doc.get("disabled_festivals") or []
        obs_overrides = db.get_observance_overrides_by_computed()
        all_occurrences: list[dict[str, Any]] = []
        for m in range(1, 13):
            occs = resolve_rule_for_month(
                rule,
                year,
                m,
                loc,
                lang=lang,
                custom_festivals=custom_fests,
                disabled_festivals=disabled_fests,
                observance_overrides=obs_overrides,
            )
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
            "rule_summary": summarize_rule(rule, lang, custom_festivals=custom_fests),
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
        pooja_category: str = "",
        include_expired: bool = False,
        msg: str = "",
        error: str = "",
        extended_name: str = "",
        extended_end: str = "",
    ) -> HTMLResponse:
        ctx = base_ctx(request, "reports")
        report = generate_monthly_report(
            db,
            year,
            month,
            lang=ctx["lang"],
            only_doubts=only_doubts,
            calendar_filter=calendar_type,
            category_filter=pooja_category,
            include_expired=include_expired,
        )
        email_cfg = email_settings_from_app(ctx["settings"], cfg, ctx["temple_display_name"])
        ctx.update({
            "report": report,
            "selected_year": year,
            "selected_month": month,
            "only_doubts": only_doubts,
            "selected_cal_type": calendar_type,
            "selected_pooja_category": pooja_category,
            "include_expired": include_expired,
            "email_cfg": email_cfg,
            "msg": msg,
            "error": error,
            "extended_name": extended_name,
            "extended_end": extended_end,
        })
        return templates.TemplateResponse(request, "reports.html", ctx)

    @app.post("/reports/email")
    def report_send_email(
        request: Request,
        year: int = Form(...),
        month: int = Form(...),
        to_emails: str = Form(...),
        subject_override: str = Form(""),
        custom_note: str = Form(""),
        calendar_type: str = Form(""),
        pooja_category: str = Form(""),
        only_doubts: str = Form(""),
        include_expired: str = Form(""),
        attach_csv: str = Form(""),
    ) -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth

        ctx = base_ctx(request, "reports")
        email_cfg = email_settings_from_app(ctx["settings"], cfg, ctx["temple_display_name"])
        only_doubts_flag = only_doubts.lower() in {"1", "true", "on", "yes"}
        include_expired_flag = include_expired.lower() in {"1", "true", "on", "yes"}
        attach_csv_flag = attach_csv.lower() in {"1", "true", "on", "yes"}

        try:
            recipients = parse_recipients(to_emails)
            report = generate_monthly_report(
                db,
                year,
                month,
                lang=ctx["lang"],
                only_doubts=only_doubts_flag,
                calendar_filter=calendar_type,
                category_filter=pooja_category,
                include_expired=include_expired_flag,
            )
            email_msg = build_monthly_report_email(
                report=report,
                recipients=recipients,
                email_cfg=email_cfg,
                temple_display_name=ctx["temple_display_name"],
                temple_org_label=ctx["temple_org_label"],
                settings_doc=ctx["settings"],
                lang=ctx["lang"],
                subject_override=subject_override,
                custom_note=custom_note,
                attach_csv=attach_csv_flag,
            )
            app.state.email_sender(email_msg, email_cfg)
        except Exception as exc:
            report = generate_monthly_report(
                db,
                year,
                month,
                lang=ctx["lang"],
                only_doubts=only_doubts_flag,
                calendar_filter=calendar_type,
                category_filter=pooja_category,
                include_expired=include_expired_flag,
            )
            ctx.update({
                "report": report,
                "selected_year": year,
                "selected_month": month,
                "only_doubts": only_doubts_flag,
                "selected_cal_type": calendar_type,
                "selected_pooja_category": pooja_category,
                "include_expired": include_expired_flag,
                "email_cfg": email_cfg,
                "msg": "",
                "error": f"Failed to send email: {exc}",
            })
            return templates.TemplateResponse(request, "reports.html", ctx, status_code=400)

        redir_params = {
            k: v
            for k, v in {
                "year": year,
                "month": month,
                "calendar_type": calendar_type,
                "pooja_category": pooja_category,
                "include_expired": "true" if include_expired_flag else "",
                "msg": "emailed",
            }.items()
            if v != ""
        }
        return RedirectResponse(
            url=f"/reports?{urlencode(redir_params)}",
            status_code=303,
        )

    @app.post("/reports/extend-seva")
    def report_extend_seva(
        request: Request,
        devotee_id: str = Form(...),
        year: int = Form(...),
        month: int = Form(...),
        calendar_type: str = Form(""),
        pooja_category: str = Form(""),
        include_expired: str = Form("true"),
        extend_start_date: str = Form(""),
        extend_months: str = Form(""),
        new_seva_end_date: str = Form(""),
        receipt_number: str = Form(""),
    ) -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth

        include_expired_flag = include_expired.lower() in {"1", "true", "on", "yes"}
        existing_dev = db.get_devotee(devotee_id)
        if not existing_dev:
            raise HTTPException(status_code=404, detail="Devotee not found")

        try:
            dur_val = int(extend_months.strip()) if extend_months.strip() else None
            update_fields = build_seva_extension_update(
                existing_dev,
                extend_start_date=extend_start_date,
                extend_months=dur_val,
                new_seva_end_date=new_seva_end_date,
                receipt_number=receipt_number,
            )
            db.update_devotee(devotee_id, update_fields)
        except Exception as exc:
            ctx = base_ctx(request, "reports")
            report = generate_monthly_report(
                db,
                year,
                month,
                lang=ctx["lang"],
                calendar_filter=calendar_type,
                category_filter=pooja_category,
                include_expired=include_expired_flag,
            )
            email_cfg = email_settings_from_app(ctx["settings"], cfg, ctx["temple_display_name"])
            ctx.update({
                "report": report,
                "selected_year": year,
                "selected_month": month,
                "only_doubts": False,
                "selected_cal_type": calendar_type,
                "selected_pooja_category": pooja_category,
                "include_expired": include_expired_flag,
                "email_cfg": email_cfg,
                "msg": "",
                "error": f"Could not extend seva: {exc}",
            })
            return templates.TemplateResponse(request, "reports.html", ctx, status_code=400)

        redir_params = {
            k: v
            for k, v in {
                "year": year,
                "month": month,
                "calendar_type": calendar_type,
                "pooja_category": pooja_category,
                "include_expired": "true" if include_expired_flag else "",
                "msg": "extended",
                "extended_name": str(existing_dev.get("name", "")),
                "extended_end": str(update_fields.get("seva_end_date", "")),
            }.items()
            if v != ""
        }
        return RedirectResponse(url=f"/reports?{urlencode(redir_params)}", status_code=303)

    @app.post("/reports/resolve")
    def report_resolve_doubt(
        request: Request,
        devotee_id: str = Form(...),
        year: int = Form(...),
        month: int = Form(...),
        occurrence_key: str = Form("1"),
        selected_date: str = Form(""),
        custom_date: str = Form(""),
        action: str = Form("save"),
        note: str = Form(""),
        apply_same_day: str = Form(""),
        calendar_type: str = Form(""),
        pooja_category: str = Form(""),
    ) -> Any:
        is_ajax = (
            "application/json" in request.headers.get("accept", "").lower()
            or request.headers.get("x-requested-with", "").lower() == "fetch"
        )
        admin = _get_verified_admin(request)
        if not admin:
            if is_ajax:
                return JSONResponse(
                    {"ok": False, "error": "Administrator login required."},
                    status_code=401,
                )
            return require_admin_or_redirect(request)

        if action == "clear":
            db.clear_date_override(devotee_id, year, month, occurrence_key)
            if is_ajax:
                return JSONResponse({"ok": True, "action": "cleared"})
            return RedirectResponse(
                url=f"/reports?year={year}&month={month}&msg=cleared", status_code=303
            )

        final_val = (
            custom_date.strip()
            if selected_date == "CUSTOM" and custom_date.strip()
            else selected_date.strip()
        )
        if final_val != "SKIP":
            try:
                datetime.strptime(final_val, "%Y-%m-%d")
            except ValueError:
                if is_ajax:
                    return JSONResponse(
                        {"ok": False, "error": "Invalid date format; expected YYYY-MM-DD."},
                        status_code=400,
                    )
                raise HTTPException(status_code=400, detail="Invalid date format; expected YYYY-MM-DD.")

        resolved_by = admin.get("u", "admin")
        clean_note = note.strip()
        apply_bulk = apply_same_day.strip().lower() in {"1", "true", "on", "yes"}
        targets: list[tuple[str, str]] = [(devotee_id, occurrence_key)]
        if apply_bulk:
            rpt = generate_monthly_report(
                db,
                year,
                month,
                calendar_filter=calendar_type,
                category_filter=pooja_category,
                only_doubts=True,
                lang=get_lang(request),
            )
            clicked_row = next(
                (
                    r
                    for r in rpt["rows"]
                    if r["devotee_id"] == devotee_id and r["occurrence_key"] == occurrence_key
                ),
                None,
            )
            target_computed_date = clicked_row["computed_date"] if clicked_row else ""
            if target_computed_date:
                targets = [
                    (r["devotee_id"], r["occurrence_key"])
                    for r in rpt["rows"]
                    if r["needs_decision"] and r["computed_date"] == target_computed_date
                ]
                if (devotee_id, occurrence_key) not in targets:
                    targets.insert(0, (devotee_id, occurrence_key))

        db.set_date_overrides_bulk(
            targets,
            year=year,
            month=month,
            selected_date=final_val,
            resolved_by=resolved_by,
            note=clean_note,
        )
        if is_ajax:
            return JSONResponse({
                "ok": True,
                "action": "saved",
                "final_date": final_val,
                "resolved_by": resolved_by,
                "note": clean_note,
                "updated_items": [
                    {"devotee_id": d_id, "occurrence_key": occ_k}
                    for d_id, occ_k in targets
                ],
            })
        return RedirectResponse(
            url=f"/reports?year={year}&month={month}&msg=resolved", status_code=303
        )

    @app.get("/reports/export.csv")
    def report_export_csv(
        request: Request,
        year: int = Query(default=date.today().year, ge=1900, le=2150),
        month: int = Query(default=date.today().month, ge=1, le=12),
        calendar_type: str = "",
        pooja_category: str = "",
        include_expired: bool = False,
    ) -> StreamingResponse:
        lang = get_lang(request)
        report = generate_monthly_report(
            db,
            year,
            month,
            lang=lang,
            calendar_filter=calendar_type,
            category_filter=pooja_category,
            include_expired=include_expired,
        )
        csv_content = generate_report_csv(report)
        filename = f"varshika_pooja_report_{year}_{month:02d}.csv"
        return StreamingResponse(
            iter([csv_content]),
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
            "festivals": get_month_observances(
                year,
                month,
                loc,
                lang=ctx["lang"],
                custom_festivals=ctx["custom_festivals"],
                disabled_festivals=ctx["disabled_festivals"],
            ),
            "location": loc,
        })
        return templates.TemplateResponse(request, "panchanga_explorer.html", ctx)

    # --- Temple Settings ---
    @app.get("/settings", response_class=HTMLResponse)
    def settings_page(request: Request, msg: str = "", error: str = "") -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth
        ctx = base_ctx(request, "settings")
        ctx["presets"] = CITY_PRESETS
        ctx["email_cfg"] = email_settings_from_app(ctx["settings"], cfg, ctx["temple_display_name"])
        ctx["msg"] = msg
        ctx["error"] = error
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

    @app.post("/settings/email")
    def settings_email_submit(
        request: Request,
        smtp_enabled: str = Form(""),
        smtp_host: str = Form(""),
        smtp_port: int = Form(587),
        smtp_security: str = Form("starttls"),
        smtp_username: str = Form(""),
        smtp_password: str = Form(""),
        smtp_from_email: str = Form(""),
        smtp_from_name: str = Form(""),
        default_report_recipients: str = Form(""),
    ) -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth

        updates: dict[str, Any] = {
            "smtp_enabled": smtp_enabled.lower() in {"1", "true", "on", "yes"},
            "smtp_host": smtp_host.strip(),
            "smtp_port": int(smtp_port),
            "smtp_security": smtp_security.strip().lower() if smtp_security.strip().lower() in {"starttls", "ssl", "none"} else "starttls",
            "smtp_username": smtp_username.strip(),
            "smtp_from_email": smtp_from_email.strip(),
            "smtp_from_name": smtp_from_name.strip(),
            "default_report_recipients": default_report_recipients.strip(),
        }
        if smtp_password.strip():
            updates["smtp_password_enc"] = encrypt_secret(smtp_password.strip(), cfg.secret_key)
        db.update_settings(updates)
        return RedirectResponse(url="/settings?msg=email_saved", status_code=303)

    @app.post("/settings/email/test")
    def settings_email_test(
        request: Request,
        test_recipient: str = Form(...),
    ) -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth

        ctx = base_ctx(request, "settings")
        email_cfg = email_settings_from_app(ctx["settings"], cfg, ctx["temple_display_name"])
        try:
            recipients = parse_recipients(test_recipient)
            msg_obj = build_test_email(recipients[0], email_cfg, ctx["temple_display_name"])
            app.state.email_sender(msg_obj, email_cfg)
        except Exception as exc:
            ctx["presets"] = CITY_PRESETS
            ctx["email_cfg"] = email_cfg
            ctx["msg"] = ""
            ctx["error"] = f"Test email failed: {exc}"
            return templates.TemplateResponse(request, "settings.html", ctx, status_code=400)

        return RedirectResponse(url="/settings?msg=email_tested", status_code=303)

    # --- Admin Management: Calendars, Festivals, Encrypted Backups ---
    def _admin_manage_ctx(
        request: Request,
        msg: str = "",
        error: str = "",
        restored: str = "",
    ) -> dict[str, Any]:
        ctx = base_ctx(request, "admin_manage")
        all_fests = ctx["all_festivals_status"]
        ctx.update({
            "enabled_festivals": [f for f in all_fests if f["enabled"]],
            "disabled_festivals_list": [f for f in all_fests if not f["enabled"]],
            "kala_options": KALA_OPTIONS,
            "msg": msg,
            "error": error,
            "restored_info": restored,
        })
        return ctx

    @app.get("/admin/manage", response_class=HTMLResponse)
    def admin_manage_page(
        request: Request,
        msg: str = "",
        error: str = "",
        restored: str = "",
    ) -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth
        return templates.TemplateResponse(
            request, "admin_manage.html", _admin_manage_ctx(request, msg=msg, error=error, restored=restored)
        )

    @app.post("/admin/calendars")
    async def admin_calendars_submit(request: Request) -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth
        form_data = await request.form()
        enabled_set = set(form_data.getlist("enabled_calendars"))
        all_keys = [k for k, _ in CALENDAR_TYPES]
        if not (enabled_set & set(all_keys)):
            ctx = _admin_manage_ctx(
                request, error="At least one calendar must remain enabled."
            )
            return templates.TemplateResponse(request, "admin_manage.html", ctx, status_code=400)
        disabled_calendars = [k for k in all_keys if k not in enabled_set]
        db.update_settings({"disabled_calendars": disabled_calendars})
        return RedirectResponse(url="/admin/manage?msg=calendars_saved", status_code=303)

    @app.post("/admin/festivals/add")
    async def admin_festival_add(request: Request) -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth
        form_data = await request.form()
        s = db.get_settings()
        custom_fests = list(s.get("custom_festivals") or [])
        disabled_fests = list(s.get("disabled_festivals") or [])
        _, all_entries = build_festival_catalog(custom_fests, disabled_fests)
        existing_keys = {e["key"] for e in all_entries}
        try:
            new_fest = normalize_custom_festival(dict(form_data), existing_keys=existing_keys)
        except Exception as exc:
            ctx = _admin_manage_ctx(request, error=str(exc))
            return templates.TemplateResponse(request, "admin_manage.html", ctx, status_code=400)
        custom_fests.append(new_fest)
        disabled_fests = [k for k in disabled_fests if k != new_fest["key"]]
        db.update_settings({
            "custom_festivals": custom_fests,
            "disabled_festivals": disabled_fests,
        })
        return RedirectResponse(url="/admin/manage?msg=festival_added", status_code=303)

    @app.post("/admin/festivals/toggle")
    def admin_festival_toggle(
        request: Request,
        festival_key: str = Form(...),
        action: str = Form(...),
    ) -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth
        s = db.get_settings()
        custom_fests = list(s.get("custom_festivals") or [])
        disabled_fests = list(s.get("disabled_festivals") or [])
        _, all_entries = build_festival_catalog(custom_fests, disabled_fests)
        known_keys = {e["key"] for e in all_entries}
        if festival_key not in known_keys:
            ctx = _admin_manage_ctx(request, error="Unknown festival key.")
            return templates.TemplateResponse(request, "admin_manage.html", ctx, status_code=400)
        act = action.strip().lower()
        if act == "disable":
            if festival_key not in disabled_fests:
                disabled_fests.append(festival_key)
            db.update_settings({"disabled_festivals": disabled_fests})
            return RedirectResponse(url="/admin/manage?msg=festival_disabled", status_code=303)
        if act == "enable":
            disabled_fests = [k for k in disabled_fests if k != festival_key]
            db.update_settings({"disabled_festivals": disabled_fests})
            return RedirectResponse(url="/admin/manage?msg=festival_enabled", status_code=303)
        ctx = _admin_manage_ctx(request, error="Invalid festival toggle action.")
        return templates.TemplateResponse(request, "admin_manage.html", ctx, status_code=400)

    @app.post("/admin/backup/export")
    def admin_backup_export(
        request: Request,
        backup_passphrase: str = Form(""),
    ) -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth
        snapshot_json = db.export_backup_json()
        encrypted_bytes = encrypt_backup_bytes(
            snapshot_json,
            cfg.secret_key,
            passphrase=backup_passphrase,
        )
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return Response(
            content=encrypted_bytes,
            media_type="application/octet-stream",
            headers={
                "Content-Disposition": f'attachment; filename="temple_backup_{stamp}.tvpbak"',
            },
        )

    @app.post("/admin/backup/import")
    async def admin_backup_import(
        request: Request,
        backup_file: UploadFile = File(...),
        backup_passphrase: str = Form(""),
    ) -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth
        raw_bytes = await backup_file.read()
        if not raw_bytes:
            ctx = _admin_manage_ctx(request, error="Backup file is empty.")
            return templates.TemplateResponse(request, "admin_manage.html", ctx, status_code=400)
        try:
            snapshot_json = decrypt_backup_bytes(
                raw_bytes,
                cfg.secret_key,
                passphrase=backup_passphrase,
            )
            counts = db.restore_backup_json(snapshot_json)
            compute_month_days_cached.cache_clear()
        except Exception as exc:
            ctx = _admin_manage_ctx(request, error=f"Backup restore failed: {exc}")
            return templates.TemplateResponse(request, "admin_manage.html", ctx, status_code=400)
        summary = (
            f"devotees={counts.get('devotees', 0)}, "
            f"overrides={counts.get('date_overrides', 0)}, "
            f"settings={counts.get('settings', 0)}, "
            f"admins={counts.get('admins', 0)}"
        )
        return RedirectResponse(
            url=f"/admin/manage?{urlencode({'msg': 'backup_restored', 'restored': summary})}",
            status_code=303,
        )

    # --- Annual Observance Date Confirmation & Published Panchanga Validation ---
    def _panchanga_dates_ctx(
        request: Request,
        year: int,
        observance_type: str = "",
        msg: str = "",
        error: str = "",
        confirmed_param: str = "",
        validation_results: list[dict[str, Any]] | None = None,
        validate_obs_type: str = "sankashta_chaturthi",
        published_dates_text: str = "",
    ) -> dict[str, Any]:
        ctx = base_ctx(request, "admin_manage")
        loc = location_from_settings(ctx["settings"])
        obs_rows = get_annual_observances_for_confirmation(
            year, loc, lang=ctx["lang"], observance_filter=observance_type
        )
        ovr_map = db.get_observance_overrides_by_computed(year=year)
        confirmed_count = 0
        for row in obs_rows:
            ovr = ovr_map.get((row["observance_type"], row["computed_date"]))
            if ovr:
                row["is_confirmed"] = True
                row["confirmed_date"] = str(ovr.get("confirmed_date") or row["computed_date"])
                row["selected_value"] = row["confirmed_date"]
                row["note"] = str(ovr.get("note") or "")
                confirmed_count += 1
            else:
                row["is_confirmed"] = False
                row["confirmed_date"] = ""
                row["selected_value"] = row["computed_date"]
                row["note"] = ""

        validatable_items: list[dict[str, Any]] = []
        if validation_results:
            for vr in validation_results:
                if vr.get("matched") and vr.get("status") in ("exact", "shifted_prev", "shifted_next", "warning"):
                    m_row = vr["matched"]
                    validatable_items.append({
                        "observance_type": m_row["observance_type"],
                        "year": m_row["year"],
                        "month": m_row["month"],
                        "occurrence_key": m_row["occurrence_key"],
                        "computed_date": m_row["computed_date"],
                        "confirmed_date": vr["published_date"],
                        "published_date": vr["published_date"],
                    })

        ctx.update({
            "selected_year": year,
            "selected_observance": observance_type,
            "observance_rows": obs_rows,
            "confirmed_count": confirmed_count,
            "validation_results": validation_results or [],
            "validate_obs_type": validate_obs_type,
            "validate_obs_label": OBSERVANCE_DISPLAY_NAMES.get(validate_obs_type, validate_obs_type),
            "published_dates_text": published_dates_text,
            "validatable_apply_json": json.dumps(validatable_items) if validatable_items else "",
            "msg": msg,
            "error": error,
            "confirmed_param": confirmed_param,
        })
        return ctx

    @app.get("/admin/panchanga-dates", response_class=HTMLResponse)
    def admin_panchanga_dates_page(
        request: Request,
        year: int = Query(default=date.today().year, ge=1950, le=2100),
        observance_type: str = "",
        msg: str = "",
        error: str = "",
        confirmed: str = "",
    ) -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth
        return templates.TemplateResponse(
            request,
            "admin_panchanga_dates.html",
            _panchanga_dates_ctx(
                request,
                year=year,
                observance_type=observance_type,
                msg=msg,
                error=error,
                confirmed_param=confirmed,
            ),
        )

    @app.post("/admin/panchanga-dates/confirm")
    def admin_panchanga_dates_confirm(
        request: Request,
        observance_type: str = Form(...),
        year: int = Form(...),
        month: int = Form(...),
        occurrence_key: str = Form("1"),
        computed_date: str = Form(...),
        confirmed_date: str = Form(...),
        note: str = Form(""),
        action: str = Form("confirm"),
        filter_observance: str = Form(""),
    ) -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth

        if action.strip().lower() == "clear":
            db.clear_observance_override(observance_type, year, month, occurrence_key)
            params = {k: v for k, v in {"year": year, "observance_type": filter_observance, "msg": "cleared"}.items() if v != ""}
            return RedirectResponse(url=f"/admin/panchanga-dates?{urlencode(params)}", status_code=303)

        clean_confirmed = confirmed_date.strip()
        try:
            datetime.strptime(clean_confirmed, "%Y-%m-%d")
        except ValueError:
            ctx = _panchanga_dates_ctx(
                request,
                year=year,
                observance_type=filter_observance,
                error="Invalid confirmed date format; expected YYYY-MM-DD.",
            )
            return templates.TemplateResponse(request, "admin_panchanga_dates.html", ctx, status_code=400)

        db.set_observance_override(
            observance_type=observance_type,
            year=year,
            month=month,
            occurrence_key=occurrence_key,
            computed_date=computed_date.strip(),
            confirmed_date=clean_confirmed,
            confirmed_by=auth.get("u", "admin"),
            note=note.strip(),
        )
        params = {k: v for k, v in {"year": year, "observance_type": filter_observance, "msg": "confirmed"}.items() if v != ""}
        return RedirectResponse(url=f"/admin/panchanga-dates?{urlencode(params)}", status_code=303)

    @app.post("/admin/panchanga-dates/confirm-all-calculated")
    def admin_panchanga_dates_confirm_all_calculated(
        request: Request,
        year: int = Form(...),
        filter_observance: str = Form(""),
    ) -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth
        loc = location_from_settings(db.get_settings())
        obs_rows = get_annual_observances_for_confirmation(
            year, loc, lang=get_lang(request), observance_filter=filter_observance
        )
        ovr_map = db.get_observance_overrides_by_computed(year=year)
        to_insert: list[dict[str, Any]] = []
        for row in obs_rows:
            if (row["observance_type"], row["computed_date"]) in ovr_map:
                continue
            to_insert.append({
                "observance_type": row["observance_type"],
                "year": row["year"],
                "month": row["month"],
                "occurrence_key": row["occurrence_key"],
                "computed_date": row["computed_date"],
                "confirmed_date": row["computed_date"],
                "note": f"Confirmed per Published Panchanga ({year})",
            })
        cnt = db.set_observance_overrides_bulk(to_insert, confirmed_by=auth.get("u", "admin"))
        params = {k: v for k, v in {"year": year, "observance_type": filter_observance, "msg": "bulk_confirmed", "confirmed": cnt}.items() if v != ""}
        return RedirectResponse(url=f"/admin/panchanga-dates?{urlencode(params)}", status_code=303)

    @app.post("/admin/panchanga-dates/validate", response_class=HTMLResponse)
    def admin_panchanga_dates_validate(
        request: Request,
        year: int = Form(...),
        validate_obs_type: str = Form(...),
        published_dates_text: str = Form(""),
        filter_observance: str = Form(""),
    ) -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth
        loc = location_from_settings(db.get_settings())
        tokens = [t for t in re.split(r"[\s,;]+", published_dates_text.strip()) if t]
        if not tokens:
            ctx = _panchanga_dates_ctx(
                request,
                year=year,
                observance_type=filter_observance,
                validate_obs_type=validate_obs_type,
                published_dates_text=published_dates_text,
                error="Please enter at least one Published Panchanga date (YYYY-MM-DD) to validate.",
            )
            return templates.TemplateResponse(request, "admin_panchanga_dates.html", ctx, status_code=400)
        results = validate_published_panchanga_dates(
            year, validate_obs_type, tokens, loc, lang=get_lang(request)
        )
        ctx = _panchanga_dates_ctx(
            request,
            year=year,
            observance_type=filter_observance,
            validation_results=results,
            validate_obs_type=validate_obs_type,
            published_dates_text=published_dates_text,
        )
        return templates.TemplateResponse(request, "admin_panchanga_dates.html", ctx)

    @app.post("/admin/panchanga-dates/confirm-validated")
    def admin_panchanga_dates_confirm_validated(
        request: Request,
        year: int = Form(...),
        validated_payload: str = Form(...),
        note: str = Form(""),
        filter_observance: str = Form(""),
    ) -> Any:
        auth = require_admin_or_redirect(request)
        if isinstance(auth, RedirectResponse):
            return auth
        try:
            parsed = json.loads(validated_payload)
            if not isinstance(parsed, list):
                raise ValueError("Invalid payload")
        except Exception as exc:
            ctx = _panchanga_dates_ctx(
                request,
                year=year,
                observance_type=filter_observance,
                error=f"Invalid validation payload: {exc}",
            )
            return templates.TemplateResponse(request, "admin_panchanga_dates.html", ctx, status_code=400)

        clean_note = note.strip() or f"Confirmed per Published Panchanga ({year})"
        items = [
            {
                "observance_type": str(item["observance_type"]),
                "year": int(item["year"]),
                "month": int(item["month"]),
                "occurrence_key": str(item["occurrence_key"]),
                "computed_date": str(item["computed_date"]),
                "confirmed_date": str(item["confirmed_date"]),
                "published_date": str(item.get("published_date", item["confirmed_date"])),
                "note": clean_note,
            }
            for item in parsed
        ]
        cnt = db.set_observance_overrides_bulk(items, confirmed_by=auth.get("u", "admin"))
        params = {k: v for k, v in {"year": year, "observance_type": filter_observance, "msg": "bulk_confirmed", "confirmed": cnt}.items() if v != ""}
        return RedirectResponse(url=f"/admin/panchanga-dates?{urlencode(params)}", status_code=303)

    return app


app = create_app()
