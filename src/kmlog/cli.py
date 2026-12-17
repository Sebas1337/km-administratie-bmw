"""Command line: `uv run kmlog --help`.

    kmlog stamdata                     <- data/stamdata.toml (vehicle, locations, rates)
    kmlog maandstaat 2026 9            -> data/reports/2026/2026-09.xlsx
    kmlog jaaroverzicht 2026           -> data/reports/2026/jaaroverzicht-2026.xlsx
    kmlog maandstaat 2026 9 --pdf      -> data/reports/2026/2026-09.pdf (ook: --out x.pdf)
    kmlog vergelijk 2026-10-01 2026-10-31   ritten opnieuw indelen op een kopie, verschillen tonen
    kmlog afsluiten 2026-10            oktober (en eerder) afsluiten; zonder maand: tonen
    kmlog afsluiten 2026-10 --heropen  oktober (en later) weer openen

Everything lives in a local SQLite database (default data/kmlog.sqlite, gitignored), or with
`--store dynamodb` in the AWS table (default kmlog-data; AWS credentials from the environment):

    kmlog --store dynamodb stamdata
    kmlog --store dynamodb maandstaat 2026 10
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from . import stamdata
from .report.maandstaat import (
    MONTHS,
    Maandstaat,
    build_jaaroverzicht,
    format_euro,
    write_jaaroverzicht,
    write_maandstaat,
)
from .report.pdf import write_jaaroverzicht_pdf, write_maandstaat_pdf
from .report.service import MissingConfig, maandstaat_from_store
from .store import Store, open_store
from .version import VERSION

DEFAULT_DB = Path("data/kmlog.sqlite")
DEFAULT_REPORTS = Path("data/reports")
DEFAULT_VEHICLE = "car"  # key for observations/legs; same as VEHICLE_ID in AWS


def _store_stamdata(store: Store, vehicle_id: str) -> stamdata.Stamdata:
    return stamdata.Stamdata(
        store.locations(), store.routes(), store.rates(), store.vehicle(vehicle_id)
    )


def cmd_stamdata(args, store: Store) -> None:
    if args.export is not None:
        text = stamdata.dumps(_store_stamdata(store, args.vehicle))
        if args.export == "-":
            print(text)
        else:
            Path(args.export).write_text(text)
            print(f"stamdata uit {args.target} → {args.export}")
        return
    data = stamdata.load(args.path, args.vehicle)
    current = _store_stamdata(store, args.vehicle)
    has_places = bool(current.locations or current.routes)
    if has_places and not stamdata.same_places(current, data) and not args.force:
        sys.exit(
            f"De stamdata in {args.target} wijkt af van {args.path} (bijv. gewijzigd via de "
            "webinterface). Exporteer eerst met `kmlog stamdata --export <bestand>` en vergelijk, "
            "of overschrijf bewust met --force."
        )
    store.replace_places(data.locations, data.routes)
    if data.vehicle:
        store.put_vehicle(data.vehicle)
    for rate in data.rates:
        store.put_rate(rate)
    print(
        f"{len(data.locations)} locaties, {len(data.rates)} tarieven "
        f"uit {args.path} → {args.target}"
    )


def _maandstaat(store: Store, vehicle_id: str, year: int, month: int) -> Maandstaat:
    try:
        return maandstaat_from_store(store, vehicle_id, year, month)
    except MissingConfig as e:
        sys.exit(str(e))


def _pdf(args) -> bool:
    """PDF instead of Excel: --pdf, or an --out that ends in .pdf."""
    return args.pdf or (args.out is not None and args.out.suffix.lower() == ".pdf")


def cmd_maandstaat(args, store: Store) -> None:
    m = _maandstaat(store, args.vehicle, args.year, args.month)
    ext = "pdf" if _pdf(args) else "xlsx"
    out = args.out or DEFAULT_REPORTS / str(args.year) / f"{args.year}-{args.month:02d}.{ext}"
    if ext == "pdf":
        write_maandstaat_pdf(m, out)
    else:
        write_maandstaat(m, out)
    print(f"{m.title}: {m.business_km} km = {format_euro(m.amount_cents)} → {out}")
    if m.open_confirmations:
        print(f"  {len(m.open_confirmations)} dag(en) met openstaande bevestiging")


def cmd_jaaroverzicht(args, store: Store) -> None:
    months = [_maandstaat(store, args.vehicle, args.year, m) for m in range(1, 13)]
    months = [m for m in months if m.rows]
    ext = "pdf" if _pdf(args) else "xlsx"
    out = args.out or DEFAULT_REPORTS / str(args.year) / f"jaaroverzicht-{args.year}.{ext}"
    if ext == "pdf":
        write_jaaroverzicht_pdf(args.year, store.vehicle(args.vehicle), months, out)
    else:
        write_jaaroverzicht(args.year, store.vehicle(args.vehicle), months, out)
    for t in build_jaaroverzicht(months):
        print(f"  {MONTHS[t.month]:10} {t.business_km:6} km  {format_euro(t.amount_cents):>12}")
    total_km = sum(m.business_km for m in months)
    total = format_euro(sum(m.amount_cents for m in months))
    print(f"Totaal {args.year}: {total_km} km = {total} → {out}")


def _show(leg) -> str:
    if leg is None:
        return "–"
    question = f", vraag {leg.question} ({leg.status.value})" if leg.question else ""
    return f"{leg.date:%d-%m} {int(leg.business_km)}/{int(leg.distance_km)} km zakelijk{question}"


def cmd_vergelijk(args, store: Store) -> None:
    from datetime import UTC, datetime

    from .compare import compare

    changes = compare(store, args.vehicle, args.first, args.last, datetime.now(UTC))
    for c in changes:
        print(f"{c.day}  {c.description:28} {_show(c.before):40} → {_show(c.after)}")
    delta = sum((c.business_delta for c in changes), 0)
    print(f"{len(changes)} rit(ten) anders; zakelijk {delta:+} km (niets opgeslagen)")


def cmd_afsluiten(args, store: Store) -> None:
    from datetime import UTC, datetime

    from .actions import ActionError, close_month, reopen_month
    from .derive import amsterdam_date

    try:
        if args.month is None:
            pass
        elif args.heropen:
            reopen_month(store, args.month.year, args.month.month)
        else:
            today = amsterdam_date(datetime.now(UTC))
            close_month(store, args.vehicle, args.month.year, args.month.month, today)
    except ActionError as e:
        sys.exit(str(e))
    closed = store.settings().closed_through
    print(f"Afgesloten t/m {closed:%d-%m-%Y}." if closed else "Geen maand afgesloten.")


def _month(text: str) -> date:
    return date.fromisoformat(f"{text}-01")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="kmlog", description="Kilometeradministratie")
    parser.add_argument("--version", action="version", version=f"kmlog {VERSION}")
    parser.add_argument("--store", choices=["sqlite", "dynamodb"], default="sqlite")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="SQLite file")
    parser.add_argument("--table", default="kmlog-data", help="DynamoDB table")
    parser.add_argument("--vehicle", default=DEFAULT_VEHICLE)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("stamdata", help="voertuig, locaties en tarieven inlezen (TOML)")
    p.add_argument("path", type=Path, nargs="?", default=stamdata.DEFAULT_PATH)
    p.add_argument(
        "--export",
        nargs="?",
        const="-",
        metavar="BESTAND",
        help="stamdata uit de database naar TOML schrijven (zonder bestand: naar stdout)",
    )
    p.add_argument(
        "--force", action="store_true", help="afwijkende stamdata in de database overschrijven"
    )
    p.set_defaults(func=cmd_stamdata)

    p = sub.add_parser("maandstaat", help="maandstaat als .xlsx (of .pdf)")
    p.add_argument("year", type=int)
    p.add_argument("month", type=int, choices=range(1, 13), metavar="month")
    p.add_argument("--out", type=Path)
    p.add_argument("--pdf", action="store_true", help="PDF in plaats van Excel")
    p.set_defaults(func=cmd_maandstaat)

    p = sub.add_parser("jaaroverzicht", help="jaaroverzicht + alle maanden als .xlsx (of .pdf)")
    p.add_argument("year", type=int)
    p.add_argument("--out", type=Path)
    p.add_argument("--pdf", action="store_true", help="PDF in plaats van Excel")
    p.set_defaults(func=cmd_jaaroverzicht)

    p = sub.add_parser(
        "vergelijk", help="ritten op een kopie opnieuw indelen en de verschillen tonen"
    )
    p.add_argument("first", type=date.fromisoformat, metavar="van (YYYY-MM-DD)")
    p.add_argument("last", type=date.fromisoformat, metavar="tot en met")
    p.set_defaults(func=cmd_vergelijk)

    p = sub.add_parser(
        "afsluiten", help="maand afsluiten (uitbetaald): ritten worden niet meer herberekend"
    )
    p.add_argument("month", type=_month, nargs="?", metavar="YYYY-MM")
    p.add_argument("--heropen", action="store_true", help="deze en latere maanden weer openen")
    p.set_defaults(func=cmd_afsluiten)

    args = parser.parse_args(argv)
    args.target = args.db if args.store == "sqlite" else f"dynamodb:{args.table}"
    store = open_store(args.store, path=args.db, table=args.table)
    try:
        args.func(args, store)
    finally:
        store.close()


if __name__ == "__main__":
    main()
