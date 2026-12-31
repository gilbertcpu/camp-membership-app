#!/usr/bin/env bash
# Pasang aplikasi di Kubernetes lokal (kind).
#
#   scripts/kind.sh up      buat cluster kalau belum ada, lalu pasang atau perbarui aplikasi
#   scripts/kind.sh down    hapus cluster beserta semua datanya
#
# Yang dipasang adalah image dari GHCR untuk commit terakhir di `main`. Untuk versi lain:
#   TAG=sha-<commit> scripts/kind.sh up
#
# Database di cluster ini terpisah dari Docker Compose, jadi data di sana tidak tersentuh.
set -euo pipefail
cd "$(dirname "$0")/.."

CLUSTER=camp
NAMESPACE=camp
CONTEXT="kind-$CLUSTER"
NODE_IMAGE=kindest/node:v1.37.0@sha256:a1ed56cfb0e7b93589bdf97c8cd566405a265939e3620fc4f5de89adff580ae5
GATEWAY_API=v1.7.0
METRICS_SERVER=v0.9.1
TRAEFIK_CHART_VERSION=43.4.0
TRAEFIK_CHART="${TRAEFIK_CHART:-oci://ghcr.io/traefik/helm/traefik}"

# Selalu menyebut cluster-nya, supaya tidak pernah mengenai cluster lain di komputer ini.
kube() { kubectl --context "$CONTEXT" "$@"; }
say() { printf '\n== %s\n' "$*"; }

need() {
  for tool in docker kind kubectl helm; do
    command -v "$tool" >/dev/null || {
      echo "$tool belum terpasang. Di Mac: brew install kind kubectl helm" >&2
      exit 1
    }
  done
  docker info >/dev/null 2>&1 || { echo "Docker belum berjalan. Buka Docker Desktop dulu." >&2; exit 1; }
}

create_cluster() {
  if kind get clusters 2>/dev/null | grep -qx "$CLUSTER"; then
    say "Cluster $CLUSTER sudah ada"
    return
  fi
  say "Membuat cluster $CLUSTER"
  kind create cluster --config "${KIND_CONFIG:-deploy/kind/cluster.yaml}" --image "$NODE_IMAGE" --wait 120s
}

install_platform() {
  say "Memasang Gateway API, Traefik, dan metrics-server"
  kube apply --server-side -f \
    "https://github.com/kubernetes-sigs/gateway-api/releases/download/$GATEWAY_API/standard-install.yaml" >/dev/null
  helm upgrade --install traefik "$TRAEFIK_CHART" --version "$TRAEFIK_CHART_VERSION" \
    --kube-context "$CONTEXT" --namespace traefik --create-namespace --skip-crds \
    --values deploy/kind/traefik-values.yaml --wait --timeout 5m >/dev/null

  # metrics-server memberi angka CPU ke HPA. Sertifikat kubelet di kind dibuat sendiri, jadi
  # pemeriksaannya dimatikan. Jangan lakukan ini di cluster sungguhan.
  if ! kube -n kube-system get deployment metrics-server >/dev/null 2>&1; then
    kube apply -f \
      "https://github.com/kubernetes-sigs/metrics-server/releases/download/$METRICS_SERVER/components.yaml" >/dev/null
    kube -n kube-system patch deployment metrics-server --type=json -p \
      '[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--kubelet-insecure-tls"}]' >/dev/null
  fi
}

create_secret() {
  kube create namespace "$NAMESPACE" --dry-run=client -o yaml | kube apply -f - >/dev/null
  if kube -n "$NAMESPACE" get secret camp-secrets >/dev/null 2>&1; then
    return
  fi
  say "Membuat password acak untuk cluster ini"
  kube -n "$NAMESPACE" create secret generic camp-secrets --from-env-file=/dev/stdin >/dev/null <<EOF
POSTGRES_PASSWORD=$(openssl rand -hex 24)
SECRET_KEY=$(openssl rand -hex 32)
PAYMENT_WEBHOOK_SECRET=$(openssl rand -hex 32)
ADMIN_EMAIL=owner@example.com
ADMIN_PASSWORD=$(openssl rand -hex 8)
EOF
}

install_app() {
  local tag="${TAG:-}"
  if [ -z "$tag" ]; then
    git fetch --quiet origin main
    tag="sha-$(git rev-parse origin/main)"
  fi
  say "Memasang aplikasi versi $tag"
  if ! helm upgrade --install camp deploy/chart --kube-context "$CONTEXT" --namespace "$NAMESPACE" \
    --set image.tag="$tag" --wait --wait-for-jobs --timeout "${TIMEOUT:-5m}" >/dev/null; then
    kube -n "$NAMESPACE" get pods
    echo "Belum berhasil. Lihat penyebabnya: kubectl --context $CONTEXT -n $NAMESPACE describe pods" >&2
    exit 1
  fi
}

case "${1:-}" in
  cluster) # dipakai CI: buat cluster saja, supaya image bisa dimasukkan sebelum `up`
    need
    create_cluster
    ;;
  up)
    need
    create_cluster
    install_platform
    create_secret
    install_app
    kube -n "$NAMESPACE" get pods
    say "Siap: http://127.0.0.1:8081"
    echo "Email owner   : owner@example.com"
    echo "Password owner: kubectl --context $CONTEXT -n $NAMESPACE get secret camp-secrets -o jsonpath='{.data.ADMIN_PASSWORD}' | base64 -d"
    ;;
  down)
    need
    kind delete cluster --name "$CLUSTER"
    ;;
  *)
    sed -n '2,10s/^# \{0,1\}//p' "$0"
    exit 1
    ;;
esac
