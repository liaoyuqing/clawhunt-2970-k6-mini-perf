// k6 load-test script: member mini-program high-frequency endpoints.
//
// Covers all five micro-program API classes required by the ticket:
//   1. home        GET /api/mini/home                (aggregate home page)
//   2. resources   GET /api/mini/resources           (resource hall list + filter)
//   3. demand      GET /api/mini/demands/{id}        (supply/demand detail)
//   4. activity    GET /api/mini/activities          (activity waterfall pagination)
//   5. profile     GET /api/mini/profile             (my page)
//
// Every request is tagged with an "api" tag so per-endpoint metrics are split
// out in the summary (http_req_duration{api:home}, http_req_failed{api:...},
// plus custom per-endpoint Trend/Check counters).
//
// Configuration is via environment variables (all optional):
//   BASE_URL      target base URL                (default http://127.0.0.1:8080)
//   MEMBER_TOKEN  fictional member bearer token  (default demo token below)
//   VUS           number of virtual users        (default 300  - official scenario)
//   DURATION      test duration                  (default 15m - official scenario)
//
// Official scenario : VUS=300, DURATION=15m (activity-day peak).
// Local demo        : e.g. -e VUS=20 -e DURATION=30s
//
// Thresholds are the acceptance gate: P95 < 800ms and error rate < 0.5%.
// If either fails, k6 exits with a non-zero status code (standard k6 gate
// behaviour, demonstrated under docs/checks/).

import http from 'k6/http';
import { check, group } from 'k6';
import { Trend, Counter, Rate } from 'k6/metrics';

const BASE_URL = __ENV.BASE_URL || 'http://127.0.0.1:8080';
const MEMBER_TOKEN = __ENV.MEMBER_TOKEN || 'demo-member-token-0001';
const VUS = parseInt(__ENV.VUS || '300', 10);
const DURATION = __ENV.DURATION || '15m';

// Per-endpoint custom duration metrics (visible per-api in summary).
const homeTrend = new Trend('api_home_duration', true);
const resourcesTrend = new Trend('api_resources_duration', true);
const demandTrend = new Trend('api_demand_duration', true);
const activityTrend = new Trend('api_activity_duration', true);
const profileTrend = new Trend('api_profile_duration', true);

// Business-check success counters per endpoint.
const apiChecks = new Counter('api_checks_total');
const apiChecksPass = new Counter('api_checks_pass');
const apiCheckRate = new Rate('api_checks_rate');

export const options = {
  scenarios: {
    mini_peak: {
      executor: 'constant-vus',
      vus: VUS,
      duration: DURATION,
      gracefulStop: '10s',
    },
  },
  thresholds: {
    // Overall acceptance gate (both mandatory):
    http_req_duration: ['p(95)<800'],
    http_req_failed: ['rate<0.005'],
    // Per-endpoint P95 gate: every class must stay under 800ms.
    'http_req_duration{api:home}': ['p(95)<800'],
    'http_req_duration{api:resources}': ['p(95)<800'],
    'http_req_duration{api:demand}': ['p(95)<800'],
    'http_req_duration{api:activity}': ['p(95)<800'],
    'http_req_duration{api:profile}': ['p(95)<800'],
    // Per-endpoint error gate.
    'http_req_failed{api:home}': ['rate<0.005'],
    'http_req_failed{api:resources}': ['rate<0.005'],
    'http_req_failed{api:demand}': ['rate<0.005'],
    'http_req_failed{api:activity}': ['rate<0.005'],
    'http_req_failed{api:profile}': ['rate<0.005'],
    // Business check success gate.
    'api_checks_rate': ['rate>0.995'],
  },
};

const HEADERS = {
  'Authorization': 'Bearer ' + MEMBER_TOKEN,
  'Content-Type': 'application/json',
};

const CATEGORIES = ['all', 'logistics', 'realestate', 'finance', 'tech', 'hr'];

// Register a business-check result against the per-endpoint check counters.
function tally(api, ok) {
  apiChecks.add(1, { api: api });
  if (ok) apiChecksPass.add(1, { api: api });
  apiCheckRate.add(ok ? 1 : 0, { api: api });
}

export default function () {
  // 1) Home aggregate
  group('home', function () {
    const res = http.get(BASE_URL + '/api/mini/home', {
      headers: HEADERS,
      tags: { api: 'home' },
    });
    homeTrend.add(res.timings.duration, { api: 'home' });
    const ok = check(res, {
      'home status 200': (r) => r.status === 200,
      'home has banners': (r) => {
        try { return Array.isArray(r.json('data.banners')); } catch (e) { return false; }
      },
      'home has quick_entries': (r) => {
        try { return Array.isArray(r.json('data.quick_entries')); } catch (e) { return false; }
      },
    });
    tally('home', ok);
  });

  // 2) Resource hall list + filter
  group('resources', function () {
    const category = CATEGORIES[Math.floor(Math.random() * CATEGORIES.length)];
    const page = 1 + Math.floor(Math.random() * 5);
    const url = BASE_URL + '/api/mini/resources?category=' + category + '&page=' + page + '&page_size=20';
    const res = http.get(url, { headers: HEADERS, tags: { api: 'resources' } });
    resourcesTrend.add(res.timings.duration, { api: 'resources' });
    const ok = check(res, {
      'resources status 200': (r) => r.status === 200,
      'resources has items': (r) => {
        try { return Array.isArray(r.json('data.items')); } catch (e) { return false; }
      },
      'resources has categories': (r) => {
        try { return Array.isArray(r.json('data.categories')); } catch (e) { return false; }
      },
    });
    tally('resources', ok);
  });

  // 3) Supply/demand detail
  group('demand', function () {
    const id = 'dmd-0000-4000-8000-000000000001';
    const res = http.get(BASE_URL + '/api/mini/demands/' + id, {
      headers: HEADERS,
      tags: { api: 'demand' },
    });
    demandTrend.add(res.timings.duration, { api: 'demand' });
    const ok = check(res, {
      'demand status 200': (r) => r.status === 200,
      'demand has title': (r) => {
        try { return typeof r.json('data.title') === 'string'; } catch (e) { return false; }
      },
      'demand has budget_cents': (r) => {
        try { return typeof r.json('data.budget_cents') === 'number'; } catch (e) { return false; }
      },
    });
    tally('demand', ok);
  });

  // 4) Activity waterfall pagination
  group('activity', function () {
    const page = 1 + Math.floor(Math.random() * 10);
    const url = BASE_URL + '/api/mini/activities?page=' + page + '&page_size=10';
    const res = http.get(url, { headers: HEADERS, tags: { api: 'activity' } });
    activityTrend.add(res.timings.duration, { api: 'activity' });
    const ok = check(res, {
      'activity status 200': (r) => r.status === 200,
      'activity has items': (r) => {
        try { return Array.isArray(r.json('data.items')); } catch (e) { return false; }
      },
      'activity has has_more flag': (r) => {
        try { return typeof r.json('data.has_more') === 'boolean'; } catch (e) { return false; }
      },
    });
    tally('activity', ok);
  });

  // 5) My page / profile
  group('profile', function () {
    const res = http.get(BASE_URL + '/api/mini/profile', {
      headers: HEADERS,
      tags: { api: 'profile' },
    });
    profileTrend.add(res.timings.duration, { api: 'profile' });
    const ok = check(res, {
      'profile status 200': (r) => r.status === 200,
      'profile has member': (r) => {
        try { return typeof r.json('data.member.id') === 'string'; } catch (e) { return false; }
      },
      'profile has counters': (r) => {
        try { return typeof r.json('data.counters') === 'object'; } catch (e) { return false; }
      },
    });
    tally('profile', ok);
  });
}
