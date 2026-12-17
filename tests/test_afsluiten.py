"""Closing a paid-out month: its legs are never re-derived or changed again (ONTWERP §9)."""

from datetime import date, datetime
from decimal import Decimal

import pytest

from kmlog import actions, cli
from kmlog.actions import ActionError
from kmlog.derive import AMSTERDAM
from kmlog.model import LegStatus, Location, LocationType
from kmlog.process import rederive, reprocess
from kmlog.store.sqlite import SqliteStore
from test_aws_handlers import seeded
from test_process import EVENING, business, day_c
from test_voorbeelddagen import UNKNOWN, WORKDAY, normal_day, observations
from test_web import csrf, env, event, login  # noqa: F401 (fixture)

OCTOBER = (date(2026, 10, 1), date(2026, 10, 31))
NOVEMBER_10 = date(2026, 11, 10)


def day_g_store():
    store = seeded(SqliteStore())
    store.put_observations(observations(WORKDAY, normal_day(96)))  # one open question
    rederive(store, "car", EVENING)
    return store


def test_closed_days_are_not_rederived():
    store = seeded(SqliteStore())
    store.put_observations(observations(WORKDAY, day_c()))
    rederive(store, "car", EVENING)
    actions.close_month(store, "car", 2026, 10, NOVEMBER_10)
    # saving the stop as a client would make day C' (160 km); a closed month keeps 141
    store.put_location(Location("shop", "Klant 3", LocationType.CLIENT, *UNKNOWN))
    assert reprocess(store, "car", *OCTOBER, EVENING) == []
    assert business(store.legs("car", WORKDAY, WORKDAY)) == 141

    assert actions.reopen_month(store, 2026, 10) == date(2026, 9, 30)
    reprocess(store, "car", *OCTOBER, EVENING)
    assert business(store.legs("car", WORKDAY, WORKDAY)) == 160


def test_close_month_only_when_past_and_answered():
    store = day_g_store()
    with pytest.raises(ActionError, match="voorbije maand"):
        actions.close_month(store, "car", 2026, 10, date(2026, 10, 31))
    with pytest.raises(ActionError, match="1 vragen open"):
        actions.close_month(store, "car", 2026, 10, NOVEMBER_10)
    (seg,) = {leg.segment_id for leg in store.legs("car", WORKDAY, WORKDAY) if leg.question}
    actions.answer(store, "car", seg, "detour", EVENING)
    assert actions.close_month(store, "car", 2026, 10, NOVEMBER_10) == date(2026, 10, 31)
    assert store.settings().closed_through == date(2026, 10, 31)
    # closing an earlier month changes nothing
    assert actions.close_month(store, "car", 2026, 9, NOVEMBER_10) == date(2026, 10, 31)


def test_closed_month_refuses_changes():
    store = day_g_store()
    (seg,) = {leg.segment_id for leg in store.legs("car", WORKDAY, WORKDAY) if leg.question}
    actions.answer(store, "car", seg, "detour", EVENING)
    actions.close_month(store, "car", 2026, 10, NOVEMBER_10)
    leg = store.legs("car", WORKDAY, WORKDAY)[1]
    with pytest.raises(ActionError, match="Oktober 2026 is afgesloten"):
        actions.undo_answer(store, "car", seg, EVENING)
    with pytest.raises(ActionError, match="afgesloten"):
        actions.correct(store, "car", leg.id, WORKDAY, Decimal(80), None, EVENING)
    with pytest.raises(ActionError, match="afgesloten"):
        actions.add_manual_trip(
            store, "car", date(2026, 10, 9), Decimal(70), "Thuis → Klant", "", EVENING
        )
    with pytest.raises(ActionError, match="afgesloten maand"):
        actions.save_rate(store, year=2026, euros="0,30")
    actions.save_rate(store, year=2027, euros="0,30")
    assert business(store.legs("car", WORKDAY, WORKDAY)) == 167


def test_auto_close_month_before_last():
    store = day_g_store()
    assert actions.auto_close(store, "car", date(2026, 11, 1)) == date(2026, 9, 30)
    assert actions.auto_close(store, "car", date(2026, 12, 1)) == date(2026, 10, 31)
    assert actions.auto_close(store, "car", date(2026, 12, 17)) is None
    # an unanswered question keeps its default and no longer asks
    assert {leg.status for leg in store.legs("car", WORKDAY, WORKDAY)} == {
        LegStatus.AUTO,
        LegStatus.TIMED_OUT,
    }
    assert business(store.legs("car", WORKDAY, WORKDAY)) == 141


def test_poll_window_keeps_the_other_settings():
    store = seeded(SqliteStore())
    actions.save_mail_settings(store, missed_days=True)
    actions.close_month(store, "car", 2026, 10, NOVEMBER_10)
    actions.save_poll_window(store, start_hour=7, end_hour=22, quota_limit=40)
    settings = store.settings()
    assert (settings.poll_start_hour, settings.poll_end_hour) == (7, 22)
    assert settings.mail_missed_days and settings.closed_through == date(2026, 10, 31)


def test_close_month_in_the_web_ui(env):  # noqa: F811
    app, store, mails, clock = env
    cookie = login(app, mails)
    body = app(event("GET", "/maand/2026-10", cookie=cookie))["body"]
    assert "maand afsluiten" not in body  # October is still running
    clock.now = datetime(2026, 11, 10, 12, tzinfo=AMSTERDAM)
    cookie = login(app, mails)  # the session of 7 October has expired by now
    token = csrf(app, cookie)
    assert (
        "Uitbetaald: maand afsluiten" in app(event("GET", "/maand/2026-10", cookie=cookie))["body"]
    )
    resp = app(event("POST", "/maand/2026-10/afsluiten", {"csrf": token}, cookie))
    assert resp["statusCode"] == 400 and "vragen open" in resp["body"]
    (seg,) = {leg.segment_id for leg in store.legs("car", WORKDAY, WORKDAY) if leg.question}
    actions.answer(store, "car", seg, "detour", EVENING)
    resp = app(event("POST", "/maand/2026-10/afsluiten", {"csrf": token}, cookie))
    assert resp["headers"]["Location"] == "/maand/2026-10?ok=afgesloten"
    body = app(event("GET", "/maand/2026-10", cookie=cookie))["body"]
    assert "Afgesloten" in body and "maand afsluiten" not in body
    body = app(event("GET", f"/dag/{WORKDAY}", cookie=cookie))["body"]
    assert (
        "Afgesloten" in body and 'action="/correctie"' not in body and 'action="/rit"' not in body
    )
    leg = store.legs("car", WORKDAY, WORKDAY)[1]
    form = {"csrf": token, "leg": leg.id, "date": str(WORKDAY), "business_km": "80"}
    resp = app(event("POST", "/correctie", form, cookie))
    assert resp["statusCode"] == 400 and "afgesloten" in resp["body"]


def test_cli_closes_and_reopens(tmp_path, capsys):
    db = str(tmp_path / "kmlog.sqlite")
    cli.main(["--db", db, "afsluiten"])
    assert capsys.readouterr().out == "Geen maand afgesloten.\n"
    cli.main(["--db", db, "afsluiten", "2026-10"])
    assert capsys.readouterr().out == "Afgesloten t/m 31-10-2026.\n"
    cli.main(["--db", db, "afsluiten", "2026-10", "--heropen"])
    assert capsys.readouterr().out == "Afgesloten t/m 30-09-2026.\n"
    with pytest.raises(SystemExit, match="niet afgesloten"):
        cli.main(["--db", db, "afsluiten", "2026-10", "--heropen"])


def test_compare_skips_closed_months():
    from kmlog.compare import compare

    store = seeded(SqliteStore())
    store.put_observations(observations(WORKDAY, day_c()))
    rederive(store, "car", EVENING)
    store.put_location(Location("shop", "Klant 3", LocationType.CLIENT, *UNKNOWN))
    assert compare(store, "car", *OCTOBER, EVENING)  # day C -> C': the ride home changes
    actions.close_month(store, "car", 2026, 10, NOVEMBER_10)
    assert compare(store, "car", *OCTOBER, EVENING) == []
