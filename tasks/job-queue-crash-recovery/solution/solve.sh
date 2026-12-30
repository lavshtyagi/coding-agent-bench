#!/bin/bash
set -euo pipefail
cd /app/huey
patch -p1 < "$(dirname "$0")/fix.patch"
