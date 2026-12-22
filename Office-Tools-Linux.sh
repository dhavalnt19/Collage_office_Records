#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if (( EUID != 0 )); then exec sudo bash ./Office-Tools-Linux.sh "$@"; fi
unset DOCKER_HOST DOCKER_CONTEXT
export DOCKER_CONTEXT=default
state=/var/lib/college-office-v1
office_compose(){ docker compose -p collegeoffice1 --env-file "$state/office.env" -f compose.yaml --profile office "$@"; }
echo "Compose operations only. K3s users should use K3s.sh."
case "${1:-}" in
 drill) action=Restore-test;;
 health) action=Health;;
 repair) action=Repair;;
 *) select action in Requirements Health Repair Restore-test Uninstall Quit; do break; done;;
esac
 case "$action" in
 Requirements) docker version; docker compose version; df -h .;;
 Health) office_compose ps; office_compose exec -T web python manage.py check;;
 Repair) office_compose up -d --no-build --wait db web vault; office_compose restart web; office_compose ps;;
 Restore-test) office_compose exec -T vault ls /vault
 read -rp "Encrypted file name only: " archive
 [[ $archive =~ ^college-[0-9-]+\.enc$ ]] || exit 2
 dest="drill_$(date +%s)"
 office_compose exec -T vault python manage.py vault check "/vault/$archive"
 office_compose exec -T db createdb -U postgres -O registrar "$dest"
 office_compose exec -T vault python manage.py vault restore "/vault/$archive" --target "$dest"
 echo "Isolated database $dest restored. Live database unchanged.";;
 Uninstall) read -rp "Remove Compose containers, retain volumes and keys? Type REMOVE: " confirm
 if [[ $confirm == REMOVE ]]; then office_compose down; fi;;
 Quit) exit;;
 esac
