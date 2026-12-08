// P1: uji beban POST /v1/orders sebagai bukti ISO/IEC 25010 Performance efficiency.
// Mencetak p95 dan persentase error, lalu menyimpan ringkasan ke docs/bukti/k6-summary.json.
//
// Jalankan lewat Docker (sistem harus hidup; ganti tag bila perlu, VERIFIKASI di Docker Hub):
//   docker run --rm -i --add-host=host.docker.internal:host-gateway \
//     -e BASE_URL=http://host.docker.internal:8002 -e STUDENT_PASSWORD="$SEED_STUDENT_PASSWORD" \
//     -v "$PWD:/work" -w /work grafana/k6:1.0.0 run loadtest/orders.js
//
// ASUMSI kontrak (samakan dengan docs/api/openapi.yaml): login memakai JSON {username, password}
// dan menjawab {access_token}; POST /v1/orders menjawab 201. Bila rate limit (P1) aktif,
// turunkan target VU atau nonaktifkan dulu selama uji beban.
import http from 'k6/http';
import { check, sleep } from 'k6';

const BASE_URL = __ENV.BASE_URL || 'http://localhost:8002';
const USERNAME = __ENV.STUDENT_USER || 'heavenly';
const PASSWORD = __ENV.STUDENT_PASSWORD || '';
const MENU_ID = Number(__ENV.MENU_ID || 1);
const JSON_HEADERS = { 'Content-Type': 'application/json' };

export const options = {
  stages: [
    { duration: '10s', target: 10 }, // naik bertahap ke 10 pengguna virtual
    { duration: '30s', target: 10 }, // tahan
    { duration: '5s', target: 0 },
  ],
  summaryTrendStats: ['avg', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
  thresholds: {
    http_req_failed: ['rate<0.01'], // error di bawah 1%
    http_req_duration: ['p(95)<500'], // p95 di bawah 500 ms
    checks: ['rate>0.99'],
  },
};

export function setup() {
  const res = http.post(`${BASE_URL}/v1/auth/login`, JSON.stringify({ username: USERNAME, password: PASSWORD }), {
    headers: JSON_HEADERS,
  });
  if (res.status !== 200) {
    throw new Error(`Login gagal (HTTP ${res.status}): isi STUDENT_PASSWORD dan periksa format login`);
  }
  return { token: res.json('access_token') };
}

export default function (data) {
  const payload = JSON.stringify({ items: [{ menu_id: MENU_ID, quantity: 1 }], note: 'k6' });
  const res = http.post(`${BASE_URL}/v1/orders`, payload, {
    headers: { ...JSON_HEADERS, Authorization: `Bearer ${data.token}` },
  });
  check(res, { 'status 201': (r) => r.status === 201 });
  sleep(0.5);
}

export function handleSummary(data) {
  const duration = data.metrics.http_req_duration.values;
  const failed = data.metrics.http_req_failed.values;
  const requests = data.metrics.http_reqs.values;
  const line =
    `permintaan=${requests.count} laju=${requests.rate.toFixed(1)}/detik ` +
    `p95=${duration['p(95)'].toFixed(1)}ms p99=${duration['p(99)'].toFixed(1)}ms ` +
    `error=${(failed.rate * 100).toFixed(2)}%\n`;
  return {
    stdout: line,
    'docs/bukti/k6-summary.json': JSON.stringify(data, null, 2),
  };
}
