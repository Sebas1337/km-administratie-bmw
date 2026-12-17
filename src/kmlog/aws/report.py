"""Monthly report: maandstaat of the previous month (+ jaaroverzicht to date) -> S3 + SES mail.

Invoked by EventBridge Scheduler on the 1st at 06:00 Europe/Amsterdam. The event may carry
{"year": 2026, "month": 9} to (re)build a specific month; {"send": false} skips the mail;
{"corrected": true} marks the subject as a corrected statement (web UI "Opnieuw mailen").
What was mailed is stored (SentReport), so the web UI can tell when the statement changed.
Environment: TABLE_NAME, VEHICLE_ID, REPORTS_BUCKET, REPORT_EMAIL, WEB_URL (links in the mail).
The jaaroverzicht is always refreshed in S3 but only attached to the last mail of the year
(december), unless the event says {"jaaroverzicht": true}.
Files: s3://$REPORTS_BUCKET/reports/<year>/<year>-<mm>.xlsx and .../jaaroverzicht-<year>.xlsx,
each also as .pdf (same content, for bookkeeping software); the mail attaches both formats.
"""

from __future__ import annotations

import tempfile
from datetime import datetime
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

from ..actions import auto_close
from ..derive import AMSTERDAM
from ..model import SentReport
from ..report.maandstaat import MONTHS, WEEKDAYS, Maandstaat, write_jaaroverzicht, write_maandstaat
from ..report.maandstaat import format_euro as euro
from ..report.pdf import write_jaaroverzicht_pdf, write_maandstaat_pdf
from ..report.service import maandstaat_from_store, year_to_date
from ..store import Store
from . import env, log_event, mail_subject

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
PDF = "application/pdf"
CONTENT_TYPES = {".xlsx": XLSX, ".pdf": PDF}


def previous_month(now: datetime) -> tuple[int, int]:
    local = now.astimezone(AMSTERDAM)
    return (local.year, local.month - 1) if local.month > 1 else (local.year - 1, 12)


def _day(d) -> str:
    return f"{WEEKDAYS[d.weekday()]} {d:%d-%m}"


def _time(ts) -> str:
    return ts.astimezone(AMSTERDAM).strftime("%H:%M") if ts else "?"


def mail_body(m: Maandstaat, months: list[Maandstaat], web_url: str | None) -> str:
    """Plain-text body: amount, year to date, and the review lists (ONTWERP §9)."""

    def link(d) -> str:
        return f"  {web_url.rstrip('/')}/dag/{d.isoformat()}\n" if web_url else ""

    body = f"{m.title}: {m.business_km} km × {euro(m.cents_per_km)} = {euro(m.amount_cents)}.\n"
    if m.open_confirmations:
        body += (
            f"{len(m.open_confirmations)} dag(en) met openstaande bevestiging "
            "(tellen mee met de conservatieve default).\n"
        )
    year_km = sum(x.business_km for x in months)
    body += (
        f"\nJaar {m.year} tot en met deze maand: {year_km} km = "
        f"{euro(sum(x.amount_cents for x in months))}.\n"
    )
    if m.unknown_places:
        body += f"\nOnbekende plekken in {MONTHS[m.month]} (geteld als privé):\n"
        for place in m.unknown_places:
            if len(place.visits) > 1:
                body += f"- Zelfde plek, {len(place.visits)}×:\n"
            for v in place.visits:
                dash = "  -" if len(place.visits) > 1 else "-"
                body += (
                    f"{dash} {_day(v.date)}: {v.km} km heen en terug "
                    f"(aankomst {_time(v.arrived_at)}, vertrek na {_time(v.departed_after)})\n"
                    + link(v.date)
                )
        body += (
            "Was een plek zakelijk? Open de dag en sla de plek op als klant of zakelijk; de ritten "
            "worden dan opnieuw berekend. Eenmalige privéplekken kun je negeren.\n"
        )
    if m.weekend_trips:
        body += "\nWeekendritten naar klanten (geteld als privé):\n"
        for t in m.weekend_trips:
            body += f"- {t.name}: {', '.join(_day(d) for d in t.dates)}\n"
            for d in t.dates:
                body += link(d)
        body += 'Was het toch zakelijk? Open de dag en kies "Toch zakelijk".\n'
    return body


def build_mail(sender: str, to: str, subject: str, body: str, files: list[Path]) -> bytes:
    msg = MIMEMultipart()
    msg["From"], msg["To"], msg["Subject"] = sender, to, mail_subject(subject)
    msg.attach(MIMEText(body, "plain", "utf-8"))
    for f in files:
        part = MIMEApplication(f.read_bytes(), _subtype=CONTENT_TYPES[f.suffix].split("/")[1])
        part.add_header("Content-Disposition", "attachment", filename=f.name)
        msg.attach(part)
    return msg.as_bytes()


def run(
    store: Store,
    vehicle: str,
    year: int,
    month: int,
    s3,
    bucket: str,
    ses,
    email: str | None,
    attach_jaaroverzicht: bool | None = None,
    web_url: str | None = None,
    corrected: bool = False,
    now: datetime | None = None,
):
    if attach_jaaroverzicht is None:
        attach_jaaroverzicht = month == 12
    m = maandstaat_from_store(store, vehicle, year, month)
    months = year_to_date(store, vehicle, year, month)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        month_name, year_name = f"{year}-{month:02d}", f"jaaroverzicht-{year}"
        maandstaat = [
            write_maandstaat(m, tmp / f"{month_name}.xlsx"),
            write_maandstaat_pdf(m, tmp / f"{month_name}.pdf"),
        ]
        jaaroverzicht = [
            write_jaaroverzicht(year, m.vehicle, months, tmp / f"{year_name}.xlsx"),
            write_jaaroverzicht_pdf(year, m.vehicle, months, tmp / f"{year_name}.pdf"),
        ]
        keys = []
        for f in maandstaat + jaaroverzicht:
            key = f"reports/{year}/{f.name}"
            s3.upload_file(str(f), bucket, key, ExtraArgs={"ContentType": CONTENT_TYPES[f.suffix]})
            keys.append(key)
        if email:
            body = mail_body(m, months, web_url)
            subject = f"{m.title} (gecorrigeerd)" if corrected else m.title
            attachments = maandstaat + jaaroverzicht if attach_jaaroverzicht else maandstaat
            raw = build_mail(email, email, subject, body, attachments)
            ses.send_raw_email(Source=email, Destinations=[email], RawMessage={"Data": raw})
            sent = SentReport(
                year, month, now or datetime.now(AMSTERDAM), m.business_km, m.amount_cents
            )
            store.put_sent_report(vehicle, sent)
    return {
        "event": "report",
        "year": year,
        "month": month,
        "business_km": m.business_km,
        "amount_cents": m.amount_cents,
        "open_confirmations": len(m.open_confirmations),
        "keys": keys,
        "mailed": bool(email),
        "corrected": bool(email) and corrected,
        "jaaroverzicht_attached": bool(email) and attach_jaaroverzicht,
    }


def handler(event, context, *, store: Store | None = None, s3=None, ses=None) -> dict:
    import boto3

    from ..store.dynamodb import DynamoDbStore

    event = event or {}
    year, month = previous_month(datetime.now(AMSTERDAM))
    year, month = int(event.get("year", year)), int(event.get("month", month))
    store = store or DynamoDbStore(env("TABLE_NAME", "kmlog-data"))
    result = run(
        store,
        env("VEHICLE_ID", "car"),
        year,
        month,
        s3 or boto3.client("s3"),
        env("REPORTS_BUCKET"),
        ses or boto3.client("ses"),
        env("REPORT_EMAIL") if event.get("send", True) else None,
        event.get("jaaroverzicht"),
        web_url=env("WEB_URL", "") or None,
        corrected=bool(event.get("corrected")),
    )
    if "year" not in event:  # the monthly run, not a resend: close the month before last
        closed = auto_close(store, env("VEHICLE_ID", "car"), datetime.now(AMSTERDAM).date())
        result["closed_through"] = closed.isoformat() if closed else None
    log_event(**result)
    return result
