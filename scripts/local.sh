#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
export APP_ENV=development
SERVICE_KEY=$(python3 -c 'import secrets; print(secrets.token_hex(32))')
export SERVICE_KEY
export PYTHONPATH="$PWD/.deps"
python3 -m uvicorn main:app --app-dir ai-service --no-access-log &
ai=$!
java -jar backend/target/repomind-1.jar &
gateway=$!
trap 'kill "$ai" "$gateway" 2>/dev/null || true' EXIT
npm --prefix frontend start
