#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ ${1:-} == --check ]]; then
  cat /etc/os-release | grep PRETTY_NAME
  command -v docker || echo 'Docker installation needed'
  exit 0
fi
if (( EUID != 0 )); then exec sudo bash ./Install-Linux.sh "$@"; fi
unset DOCKER_HOST DOCKER_CONTEXT
export DOCKER_CONTEXT=default
. /etc/os-release
if [[ "$ID" != ubuntu || "$VERSION_ID" != 24.04 ]]; then
  echo 'Automatic setup targets Ubuntu 24.04 only.'; exit 1
fi
if ! command -v docker >/dev/null; then
  apt-get update
  apt-get install -y docker.io docker-compose-v2
elif ! docker compose version; then
  if dpkg-query -W docker.io >/dev/null 2>&1; then
    apt-get update
    apt-get install -y docker-compose-v2
  else
    echo 'Install the Compose v2 plugin from your existing Docker provider.'; exit 1
  fi
fi
if ! docker info >/dev/null 2>&1; then
  if [[ -d /run/systemd/system ]]; then systemctl enable --now docker; else service docker start; fi
fi
docker info >/dev/null
umask 077
state=/var/lib/college-office-v1
install -d -m 700 "$state"
if [[ ! -e "$state/office.env" ]]; then
  if [[ -n ${1:-} ]]; then echo "Missing office.env. Stop and locate the original configuration."; exit 1; fi
  volumes=$(docker volume ls -q --filter name=collegeoffice1_data)
  if [[ -n "$volumes" ]]; then echo "Existing data found. Restore the matching office.env first."; exit 1; fi
  install -d -o 10001 -m 700 "$state/backups"
  {
    for key in ROOT_PASSWORD OFFICE_KEY DB_PASSWORD; do printf '%s=%s\n' "$key" "$(head -c 48 /dev/urandom | base64)"; done
    echo "VAULT_KEY=$(head -c 32 /dev/urandom | base64 | tr '+/' '-_')"
    echo "BACKUP_DIR=$state/backups"
  } > "$state/office.env"
fi
compose=(docker compose -p collegeoffice1 --env-file "$state/office.env" -f compose.yaml)
if grep -q '^OFFICE_HOST=' "$state/office.env"; then compose+=(--profile office); fi
case "${1:-}" in
 --stop) "${compose[@]}" stop; exit;;
 --backup) "${compose[@]}" exec -T vault python manage.py vault now; exit;;
 --faculty) "${compose[@]}" exec web python manage.py staff --faculty; exit;;
 --start) docker volume inspect collegeoffice1_data >/dev/null; "${compose[@]}" up -d --no-build --wait; exit;;
 --update) docker volume inspect collegeoffice1_data >/dev/null; "${compose[@]}" exec -T vault python manage.py vault now;;
 "") ids=$(docker ps -aq --filter label=com.docker.compose.project=collegeoffice1)
     if [[ -n "$ids" ]]; then echo "Existing installation. Use Start or Update."; exit 1; fi;;
 *) echo "Unknown option"; exit 1;;
esac
"${compose[@]}" up -d --build --wait
"${compose[@]}" exec web python manage.py staff
if grep -q '^OFFICE_HOST=' "$state/office.env"; then
  echo "Office mode. Use HTTPS at the reserved address."
else
  echo "Local application http://127.0.0.1:8790/"
fi
