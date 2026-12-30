#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
python3 scripts/setup.py
mvn -B -f backend/pom.xml -Dartifact.name=repomind-compose package
export BACKEND_DOCKERFILE=Dockerfile.local
if [ "${1:-}" = intelligence ]; then
  python3 scripts/model.py
  set -- -f compose.yaml -f compose.full.yaml -f compose.intelligence.yaml --profile monitoring
elif [ "${1:-}" = full ]; then
  set -- -f compose.yaml -f compose.full.yaml
else
  set -- -f compose.yaml
fi
docker compose "$@" build ai backend frontend
docker compose "$@" up --no-build -d --wait
