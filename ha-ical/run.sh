#!/usr/bin/with-contenv bashio

bashio::log.info "Starting HA iCal feed on port 8099"
exec python3 /app/app.py
