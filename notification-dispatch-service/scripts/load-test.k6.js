import http from 'k6/http';
import { check, sleep } from 'k6';
export const options = { stages: [{duration:'30s',target:20},{duration:'1m',target:50},{duration:'30s',target:0}] };
const BASE = __ENV.BASE_URL || 'http://localhost:4000';
const TOKEN = __ENV.TOKEN;
export default function () {
  const res = http.get(BASE + '/api/v1/status/queues', { headers: { Authorization: 'Bearer ' + TOKEN } });
  check(res, { 'status 200': r => r.status === 200 });
  sleep(1);
}
