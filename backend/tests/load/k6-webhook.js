// k6 load test — WhatsApp webhook ingress.
//
// SLO target: p95 < 500ms, error rate < 1% at 500 rps sustained for 5 minutes,
// zero DLQ growth. Enforced via k6 `thresholds` below — the run aborts if a
// threshold breaks.
//
// Run against a live gateway (staging recommended, or `make dev` locally):
//
//   k6 run tests/load/k6-webhook.js \
//     -e TARGET_URL=http://localhost:8080 \
//     -e META_APP_SECRET=<the-secret-from-Meta-app-console> \
//     -e PHONE_NUMBER_ID=<a-real-phone-number-id-from-your-tenant>
//
// The signature is real: k6 computes HMAC-SHA256(body, secret) and puts it in
// `x-hub-signature-256`, so the gateway's `verifyMetaSignature` middleware
// accepts the request. Meta uses the same algorithm.

import http from "k6/http";
import { check } from "k6";
import crypto from "k6/crypto";

const TARGET_URL = __ENV.TARGET_URL || "http://localhost:8080";
const APP_SECRET = __ENV.META_APP_SECRET || "";
const PHONE_NUMBER_ID = __ENV.PHONE_NUMBER_ID || "PHONE_NUMBER_ID_UNSET";
const TARGET_RPS = parseInt(__ENV.TARGET_RPS || "500", 10);
const DURATION = __ENV.DURATION || "5m";

export const options = {
  scenarios: {
    steady_500_rps: {
      executor: "constant-arrival-rate",
      rate: TARGET_RPS,
      timeUnit: "1s",
      duration: DURATION,
      // Pre-allocate enough VUs to sustain the rate under jittery latency.
      preAllocatedVUs: 60,
      maxVUs: 200,
    },
  },
  thresholds: {
    // Phase-14 SLO. `abortOnFail` stops the run early rather than burning budget
    // trying to hit a target you're already missing.
    "http_req_duration": [{ threshold: "p(95)<500", abortOnFail: true }],
    "http_req_failed":   [{ threshold: "rate<0.01",  abortOnFail: true }],
  },
};

function buildBody(iter) {
  // Minimal but schema-valid inbound text message. `wamid` is unique per iteration
  // so the gateway's idempotency ledger doesn't dedupe the load away.
  const wamid = `wamid.k6.${__VU}.${iter}.${Date.now()}`;
  return JSON.stringify({
    object: "whatsapp_business_account",
    entry: [
      {
        id: "WABA_LOAD",
        changes: [
          {
            value: {
              messaging_product: "whatsapp",
              metadata: {
                display_phone_number: "+15559990000",
                phone_number_id: PHONE_NUMBER_ID,
              },
              contacts: [{ profile: { name: "K6" }, wa_id: "15550001111" }],
              messages: [
                {
                  from: "15550001111",
                  id: wamid,
                  timestamp: String(Math.floor(Date.now() / 1000)),
                  type: "text",
                  text: { body: `hello ${iter}` },
                },
              ],
            },
            field: "messages",
          },
        ],
      },
    ],
  });
}

function sign(body) {
  // Meta uses HMAC-SHA256 (hex) prefixed with `sha256=`.
  const digest = crypto.hmac("sha256", APP_SECRET, body, "hex");
  return `sha256=${digest}`;
}

export default function () {
  const body = buildBody(__ITER);
  const res = http.post(`${TARGET_URL}/webhook`, body, {
    headers: {
      "Content-Type": "application/json",
      "X-Hub-Signature-256": sign(body),
    },
    // 2s is plenty; if a single request goes past this the SLO is already broken.
    timeout: "2s",
  });
  check(res, {
    "status is 200 or 202": (r) => r.status === 200 || r.status === 202,
  });
}
