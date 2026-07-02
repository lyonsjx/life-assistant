import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";

const __dirname = dirname(fileURLToPath(import.meta.url));
const source = readFileSync(resolve(__dirname, "../src/routes.ts"), "utf8");

const requiredSnippets = [
  'key: "today"',
  'path: "/today"',
  'key: "planner"',
  'path: "/planner"',
  'key: "fitness"',
  'moduleKey: "fitness"',
  'key: "workout-logger"',
  'path: "/fitness/workouts/:workoutId/log"',
  'key: "settings"',
  'key: "security-settings"',
  'export function isModuleRouteEnabled',
  'export function routeForPath',
  'export function breadcrumbsForPath',
  'Fitness plan detail',
  'Lift workout detail',
];

const removedSnippets = [
  'key: "meals"',
  'key: "finance"',
  'key: "housework"',
  'key: "habits"',
  'key: "reminders"',
  'key: "insights"',
  'key: "review-queue"',
];

const missing = requiredSnippets.filter((snippet) => !source.includes(snippet));
const stale = removedSnippets.filter((snippet) => source.includes(snippet));

if (missing.length > 0) {
  console.error("Route registry check failed. Missing expected route metadata:");
  for (const snippet of missing) console.error(`- ${snippet}`);
  process.exit(1);
}

if (stale.length > 0) {
  console.error("Route registry check failed. Removed modules are still registered:");
  for (const snippet of stale) console.error(`- ${snippet}`);
  process.exit(1);
}

console.log("Route registry check passed.");
