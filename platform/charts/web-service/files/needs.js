// Asks, from inside the cluster, whether everything that the application needs can be found and reached.
// It names variables and never prints their values: an address can hold a password.
import http from "k6/http";
import exec from "k6/execution";
import { sleep } from "k6";

const ATTEMPTS = 5;
const OFF = "it was found, but";
const PORTS = { http: 80, ws: 80, https: 443, wss: 443, postgres: 5432, postgresql: 5432, mysql: 3306, redis: 6379, mqtt: 1883 };

export const options = { vus: 1, iterations: 1, maxRedirects: 0, discardResponseBodies: true };

// Where to knock: the host and port only, without the user, the password or the path.
function door(value) {
  const parts = /^(?:([a-z][a-z0-9+.-]*):\/\/)?(?:[^/?#]*@)?(\[[^\]]+\]|[^:/?#\s]+)(?::(\d+))?(?:[/?#]|$)/i.exec(value);
  if (!parts) return null;
  const scheme = (parts[1] || "").toLowerCase();
  const port = parts[3] || PORTS[scheme];
  return port && `${["https", "wss"].includes(scheme) ? "https" : "http"}://${parts[2]}:${port}/`;
}

// What is wrong, from k6's error codes. Any answer at all, even one that is not HTTP, means it was reached.
function problem({ error_code: code }) {
  if (code >= 1100 && code < 1200)
    return "the cluster cannot find this name. Its DNS knows public names and Services, and no names of the home network";
  if (code >= 1300 && code < 1400) return "its certificate is not valid for this name, or nobody the cluster trusts signed it";
  if (code === 1212) return `${OFF} refuses connections on this port`;
  if (code === 1050 || (code >= 1202 && code < 1220)) return `${OFF} does not answer on this port`;
  return null;
}

function check(value, mayBeOff) {
  const address = door(value);
  if (!address) return "it does not hold an address with a port, such as https://example.com or example.com:5432";
  let found;
  for (let attempt = 0; attempt < ATTEMPTS; attempt++) {
    if (attempt) sleep(3);
    found = problem(http.get(address, { timeout: "5s" }));
    if (!found) return null;
    if (mayBeOff && found.startsWith(OFF)) return null;
  }
  return found;
}

export default function () {
  const failed = JSON.parse(__ENV.NEEDS).filter(({ component, variable, mayBeOff }, index) => {
    const found = check(__ENV[`NEED_${index}`], mayBeOff);
    console.log(`${component} ${variable}: ${found || (mayBeOff ? "found" : "reached")}`);
    return found;
  });
  if (failed.length) exec.test.abort("This version was not released, because something it needs is missing.");
}
