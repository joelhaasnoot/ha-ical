# HA iCal Feed — Home Assistant Add-on

Serves an iCalendar (`.ics`) feed of Home Assistant entities whose state is a
date or timestamp — trash pickup, next grocery delivery, cheapest-power hour,
upcoming bin day, charger start time, etc. — so you can subscribe to it from
Google Calendar, Apple Calendar, Outlook, Fastmail, etc.

## Install

1. In Home Assistant: **Settings → Add-ons → Add-on Store → ⋮ → Repositories**
2. Add the URL of this repo.
3. Install **HA iCal Feed**, configure, and start it.

## Configuration

```yaml
calendar_name: Home Assistant
refresh_seconds: 300
access_token: ""          # optional; if set, feed requires ?token=...
default_duration_minutes: 60
entities:
  - entity_id: sensor.trash_pickup_next
    summary: Trash pickup
    all_day: true
  - entity_id: sensor.groceries_delivery_next
    summary: Groceries delivery
    duration_minutes: 120
  - entity_id: sensor.cheapest_electricity_hour
    summary: Cheap power hour
```

Per-entity options:
- `entity_id` (required) — any entity whose state parses as a date or datetime
  (e.g. `sensor` with `device_class: timestamp`, `input_datetime`, `datetime`).
- `summary` — event title (falls back to `friendly_name`).
- `description` — optional event body.
- `duration_minutes` — overrides `default_duration_minutes`.
- `all_day` — render as an all-day event.

## Subscribing

Once running, the feed is on port `8099`:

```
http://<home-assistant-host>:8099/calendar.ics
```

If you set `access_token`, append `?token=<value>`. The feed is cached for
`refresh_seconds`, so calendar clients polling more often won't hammer the HA
API.

## How it works

The container talks to the Supervisor Core API
(`http://supervisor/core/api/states/<entity_id>`) using the auto-provisioned
`SUPERVISOR_TOKEN`. Each entity's current state is parsed as a timestamp and
rendered as one VEVENT. UIDs are derived from `entity_id + timestamp`, so when
an entity advances (e.g. next pickup date moves forward), calendar clients see
it as a new event rather than a moved one.
