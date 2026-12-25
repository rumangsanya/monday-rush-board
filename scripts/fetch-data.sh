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
echo "Snapshot is for offline tests only; the UI reads live SCO data via GET /holiday-rush/dashboard."
