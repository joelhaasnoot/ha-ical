import hashlib
import json
import logging
import os
import threading
import time
from datetime import date, datetime, timedelta, timezone

import requests
from dateutil import parser as date_parser
from flask import Flask, Response, abort, request
from icalendar import Calendar, Event

SUPERVISOR_URL = "http://supervisor/core/api"
SUPERVISOR_TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
PORT = 8099

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("ha-ical")

CALENDAR_NAME = os.environ.get("CALENDAR_NAME", "Home Assistant")
REFRESH_SECONDS = int(os.environ.get("REFRESH_SECONDS", "300"))
ACCESS_TOKEN = os.environ.get("ACCESS_TOKEN", "").strip()
DEFAULT_DURATION = int(os.environ.get("DEFAULT_DURATION_MINUTES", "60"))
ENTITIES = json.loads(os.environ.get("ENTITIES_JSON", "[]"))

UNAVAILABLE_STATES = {"unknown", "unavailable", "none", "", None}

_cache_lock = threading.Lock()
_cache = {"ics": None, "fetched_at": 0.0}


def fetch_state(entity_id: str) -> dict | None:
    try:
        r = requests.get(
            f"{SUPERVISOR_URL}/states/{entity_id}",
            headers={"Authorization": f"Bearer {SUPERVISOR_TOKEN}"},
            timeout=10,
        )
    except requests.RequestException as e:
        log.warning("HA API error for %s: %s", entity_id, e)
        return None
    if r.status_code != 200:
        log.warning("HA API %s returned %s", entity_id, r.status_code)
        return None
    return r.json()


def parse_state_to_datetime(state: str) -> datetime | date | None:
    s = (state or "").strip()
    if s.lower() in UNAVAILABLE_STATES:
        return None
    try:
        parsed = date_parser.parse(s)
    except (ValueError, OverflowError):
        return None
    if len(s) == 10 and "T" not in s and ":" not in s:
        return parsed.date()
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def build_event(cfg: dict, state_obj: dict) -> Event | None:
    when = parse_state_to_datetime(state_obj.get("state", ""))
    if when is None:
        return None

    attrs = state_obj.get("attributes", {}) or {}
    summary = cfg.get("summary") or attrs.get("friendly_name") or cfg["entity_id"]
    description = cfg.get("description", "")
    all_day = cfg.get("all_day", False) or isinstance(when, date) and not isinstance(when, datetime)
    duration = int(cfg.get("duration_minutes") or DEFAULT_DURATION)

    ev = Event()
    ev.add("summary", summary)
    if description:
        ev.add("description", description)

    if all_day:
        start_date = when if isinstance(when, date) and not isinstance(when, datetime) else when.date()
        ev.add("dtstart", start_date)
        ev.add("dtend", start_date + timedelta(days=1))
        uid_seed = f"{cfg['entity_id']}|{start_date.isoformat()}"
    else:
        ev.add("dtstart", when)
        ev.add("dtend", when + timedelta(minutes=duration))
        uid_seed = f"{cfg['entity_id']}|{when.isoformat()}"

    uid_hash = hashlib.sha1(uid_seed.encode()).hexdigest()
    ev.add("uid", f"{uid_hash}@ha-ical")
    ev.add("dtstamp", datetime.now(timezone.utc))
    return ev


def build_calendar() -> bytes:
    cal = Calendar()
    cal.add("prodid", "-//ha-ical//joelhaasnoot//EN")
    cal.add("version", "2.0")
    cal.add("x-wr-calname", CALENDAR_NAME)

    for cfg in ENTITIES:
        entity_id = cfg.get("entity_id")
        if not entity_id:
            continue
        state_obj = fetch_state(entity_id)
        if state_obj is None:
            continue
        event = build_event(cfg, state_obj)
        if event is None:
            log.info("Skipping %s — state not a usable timestamp", entity_id)
            continue
        cal.add_component(event)

    return cal.to_ical()


def get_cached_ics() -> bytes:
    now = time.time()
    with _cache_lock:
        if _cache["ics"] is not None and now - _cache["fetched_at"] < REFRESH_SECONDS:
            return _cache["ics"]
        ics = build_calendar()
        _cache["ics"] = ics
        _cache["fetched_at"] = now
        return ics


app = Flask(__name__)


def check_token() -> None:
    if not ACCESS_TOKEN:
        return
    supplied = request.args.get("token") or request.headers.get("X-Auth-Token", "")
    if supplied != ACCESS_TOKEN:
        abort(401)


@app.route("/")
def index() -> Response:
    return Response(
        f"HA iCal feed running. Subscribe to /calendar.ics "
        f"({len(ENTITIES)} entities configured).\n",
        mimetype="text/plain",
    )


@app.route("/calendar.ics")
def calendar_feed() -> Response:
    check_token()
    ics = get_cached_ics()
    return Response(
        ics,
        mimetype="text/calendar; charset=utf-8",
        headers={"Content-Disposition": 'inline; filename="ha.ics"'},
    )


@app.route("/healthz")
def healthz() -> Response:
    return Response("ok\n", mimetype="text/plain")


if __name__ == "__main__":
    if not SUPERVISOR_TOKEN:
        log.error("SUPERVISOR_TOKEN missing — the add-on must run inside Home Assistant supervisor.")
    log.info("Configured %d entities, refresh %ds", len(ENTITIES), REFRESH_SECONDS)
    app.run(host="0.0.0.0", port=PORT, threaded=True)
