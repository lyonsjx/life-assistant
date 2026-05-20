import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";
import ts from "typescript";

const __dirname = dirname(fileURLToPath(import.meta.url));
const sourcePath = resolve(__dirname, "../src/components/today/nextActionRules.ts");
const source = readFileSync(sourcePath, "utf8");

const transpiled = ts.transpileModule(source, {
  compilerOptions: {
    module: ts.ModuleKind.CommonJS,
    target: ts.ScriptTarget.ES2022,
  },
}).outputText;

const module = { exports: {} };
vm.runInNewContext(transpiled, {
  module,
  exports: module.exports,
  Intl,
  Date,
  console,
});

const { getNextActions } = module.exports;

function assert(condition, message) {
  if (!condition) {
    console.error(`Next action check failed: ${message}`);
    process.exit(1);
  }
}

function baseToday(overrides = {}) {
  return {
    today_time_blocks: [],
    daily_check_in: { id: 1, date: "2026-05-19", completed_at: "2026-05-19T12:00:00" },
    daily_closeout: { id: 1, date: "2026-05-19", completed_at: "2026-05-19T21:00:00" },
    overdue_action_items: [],
    reminders_today: [],
    pending_schedule_requests_due_soon: [],
    meals_today: [{ id: 1 }],
    garmin_summary: null,
    habit_streaks: [],
    ...overrides,
  };
}

function completeReview(overrides = {}) {
  return {
    completed_blocks: [],
    skipped_blocks: [],
    scheduled_blocks_summary: [{ completed_count: 5, skipped_count: 0 }],
    existing_weekly_review: { id: 1, status: "completed", completed_at: "2026-05-18T10:00:00" },
    ...overrides,
  };
}

function block(overrides = {}) {
  return {
    id: 1,
    title: "Deep work",
    date: "2026-05-19",
    start_time: "15:15",
    end_time: "16:00",
    status: "scheduled",
    category: "work",
    ...overrides,
  };
}

function firstRule(todayDashboard, dashboardWeeklyReview, now) {
  return getNextActions({ todayDashboard, dashboardWeeklyReview, now })[0]?.ruleKey;
}

const imminent = firstRule(
  baseToday({ today_time_blocks: [block()] }),
  completeReview(),
  new Date("2026-05-19T15:00:00"),
);
assert(imminent === "imminent_block", `expected imminent block to win, got ${imminent}`);

const morning = firstRule(
  baseToday({ daily_check_in: null }),
  completeReview(),
  new Date("2026-05-19T08:00:00"),
);
assert(morning === "morning_check_in", `expected morning check-in to win, got ${morning}`);

const sunday = firstRule(
  baseToday({ daily_check_in: { id: 1, date: "2026-05-17", completed_at: "2026-05-17T08:00:00" }, meals_today: [] }),
  completeReview({ scheduled_blocks_summary: [], completed_blocks: [], skipped_blocks: [] }),
  new Date("2026-05-17T14:00:00"),
);
assert(sunday === "sunday_plan_week", `expected Sunday plan week to win, got ${sunday}`);

const habitRisk = firstRule(
  baseToday({
    daily_check_in: { id: 1, date: "2026-05-19", completed_at: "2026-05-19T08:00:00" },
    habit_streaks: [{ habit_id: 7, habit_name: "Yoga", current_streak: 12, longest_streak: 12, last_completed_on: "2026-05-18", at_risk: true, recent_completion_rate: 0.8 }],
  }),
  completeReview(),
  new Date("2026-05-19T19:00:00"),
);
assert(habitRisk === "habit_streak_at_risk", `expected at-risk habit to win after check-in, got ${habitRisk}`);

const fallback = firstRule(
  baseToday(),
  completeReview(),
  new Date("2026-05-20T12:00:00"),
);
assert(fallback === "all_caught_up", `expected quiet day fallback to win, got ${fallback}`);

const multiple = getNextActions({
  todayDashboard: baseToday({
    today_time_blocks: [block({ title: "Gym", start_time: "15:15", end_time: "16:00" })],
    daily_check_in: null,
    overdue_action_items: [{ id: 1, title: "Tax thing" }],
    reminders_today: [{ id: 1, title: "Take vitamins", status: "pending" }],
    pending_schedule_requests_due_soon: [{ id: 1, title: "Call" }],
    meals_today: [],
  }),
  dashboardWeeklyReview: completeReview({ existing_weekly_review: null }),
  now: new Date("2026-05-19T15:00:00"),
});

assert(multiple[0]?.ruleKey === "imminent_block", `expected highest-priority rule to win, got ${multiple[0]?.ruleKey}`);
assert(multiple.length > 3, "expected alternatives when multiple rules match");
for (let index = 1; index < multiple.length; index += 1) {
  assert(multiple[index - 1].score >= multiple[index].score, "expected alternatives to be score-sorted");
}

console.log("Next action check passed.");
