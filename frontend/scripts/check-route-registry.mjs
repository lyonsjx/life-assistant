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
  'key: "weekly-review"',
  'path: "/weekly-review"',
  'key: "review-queue"',
  'path: "/review/queue"',
  'key: "meals"',
  'moduleKey: "meals"',
  'key: "finance"',
  'moduleKey: "finance"',
  'key: "fitness"',
  'moduleKey: "fitness"',
  'key: "settings"',
  'key: "system"',
  'export function isModuleRouteEnabled',
  'export function routeForPath',
  'export function breadcrumbsForPath',
  'Import detail',
  'Recipe detail',
  'Conversation',
];

const missing = requiredSnippets.filter((snippet) => !source.includes(snippet));

if (missing.length > 0) {
  console.error("Route registry check failed. Missing expected route metadata:");
  for (const snippet of missing) console.error(`- ${snippet}`);
  process.exit(1);
}

console.log("Route registry check passed.");
