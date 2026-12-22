#!/usr/bin/env bash
set -euo pipefail
[[ $EUID == 0 ]] || { echo 'Use sudo bash Prepare-Z2.sh on a new dedicated Ubuntu Z2.'; exit 1; }
. /etc/os-release
[[ "$ID" == ubuntu ]] || { echo "This preparation targets Ubuntu."; exit 1; }
if command -v k3s >/dev/null || [[ -e /etc/rancher/k3s || -e /var/lib/college-office-v1 ]]; then echo "Existing setup detected. Check OFFICE-DEPLOYMENT.md before continuing."; exit 1; fi
echo 'Dedicated new Z2 only. This installs Docker and single-server K3s with startup at boot.'
read -rp 'Type INSTALL to continue: ' ok
[[ $ok == INSTALL ]] || exit 1
apt-get update
apt-get install -y curl ca-certificates python3
if ! command -v docker >/dev/null; then apt-get install -y docker.io; fi
systemctl enable --now docker
installer=$(mktemp)
trap 'rm -f "$installer"' EXIT
curl --proto '=https' -fsSL https://get.k3s.io -o "$installer"
echo "Review the official K3s installer. Press q to finish reading."
if command -v less >/dev/null; then less "$installer"; else cat "$installer"; fi
read -rp 'Type K3S to run the installer: ' ok
[[ $ok == K3S ]] || exit 1
sh "$installer" server --disable traefik --disable servicelb --secrets-encryption
systemctl enable --now k3s
k3s kubectl get nodes
