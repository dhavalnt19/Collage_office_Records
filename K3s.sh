#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
[[ $EUID == 0 ]] || { echo "Use sudo bash K3s.sh <action>"; exit 1; }
umask 077
unset DOCKER_HOST DOCKER_CONTEXT KUBECONFIG
export DOCKER_CONTEXT=default
ns=collage-office
state=/var/lib/collage-office-k3s
k(){ k3s kubectl -n "$ns" "$@"; }
ready(){ k rollout status "deployment/$1" --timeout=300s; }
save(){ k exec deployment/vault -- python manage.py vault now; }
normal_scale(){
  k apply -f k8s/scale.yaml
  k patch hpa web --type=merge -p '{"spec":{"minReplicas":3}}'
}
rollout_buffer(){
  # Keep at least four desired during a web rollout, then restore three.
  # If a rollout fails, leave the extra capacity until the operator repairs it.
  if [[ -n $(k get hpa web --ignore-not-found -o name) ]]; then
    k patch hpa web --type=merge -p '{"spec":{"minReplicas":4}}'
  fi
  replicas=$(k get deployment web -o jsonpath='{.spec.replicas}')
  if (( replicas < 4 )); then k scale deployment/web --replicas=4; fi
  ready web
}
case "${1:-status}" in
 status) k get deployments,hpa,pods,pvc,services; k top pods || echo "CPU readings unavailable. Check Metrics Server."; exit;;
 backup) save; exit;;
 archives) k exec deployment/vault -- ls -l /vault; exit;;
 export)
  file=${2:?Choose archive filename}
  [[ $file =~ ^college-[0-9-]+\.enc$ && ! -e $state/$file ]] || exit 2
  k exec deployment/vault -- python manage.py vault check "/vault/$file"
  k exec deployment/vault -- cat "/vault/$file" > "$state/$file.tmp"
  mv "$state/$file.tmp" "$state/$file"
  echo "Copy $state/$file to separate storage."; exit;;
 drill)
  file=${2:?Choose archive filename}
  [[ $file =~ ^college-[0-9-]+\.enc$ ]] || exit 2
  dest="drill_$(date +%s)"
  k exec deployment/vault -- python manage.py vault check "/vault/$file"
  k exec deployment/db -- createdb -U postgres -O registrar "$dest"
  k exec deployment/vault -- python manage.py vault restore "/vault/$file" --target "$dest"
  k exec deployment/db -- psql -U postgres -d "$dest" -c 'SELECT count(*) FROM records_entry'
  echo "Restored isolated copy $dest. Live database unchanged."; exit;;
 admin) k exec -it deployment/web -- python manage.py staff; exit;;
 ca) k exec deployment/gateway -- cat /data/caddy/pki/authorities/local/root.crt > "$state/office-root.crt"; echo "$state/office-root.crt"; exit;;
 repair) rollout_buffer; k rollout restart deployment/web; ready web; normal_scale; exit;;
 install|update) ;;
 *) echo "Choose install, update, status, admin, backup, repair or ca"; exit 2;;
esac
for exe in docker python3 k3s; do command -v "$exe" >/dev/null || { echo "Missing $exe. Read OFFICE-DEPLOYMENT.md"; exit 1; }; done
k3s kubectl get storageclass local-path
k3s kubectl wait --for=condition=Ready nodes --all --timeout=120s
[[ $(k3s kubectl get nodes -o name | wc -l) == 1 ]] || { echo "Requires a dedicated single-node K3s server"; exit 1; }
k3s kubectl wait --for=condition=Available apiservice/v1beta1.metrics.k8s.io --timeout=180s || { echo "Metrics Server is required for automatic scaling. Check K3s and retry."; exit 1; }
echo "This server has $(nproc) logical CPUs. Available memory:"
free -h
if [[ $1 == install ]]; then
  if [[ -e "$state/office.env" ]] || k3s kubectl get ns "$ns" >/dev/null 2>&1; then echo "Existing installation. Check status, then use update."; exit 1; fi
  if docker volume inspect collegeoffice1_data >/dev/null 2>&1; then echo "Existing Compose installation. Use an isolated Z2 or plan a data migration first."; exit 1; fi
  install -d -m700 "$state"
  python3 - "${2:?Supply the reserved IPv4 address}" "${3:?Supply the office subnet in CIDR format}" "$state" <<'PY'
import sys,ipaddress,secrets,pathlib,base64
ip=ipaddress.IPv4Address(sys.argv[1])
net=ipaddress.IPv4Network(sys.argv[2])
if ip not in net or net.prefixlen<16 or not any(net.subnet_of(ipaddress.ip_network(x)) for x in ['10.0.0.0/8','172.16.0.0/12','192.168.0.0/16']):
    sys.exit("Use the reserved private LAN address and its office subnet.")
with (pathlib.Path(sys.argv[3])/'office.env').open('x') as f:
    print('OFFICE_HOST='+str(ip),'STAFF_NETWORK='+str(net),sep='\n',file=f)
    for key in ['POSTGRES_PASSWORD','DB_PASSWORD','OFFICE_KEY','VAULT_KEY']:
        print(key+'='+base64.urlsafe_b64encode(secrets.token_bytes(32 if key=='VAULT_KEY' else 48)).decode(),file=f)
PY
  k3s kubectl create namespace "$ns"
  k create secret generic office --from-env-file="$state/office.env"
else
  test -s "$state/office.env"
  k get secret office >/dev/null
  if [[ -n $(k get deploy vault --ignore-not-found -o name) ]]; then save; fi
fi
tag=localhost/collage-office:rc6-$(date +%s)
docker build -t "$tag" web
docker save "$tag" | k3s ctr images import -
# Host networking preserves client IP for Caddy. Disable the admin endpoint on the host.
sed -e '1a\    admin off' -e '/tls internal/i\    bind {$OFFICE_HOST}' Caddyfile > "$state/Caddyfile"
k create configmap office-files --from-file=init.sh --from-file="$state/Caddyfile" --dry-run=client -o yaml | k apply -f -
k apply -f k8s/monitor.yaml
k apply -f k8s/storage.yaml
ready db
k delete job migration --ignore-not-found --wait=true
sed "s|localhost/collage-office:rc6|$tag|g" k8s/migration.yaml | k apply -f -
k wait --for=condition=complete job/migration --timeout=300s || { k logs job/migration; exit 1; }
# Keep an existing scale-up during an update.
count=3
if [[ -n $(k get deployment web --ignore-not-found -o name) ]]; then
  rollout_buffer
  count=$(k get deployment web -o jsonpath='{.spec.replicas}')
fi
case "$count" in 4|5|6) ;; *) count=3;; esac
sed -e "s|localhost/collage-office:rc6|$tag|g" -e "s/^  replicas: 3$/  replicas: $count/" k8s/office.yaml | k apply -f -
ready web
normal_scale
ready vault
ready gateway
k exec -it deployment/web -- python manage.py staff
save
k get pods
k wait --for=condition=ScalingActive hpa/web --timeout=240s || { k describe hpa web; echo "Web service installed. Automatic scaling is not confirmed."; exit 1; }
k get hpa web
echo "Verify HTTPS from an office device after installing the public CA. See OFFICE-DEPLOYMENT.md."
