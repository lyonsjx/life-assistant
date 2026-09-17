import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const scriptDir = dirname(fileURLToPath(import.meta.url));
const serviceWorkerPath = resolve(scriptDir, "../public/sw.js");
const source = readFileSync(serviceWorkerPath, "utf8");
const listeners = new Map();

const self = {
  location: { origin: "https://fitness.example.test" },
  addEventListener(type, listener) {
    listeners.set(type, listener);
  },
  skipWaiting() {
    return Promise.resolve();
  },
  clients: {
    claim() {
      return Promise.resolve();
    },
  },
};

vm.runInNewContext(source, {
  URL,
  Promise,
  caches: {},
  fetch: () => Promise.resolve(),
  self,
});

const fetchListener = listeners.get("fetch");
if (!fetchListener) {
  throw new Error("Service worker does not register a fetch handler.");
}

let responded = false;
fetchListener({
  request: { method: "GET", url: "https://fitness.example.test/api/schedule/week?week_start=2026-09-14", mode: "cors" },
  respondWith() {
    responded = true;
  },
});

if (responded) {
  throw new Error("Service worker attempted to cache a proxied /api Planner response.");
}

if (!source.includes("fitness-planner-shell-v5")) {
  throw new Error("Service worker cache version was not advanced for the API-cache fix.");
}

console.log("Service worker API cache check passed.");
