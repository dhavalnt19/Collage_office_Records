#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if (( EUID != 0 )); then exec sudo bash ./Enable-Office-Linux.sh; fi
config=/var/lib/college-office-v1/office.env
[[ -f $config ]] || { echo 'Complete local setup first.'; exit 1; }
unset DOCKER_HOST
export DOCKER_CONTEXT=default
read -rp "Reserved Z2 private IPv4 address: " host
read -rp "Dedicated staff Wi-Fi CIDR (example 192.168.40.0/24): " subnet
python3 - "$host" "$subnet" <<'PY'
import ipaddress,sys,subprocess
host=ipaddress.IPv4Address(sys.argv[1])
net=ipaddress.IPv4Network(sys.argv[2])
private=[ipaddress.IPv4Network(n) for n in ['10.0.0.0/8','172.16.0.0/12','192.168.0.0/16']]
if not any(host in n for n in private) or not any(net.subnet_of(n) for n in private):
    raise SystemExit('Use private IPv4 addresses only.')
if not any(ipaddress.ip_interface(addr).ip==host for addr in subprocess.check_output(['hostname','-I'],text=True).split()):
    raise SystemExit('Address is not assigned to this machine.')
PY
read -rp "Confirm network segregation and authorization to publish HTTPS. Type ENABLE: " answer
[[ "$answer" == ENABLE ]] || exit 1
bash ./Backup-Linux.sh
cp -p "$config" "$config.previous"
sed -i '/^OFFICE_HOST=/d;/^STAFF_NETWORK=/d' "$config"
printf 'OFFICE_HOST=%s\nSTAFF_NETWORK=%s\n' "$host" "$subnet" >> "$config"
docker compose -p collegeoffice1 --env-file "$config" --profile office up -d --wait
for i in {1..15}; do
  if docker compose -p collegeoffice1 --env-file "$config" --profile office cp gateway:/data/caddy/pki/authorities/local/root.crt staff-root.crt && curl -fsS --cacert staff-root.crt "https://$host/health/" ; then
    echo "HTTPS ready. Verify permitted and denied clients before use."
    exit 0
  fi
  sleep 2
done
echo 'Check HTTPS from a staff Wi-Fi device. The Z2 itself may be outside the allowed subnet.'
exit 1
