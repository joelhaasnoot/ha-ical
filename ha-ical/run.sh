#!/usr/bin/with-contenv bashio

export CALENDAR_NAME="$(bashio::config 'calendar_name')"
export REFRESH_SECONDS="$(bashio::config 'refresh_seconds')"
export ACCESS_TOKEN="$(bashio::config 'access_token')"
export DEFAULT_DURATION_MINUTES="$(bashio::config 'default_duration_minutes')"
export ENTITIES_JSON="$(bashio::config 'entities')"

bashio::log.info "Starting HA iCal feed on port 8099"
exec python3 /app/app.py
