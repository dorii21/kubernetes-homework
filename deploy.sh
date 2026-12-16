#!/usr/bin/env bash
set -euo pipefail

RELEASE="webapp"
NAMESPACE="hpccfi"
CHART="./helm/webapp"

if ! command -v helm >/dev/null 2>&1; then
  echo "HIBA: a Helm nincs telepitve." >&2
  exit 1
fi

# upgrade --install: ha nincs release, telepit; ha van, frissit
helm upgrade --install "$RELEASE" "$CHART" \
  --namespace "$NAMESPACE" \
  --create-namespace \
  --force-conflicts

helm status "$RELEASE" -n "$NAMESPACE"
