import type { AppView } from "../../routes";
import type { DashboardWeeklyReviewSummary, TimeBlock, TodayDashboardSummary } from "../../types";

export type NextActionRuleKey =
  | "imminent_block"
  | "in_progress_block"
  | "morning_check_in"
  | "habit_streak_at_risk"
  | "sunday_plan_week"
  | "overdue_weekly_review"
  | "overdue_actions"
  | "reminders_due_today"
  | "today_schedule_unconfirmed"
  | "pending_schedule_requests"
  | "meal_plan_missing"
  | "fitness_sync_pending"
  | "end_of_day_closeout"
  | "all_caught_up";

export type NextActionTarget =
  | AppView
  | {
      view: AppView;
      subview?: string;
      scrollTo?: string;
      blockId?: number;
    };

export type NextAction = {
  ruleKey: NextActionRuleKey;
  prompt: string;
  ctaLabel: string;
  target: NextActionTarget;
  score: number;
};

type RuleInput = {
  todayDashboard: TodayDashboardSummary | null;
  dashboardWeeklyReview: DashboardWeeklyReviewSummary | null;
  now: Date;
};

type NextActionRule = (input: RuleInput) => NextAction | null;

function plural(count: number, singular: string, pluralText = `${singular}s`) {
  return `${count} ${count === 1 ? singular : pluralText}`;
}

function localDateKey(value: Date) {
  const localDate = new Date(value.getTime() - value.getTimezoneOffset() * 60_000);
  return localDate.toISOString().slice(0, 10);
}

function blockStart(block: TimeBlock) {
  return new Date(`${block.date}T${block.start_time || "00:00"}:00`);
}

function blockEnd(block: TimeBlock) {
  const start = blockStart(block);
  const end = new Date(`${block.date}T${block.end_time || block.start_time || "00:00"}:00`);
  if (end <= start) end.setDate(end.getDate() + 1);
  return end;
}

function formatMinutesUntil(minutes: number) {
  if (minutes <= 1) return "now";
  return `${minutes} minutes`;
}

function formatTime(value: string | null) {
  if (!value) return "";
  const [hoursText, minutesText] = value.split(":");
  const hours = Number(hoursText);
  const minutes = Number(minutesText ?? 0);
  if (!Number.isFinite(hours) || !Number.isFinite(minutes)) return value.slice(0, 5);
  return new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit" }).format(new Date(2000, 0, 1, hours, minutes));
}

function activeBlocks(todayDashboard: TodayDashboardSummary | null) {
  return [...(todayDashboard?.today_time_blocks ?? [])]
    .filter((block) => !["completed", "skipped", "cancelled"].includes(block.status.toLowerCase()))
    .sort((a, b) => blockStart(a).getTime() - blockStart(b).getTime());
}

function latestGarminDate(todayDashboard: TodayDashboardSummary | null) {
  const summary = todayDashboard?.garmin_summary;
  const latestSteps = summary?.latest_steps as Record<string, unknown> | null | undefined;
  const latestActivity = summary?.latest_activity as Record<string, unknown> | null | undefined;
  const dateValue = latestSteps?.date ?? latestActivity?.start_time;
  return typeof dateValue === "string" ? new Date(dateValue) : null;
}

function plannedWeekBlockCount(summary: DashboardWeeklyReviewSummary | null) {
  if (!summary) return 0;
  const explicitBlocks = (summary.completed_blocks?.length ?? 0) + (summary.skipped_blocks?.length ?? 0);
  const summarizedBlocks = (summary.scheduled_blocks_summary ?? []).reduce(
    (total, item) => total + (item.completed_count ?? 0) + (item.skipped_count ?? 0),
    0,
  );
  return Math.max(explicitBlocks, summarizedBlocks);
}

function weeklyReviewIsComplete(summary: DashboardWeeklyReviewSummary | null) {
  const review = summary?.existing_weekly_review;
  if (!review) return false;
  const status = (review.status ?? "").toLowerCase();
  return Boolean(review.completed_at) || ["completed", "complete", "done", "submitted"].includes(status);
}

export const nextActionRules: NextActionRule[] = [
  ({ todayDashboard, now }) => {
    const upcoming = activeBlocks(todayDashboard).find((block) => blockStart(block) > now);
    if (!upcoming) return null;
    const minutes = Math.ceil((blockStart(upcoming).getTime() - now.getTime()) / 60_000);
    if (minutes > 30) return null;
    return {
      ruleKey: "imminent_block",
      prompt: `Your "${upcoming.title}" block starts in ${formatMinutesUntil(minutes)}.`,
      ctaLabel: "Open Planner",
      target: { view: "planner", subview: "day", blockId: upcoming.id },
      score: 100,
    };
  },
  ({ todayDashboard, now }) => {
    const current = activeBlocks(todayDashboard).find((block) => blockStart(block) <= now && now < blockEnd(block) && ["scheduled", "in_progress"].includes(block.status.toLowerCase()));
    if (!current) return null;
    return {
      ruleKey: "in_progress_block",
      prompt: `You're in the "${current.title}" block right now.`,
      ctaLabel: "Mark complete",
      target: { view: "planner", subview: "day", blockId: current.id },
      score: 95,
    };
  },
  ({ todayDashboard, now }) => {
    if (now.getHours() < 5 || now.getHours() > 11 || todayDashboard?.daily_check_in) return null;
    return {
      ruleKey: "morning_check_in",
      prompt: "Start your day with a 1-minute check-in.",
      ctaLabel: "Check in",
      target: { view: "today", scrollTo: "today-daily-check-in" },
      score: 90,
    };
  },
  ({ todayDashboard, now }) => {
    if (now.getHours() < 18) return null;
    const atRisk = [...(todayDashboard?.habit_streaks ?? [])]
      .filter((streak) => streak.at_risk)
      .sort((a, b) => b.current_streak - a.current_streak || a.habit_name.localeCompare(b.habit_name))[0];
    if (!atRisk) return null;
    return {
      ruleKey: "habit_streak_at_risk",
      prompt: `Your ${atRisk.habit_name} streak is at risk — ${plural(atRisk.current_streak, "day")}.`,
      ctaLabel: "Mark done",
      target: { view: "today", scrollTo: `today-habit-${atRisk.habit_id}` },
      score: 88,
    };
  },
  ({ dashboardWeeklyReview, now }) => {
    if (now.getDay() !== 0 || now.getHours() < 12) return null;
    if (plannedWeekBlockCount(dashboardWeeklyReview) >= 5) return null;
    return {
      ruleKey: "sunday_plan_week",
      prompt: "It's Sunday — want to plan next week?",
      ctaLabel: "Plan week",
      target: { view: "planner", subview: "week" },
      score: 85,
    };
  },
  ({ dashboardWeeklyReview, now }) => {
    const isAfterMondayClose = now.getDay() > 1 || (now.getDay() === 1 && now.getHours() >= 20);
    if (!isAfterMondayClose || weeklyReviewIsComplete(dashboardWeeklyReview)) return null;
    return {
      ruleKey: "overdue_weekly_review",
      prompt: "Your weekly review from last week is still open.",
      ctaLabel: "Finish review",
      target: "review",
      score: 80,
    };
  },
  ({ todayDashboard }) => {
    const count = todayDashboard?.overdue_action_items.length ?? 0;
    if (!count) return null;
    return {
      ruleKey: "overdue_actions",
      prompt: `${plural(count, "action")} overdue — handle the top one?`,
      ctaLabel: "Open first",
      target: { view: "today", scrollTo: "today-action-items" },
      score: 75,
    };
  },
  ({ todayDashboard }) => {
    const reminders = (todayDashboard?.reminders_today ?? []).filter((reminder) => !["completed", "dismissed", "snoozed"].includes(reminder.status.toLowerCase()));
    if (!reminders.length) return null;
    return {
      ruleKey: "reminders_due_today",
      prompt: `You have ${plural(reminders.length, "reminder")} for today.`,
      ctaLabel: "Open reminders",
      target: "reminders",
      score: 70,
    };
  },
  ({ todayDashboard, now }) => {
    const blocks = activeBlocks(todayDashboard);
    if (!blocks.length || blocks.some((block) => ["in_progress", "completed"].includes(block.status.toLowerCase()))) return null;
    const earliest = blocks.find((block) => blockStart(block) > now);
    if (!earliest) return null;
    return {
      ruleKey: "today_schedule_unconfirmed",
      prompt: `You have ${plural(blocks.length, "block")} today. First up: "${earliest.title}" at ${formatTime(earliest.start_time)}.`,
      ctaLabel: "See today",
      target: { view: "planner", subview: "day", blockId: earliest.id },
      score: 65,
    };
  },
  ({ todayDashboard }) => {
    const count = todayDashboard?.pending_schedule_requests_due_soon.length ?? 0;
    if (!count) return null;
    return {
      ruleKey: "pending_schedule_requests",
      prompt: `${plural(count, "request")} waiting to be placed on the calendar.`,
      ctaLabel: "Process pending",
      target: { view: "planner", subview: "requests" },
      score: 60,
    };
  },
  ({ todayDashboard, now }) => {
    if (now.getDay() === 0 || (todayDashboard?.meals_today.length ?? 0) > 0) return null;
    return {
      ruleKey: "meal_plan_missing",
      prompt: "No meals planned for today.",
      ctaLabel: "Plan meals",
      target: "meals",
      score: 55,
    };
  },
  ({ todayDashboard, now }) => {
    const latest = latestGarminDate(todayDashboard);
    if (!latest || Number.isNaN(latest.getTime())) return null;
    const gapDays = (now.getTime() - latest.getTime()) / 86_400_000;
    if (gapDays <= 1) return null;
    return {
      ruleKey: "fitness_sync_pending",
      prompt: `Garmin hasn't synced since ${latest.toLocaleDateString(undefined, { month: "short", day: "numeric" })}.`,
      ctaLabel: "Sync now",
      target: "fitness",
      score: 50,
    };
  },
  ({ todayDashboard, now }) => {
    if (now.getHours() < 20 || todayDashboard?.daily_closeout) return null;
    return {
      ruleKey: "end_of_day_closeout",
      prompt: "Wrap your day in 1 minute.",
      ctaLabel: "Close out",
      target: { view: "today", scrollTo: "today-daily-closeout" },
      score: 45,
    };
  },
  () => ({
    ruleKey: "all_caught_up",
    prompt: "Nothing urgent right now. Capture something for later?",
    ctaLabel: "Quick capture",
    target: { view: "today", scrollTo: "today-quick-capture" },
    score: 10,
  }),
];

export function getNextActions(input: RuleInput) {
  return nextActionRules
    .map((rule, order) => ({ action: rule(input), order }))
    .filter((item): item is { action: NextAction; order: number } => item.action !== null)
    .sort((a, b) => b.action.score - a.action.score || a.order - b.order)
    .map((item) => item.action);
}

export function getNextAction(input: RuleInput) {
  return getNextActions(input)[0] ?? null;
}

export function nextActionDateKey(now: Date) {
  return localDateKey(now);
}
