#!/bin/bash
set -euo pipefail
mkdir -p /app/port
cp -r "$(dirname "$0")/port/." /app/port/
make -C /app/port
