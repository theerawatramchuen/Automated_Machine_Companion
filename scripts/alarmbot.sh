#!/bin/sh
set -eu
cd /data/work/extensions/alarmbot
exec ./venv/bin/python -m alarmbot.main --config config/pilot.yaml
