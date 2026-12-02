#!/usr/bin/env node
import { chromium } from "@playwright/test";
import { createServer } from "node:net";
import { createInterface } from "node:readline";
import { existsSync, mkdirSync, readFileSync, rmSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { spawn } from "node:child_process";

const scriptDir = dirname(fileURLToPath(import.meta.url));
const frontendDir = resolve(scriptDir, "..");
const repoRoot = resolve(frontendDir, "..");
const backendDir = resolve(repoRoot, "backend");
const routesPath = resolve(frontendDir, "src/routes.ts");
const failuresDir = resolve(repoRoot, ".dev/smoke-failures");
const timeoutMs = 45_000;

const optionalIntegrationPatterns = [
  /\/calendar\/google\//i,
  /\/fitness\/garmin\//i,
  /accounts\.google\.com/i,
  /googleapis\.com/i,
  /garmin/i,
];
const chromelessRouteKeys = new Set(["workout-logger"]);

let shuttingDown = false;
const childProcesses = new Set();

function fail(message) {
  console.error(message);
  process.exit(1);
}

function parseRoutes() {
  const source = readFileSync(routesPath, "utf8");
  const start = source.indexOf("export const ROUTES");
  if (start === -1) {
    fail("Could not find ROUTES export in frontend/src/routes.ts");
  }
  const arrayStart = source.indexOf("[", start);
  const arrayEnd = source.indexOf("];", arrayStart);
  if (arrayStart === -1 || arrayEnd === -1) {
    fail("Could not find ROUTES array body in frontend/src/routes.ts");
  }
  const routeBody = source.slice(arrayStart, arrayEnd);
  const routes = [];
  for (const line of routeBody.split("\n")) {
    const key = line.match(/key:\s*"([^"]+)"/)?.[1];
    const path = line.match(/path:\s*"([^"]+)"/)?.[1];
    const label = line.match(/label:\s*"([^"]+)"/)?.[1] ?? key;
    if (key && path && path.startsWith("/")) {
      routes.push({ key, path: path.replace(/:[^/]+/g, "1"), label });
      const aliases = line.match(/aliases:\s*\[([^\]]*)\]/)?.[1] ?? "";
      for (const aliasMatch of aliases.matchAll(/"([^"]+)"/g)) {
        routes.push({ key: `${key}-alias-${routes.length}`, path: aliasMatch[1], label: `${label} alias` });
      }
    }
  }
  if (!routes.length) {
    fail("No route path entries were parsed from frontend/src/routes.ts");
  }
  routes.push({ key: "intentional-404", path: "/smoke-intentional-404", label: "Intentional 404" });
  return routes;
}

function backendPython() {
  const venvPython = resolve(backendDir, ".venv/bin/python");
  return existsSync(venvPython) ? venvPython : "python3";
}

function spawnTracked(command, args, options = {}) {
  const child = spawn(command, args, {
    stdio: ["ignore", "pipe", "pipe"],
    ...options,
  });
  childProcesses.add(child);
  child.on("exit", () => childProcesses.delete(child));
  return child;
}

function pipePrefixed(stream, prefix) {
  stream.on("data", (chunk) => {
    const text = chunk.toString();
    for (const line of text.split(/\r?\n/)) {
      if (line.trim()) {
        process.stderr.write(`${prefix} ${line}\n`);
      }
    }
  });
}

function waitForExit(child) {
  return new Promise((resolveExit) => {
    child.once("exit", (code, signal) => resolveExit({ code, signal }));
  });
}

async function terminateChild(child) {
  if (!child || child.killed || child.exitCode !== null) return;
  child.kill("SIGTERM");
  const exited = await Promise.race([
    waitForExit(child),
    new Promise((resolveTimeout) => setTimeout(() => resolveTimeout(null), 8_000)),
  ]);
  if (!exited && child.exitCode === null) {
    child.kill("SIGKILL");
    await waitForExit(child);
  }
}

async function cleanup() {
  if (shuttingDown) return;
  shuttingDown = true;
  const children = Array.from(childProcesses).reverse();
  await Promise.all(children.map((child) => terminateChild(child)));
}

process.on("SIGINT", async () => {
  await cleanup();
  process.exit(130);
});

process.on("SIGTERM", async () => {
  await cleanup();
  process.exit(143);
});

async function freePort() {
  return new Promise((resolvePort, rejectPort) => {
    const server = createServer();
    server.once("error", rejectPort);
    server.listen(0, "127.0.0.1", () => {
      const address = server.address();
      const port = typeof address === "object" && address ? address.port : null;
      server.close(() => {
        if (!port) rejectPort(new Error("Could not allocate a free local port"));
        else resolvePort(port);
      });
    });
  });
}

function runCommand(command, args, options = {}) {
  return new Promise((resolveRun, rejectRun) => {
    const child = spawnTracked(command, args, {
      cwd: options.cwd,
      env: options.env,
      stdio: ["ignore", "inherit", "inherit"],
    });
    child.once("error", rejectRun);
    child.once("exit", (code, signal) => {
      if (code === 0) {
        resolveRun();
        return;
      }
      rejectRun(new Error(`${command} ${args.join(" ")} exited with ${code ?? signal}`));
    });
  });
}

async function startSmokeBackend() {
  const helperPath = resolve(backendDir, "scripts/run_smoke_backend.py");
  const child = spawnTracked(backendPython(), [helperPath], {
    cwd: repoRoot,
    env: process.env,
  });
  pipePrefixed(child.stderr, "[smoke-backend]");

  const backendInfo = await new Promise((resolveInfo, rejectInfo) => {
    const lines = createInterface({ input: child.stdout });
    const timer = setTimeout(() => {
      lines.close();
      rejectInfo(new Error("Timed out waiting for smoke backend startup JSON"));
    }, timeoutMs);

    child.once("exit", (code, signal) => {
      clearTimeout(timer);
      rejectInfo(new Error(`Smoke backend exited before startup JSON with ${code ?? signal}`));
    });

    lines.once("line", (line) => {
      clearTimeout(timer);
      try {
        resolveInfo(JSON.parse(line));
      } catch (error) {
        rejectInfo(new Error(`Smoke backend printed invalid startup JSON: ${line}\n${error.message}`));
      }
    });
  });

  return { child, backendInfo };
}

async function waitForUrl(url, label) {
  const deadline = Date.now() + timeoutMs;
  let lastError = null;
  while (Date.now() < deadline) {
    try {
      const response = await fetch(url, { cache: "no-store" });
      if (response.ok) return;
      lastError = `${response.status} ${response.statusText}`;
    } catch (error) {
      lastError = error.message;
    }
    await new Promise((resolveDelay) => setTimeout(resolveDelay, 300));
  }
  throw new Error(`${label} did not become reachable at ${url}. Last error: ${lastError ?? "none"}`);
}

async function startFrontendPreview(backendUrl) {
  const port = await freePort();
  const frontendUrl = `http://127.0.0.1:${port}`;
  const env = {
    ...process.env,
    VITE_API_BASE_URL: backendUrl,
  };

  await runCommand("npm", ["run", "build"], { cwd: frontendDir, env });

  const child = spawnTracked("npm", ["run", "preview", "--", "--host", "127.0.0.1", "--port", String(port), "--strictPort"], {
    cwd: frontendDir,
    env,
  });
  pipePrefixed(child.stdout, "[vite-preview]");
  pipePrefixed(child.stderr, "[vite-preview]");
  await waitForUrl(frontendUrl, "Vite preview");
  return { child, frontendUrl };
}

function shouldIgnoreNetworkIssue(url) {
  return optionalIntegrationPatterns.some((pattern) => pattern.test(url));
}

async function login(page, frontendUrl, username, password) {
  await page.goto(`${frontendUrl}/today`, { waitUntil: "domcontentloaded", timeout: timeoutMs });
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Log In" }).click();
  await page.locator('nav[aria-label="Primary navigation"]').waitFor({ state: "attached", timeout: timeoutMs });
  await page.waitForLoadState("networkidle", { timeout: timeoutMs });
}

async function seedWorkoutLoggerRoute(page, backendUrl) {
  const token = await page.evaluate(() => window.localStorage.getItem("lifeAssistant.accessToken"));
  if (!token) throw new Error("Could not seed workout logger route because no access token was stored after login");
  const headers = {
    Authorization: `Bearer ${token}`,
    "Content-Type": "application/json",
  };
  const templateResponse = await fetch(`${backendUrl}/fitness/lifting/templates/seed-defaults`, { method: "POST", headers });
  if (!templateResponse.ok) throw new Error(`Could not seed lifting templates for browser smoke: ${templateResponse.status}`);
  const templates = await templateResponse.json();
  const template = Array.isArray(templates) ? templates[0] : null;
  if (!template?.id) throw new Error("Could not seed workout logger route because no lifting template was returned");

  const today = new Date();
  const localDate = new Date(today.getTime() - today.getTimezoneOffset() * 60_000).toISOString().slice(0, 10);
  const workoutResponse = await fetch(`${backendUrl}/fitness/lifting/workouts`, {
    method: "POST",
    headers,
    body: JSON.stringify({
      fitness_plan_id: null,
      workout_template_id: template.id,
      title: "[Demo] Browser smoke lift",
      planned_date: localDate,
      planned_duration_minutes: 45,
      focus: template.focus || "strength",
      status: "planned",
      schedule_request_id: null,
      planner_time_block_id: null,
      notes: "Created by the browser smoke test so the workout logger route has real data.",
    }),
  });
  if (!workoutResponse.ok) throw new Error(`Could not seed lifting workout for browser smoke: ${workoutResponse.status}`);
  return workoutResponse.json();
}

async function assertWorkoutLoggerRecoversDraft(page, frontendUrl, workoutId) {
  const loggerUrl = `${frontendUrl}/fitness/workouts/${workoutId}/log`;
  await page.goto(loggerUrl, { waitUntil: "domcontentloaded", timeout: timeoutMs });
  const repsInput = page.getByLabel(/Set 1 reps for /).first();
  const weightInput = page.getByLabel(/Set 1 weight for /).first();
  await repsInput.waitFor({ state: "visible", timeout: timeoutMs });
  await repsInput.fill("11");
  await weightInput.fill("135");
  await page.waitForFunction(
    (id) => {
      const raw = window.localStorage.getItem(`lifeAssistant.workoutLogger.draft.${id}`);
      return Boolean(raw && JSON.parse(raw).setInputs && Object.keys(JSON.parse(raw).setInputs).length);
    },
    workoutId,
    { timeout: timeoutMs },
  );

  await page.reload({ waitUntil: "domcontentloaded", timeout: timeoutMs });
  const restoredRepsInput = page.getByLabel(/Set 1 reps for /).first();
  const restoredWeightInput = page.getByLabel(/Set 1 weight for /).first();
  await restoredRepsInput.waitFor({ state: "visible", timeout: timeoutMs });
  if ((await restoredRepsInput.inputValue()) !== "11" || (await restoredWeightInput.inputValue()) !== "135") {
    throw new Error("Workout logger did not restore unfinished set input after reload");
  }

  await page.evaluate((id) => window.localStorage.setItem("lifeAssistant.workoutLogger.resumeWorkoutId", String(id)), workoutId);
  await page.goto(`${frontendUrl}/today`, { waitUntil: "domcontentloaded", timeout: timeoutMs });
  await page.waitForURL(`**/fitness/workouts/${workoutId}/log`, { timeout: timeoutMs });
  await page.getByLabel(/Set 1 reps for /).first().waitFor({ state: "visible", timeout: timeoutMs });
  await leaveWorkoutLoggerForRouteSweep(page);
}

async function leaveWorkoutLoggerForRouteSweep(page) {
  const isLoggerRoute = await page.evaluate(() => /^\/fitness\/workouts\/\d+\/log$/.test(window.location.pathname));
  if (!isLoggerRoute) return;
  // The route sweep intentionally moves on. Use the SPA path a real user takes;
  // a browser-level unload of an active logger correctly triggers lock recovery.
  await page.evaluate(() => {
    window.localStorage.removeItem("lifeAssistant.workoutLogger.resumeWorkoutId");
    window.history.pushState({}, "", "/today");
    window.dispatchEvent(new PopStateEvent("popstate"));
  });
  await page.locator('nav[aria-label="Primary navigation"]').waitFor({ state: "attached", timeout: timeoutMs });
}

async function assertWorkoutLoggerMobileControls(page, frontendUrl, workoutId) {
  const previousViewport = page.viewportSize();
  try {
    await page.setViewportSize({ width: 375, height: 812 });
    await page.goto(`${frontendUrl}/fitness/workouts/${workoutId}/log`, { waitUntil: "domcontentloaded", timeout: timeoutMs });
    const repsInput = page.getByLabel(/Set 1 reps for /).first();
    await repsInput.fill("12");

    // Approximate the visible space left when a phone opens the numeric keyboard.
    await page.setViewportSize({ width: 375, height: 360 });
    const mobileNav = page.getByRole("navigation", { name: "Mobile navigation" });
    if (await mobileNav.count() || await page.getByRole("button", { name: "Open command palette" }).count()) {
      throw new Error("Global mobile controls still cover the workout logger");
    }
    const nextExercise = page.getByRole("button", { name: "Next exercise" });
    if (await nextExercise.evaluate((button) => getComputedStyle(button.parentElement).position) !== "static") {
      throw new Error("Exercise navigation should scroll with the set rows on mobile");
    }

    await page.getByRole("button", { name: "Done", exact: true }).first().click();
    const timer = page.getByRole("timer");
    await timer.waitFor({ state: "visible", timeout: timeoutMs });
    await timer.getByRole("button", { name: "Skip", exact: true }).click();
    await timer.waitFor({ state: "detached", timeout: timeoutMs });
    await nextExercise.click();
    if (await page.getByRole("button", { name: "Previous", exact: true }).isDisabled()) {
      throw new Error("Next exercise did not advance the mobile workout logger");
    }

    await page.getByRole("button", { name: /Planner$/ }).click();
    await page.waitForURL("**/planner", { timeout: timeoutMs });
    await mobileNav.waitFor({ state: "visible", timeout: timeoutMs });
  } finally {
    await page.setViewportSize(previousViewport);
  }
}

async function assertRoute(page, frontendUrl, route) {
  const consoleErrors = [];
  const failedRequests = [];
  const serverErrors = [];

  const onConsole = (message) => {
    if (message.type() === "error") {
      consoleErrors.push(message.text());
    }
  };
  const onRequestFailed = (request) => {
    const url = request.url();
    const failure = request.failure()?.errorText ?? "request failed";
    // A route sweep deliberately replaces the document. Browsers report any
    // in-flight request from the old document as ERR_ABORTED; that is expected,
    // unlike a real network, CORS, or backend failure.
    if (!shouldIgnoreNetworkIssue(url) && failure !== "net::ERR_ABORTED") {
      failedRequests.push(`${request.method()} ${url}: ${failure}`);
    }
  };
  const onResponse = (response) => {
    const url = response.url();
    if (response.status() >= 500 && !shouldIgnoreNetworkIssue(url)) {
      serverErrors.push(`${response.status()} ${response.request().method()} ${url}`);
    }
  };

  await leaveWorkoutLoggerForRouteSweep(page);
  await page.waitForLoadState("networkidle", { timeout: timeoutMs }).catch(() => {});

  page.on("console", onConsole);
  page.on("requestfailed", onRequestFailed);
  page.on("response", onResponse);

  const started = performance.now();
  try {
    await page.goto(`${frontendUrl}${route.path}`, { waitUntil: "domcontentloaded", timeout: timeoutMs });
    await page.waitForLoadState("networkidle", { timeout: timeoutMs });
    await page.locator("main").waitFor({ state: "attached", timeout: timeoutMs });
    if (!chromelessRouteKeys.has(route.key)) {
      await page.locator('nav[aria-label="Primary navigation"]').waitFor({ state: "attached", timeout: timeoutMs });
    }
    const mainText = (await page.locator("main").innerText({ timeout: 10_000 })).trim();
    if (!mainText) {
      throw new Error("React shell mounted, but main content is blank");
    }
    if (serverErrors.length) {
      throw new Error(`5xx response: ${serverErrors.join("; ")}`);
    }
    if (failedRequests.length) {
      throw new Error(`failed request: ${failedRequests.join("; ")}`);
    }
    if (consoleErrors.length) {
      throw new Error(`console error: ${consoleErrors.join("; ")}`);
    }
    return { ok: true, durationMs: Math.round(performance.now() - started) };
  } catch (error) {
    return { ok: false, durationMs: Math.round(performance.now() - started), reason: error.message };
  } finally {
    page.off("console", onConsole);
    page.off("requestfailed", onRequestFailed);
    page.off("response", onResponse);
  }
}

function screenshotName(route) {
  const name = route.path.replace(/^\/$/, "root").replace(/[^a-z0-9]+/gi, "-").replace(/^-|-$/g, "") || "root";
  return `${route.key}-${name}.png`;
}

async function runBrowserSmoke(frontendUrl, backendInfo) {
  rmSync(failuresDir, { recursive: true, force: true });
  mkdirSync(failuresDir, { recursive: true });

  const routes = parseRoutes();
  const browser = await chromium.launch();
  const context = await browser.newContext({
    viewport: { width: 1440, height: 1200 },
  });
  const page = await context.newPage();
  const results = [];

  try {
    await login(page, frontendUrl, backendInfo.username, backendInfo.password);
    const seededWorkout = await seedWorkoutLoggerRoute(page, backendInfo.backend_url);
    if (!seededWorkout?.id) throw new Error("Could not read the seeded workout id for workout logger recovery smoke coverage");
    await assertWorkoutLoggerRecoversDraft(page, frontendUrl, seededWorkout.id);
    await assertWorkoutLoggerMobileControls(page, frontendUrl, seededWorkout.id);
    for (const route of routes) {
      const result = await assertRoute(page, frontendUrl, route);
      if (!result.ok) {
        const screenshotPath = resolve(failuresDir, screenshotName(route));
        await page.screenshot({ path: screenshotPath, fullPage: true }).catch(() => {});
        results.push({ ...route, ...result, screenshotPath });
      } else {
        results.push({ ...route, ...result });
      }
    }
  } finally {
    await context.close();
    await browser.close();
  }

  return results;
}

function printResults(results) {
  console.log("Browser smoke route status");
  console.log("--------------------------");
  for (const result of results) {
    const status = result.ok ? "OK  " : "FAIL";
    const duration = `${result.durationMs}ms`.padStart(7);
    console.log(`${status} ${duration} ${result.path} ${result.label ? `(${result.label})` : ""}`);
    if (!result.ok) {
      console.log(`     Reason: ${result.reason}`);
      console.log(`     Screenshot: ${result.screenshotPath}`);
    }
  }
}

async function main() {
  let backend;
  let frontend;
  try {
    backend = await startSmokeBackend();
    frontend = await startFrontendPreview(backend.backendInfo.backend_url);
    const results = await runBrowserSmoke(frontend.frontendUrl, backend.backendInfo);
    printResults(results);
    const failures = results.filter((result) => !result.ok);
    if (failures.length) {
      console.error(`Browser smoke failed on ${failures.length} route(s). Screenshots are in ${failuresDir}`);
      process.exitCode = 1;
    }
  } catch (error) {
    console.error(`Browser smoke failed: ${error.message}`);
    process.exitCode = 1;
  } finally {
    if (frontend?.child) await terminateChild(frontend.child);
    if (backend?.child) await terminateChild(backend.child);
    await cleanup();
  }
}

main();
