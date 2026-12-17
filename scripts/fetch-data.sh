#!/usr/bin/env bash
# Fetch the official CrunchCo contest snapshot into data/crunchco/.
set -euo pipefail
cd "$(dirname "$0")/.."
if [ ! -d data/crunchco ]; then
  git clone --depth 1 https://github.com/isc-chlangle/sc-developer-contest-setup.git /tmp/sc-setup
  mkdir -p data/crunchco
  cp /tmp/sc-setup/dataset/*.csv data/crunchco/
fi
echo "CrunchCo snapshot ready in data/crunchco/"
python3 src/python/holiday_rush.py data/crunchco data/humidity_harrisburg.csv > dashboard/summary.json
echo "Dashboard summary written to dashboard/summary.json"
