# Hasil build sama untuk semua CPU, jadi cukup dibuat sekali di CPU mesin yang membangun.
FROM --platform=$BUILDPLATFORM node:24-alpine AS build
WORKDIR /src
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
# Izin file ikut tersalin dari laptop. Pastikan nginx bisa membaca semuanya.
RUN npm run build && chmod -R a+rX dist nginx.conf.template

FROM nginx/nginx-unprivileged:1.30-alpine AS production
# Perbaikan keamanan Alpine yang belum masuk ke image dasarnya.
USER root
RUN apk upgrade --no-cache
USER 101
# Alamat API dan DNS diisi saat container mulai, jadi image yang sama bisa dipakai di Compose
# dan nanti di Kubernetes.
ENV API_UPSTREAM=api:8000 TRUSTED_PROXIES=127.0.0.1 NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1
COPY --from=build /src/nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /src/dist /usr/share/nginx/html
EXPOSE 8080
