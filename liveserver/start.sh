#!/usr/bin/env bash
# ZCode Sites start.sh for the TELUGUVOICE live server (Node.js).
# Dependencies are pre-installed in ./node_modules (linux x64); never install here.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

export NODE_ENV=production
export PORT="${PORT:-3000}"
# Different frameworks read different variables for the bind address; set all of them.
export HOST=0.0.0.0 HOSTNAME=0.0.0.0
# The instance has 1 GB; leave headroom for non-heap memory.
export NODE_OPTIONS="${NODE_OPTIONS:---max-old-space-size=768}"
# Writable but temporary storage (lost when the instance is recycled).
export DATA_DIR="${DATA_DIR:-$PWD/data}"
mkdir -p "$DATA_DIR"

exec node server.mjs
