#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if (( EUID != 0 )); then exec sudo bash ./Local-Only-Linux.sh; fi
unset DOCKER_HOST
export DOCKER_CONTEXT=default
config=/var/lib/college-office-v1/office.env
docker compose -p collegeoffice1 --env-file "$config" --profile office stop gateway
sed -i '/^OFFICE_HOST=/d;/^STAFF_NETWORK=/d' "$config"
bash ./Start-Linux.sh
