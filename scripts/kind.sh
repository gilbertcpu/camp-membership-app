#!/usr/bin/env bash
# Jalankan aplikasi di Kubernetes lokal (kind).
#
#   scripts/kind.sh up        buat cluster kalau belum ada, lalu pasang Argo CD dan aplikasi
#   scripts/kind.sh argocd    buka halaman Argo CD
#   scripts/kind.sh down      hapus cluster beserta semua datanya
#
# Versi aplikasi ditentukan oleh deploy/env/local.yaml di branch `main` di GitHub, bukan oleh
# file di laptop ini. Argo CD yang memasang dan memperbaruinya.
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
ARGOCD_CHART_VERSION=10.21.2
ARGOCD_CHART="${ARGOCD_CHART:-oci://ghcr.io/argoproj/argo-helm/argo-cd}"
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

# Kalau Docker mati di tengah pemasangan, Helm terus mencatat "sedang dipasang" dan menolak dicoba
# lagi. Hapus pemasangan yang terputus itu, supaya bisa diulang dari awal.
clear_interrupted() {
  local name="$1"
  if [ -n "$(helm list --kube-context "$CONTEXT" --namespace "$name" --pending --short)" ]; then
    say "Membersihkan pemasangan $name yang terputus"
    helm uninstall "$name" --kube-context "$CONTEXT" --namespace "$name" --wait >/dev/null
  fi
}

install_platform() {
  say "Memasang Gateway API, Traefik, dan metrics-server"
  kube apply --server-side -f \
    "https://github.com/kubernetes-sigs/gateway-api/releases/download/$GATEWAY_API/standard-install.yaml" >/dev/null
  clear_interrupted traefik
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

install_argocd() {
  say "Memasang Argo CD"
  clear_interrupted argocd
  helm upgrade --install argocd "$ARGOCD_CHART" --version "$ARGOCD_CHART_VERSION" \
    --kube-context "$CONTEXT" --namespace argocd --create-namespace \
    --values deploy/argocd/values.yaml --wait --timeout 8m >/dev/null
}

# Cara biasa: serahkan ke Argo CD, lalu tunggu sampai isi cluster sama dengan Git.
install_from_git() {
  say "Memasang aplikasi dari Git"
  # Catatan Helm dari Fase 3 dihapus, karena sekarang Argo CD yang mengatur. Aplikasinya tetap jalan.
  kube -n "$NAMESPACE" delete secret -l owner=helm,name=camp >/dev/null
  kube apply -f "${APPLICATION:-deploy/argocd/application.yaml}" >/dev/null
  kube -n argocd annotate application camp argocd.argoproj.io/refresh=normal --overwrite >/dev/null
  if ! { kube -n argocd wait application/camp --for=jsonpath='{.status.sync.status}'=Synced --timeout=5m &&
    kube -n argocd wait application/camp --for=jsonpath='{.status.health.status}'=Healthy --timeout=5m; } >/dev/null; then
    kube -n "$NAMESPACE" get pods
    echo "Belum berhasil. Lihat penyebabnya: kubectl --context $CONTEXT -n argocd describe application camp" >&2
    exit 1
  fi
}

# Untuk CI: pasang chart di folder ini langsung dengan Helm, karena perubahannya belum ada di `main`.
install_from_folder() {
  say "Memasang aplikasi versi $TAG dari folder ini"
  if ! helm upgrade --install camp deploy/chart --kube-context "$CONTEXT" --namespace "$NAMESPACE" \
    --values deploy/env/local.yaml --set image.tag="$TAG" \
    --wait --wait-for-jobs --timeout 5m >/dev/null; then
    kube -n "$NAMESPACE" get pods
    exit 1
  fi
}

case "${1:-}" in
  up)
    need
    create_cluster
    install_platform
    install_argocd
    create_secret
    install_from_git
    kube -n "$NAMESPACE" get pods
    say "Siap: http://127.0.0.1:8081"
    echo "Email owner   : owner@example.com"
    echo "Password owner: kubectl --context $CONTEXT -n $NAMESPACE get secret camp-secrets -o jsonpath='{.data.ADMIN_PASSWORD}' | base64 -d"
    echo "Argo CD       : scripts/kind.sh argocd"
    ;;
  argocd)
    echo "Buka http://127.0.0.1:8082 dan biarkan jendela ini terbuka. Ctrl+C untuk menutup."
    echo "Username: admin"
    echo "Password: $(kube -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' | base64 -d)"
    kube -n argocd port-forward svc/argocd-server 8082:80 >/dev/null
    ;;
  down)
    need
    kind delete cluster --name "$CLUSTER"
    ;;
  ci-cluster) # cluster saja, supaya image bisa dimasukkan sebelum aplikasi dipasang
    need
    create_cluster
    ;;
  ci-install)
    install_platform
    create_secret
    install_from_folder
    ;;
  *)
    sed -n '2,7s/^# \{0,1\}//p' "$0"
    exit 1
    ;;
esac
