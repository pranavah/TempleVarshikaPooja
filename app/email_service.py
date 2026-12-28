"""SMTP email integration and monthly report email builder."""

from __future__ import annotations

from dataclasses import dataclass
import html
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr
from typing import Any

from app.auth import decrypt_secret
from app.config import AppConfig
from app.i18n import label_gregorian_month
from app.report import generate_report_csv

_EMAIL_RE = re.compile(r"^[^@\s\r\n]+@[^@\s\r\n]+\.[^@\s\r\n]+$")


@dataclass(frozen=True)
class EmailSettings:
    enabled: bool = False
    host: str = ""
    port: int = 587
    security: str = "starttls"  # "starttls" | "ssl" | "none"
    username: str = ""
    password: str = ""
    from_email: str = ""
    from_name: str = ""
    default_recipients: str = ""

    @property
    def is_ready(self) -> bool:
        return bool(self.enabled and self.host and (self.from_email or self.username))


def email_settings_from_app(
    settings_doc: dict[str, Any], cfg: AppConfig, temple_display_name: str = ""
) -> EmailSettings:
    host = str(settings_doc.get("smtp_host", "") or cfg.smtp_host).strip()
    port_raw = settings_doc.get("smtp_port") or cfg.smtp_port or 587
    port = int(port_raw)
    security = str(settings_doc.get("smtp_security", "") or cfg.smtp_security or "starttls").strip().lower()
    if security not in {"starttls", "ssl", "none"}:
        security = "starttls"

    username = str(settings_doc.get("smtp_username", "") or cfg.smtp_username).strip()
    enc_pw = str(settings_doc.get("smtp_password_enc", "")).strip()
    password = decrypt_secret(enc_pw, cfg.secret_key) if enc_pw else cfg.smtp_password

    from_email = str(
        settings_doc.get("smtp_from_email", "")
        or cfg.smtp_from_email
        or username
        or settings_doc.get("temple_email", "")
    ).strip()
    from_name = str(
        settings_doc.get("smtp_from_name", "")
        or cfg.smtp_from_name
        or temple_display_name
        or settings_doc.get("temple_name", "Sri Temple Trust")
    ).strip()
    default_recipients = str(
        settings_doc.get("default_report_recipients", "") or cfg.default_report_recipients
    ).strip()

    enabled_val = settings_doc.get("smtp_enabled")
    enabled = bool(enabled_val) if enabled_val is not None else bool(host and from_email)

    return EmailSettings(
        enabled=enabled,
        host=host,
        port=port,
        security=security,
        username=username,
        password=password,
        from_email=from_email,
        from_name=from_name,
        default_recipients=default_recipients,
    )


def parse_recipients(raw: str) -> list[str]:
    """Parse and validate comma/semicolon-separated email addresses."""
    recipients: list[str] = []
    seen: set[str] = set()
    for part in raw.replace(";", ",").split(","):
        addr = part.strip()
        if not addr:
            continue
        if not _EMAIL_RE.match(addr):
            raise ValueError(f"Invalid email address: '{addr}'")
        lower = addr.lower()
        if lower not in seen:
            seen.add(lower)
            recipients.append(addr)
    if not recipients:
        raise ValueError("Please provide at least one valid recipient email address.")
    return recipients


def build_monthly_report_email(
    report: dict[str, Any],
    recipients: list[str],
    email_cfg: EmailSettings,
    temple_display_name: str,
    temple_org_label: str = "",
    settings_doc: dict[str, Any] | None = None,
    lang: str = "en",
    subject_override: str = "",
    custom_note: str = "",
    attach_csv: bool = True,
) -> EmailMessage:
    settings_doc = settings_doc or {}
    year = int(report["year"])
    month = int(report["month"])
    month_label = label_gregorian_month(month, lang)
    report_title = str(report.get("report_title") or "Pooja Report")
    variant = str(report.get("report_variant") or "standard")
    safe_subject = (
        subject_override.strip()
        or f"{temple_display_name} — {month_label} {year} {report_title} ({year}-{month:02d})"
    ).replace("\r", " ").replace("\n", " ")

    msg = EmailMessage()
    msg["Subject"] = safe_subject
    msg["From"] = formataddr((email_cfg.from_name or temple_display_name, email_cfg.from_email))
    msg["To"] = ", ".join(recipients)

    # Plain-text summary
    text_lines = [
        f"{temple_display_name}",
        f"{temple_org_label}" if temple_org_label else "",
        f"{report_title}: {month_label} {year} ({year}-{month:02d})",
        f"Location: {report['location'].city}",
        f"Total Scheduled: {report['total_count']} | Needs Admin Decision: {report['needs_decision_count']} | Admin Confirmed: {report['resolved_count']}",
        "",
    ]
    sankashta_header = report.get("sankashta_header")
    if sankashta_header:
        text_lines.extend([
            f"Samvatsara: {sankashta_header['samvatsara']} | Chandramaana Month (Amavasya Anta): {sankashta_header['chandramaana_month']}",
            f"Date: {sankashta_header['date_str']} ({sankashta_header['weekday']}) | Moonrise: {sankashta_header['moonrise_ist']}",
        ])
        if sankashta_header.get("next_date_str"):
            text_lines.append(
                f"Next Sankashta Hara Chaturthi: {sankashta_header['next_date_str']} ({sankashta_header['next_chandramaana_month']}) | {sankashta_header['next_weekday']} | Moonrise: {sankashta_header['next_moonrise_ist']}"
            )
        text_lines.append("")

    if custom_note.strip():
        text_lines.extend([f"Note: {custom_note.strip()}", ""])

    for idx, r in enumerate(report["rows"], start=1):
        status = "Admin Confirmed" if r["is_resolved"] else ("Needs Decision" if r["needs_decision"] else "Confirmed")
        rcpt = f" | Receipt: {r['receipt_number']}" if r.get("receipt_number") else ""
        if variant == "seva_end_my":
            seva_end_lbl = r.get("seva_end_month_year") or "Ongoing"
            text_lines.append(
                f"{idx}. {r['devotee_name']} | Gotra: {r.get('gotra') or '-'} | Nakshatra: {r.get('janma_nakshatra') or '-'}{rcpt} | Seva End: {seva_end_lbl}"
            )
        elif variant == "shashvata":
            text_lines.append(
                f"{idx}. {r['final_date']} | {r['devotee_name']} | Gotra: {r.get('gotra') or '-'} | Nakshatra: {r.get('janma_nakshatra') or '-'} | Notes: {r.get('sankalpa_notes') or '-'}"
            )
        else:
            text_lines.append(
                f"{idx}. {r['final_date']} | {r['devotee_name']} | {r['pooja_name']}{rcpt} | {r['rule_summary']} [{status}]"
            )
    if not report["rows"]:
        text_lines.append("No poojas scheduled for this month.")

    expired_rows = report.get("expired_rows") or []
    if expired_rows:
        text_lines.extend(["", f"Seva Devotees Pending Renewal ({len(expired_rows)}):"])
        for idx, r in enumerate(expired_rows, start=1):
            rcpt = f" | Receipt: {r['receipt_number']}" if r.get("receipt_number") else ""
            phone_txt = f" | {r['phone']}" if r.get("phone") else ""
            end_lbl = r.get("seva_end_month_year") or r.get("seva_end_date") or "-"
            exact_end = f" ({r['seva_end_date']})" if r.get("seva_end_date") else ""
            text_lines.append(
                f"{idx}. {r['devotee_name']} | Gotra: {r.get('gotra') or '-'} | Nakshatra: {r.get('janma_nakshatra') or '-'}{phone_txt}{rcpt} | Seva End: {end_lbl}{exact_end}"
            )

    msg.set_content("\n".join(line for line in text_lines if line is not None), charset="utf-8")

    # HTML body
    address = str(settings_doc.get("temple_address", "")).strip()
    phone = str(settings_doc.get("temple_phone", "")).strip()
    t_email = str(settings_doc.get("temple_email", "")).strip()
    contact_bits = [b for b in (temple_org_label, address, f"Tel: {phone}" if phone else "", t_email) if b]

    rows_html_parts: list[str] = []
    for idx, r in enumerate(report["rows"], start=1):
        status = "Admin Confirmed" if r["is_resolved"] else ("Needs Decision" if r["needs_decision"] else "Confirmed")
        bg = "#fff7ed" if r["needs_decision"] else "#ffffff"
        if variant == "seva_end_my":
            rows_html_parts.append(
                f"<tr style='background:{bg};'>"
                f"<td style='padding:8px;border:1px solid #e5d8c5;'>{idx}</td>"
                f"<td style='padding:8px;border:1px solid #e5d8c5;'><strong>{html.escape(str(r['devotee_name']))}</strong></td>"
                f"<td style='padding:8px;border:1px solid #e5d8c5;'>{html.escape(str(r.get('gotra') or '-'))}</td>"
                f"<td style='padding:8px;border:1px solid #e5d8c5;'>{html.escape(str(r.get('janma_nakshatra') or '-'))}</td>"
                f"<td style='padding:8px;border:1px solid #e5d8c5;'>{html.escape(str(r.get('receipt_number') or '-'))}</td>"
                f"<td style='padding:8px;border:1px solid #e5d8c5;'>{html.escape(str(r.get('seva_end_month_year') or 'Ongoing'))}</td>"
                "</tr>"
            )
        elif variant == "shashvata":
            rows_html_parts.append(
                f"<tr style='background:{bg};'>"
                f"<td style='padding:8px;border:1px solid #e5d8c5;'>{idx}</td>"
                f"<td style='padding:8px;border:1px solid #e5d8c5;'><strong>{html.escape(str(r['devotee_name']))}</strong></td>"
                f"<td style='padding:8px;border:1px solid #e5d8c5;'>{html.escape(str(r.get('gotra') or '-'))}</td>"
                f"<td style='padding:8px;border:1px solid #e5d8c5;'>{html.escape(str(r.get('janma_nakshatra') or '-'))}</td>"
                f"<td style='padding:8px;border:1px solid #e5d8c5;font-family:monospace;font-weight:bold;white-space:nowrap;'>{html.escape(str(r['final_date']))}</td>"
                f"<td style='padding:8px;border:1px solid #e5d8c5;'>{html.escape(str(r.get('sankalpa_notes') or '-'))}</td>"
                "</tr>"
            )
        else:
            seva_end_lbl = r.get("seva_end_month_year") if variant == "masika" else r.get("seva_end_date")
            receipt_html = (
                f"<div style='font-size:12px;color:#6c5b4b;'>Receipt: {html.escape(str(r.get('receipt_number', '')))}"
                + (f" (Ends {html.escape(str(seva_end_lbl or ''))})" if seva_end_lbl else "")
                + "</div>"
                if r.get("receipt_number")
                else ""
            )
            doubt_html = (
                f"<div style='font-size:12px;color:#9a3412;'><strong>Note:</strong> {html.escape(str(r['doubt_reason']))}</div>"
                if r.get("doubt_reason")
                else ""
            )
            rows_html_parts.append(
                f"<tr style='background:{bg};'>"
                f"<td style='padding:8px;border:1px solid #e5d8c5;'>{idx}</td>"
                f"<td style='padding:8px;border:1px solid #e5d8c5;font-family:monospace;font-weight:bold;white-space:nowrap;'>{html.escape(str(r['final_date']))}</td>"
                f"<td style='padding:8px;border:1px solid #e5d8c5;'><strong>{html.escape(str(r['devotee_name']))}</strong>"
                + (f"<div style='font-size:12px;color:#6c5b4b;'>Gotra: {html.escape(str(r['gotra']))}</div>" if r.get("gotra") else "")
                + (f"<div style='font-size:12px;color:#6c5b4b;'>{html.escape(str(r['phone']))}</div>" if r.get("phone") else "")
                + "</td>"
                f"<td style='padding:8px;border:1px solid #e5d8c5;'>{html.escape(str(r['pooja_name']))}{receipt_html}</td>"
                f"<td style='padding:8px;border:1px solid #e5d8c5;'><strong>{html.escape(str(r['rule_summary']))}</strong>"
                f"<div style='font-size:12px;color:#6c5b4b;'>{html.escape(str(r['panchanga_details']))}</div></td>"
                f"<td style='padding:8px;border:1px solid #e5d8c5;'>{html.escape(status)}{doubt_html}</td>"
                "</tr>"
            )

    note_block = (
        f"<p style='padding:10px;background:#fef3c7;border-left:4px solid #d97706;'><strong>Admin Note:</strong> {html.escape(custom_note.strip())}</p>"
        if custom_note.strip()
        else ""
    )
    if variant == "seva_end_my":
        thead_cols = (
            "<th style='padding:8px;border:1px solid #e5d8c5;'>Krama Sankhye</th>"
            "<th style='padding:8px;border:1px solid #e5d8c5;'>Name</th>"
            "<th style='padding:8px;border:1px solid #e5d8c5;'>Gotra</th>"
            "<th style='padding:8px;border:1px solid #e5d8c5;'>Nakshatra</th>"
            "<th style='padding:8px;border:1px solid #e5d8c5;'>Receipt Number</th>"
            "<th style='padding:8px;border:1px solid #e5d8c5;'>Seva End</th>"
        )
    elif variant == "shashvata":
        thead_cols = (
            "<th style='padding:8px;border:1px solid #e5d8c5;'>Krama Sankhye</th>"
            "<th style='padding:8px;border:1px solid #e5d8c5;'>Name</th>"
            "<th style='padding:8px;border:1px solid #e5d8c5;'>Gotra</th>"
            "<th style='padding:8px;border:1px solid #e5d8c5;'>Nakshatra</th>"
            "<th style='padding:8px;border:1px solid #e5d8c5;'>Date</th>"
            "<th style='padding:8px;border:1px solid #e5d8c5;'>Sankalpa / Family Notes</th>"
        )
    else:
        thead_cols = (
            "<th style='padding:8px;border:1px solid #e5d8c5;'>Krama Sankhye</th>"
            "<th style='padding:8px;border:1px solid #e5d8c5;'>Date (yyyy-MM-dd)</th>"
            "<th style='padding:8px;border:1px solid #e5d8c5;'>Devotee</th>"
            "<th style='padding:8px;border:1px solid #e5d8c5;'>Pooja / Seva</th>"
            "<th style='padding:8px;border:1px solid #e5d8c5;'>Rule &amp; Panchanga</th>"
            "<th style='padding:8px;border:1px solid #e5d8c5;'>Status</th>"
        )
    table_html = (
        "<table style='width:100%;border-collapse:collapse;font-size:14px;'>"
        f"<thead><tr style='background:#f5efe6;color:#8b261d;text-align:left;'>{thead_cols}</tr></thead>"
        f"<tbody>{''.join(rows_html_parts)}</tbody></table>"
        if rows_html_parts
        else "<p>No poojas scheduled for this month.</p>"
    )

    sh_block = ""
    if sankashta_header:
        sh_next = (
            f"<div>Next Sankashta Hara Chaturthi: <strong>{html.escape(str(sankashta_header['next_date_str']))}</strong> "
            f"({html.escape(str(sankashta_header['next_chandramaana_month']))}) | "
            f"Weekday: <strong>{html.escape(str(sankashta_header['next_weekday']))}</strong> | "
            f"Moonrise: <strong>{html.escape(str(sankashta_header['next_moonrise_ist']))}</strong></div>"
            if sankashta_header.get("next_date_str")
            else ""
        )
        sh_block = (
            "<div style='padding:10px 12px;margin:10px 0;background:#faf5ef;border:1px solid #e5d8c5;border-left:4px solid #8b261d;font-size:13px;'>"
            f"<div>Samvatsara: <strong>{html.escape(str(sankashta_header['samvatsara']))}</strong> | "
            f"Chandramaana Month (Amavasya Anta): <strong>{html.escape(str(sankashta_header['chandramaana_month']))}</strong></div>"
            f"<div>Date: <strong>{html.escape(str(sankashta_header['date_str']))}</strong> "
            f"({html.escape(str(sankashta_header['weekday']))}) | "
            f"Moonrise: <strong>{html.escape(str(sankashta_header['moonrise_ist']))}</strong></div>"
            f"{sh_next}</div>"
        )

    expired_html_block = ""
    if expired_rows:
        exp_parts: list[str] = []
        for idx, r in enumerate(expired_rows, start=1):
            end_txt = r.get("seva_end_month_year") or "-"
            if r.get("seva_end_date"):
                end_txt = f"{end_txt} ({r['seva_end_date']})"
            exp_parts.append(
                "<tr style='background:#fff7ed;'>"
                f"<td style='padding:8px;border:1px solid #e5d8c5;'>{idx}</td>"
                f"<td style='padding:8px;border:1px solid #e5d8c5;'><strong>{html.escape(str(r['devotee_name']))}</strong></td>"
                f"<td style='padding:8px;border:1px solid #e5d8c5;'>{html.escape(str(r.get('gotra') or '-'))}</td>"
                f"<td style='padding:8px;border:1px solid #e5d8c5;'>{html.escape(str(r.get('janma_nakshatra') or '-'))}</td>"
                f"<td style='padding:8px;border:1px solid #e5d8c5;'>{html.escape(str(r.get('phone') or '-'))}</td>"
                f"<td style='padding:8px;border:1px solid #e5d8c5;'>{html.escape(str(r.get('receipt_number') or '-'))}</td>"
                f"<td style='padding:8px;border:1px solid #e5d8c5;'>{html.escape(end_txt)}</td>"
                "</tr>"
            )
        expired_html_block = (
            f"<h4 style='color:#9a3412;margin-top:20px;'>Seva Devotees Pending Renewal/ Extension ({len(expired_rows)})</h4>"
            "<table style='width:100%;border-collapse:collapse;font-size:14px;'>"
            "<thead><tr style='background:#fef3c7;color:#8b261d;text-align:left;'>"
            "<th style='padding:8px;border:1px solid #e5d8c5;'>Krama Sankhye</th>"
            "<th style='padding:8px;border:1px solid #e5d8c5;'>Name</th>"
            "<th style='padding:8px;border:1px solid #e5d8c5;'>Gotra</th>"
            "<th style='padding:8px;border:1px solid #e5d8c5;'>Nakshatra</th>"
            "<th style='padding:8px;border:1px solid #e5d8c5;'>Phone</th>"
            "<th style='padding:8px;border:1px solid #e5d8c5;'>Receipt Number</th>"
            "<th style='padding:8px;border:1px solid #e5d8c5;'>Seva End</th>"
            "</tr></thead>"
            f"<tbody>{''.join(exp_parts)}</tbody></table>"
        )

    html_body = (
        "<!DOCTYPE html><html><body style='font-family:Segoe UI,Arial,sans-serif;color:#2a1f16;'>"
        "<div style='background:#8b261d;color:#fff8ed;padding:14px 18px;border-bottom:3px solid #d97706;'>"
        f"<h2 style='margin:0;'>{html.escape(temple_display_name)}</h2>"
        + (f"<div style='font-size:13px;color:#fde6c4;'>{html.escape(' | '.join(contact_bits))}</div>" if contact_bits else "")
        + "</div>"
        "<div style='padding:16px;'>"
        f"<h3 style='color:#8b261d;margin-top:0;'>{html.escape(month_label)} {year} — {html.escape(report_title)}</h3>"
        f"<p style='font-size:13px;color:#6c5b4b;'>Location: {html.escape(report['location'].city)} | "
        f"Total Scheduled: <strong>{report['total_count']}</strong> | "
        f"Needs Decision: <strong>{report['needs_decision_count']}</strong> | "
        f"Admin Confirmed: <strong>{report['resolved_count']}</strong></p>"
        f"{sh_block}{note_block}{table_html}{expired_html_block}"
        "</div></body></html>"
    )
    msg.add_alternative(html_body, subtype="html", charset="utf-8")

    if attach_csv:
        csv_text = generate_report_csv(report)
        filename = f"varshika_pooja_report_{year}_{month:02d}.csv"
        msg.add_attachment(
            csv_text.encode("utf-8"),
            maintype="text",
            subtype="csv",
            filename=filename,
        )

    return msg


def build_test_email(
    recipient: str, email_cfg: EmailSettings, temple_display_name: str
) -> EmailMessage:
    msg = EmailMessage()
    msg["Subject"] = f"{temple_display_name} — SMTP Email Integration Test"
    msg["From"] = formataddr((email_cfg.from_name or temple_display_name, email_cfg.from_email))
    msg["To"] = recipient
    msg.set_content(
        f"This is a test email from {temple_display_name} (Temple Varshika Pooja Management).\n"
        f"SMTP Host: {email_cfg.host}:{email_cfg.port} ({email_cfg.security.upper()})\n"
        "Your monthly report email integration is working.",
        charset="utf-8",
    )
    return msg


def send_email_message(msg: EmailMessage, email_cfg: EmailSettings) -> None:
    if not email_cfg.is_ready:
        raise ValueError("SMTP email integration is not enabled or missing Host / From Email.")

    context = ssl.create_default_context()
    if email_cfg.security == "ssl":
        with smtplib.SMTP_SSL(email_cfg.host, email_cfg.port, timeout=20, context=context) as server:
            if email_cfg.username and email_cfg.password:
                server.login(email_cfg.username, email_cfg.password)
            server.send_message(msg)
    else:
        with smtplib.SMTP(email_cfg.host, email_cfg.port, timeout=20) as server:
            server.ehlo()
            if email_cfg.security == "starttls":
                server.starttls(context=context)
                server.ehlo()
            if email_cfg.username and email_cfg.password:
                server.login(email_cfg.username, email_cfg.password)
            server.send_message(msg)
