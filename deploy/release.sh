#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
ENV_FILE="${ROOT_DIR}/.env"
REPO="zzbazzzbaz/iot-smart-cabinet"

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "Missing ${ENV_FILE}" >&2
  exit 1
fi

gh secret set APP_DOTENV --repo "${REPO}" < "${ENV_FILE}"
gh workflow run cd.yml --repo "${REPO}"
echo "Synced .env to GitHub Secret APP_DOTENV and triggered cd.yml."
