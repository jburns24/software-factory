// Judges a new version by asking it directly. The same thresholds the application promises its visitors.
import http from "k6/http";
import { sleep } from "k6";

const paths = JSON.parse(__ENV.PATHS);

export const options = {
  discardResponseBodies: true,
  setupTimeout: "110s",
  scenarios: {
    check: {
      executor: "constant-arrival-rate",
      rate: Number(__ENV.REQUESTS_PER_SECOND),
      duration: `${__ENV.SECONDS}s`,
      preAllocatedVUs: 10,
      maxVUs: 50,
      gracefulStop: "5s",
    },
  },
  thresholds: {
    "http_req_failed{scenario:check}": [
      `rate<=${Number(__ENV.MAX_ERROR_PERCENT) / 100}`,
      // Plainly broken: stop at once, because a canary's visitors see these errors until the check ends.
      { threshold: "rate<=0.25", abortOnFail: true, delayAbortEval: "3s" },
    ],
    "http_req_duration{scenario:check}": [`p(95)<=${__ENV.P95_MILLISECONDS}`],
    // Requests that k6 could not even start mean that the version is too slow to judge.
    dropped_iterations: ["count<=5"],
  },
};

// The cluster lets a new pod through the network policy a moment after it starts. Wait for any answer, so
// that this is not counted against the version. An application that never answers still fails the check.
export function setup() {
  for (let attempt = 0; attempt < 40; attempt++) {
    if (http.get(`${__ENV.TARGET}${paths[0]}`, { timeout: "2s" }).status !== 0) return;
    sleep(0.5);
  }
}

export default function () {
  http.get(`${__ENV.TARGET}${paths[__ITER % paths.length]}`, { timeout: "5s" });
}
