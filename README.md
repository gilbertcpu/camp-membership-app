# Camp Membership

Aplikasi membership untuk camp combat sports dengan dua cabang: beli paket, booking private dengan
coach, lihat jadwal kelas, dan check-in dengan QR yang berganti setiap 30 detik.

**Stack:** React + Vite + Tailwind, FastAPI, PostgreSQL, nginx, Docker Compose.

## Memperbarui dari versi sebelumnya (Fase 2)

Databasenya dipakai terus. Migrasi `0003` mengubahnya di tempat, dan semua member, paket, pembayaran,
harga, serta check-in tetap ada.

Sebelum mulai, di aplikasi yang **lama**: buka **Pembayaran** dan konfirmasi tagihan yang uangnya
sudah diterima. Tagihan yang belum dikonfirmasi akan ditutup sebagai "Not paid in time", karena bayar
di kasir sudah tidak ada.

1. Ekstrak kode baru ke folder **baru**. Jangan ditimpakan ke folder lama, karena file lama yang
   sudah tidak dipakai akan ikut tertinggal.
2. Salin file `.env` dari folder lama ke folder baru. Password database ada di sana, jadi jangan
   membuat yang baru.
3. Di folder baru, jalankan:

```bash
# Cadangan dulu. File backup.sql berisi seluruh database.
docker compose up -d --no-recreate db
docker compose exec db sh -c "pg_dump -U camp camp > /tmp/backup.sql"
docker compose cp db:/tmp/backup.sql backup.sql

docker compose stop web api
python3 scripts/buat_env.py        # menambah isian baru ke .env, yang lama tidak berubah
docker compose up --build -d
docker compose logs migrate       # baris terakhir harus "Data awal siap."
```

Volume database tersambung sendiri karena nama proyek Compose-nya sama, `camp-membership`.
**Jangan jalankan `docker compose down -v`**: `-v` menghapus database.

Setelah diperbarui, semua orang harus masuk ulang (email dan password tetap sama), dan QR lama yang
tersimpan sebagai gambar tidak berlaku lagi.

<details>
<summary>Kembali ke versi lama</summary>

Migrasi ini satu arah, jadi kembalinya lewat cadangan. Data yang masuk setelah pembaruan ikut hilang.

```bash
# Di folder baru
docker compose stop web api worker
docker compose cp backup.sql db:/tmp/backup.sql
docker compose exec db psql -U camp -d camp -c "drop schema public cascade" -c "create schema public"
docker compose exec db psql -U camp -d camp -q -f /tmp/backup.sql
# Di folder lama
docker compose up --build -d --remove-orphans
```

</details>

## Menjalankan dari awal

Butuh Docker Desktop dan Python 3.

```bash
python3 scripts/buat_env.py        # membuat .env dan mencetak password owner
docker compose up --build -d
```

Buka <http://localhost:8080>. Masuk dengan akun owner untuk halaman admin, atau daftar akun baru
untuk halaman member. Dokumentasi API ada di <http://localhost:8080/api/docs>.

Coba alurnya:

1. Daftar sebagai member, pilih paket, lalu geser **Slide to pay**.
2. Tekan **I've paid**. Dalam mode simulasi, pembayaran langsung dianggap lunas.
3. Buka **Check-in** di aplikasi member. Di jendela penyamaran (incognito), masuk sebagai owner lalu
   scan QR-nya, atau tekan **Find by name**.

Kamera hanya bisa dipakai lewat `localhost` atau HTTPS. Itu aturan browser. Kalau aplikasi dibuka
dari HP lewat alamat IP, pakai pencarian nama.

## Sebelum dibuka untuk member

| Yang perlu disiapkan | Isian di `.env` | Selama belum ada |
| --- | --- | --- |
| Akun penyedia QRIS/VA (misalnya Midtrans atau Xendit) | `PAYMENT_PROVIDER`, dan kode penghubungnya di `payments.py` | `simulasi`: lunas tanpa uang sungguhan. `off`: checkout ditutup |
| Login Google | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Tombol Google tidak tampil |
| Email (SMTP) | `SMTP_HOST` dan seterusnya, `MAIL_FROM` | Tautan lupa password hanya ada di log: `docker compose logs api` |
| Domain dan HTTPS | `PUBLIC_URL`, `COOKIE_SECURE=true` | Hanya untuk dicoba di komputer sendiri |

**Jangan memakai `PAYMENT_PROVIDER=simulasi` saat aplikasi dibuka untuk umum.** Siapa pun bisa
mendapat paket gratis.

Yang masih data contoh dan perlu diganti: alamat dan WhatsApp cabang, nama coach, serta hari kerja
coach di tiap cabang. Isinya ada di `backend/app/seed.py`, dan yang sudah masuk database diubah lewat
SQL. Coach belum punya foto dan bio. Pengingat baru tampil di dalam aplikasi, belum sebagai notifikasi
HP.

## Melihat 2 replika bekerja

```bash
docker compose ps api
# Jalankan beberapa kali: nilai x-served-by berganti-ganti
curl -sI -X GET http://localhost:8080/api/health
# Matikan satu replika: aplikasi tetap jalan
docker stop camp-membership-api-1
docker compose up -d
```

## Menjalankan di Kubernetes

Cluster-nya kecil dan berjalan di dalam Docker (kind). Database-nya terpisah dari Docker Compose, jadi
data di sana tidak tersentuh dan keduanya boleh menyala bersamaan.

```bash
brew install kind kubectl helm     # sekali saja
scripts/kind.sh up                 # pertama kali beberapa menit
```

Buka <http://127.0.0.1:8081>. Halaman Argo CD dibuka dengan `scripts/kind.sh argocd`.

Skrip itu hanya perlu sekali. Setelahnya, **Argo CD** memeriksa branch `main` setiap menit dan
menyamakan isi cluster dengan Git:

1. PR digabung, pipeline menguji lalu menyimpan image baru di GHCR.
2. Pipeline menulis tag image itu ke `deploy/env/local.yaml` di `main`.
3. Argo CD melihat perubahan itu dan memasangnya. Perubahan manual di cluster dikembalikan.

```bash
# Versi yang seharusnya terpasang, dan keadaannya
kubectl --context kind-camp -n argocd get application camp

# Ubah sesuatu dengan tangan: Argo CD mengembalikannya dalam beberapa detik
kubectl --context kind-camp -n camp scale deployment camp-web --replicas=5
kubectl --context kind-camp -n camp get deployment camp-web

# Hapus cluster beserta datanya
scripts/kind.sh down
```

**Kembali ke versi sebelumnya:** ganti `tag` di `deploy/env/local.yaml` lewat PR. Yang kembali hanya
kode, bukan database. Karena itu migrasi baru harus tetap cocok dengan kode satu versi sebelumnya:
tambah kolom dulu, hapus kolom lama di rilis berikutnya.

Password tidak ada di Git. `kind.sh` membuatnya acak langsung di cluster, di Secret `camp-secrets`.

## Memantau dan menguji beban

Butuh Docker dengan memori sekitar 6 GB (Docker Desktop, Settings, Resources).

```bash
brew install k6                    # sekali saja
scripts/kind.sh pantau             # memasang Prometheus, Loki, Alloy, dan Grafana
scripts/kind.sh grafana            # alamat dan password Grafana; biarkan jendelanya terbuka
k6 run deploy/k6/ramai.js          # di jendela lain: 30 pengunjung selama hampir 3 menit
```

| Alat | Tugasnya |
| --- | --- |
| Prometheus | mengambil angka tiap 15 detik: permintaan, lama jawaban, CPU, memori |
| Alloy | membaca log semua pod dan mengirimnya ke Loki |
| Loki | menyimpan log |
| Grafana | menampilkan semuanya di dashboard **Camp Membership** |
| k6 | berpura-pura menjadi banyak pengunjung |

Saat k6 berjalan, garis CPU melewati 60% dan HPA menambah API dari 2 sampai paling banyak 5. Replika
berkurang lagi sekitar 5 menit setelah sepi. k6 hanya membaca halaman, jadi tidak membuat data.

API mengeluarkan angkanya di `/metrics` (`backend/app/metrics.py`). Alamat itu hanya bisa dibuka dari
dalam cluster.

## Tes

```bash
docker compose --profile test run --build --rm test
docker compose --profile test down
```

Tes memakai PostgreSQL sungguhan di database terpisah. Yang diuji antara lain: sepuluh scan
bersamaan saat sisa sesi tinggal 1 hanya memotong satu sesi, dua member yang berebut jam coach yang
sama, dan database Fase 2 berisi data yang diperbarui ke versi ini.

## CI (GitHub Actions)

Setiap push ke `main` dan setiap pull request menjalankan `.github/workflows/ci.yml`:

1. **API:** ruff, pytest dengan PostgreSQL, dan cek migrasi cocok dengan `models.py`.
2. **Web:** Biome, TypeScript, dan build.
3. **Image:** build kedua image, jalankan `docker compose up`, coba alur daftar sampai check-in
   (`scripts/smoke_test.py`), lalu scan dengan Trivy.
4. **Kubernetes:** pasang aplikasi di cluster kind sementara dengan Helm, coba alur yang sama, dan
   pastikan HPA bisa membaca CPU.
5. **Push ke GHCR**, hanya dari `main` dan hanya kalau langkah 1 sampai 4 lolos:
   `ghcr.io/<pemilik>/<repo>/api` dan `/web`, untuk Intel/AMD dan ARM. Tag-nya `latest` dan
   `sha-<commit>`.
6. **Tulis versi baru ke Git**: tag `sha-<commit>` itu dicatat di `deploy/env/local.yaml`, lalu Argo CD
   memasangnya. Jalankan `git pull` setelahnya, karena commit ini dibuat oleh pipeline.

Tidak perlu membuat secret; `GITHUB_TOKEN` disediakan otomatis oleh GitHub.

Kalau scan Trivy gagal, baca tabelnya: kolom **Fixed Version** menunjukkan versi yang harus dipasang
di `requirements.txt`, `package.json`, atau baris `FROM` di Dockerfile. Untuk celah yang memang
tidak berlaku, tulis ID CVE-nya di file `.trivyignore` beserta alasannya.

## Aturan

- Paket hanya berlaku di cabang tempat dibeli. Harga diatur per cabang.
- 1 check-in = 1 sesi, termasuk sparring. Boleh lebih dari sekali sehari, tanpa booking.
- Sisa sesi dihitung dari riwayat check-in, tidak disimpan terpisah. Undo otomatis mengembalikan
  sesinya.
- Scan lagi dalam 30 menit harus dikonfirmasi admin dulu (`CHECKIN_GAP_MINUTES`).
- Hari mulai ikut dihitung: paket 30 hari yang mulai 1 Des berakhir 30 Des, dan paket 1 tahun berakhir
  30 Nov tahun depannya. Paket yang sudah berjalan sebelum pembaruan memakai tanggal akhir lamanya.
- Paket berikutnya mulai sehari setelah yang lama berakhir. Kalau sesi habis lebih cepat, paket itu
  maju ke hari yang sama. Paket Kids berjalan terpisah dari yang lain.
- Unlimited 26x per bulan. Paket 1 tahun mulai lagi dari 26 setiap bulan.
- Checkout, QR, dan nomor VA kedaluwarsa setelah 10 menit. Setelah itu tidak bisa dibayar, dan member
  membuat checkout baru.
- Yang dihitung adalah jam membayar. Kalau member membayar tepat waktu tetapi kabar dari penyedia
  terlambat sampai, paketnya tetap aktif. Untuk private, member memilih jam baru kalau jamnya sudah
  diambil orang.
- Private: 1 pembelian = 1 sesi 60 menit, dibeli paling lambat 1 jam sebelumnya. Boleh pindah jam atau
  batal sampai 1 jam sebelum mulai, tanpa refund. Kalau coach berhalangan, member memilih jam baru
  dengan coach yang sama.
- Jam private mengikuti jam buka cabang. Di pintu, sesi private bisa check-in mulai 1 jam sebelumnya.

## Struktur

```
backend/app/memberships.py   aturan paket: antre, maju, sisa sesi
backend/app/door.py          check-in di pintu
backend/app/private.py       jam coach, booking, pindah, batal
backend/app/payments.py      checkout, lunas, lewat waktu
backend/app/worker.py        menutup checkout yang lewat waktu dan mengirim pengingat
backend/app/routers/         alamat API: auth, me, catalog, checkout, admin
backend/app/seed.py          cabang, jam buka, paket, harga, jadwal, dan coach contoh
backend/migrations/          perubahan skema database
backend/tests/
frontend/src/pages/          layar member
frontend/src/admin/          layar admin
frontend/src/index.css       warna, huruf, dan animasi
frontend/nginx.conf.template pembagian beban ke replika API
deploy/chart/                Helm chart: semua yang dipasang di Kubernetes
deploy/env/local.yaml        versi yang terpasang di cluster lokal, ditulis oleh pipeline
deploy/argocd/               pengaturan Argo CD dan apa yang harus diikutinya
deploy/kind/                 pengaturan cluster lokal dan Traefik
deploy/monitoring/           pengaturan Prometheus, Loki, Alloy, Grafana, dan dashboard-nya
deploy/k6/                   tes beban
scripts/kind.sh              membuat cluster, memasang Argo CD, aplikasi, dan pemantauan
```

Jadwal di `seed.py` berasal dari poster camp dan berlaku sama di kedua cabang. Cabang yang sudah
punya jadwal di database tidak ditimpa. Untuk mengisinya ulang setelah mengubah `seed.py`:

```bash
docker compose exec db psql -U camp -d camp -c "delete from classes"
docker compose up --build -d
```

## Mengembangkan

```bash
# Tampilan, dengan perubahan langsung terlihat (butuh Node.js 24)
cd frontend && npm install && npm run dev

# Setelah mengubah kode API
docker compose up --build -d

# Setelah mengubah models.py: buat file migrasi baru, lalu periksa isinya
docker compose run --rm -v ./backend:/srv -u root migrate alembic revision --autogenerate -m "nama perubahan"
```

Menghapus semua data dan mulai dari awal: `docker compose down -v`.

## Rencana

Cara push dan cara membaca pipeline dijelaskan di Panduan CI/CD:
<https://claude.ai/artifact/RgRS8FszaLEWTwKyoc2JZc>

- [x] Fase 1: aplikasi + Docker Compose dengan 2 replika API
- [x] Fase 1b: desain baru, booking private, profil coach, pengingat, worker
- [ ] Pembayaran sungguhan (QRIS dan VA) dan notifikasi HP
- [x] Fase 2: GitHub Actions: lint, tes, build, Trivy, push ke GHCR, Dependabot
- [x] Fase 3: Kubernetes + Helm + Gateway API + HPA
- [x] Fase 4: GitOps dengan Argo CD
- [x] Fase 5: Prometheus, Grafana, Loki, Alloy, dan load test k6
- [ ] Fase 6: OpenTofu
