// Tes beban: meniru banyak member yang melihat paket, jadwal kelas, dan jam coach bersamaan.
// Hanya membaca, jadi tidak membuat data.
//
//   k6 run deploy/k6/ramai.js

import http from "k6/http";
import { check, sleep } from "k6";

const BASE_URL = __ENV.BASE_URL || "http://127.0.0.1:8081";

export const options = {
  stages: [
    { duration: "30s", target: 30 }, // member mulai berdatangan
    { duration: "2m", target: 30 }, // ramai
    { duration: "15s", target: 0 }, // pulang
  ],
  // Tes dinyatakan gagal kalau salah satu batas ini dilewati.
  thresholds: {
    http_req_failed: ["rate<0.01"], // kurang dari 1% permintaan gagal
    http_req_duration: ["p(95)<1000"], // 95% dijawab dalam 1 detik
  },
};

export function setup() {
  return {
    branches: http.get(`${BASE_URL}/api/branches`).json(),
    coaches: http.get(`${BASE_URL}/api/coaches`).json(),
  };
}

const pick = (list) => list[Math.floor(Math.random() * list.length)];

export default function ({ branches, coaches }) {
  const branch = `${BASE_URL}/api/branches/${pick(branches).id}`;
  const pages = http.batch([
    ["GET", `${branch}/packages`, null, { tags: { name: "paket" } }],
    ["GET", `${branch}/classes`, null, { tags: { name: "jadwal" } }],
    ["GET", `${branch}/coaches/${pick(coaches).id}/slots`, null, { tags: { name: "jam coach" } }],
  ]);
  check(pages, { "semua halaman terbuka": (all) => all.every((page) => page.status === 200) });
  sleep(0.5 + Math.random()); // membaca sebentar sebelum membuka halaman lain
}
