#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
echo "1 Install Compose    2 Start Compose    3 Stop Compose"
echo "4 Update Compose     5 Make backup      6 Test restore"
echo "7 Check status       8 Repair           9 Kubernetes      0 Exit"
read -rp "Enter a number: " op
if [[ $op == 9 ]]; then
 echo "1 Prepare Ubuntu  2 Install  3 Update  4 Status  5 Backup  6 Repair web  7 List backups  8 Test restore  0 Exit"
 read -rp "Enter a number: " k
 case $k in
 1) sudo bash Prepare-Z2.sh;;
 2) read -rp "Reserved server IP: " ip; read -rp "Staff subnet (example 192.168.20.0/24): " net; sudo bash K3s.sh install "$ip" "$net";;
 3) sudo bash K3s.sh update;;
 4) sudo bash K3s.sh status;;
 5) sudo bash K3s.sh backup;;
 6) sudo bash K3s.sh repair;;
 7) sudo bash K3s.sh archives;;
 8) read -rp "Archive filename: " archive; sudo bash K3s.sh drill "$archive";;
 esac
 exit
fi
if [[ $op == 0 ]]; then exit; fi
if sudo test -e /var/lib/collage-office-k3s/office.env; then echo "This server uses Kubernetes. Choose 9."; exit 1; fi
case $op in
 1) bash Install-Linux.sh;;
 2) bash Start-Linux.sh;;
 3) bash Stop-Linux.sh;;
 4) bash Update-Linux.sh;;
 5) bash Backup-Linux.sh;;
 6) sudo bash Office-Tools-Linux.sh drill;;
 7) sudo bash Office-Tools-Linux.sh health;;
 8) sudo bash Office-Tools-Linux.sh repair;;
esac
