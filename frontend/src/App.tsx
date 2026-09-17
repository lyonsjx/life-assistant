import { FormEvent, useEffect, useMemo, useState, type ReactNode } from "react";
import { friendlyErrorMessage } from "./errorHandling";
import { AlertTriangle, Bell, Bot, CalendarCheck, CalendarDays, CheckCircle2, Circle, Command, DollarSign, Dumbbell, FileText, Flame, Home, Inbox, Lightbulb, ListTodo, Loader2, LockKeyhole, MoreVertical, Plus, Search, Send, Settings, ShieldCheck, Utensils, X } from "lucide-react";

import {
  completeCoreAction,
  completeDashboardWeeklyReview,
  createCoreAction,
  createDailyCheckIn,
  createDailyCloseout,
  createHabit,
  createInboxItem,
  createScheduleRequest,
  createTask,
  createWeeklyReview,
  deleteGoogleCalendarEvent,
  dismissCoreReviewItem,
  findScheduleSlot,
  generateScheduleDay,
  generateScheduleWeek,
  generateDashboardWeeklyReviewSummary,
  getCurrentWeekHabitLogs,
  getCoreActions,
  getCoreReviewItems,
  getDailyBriefing,
  getDashboardWeeklyReview,
  getHabits,
  getInboxItems,
  getModuleSettings,
  getScheduleWeek,
  getSystemLog,
  getTasks,
  getTodayDashboard,
  getWeeklyReview,
  importGoogleBusyEvents,
  logHabitCompletion,
  markMealPlanEntryMade,
  placeScheduleSlot,
  resolveCoreReviewItem,
  rescheduleLiftingWorkout,
  searchGlobal,
  setupNextWeek,
  skipLiftingWorkout,
  skipCoreAction,
  syncGoogleCalendar,
  syncGoogleTimeBlock,
  updateDailyCheckIn,
  updateDailyCloseout,
  updateTimeBlock,
  updateInboxItem,
} from "./api";
import FitnessSection from "./FitnessSection";
import CalendarSettings from "./CalendarSettings";
import PlannerCalendarPage from "./PlannerCalendarPage";
import SettingsSection from "./SettingsSection";
import TrainingTodayPage from "./TrainingTodayPage";
import WorkoutLoggerPage from "./WorkoutLoggerPage";
import { consumeWorkoutLoggerResume, getActiveWorkoutLoggerId } from "./workoutLoggerSession";
import type {
  ActionItem,
  DashboardWeeklyReviewSummary,
  DailyAutopilotSummary,
  DailyBriefing,
  Habit,
  HabitLog,
  InboxItem,
  ModuleSetting,
  NewHabit,
  NewTask,
  Reminder,
  ReviewItem,
  ScheduleWeek,
  ScheduleSlotProposal,
  ScheduleSlotSearchRequest,
  SystemLog,
  Task,
  TimeBlock,
  TodayDashboardSummary,
  GlobalSearchResult,
  WeeklyReviewSetupSummary,
  WeeklyReviewSummary,
} from "./types";
import AuthGate from "./AuthGate";
import { AuthProvider, useAuth } from "./AuthContext";
import CommandPalette from "./CommandPalette";
import MobileNavigation from "./MobileNavigation";
import { InstallPrompt, OfflineBanner, UpdateAvailablePrompt } from "./PwaStatus";
import { CollapsibleSection, EmptyState, ErrorState, LoadingState, ModuleDisabledState } from "./components/ui";
import type { NextAction, NextActionTarget } from "./components/today/nextActionRules";
import {
  breadcrumbsForPath,
  isModuleRouteEnabled,
  pathForView as registryPathForView,
  ROUTES,
  routeForPath,
  routeForView,
  routesByGroup,
  viewForPath as registryViewForPath,
} from "./routes";
import type { AppView as View, MealsRouteView as MealsInitialView, RouteMeta } from "./routes";

const initialTask: NewTask = {
  title: "",
  description: "",
  status: "todo",
  priority: "medium",
  area: "",
  due_date: "",
};

const initialHabit: NewHabit = {
  name: "",
  description: "",
  frequency: "daily",
  area: "",
  is_active: true,
  unlocks_habit_id: null,
};

const initialWeeklyReview = {
  reflection: "",
  priorities_next_week: "",
};

const initialCheckInForm = {
  mood_score: "7",
  energy_score: "7",
  sleep_quality_score: "7",
  focus_text: "",
  notes: "",
};

const initialCloseoutForm = {
  went_well: "",
  blockers: "",
  carried_forward_notes: "",
};

const initialBlockEdit = {
  title: "",
  category: "",
  date: "",
  start_time: "",
  end_time: "",
  status: "scheduled",
  sync_to_google_calendar: false,
};

type SlotRecoveryContext = ScheduleSlotSearchRequest & {
  existingBlockId?: number | null;
};

type LiftingMoveFollowup = {
  workoutId: number;
  title: string;
  baseDate: string;
  start_time: string;
  end_time: string;
};

function minutesFromTimeValue(value?: string | null) {
  if (!value) return 0;
  const [hours = "0", minutes = "0"] = value.slice(0, 5).split(":");
  return Number(hours) * 60 + Number(minutes);
}

function minutesBetweenTimes(start?: string | null, end?: string | null, fallback = 30) {
  const difference = minutesFromTimeValue(end) - minutesFromTimeValue(start);
  return difference > 0 ? difference : fallback;
}

function isOverlapRecoveryMessage(message: string) {
  const lower = message.toLowerCase();
  return lower.includes("already has") || lower.includes("already taken") || lower.includes("overlaps with");
}

function slotRecoveryFromBlock(block: TimeBlock, form = initialBlockEdit): SlotRecoveryContext {
  const date = form.date || block.date;
  const category = form.category.trim() || block.category || "general";
  return {
    existingBlockId: block.id,
    title: form.title.trim() || block.title,
    estimated_minutes: minutesBetweenTimes(form.start_time || block.start_time, form.end_time || block.end_time, block.estimated_minutes || 30),
    requested_category: category,
    rigidity: block.rigidity || "flexible",
    earliest_date: date,
    latest_date: date,
    preferred_window: "any",
    source_module: "planner",
    source_object_type: block.source_type,
    source_object_id: block.source_id,
    priority: block.priority || "medium",
  };
}

const priorityClass: Record<string, string> = {
  low: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  medium: "bg-amber-50 text-amber-700 ring-amber-200",
  high: "bg-rose-50 text-rose-700 ring-rose-200",
};

const technicalReviewModules = new Set([
  "assistant",
  "auth",
  "backup",
  "backups",
  "calendar",
  "deployment",
  "finance",
  "garmin",
  "google_calendar",
  "insights",
  "reminders",
  "security",
  "settings",
  "system",
]);
const technicalReminderModules = new Set(["assistant", "auth", "backup", "backups", "calendar", "deployment", "finance", "garmin", "insights", "reminders", "security", "settings", "system"]);
const todayReviewModules = new Set(["fitness", "housework", "meals", "planner", "scheduling"]);

function isTodayFacingReviewItem(item: ReviewItem) {
  const module = item.source_module.toLowerCase();
  if (technicalReviewModules.has(module)) return false;
  return todayReviewModules.has(module);
}

function isTodayFacingReminder(reminder: Reminder) {
  const module = reminder.source_module.toLowerCase();
  if (technicalReminderModules.has(module)) return false;
  const title = reminder.title.toLowerCase();
  return !["failed", "stale", "error", "auth", "token", "sync"].some((word) => title.includes(word));
}

function tuckedCountText(count: number) {
  if (count <= 0) return "No wall of alerts.";
  if (count <= 3) return `${count} more parked`;
  return "More parked safely";
}

function formatDate(value: string | null) {
  if (!value) {
    return "No due date";
  }

  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
  }).format(new Date(`${value}T00:00:00`));
}

function formatDateTime(value: string) {
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(new Date(value));
}

function formatTime(value: string | null) {
  return value ? value.slice(0, 5) : "";
}

function summaryValue(summary: Record<string, unknown> | null | undefined, key: string, fallback = "0") {
  const value = summary?.[key];
  return value === null || value === undefined || value === "" ? fallback : String(value);
}

function textValue(value: unknown, fallback = "Not set") {
  if (value === null || value === undefined || value === "") return fallback;
  return String(value);
}

function numberValue(value: unknown) {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function parseWorkoutLoggerId(pathname: string) {
  const match = pathname.match(/\/fitness\/workouts\/(\d+)\/log/);
  return match?.[1] ? Number(match[1]) : null;
}

type HeaderMetricItem = {
  label: string;
  value: string | number;
  helper: string;
  onClick: () => void;
};

function shouldShowPhoneHeaderMetric(value: string | number) {
  if (typeof value === "number") return value !== 0;
  const trimmed = value.trim();
  if (trimmed === "0") return false;
  const ratio = trimmed.match(/^0\s*\/\s*\d+$/);
  return !ratio;
}

const structuralTodayBlockCategories = new Set(["sleep", "rest", "routine"]);
const structuralTodayBlockTitles = new Set(["sleep", "am routine", "pm routine", "morning routine", "wind down", "wake up"]);

function isStructuralTodayBlock(block: TimeBlock) {
  const category = block.category.trim().toLowerCase();
  const title = block.title.trim().toLowerCase().replace(/\s+/g, " ");
  return structuralTodayBlockCategories.has(category) || structuralTodayBlockTitles.has(title);
}

function isActiveScheduleStatus(status: string | null | undefined) {
  return !["completed", "skipped", "cancelled", "archived"].includes((status ?? "").toLowerCase());
}

function isMealPlanEntryBlock(block: TimeBlock) {
  return block.source_type === "meal_plan_entry";
}

function moneyValue(value: unknown) {
  const amount = numberValue(value);
  return amount === null
    ? null
    : new Intl.NumberFormat(undefined, { style: "currency", currency: "CAD", maximumFractionDigits: 0 }).format(amount);
}

function financeNudgeTitle(item: Record<string, unknown>) {
  const type = textValue(item.type, "finance");
  if (type === "upcoming_bill") return `${textValue(item.name, "Bill")} is coming up`;
  if (type === "failed_import") return `${textValue(item.name, "Finance import")} needs a retry`;
  if (type === "latest_import") return `${textValue(item.account, "Finance")} was updated`;
  if (type === "transactions_needing_review") return `${textValue(item.count, "Some")} transaction${Number(item.count ?? 0) === 1 ? "" : "s"} need review`;
  if (type === "amex_due_date") return "Amex due date is on deck";
  return type.replace(/_/g, " ");
}

function financeNudgeDetail(item: Record<string, unknown>) {
  const type = textValue(item.type, "finance");
  if (type === "upcoming_bill") {
    const amount = moneyValue(item.amount);
    return [amount, item.due_date ? `due ${formatDate(String(item.due_date))}` : null, item.autopay ? "autopay" : null].filter(Boolean).join(" · ") || "Upcoming bill";
  }
  if (type === "failed_import") return textValue(item.error, "Upload/import needs a look");
  if (type === "latest_import") return item.finished_at ? `Imported ${formatDateTime(String(item.finished_at))}` : "Latest successful import";
  if (type === "transactions_needing_review") return "Open Finance when you have review time.";
  if (type === "amex_due_date") {
    const balance = moneyValue(item.balance);
    return [balance, item.due_date ? `due ${formatDate(String(item.due_date))}` : null].filter(Boolean).join(" · ") || "Statement reminder";
  }
  return "Finance nudge";
}

function workoutTitle(item: Record<string, unknown>) {
  return textValue(item.title, "Workout");
}

function workoutDetail(item: Record<string, unknown>) {
  const type = textValue(item.type, "workout");
  const status = textValue(item.status, "planned");
  const distance = item.planned_distance ? `${textValue(item.planned_distance)} ${textValue(item.planned_distance_unit, "")}`.trim() : null;
  const duration = item.planned_duration_minutes ? `${textValue(item.planned_duration_minutes)} min` : null;
  const intensity = item.planned_intensity ? textValue(item.planned_intensity) : null;
  const focus = item.focus ? textValue(item.focus) : null;
  return [type, distance ?? duration ?? focus, intensity, status].filter(Boolean).join(" · ");
}

function formatDateKey(value = new Date()) {
  const localDate = new Date(value.getTime() - value.getTimezoneOffset() * 60_000);
  return localDate.toISOString().slice(0, 10);
}

function getWeekDays(anchorDate = new Date()) {
  const monday = new Date(anchorDate);
  const dayOffset = (anchorDate.getDay() + 6) % 7;
  monday.setDate(anchorDate.getDate() - dayOffset);

  return Array.from({ length: 7 }, (_, index) => {
    const date = new Date(monday);
    date.setDate(monday.getDate() + index);
    return {
      key: formatDateKey(date),
      label: new Intl.DateTimeFormat(undefined, { weekday: "short" }).format(date),
      day: new Intl.DateTimeFormat(undefined, { day: "numeric" }).format(date),
    };
  });
}

type TodayLoadPhase = "initial" | "deferred";
type TodayLoadTiming = {
  endpoint: string;
  phase: TodayLoadPhase;
  started_at_ms: number;
  ended_at_ms: number;
  ms: number;
  ok: boolean;
};

function isTodayLoadMeasurementEnabled() {
  try {
    const params = new URLSearchParams(window.location.search);
    return params.get("measureTodayLoad") === "1" || window.localStorage.getItem("lifeAssistant.measureTodayLoad") === "1";
  } catch {
    return false;
  }
}

function recordTodayLoadTiming(entry: TodayLoadTiming) {
  if (!isTodayLoadMeasurementEnabled()) return;
  const target = window as Window & { __lifeAssistantTodayTimings?: TodayLoadTiming[] };
  target.__lifeAssistantTodayTimings = [...(target.__lifeAssistantTodayTimings ?? []), entry];
  console.info("life-assistant:today-load", entry);
}

async function timedTodayLoad<T>(endpoint: string, phase: TodayLoadPhase, callback: () => Promise<T>): Promise<T> {
  const shouldMeasure = isTodayLoadMeasurementEnabled();
  const startedAt = shouldMeasure ? performance.now() : 0;
  try {
    const result = await callback();
    if (shouldMeasure) {
      const endedAt = performance.now();
      recordTodayLoadTiming({
        endpoint,
        phase,
        started_at_ms: Math.round(startedAt * 10) / 10,
        ended_at_ms: Math.round(endedAt * 10) / 10,
        ms: Math.round((endedAt - startedAt) * 10) / 10,
        ok: true,
      });
    }
    return result;
  } catch (error) {
    if (shouldMeasure) {
      const endedAt = performance.now();
      recordTodayLoadTiming({
        endpoint,
        phase,
        started_at_ms: Math.round(startedAt * 10) / 10,
        ended_at_ms: Math.round(endedAt * 10) / 10,
        ms: Math.round((endedAt - startedAt) * 10) / 10,
        ok: false,
      });
    }
    throw error;
  }
}

function scheduleIdleWork(callback: () => void) {
  const requestIdle = (window as Window & { requestIdleCallback?: (cb: () => void, options?: { timeout: number }) => number }).requestIdleCallback;
  if (requestIdle) {
    requestIdle(callback, { timeout: 1200 });
    return;
  }
  window.setTimeout(callback, 250);
}

function isInboxItemProcessed(item: InboxItem) {
  const status = item.status.toLowerCase();
  return status === "processed" || status === "done" || Boolean(item.processed_at);
}

function viewFromPath(pathname: string): { view: View; mealsView?: MealsInitialView } {
  return registryViewForPath(pathname);
}

function pathForView(view: View, mealsView?: MealsInitialView) {
  return registryPathForView(view, mealsView);
}

function AppContent() {
  const auth = useAuth();
  const initialRoute = viewFromPath(window.location.pathname);
  const [activeView, setActiveView] = useState<View>(initialRoute.view);
  const [mealsInitialView, setMealsInitialView] = useState<MealsInitialView>(initialRoute.mealsView ?? "dashboard");
  const [tasks, setTasks] = useState<Task[]>([]);
  const [inboxItems, setInboxItems] = useState<InboxItem[]>([]);
  const [habits, setHabits] = useState<Habit[]>([]);
  const [habitLogs, setHabitLogs] = useState<HabitLog[]>([]);
  const [weeklyReview, setWeeklyReview] = useState<WeeklyReviewSummary | null>(null);
  const [todayDashboard, setTodayDashboard] = useState<TodayDashboardSummary | null>(null);
  const [dashboardWeeklyReview, setDashboardWeeklyReview] = useState<DashboardWeeklyReviewSummary | null>(null);
  const [setupSummary, setSetupSummary] = useState<WeeklyReviewSetupSummary | null>(null);
  const [scheduleWeek, setScheduleWeek] = useState<ScheduleWeek | null>(null);
  const [coreActions, setCoreActions] = useState<ActionItem[]>([]);
  const [coreReviewItems, setCoreReviewItems] = useState<ReviewItem[]>([]);
  const [coreSystemLogs, setCoreSystemLogs] = useState<SystemLog[]>([]);
  const [moduleSettings, setModuleSettings] = useState<ModuleSetting[]>([]);
  const [editingBlock, setEditingBlock] = useState<TimeBlock | null>(null);
  const [blockEditForm, setBlockEditForm] = useState(initialBlockEdit);
  const [taskForm, setTaskForm] = useState<NewTask>(initialTask);
  const [habitForm, setHabitForm] = useState<NewHabit>(initialHabit);
  const [weeklyReviewForm, setWeeklyReviewForm] = useState(initialWeeklyReview);
  const [checkInForm, setCheckInForm] = useState(initialCheckInForm);
  const [closeoutForm, setCloseoutForm] = useState(initialCloseoutForm);
  const [capture, setCapture] = useState("");
  const [captureType, setCaptureType] = useState("note");
  const [captureRecurrence, setCaptureRecurrence] = useState("none");
  const [isLoading, setIsLoading] = useState(true);
  const [isSavingTask, setIsSavingTask] = useState(false);
  const [isSavingHabit, setIsSavingHabit] = useState(false);
  const [isSavingWeeklyReview, setIsSavingWeeklyReview] = useState(false);
  const [isSavingCheckIn, setIsSavingCheckIn] = useState(false);
  const [isSavingCloseout, setIsSavingCloseout] = useState(false);
  const [isSettingUpWeek, setIsSettingUpWeek] = useState(false);
  const [isGeneratingWeek, setIsGeneratingWeek] = useState(false);
  const [isGeneratingDay, setIsGeneratingDay] = useState(false);
  const [isRefreshingBriefing, setIsRefreshingBriefing] = useState(false);
  const [isSavingBlock, setIsSavingBlock] = useState(false);
  const [isCapturing, setIsCapturing] = useState(false);
  const [isCommandPaletteOpen, setIsCommandPaletteOpen] = useState(false);
  const [isMobileMoreOpen, setIsMobileMoreOpen] = useState(false);
  const [processingItemId, setProcessingItemId] = useState<number | null>(null);
  const [loggingHabitId, setLoggingHabitId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [slotRecoveryContext, setSlotRecoveryContext] = useState<SlotRecoveryContext | null>(null);
  const [liftingMoveFollowup, setLiftingMoveFollowup] = useState<LiftingMoveFollowup | null>(null);

  const todayKey = formatDateKey();
  const weekDays = useMemo(() => getWeekDays(), []);
  const [plannerWeekStart, setPlannerWeekStart] = useState(() => getWeekDays()[0].key);
  const plannerWeekDays = useMemo(() => getWeekDays(new Date(`${plannerWeekStart}T00:00:00`)), [plannerWeekStart]);
  const enabledModuleKeys = useMemo(() => {
    const configuredKeys = new Set(moduleSettings.map((module) => module.module_key));
    const enabledKeys = new Set(moduleSettings.filter((module) => module.enabled).map((module) => module.module_key));
    for (const route of ROUTES) {
      if (route.moduleKey && !configuredKeys.has(route.moduleKey)) {
        enabledKeys.add(route.moduleKey);
      }
    }
    return enabledKeys;
  }, [moduleSettings]);
  const activeRoute = routeForPath(window.location.pathname) ?? routeForView(activeView, mealsInitialView);
  const activeBreadcrumbs = breadcrumbsForPath(window.location.pathname);
  const desktopNavGroups = useMemo(
    () => routesByGroup((route) => Boolean(route.showInDesktopNav) && isModuleRouteEnabled(route, enabledModuleKeys)),
    [enabledModuleKeys],
  );

  function navigate(view: string, options?: { mealsView?: MealsInitialView }) {
    const nextView = view as View;
    if (options?.mealsView) setMealsInitialView(options.mealsView);
    if (nextView === "meals" && !options?.mealsView) setMealsInitialView("dashboard");
    setActiveView(nextView);
    const nextPath = pathForView(nextView, options?.mealsView);
    if (window.location.pathname !== nextPath) {
      window.history.pushState({}, "", nextPath);
    }
  }

  function openWorkoutLogger(workoutId: number) {
    setActiveView("workout_logger");
    setIsMobileMoreOpen(false);
    const nextPath = `/fitness/workouts/${workoutId}/log`;
    if (window.location.pathname !== nextPath) {
      window.history.pushState({}, "", nextPath);
    }
  }

  function openTodayScrollTarget(scrollTo: string) {
    const sectionByTarget: Record<string, string> = {
      "today-daily-check-in": "daily-check-in",
      "today-action-items": "review-overflow",
      "today-quick-capture": "quick-capture",
      "today-daily-closeout": "daily-closeout",
      "today-habits": "habit-checkoffs",
    };
    const storageKey = scrollTo.startsWith("today-habit-") ? "habit-checkoffs" : sectionByTarget[scrollTo];
    window.setTimeout(() => {
      window.dispatchEvent(
        new CustomEvent("lifeAssistant:openTodaySection", {
          detail: { storageKey, id: scrollTo, scrollTo },
        }),
      );
    }, 50);
  }

  function handleNextActionTarget(target: NextActionTarget, _action: NextAction) {
    const resolved = typeof target === "string" ? { view: target } : target;
    if (resolved.view === "meals" && resolved.subview) {
      navigate("meals", { mealsView: resolved.subview as MealsInitialView });
    } else {
      navigate(resolved.view);
    }
    if (resolved.view === "today" && resolved.scrollTo) {
      openTodayScrollTarget(resolved.scrollTo);
    }
  }

  useEffect(() => {
    function handlePopState() {
      const next = viewFromPath(window.location.pathname);
      setActiveView(next.view);
      setMealsInitialView(next.mealsView ?? "dashboard");
      setIsMobileMoreOpen(false);
    }

    window.addEventListener("popstate", handlePopState);
    return () => window.removeEventListener("popstate", handlePopState);
  }, []);

  useEffect(() => {
    if (auth.isLoading || !auth.isAuthenticated || activeView === "workout_logger") return;
    const workoutId = consumeWorkoutLoggerResume();
    if (!workoutId || getActiveWorkoutLoggerId() !== workoutId) return;
    const resumePath = `/fitness/workouts/${workoutId}/log`;
    setActiveView("workout_logger");
    if (window.location.pathname !== resumePath) {
      window.history.replaceState({}, "", resumePath);
    }
  }, [activeView, auth.isAuthenticated, auth.isLoading]);

  useEffect(() => {
    function handleCommandShortcut(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setIsCommandPaletteOpen(true);
      }
    }

    window.addEventListener("keydown", handleCommandShortcut);
    return () => window.removeEventListener("keydown", handleCommandShortcut);
  }, []);

  useEffect(() => {
    if (!notice) return;
    const timeout = window.setTimeout(() => setNotice(null), 6000);
    return () => window.clearTimeout(timeout);
  }, [notice]);

  function showNotice(message: string) {
    setError(null);
    setSlotRecoveryContext(null);
    setNotice(message);
  }

  async function loadData() {
    setIsLoading(true);
    setError(null);
    setSlotRecoveryContext(null);

    try {
      const [todaySummary, modules] = await Promise.all([
        timedTodayLoad("getTodayDashboard", "initial", () => getTodayDashboard(todayKey)),
        timedTodayLoad("getModuleSettings", "initial", () => getModuleSettings()),
      ]);
      setTodayDashboard(todaySummary);
      setModuleSettings(modules);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to load your workspace"));
    } finally {
      setIsLoading(false);
    }
  }

  async function loadDeferredTodayData() {
    try {
      const [
        reviewSummary,
        dashboardReviewSummary,
        scheduleSummary,
        actions,
        reviewItems,
        systemLogs,
      ] = await Promise.all([
        timedTodayLoad("getWeeklyReview", "deferred", () => getWeeklyReview()),
        timedTodayLoad("getDashboardWeeklyReview", "deferred", () => getDashboardWeeklyReview(weekDays[0].key)),
        timedTodayLoad("getScheduleWeek", "deferred", () => getScheduleWeek(weekDays[0].key)),
        timedTodayLoad("getCoreActions", "deferred", () => getCoreActions({ status_filter: "suggested" })),
        timedTodayLoad("getCoreReviewItems", "deferred", () => getCoreReviewItems({ status_filter: "open" })),
        timedTodayLoad("getSystemLog", "deferred", () => getSystemLog({ level: "error", limit: 10 })),
      ]);
      setWeeklyReview(reviewSummary);
      setDashboardWeeklyReview(dashboardReviewSummary);
      setScheduleWeek(scheduleSummary);
      setCoreActions(actions);
      setCoreReviewItems(reviewItems);
      setCoreSystemLogs(systemLogs);
      setWeeklyReviewForm({
        reflection: dashboardReviewSummary.existing_weekly_review?.reflection ?? reviewSummary.latest_review?.reflection ?? "",
        priorities_next_week:
          dashboardReviewSummary.existing_weekly_review?.priorities_next_week ?? reviewSummary.latest_review?.priorities_next_week ?? "",
      });
    } catch (caught) {
      if (activeView !== "today") {
        setError(friendlyErrorMessage(caught, "Unable to load supporting workspace data"));
      }
    }
  }

  async function refreshDailyBriefing() {
    setIsRefreshingBriefing(true);
    setError(null);
    try {
      const briefing = await getDailyBriefing(todayKey, true);
      setTodayDashboard((current) => (current ? { ...current, daily_briefing: briefing } : current));
      showNotice("Daily briefing refreshed.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to refresh the daily briefing"));
    } finally {
      setIsRefreshingBriefing(false);
    }
  }

  useEffect(() => {
    void loadData();
  }, []);

  useEffect(() => {
    if (activeView !== "planner") {
      return;
    }

    let isMounted = true;
    setError(null);
    getScheduleWeek(plannerWeekStart)
      .then((week) => {
        if (isMounted) {
          setScheduleWeek(week);
          setEditingBlock(null);
        }
      })
      .catch((caught) => {
        if (isMounted) {
          setError(friendlyErrorMessage(caught, "Unable to load planner week"));
        }
      });

    return () => {
      isMounted = false;
    };
  }, [activeView, plannerWeekStart]);

  const openTaskCount = useMemo(
    () => tasks.filter((task) => task.status.toLowerCase() !== "completed").length,
    [tasks],
  );

  const unprocessedInboxItems = useMemo(
    () => inboxItems.filter((item) => !isInboxItemProcessed(item)),
    [inboxItems],
  );

  const habitLogLookup = useMemo(() => {
    const lookup = new Map<string, HabitLog>();
    for (const log of habitLogs) {
      lookup.set(`${log.habit_id}:${log.log_date}`, log);
    }
    return lookup;
  }, [habitLogs]);

  const todayHabitCount = useMemo(
    () => habits.filter((habit) => habitLogLookup.get(`${habit.id}:${todayKey}`)?.completed).length,
    [habitLogLookup, habits, todayKey],
  );
  const habitStreaks = todayDashboard?.habit_streaks ?? [];
  const habitStreakById = useMemo(() => new Map(habitStreaks.map((streak) => [streak.habit_id, streak])), [habitStreaks]);
  const visibleHabitStreaks = useMemo(
    () => [...habitStreaks].filter((streak) => streak.current_streak >= 2).sort((a, b) => b.current_streak - a.current_streak || a.habit_name.localeCompare(b.habit_name)),
    [habitStreaks],
  );
  const atRiskHabitStreaks = useMemo(() => visibleHabitStreaks.filter((streak) => streak.at_risk), [visibleHabitStreaks]);

  const activeTodayBlocks = useMemo(
    () => (todayDashboard?.today_time_blocks ?? []).filter((block) => isActiveScheduleStatus(block.status)),
    [todayDashboard],
  );

  const nextTodayBlock = activeTodayBlocks[0] ?? null;
  const criticalSystemIssueCount = todayDashboard?.system_health_summary.open_critical_review_items ?? 0;
  const todayFacingReviewItems = useMemo(
    () => (todayDashboard?.open_review_items ?? []).filter(isTodayFacingReviewItem),
    [todayDashboard],
  );
  const urgentTodayReviewItems = useMemo(() => todayFacingReviewItems.slice(0, 3), [todayFacingReviewItems]);
  const parkedReviewCount = Math.max(0, (todayDashboard?.open_review_items.length ?? 0) - todayFacingReviewItems.length);
  const visibleReminderNudges = useMemo(() => {
    const byId = new Map<number, Reminder>();
    for (const reminder of todayDashboard?.reminders_today ?? []) {
      if (reminder.status === "snoozed") continue;
      if (!isTodayFacingReminder(reminder)) continue;
      byId.set(reminder.id, reminder);
    }
    for (const reminder of todayDashboard?.overdue_reminders ?? []) {
      if (reminder.status === "snoozed" || byId.has(reminder.id)) continue;
      if (!isTodayFacingReminder(reminder)) continue;
      byId.set(reminder.id, reminder);
    }
    return Array.from(byId.values()).slice(0, 3);
  }, [todayDashboard]);
  const totalReminderNudges = useMemo(() => {
    const ids = new Set<number>();
    for (const reminder of [...(todayDashboard?.overdue_reminders ?? []), ...(todayDashboard?.reminders_today ?? [])]) {
      if (reminder.status !== "snoozed" && isTodayFacingReminder(reminder)) ids.add(reminder.id);
    }
    return ids.size;
  }, [todayDashboard]);
  const tuckedAwayReminderCount = Math.max(0, totalReminderNudges - visibleReminderNudges.length);
  const activeTodayConflictCount = todayDashboard?.conflicts_for_today.length ?? 0;
  const todayScheduleSummary = activeTodayBlocks.length
    ? `${activeTodayBlocks.length} block${activeTodayBlocks.length === 1 ? "" : "s"} left · next: ${nextTodayBlock?.title ?? "open space"}`
    : "No blocks yet · Plan Today can build the path";
  const todayReviewSummary = urgentTodayReviewItems.length
    ? `${urgentTodayReviewItems.length} personal item${urgentTodayReviewItems.length === 1 ? "" : "s"} to decide`
    : parkedReviewCount
      ? `${parkedReviewCount} parked for later`
      : "No personal review item is asking for attention";
  const todayReminderSummary = visibleReminderNudges.length
    ? `${visibleReminderNudges.length} nudge${visibleReminderNudges.length === 1 ? "" : "s"} shown · ${tuckedCountText(tuckedAwayReminderCount)}`
    : "No high-priority reminders right now";
  const autopilotSummary = todayDashboard?.daily_autopilot
    ? `${todayDashboard.daily_autopilot.handled_today.length} handled · ${todayDashboard.daily_autopilot.queued_or_pending.length} queued · ${todayDashboard.daily_autopilot.needs_user_action.length} need you`
    : "Routine status appears after Today loads";
  const nextFitnessText = todayDashboard?.next_fitness_block
    ? `${todayDashboard.next_fitness_block.title} is on deck`
    : (todayDashboard?.fitness_today.length ?? 0) > 0
      ? "Workout is planned; Planner is finding the slot"
      : "No workout on deck";
  const todayLiftToStart = useMemo(() => {
    for (const block of activeTodayBlocks) {
      const id = numberValue(block.source_id);
      if (id !== null && block.source_type === "LiftingWorkout") {
        return { id, title: block.title };
      }
    }
    for (const item of todayDashboard?.fitness_today ?? []) {
      const id = numberValue(item.id);
      const type = textValue(item.type, "").toLowerCase();
      const status = textValue(item.status, "planned").toLowerCase();
      if (id !== null && type === "lift" && isActiveScheduleStatus(status)) {
        return { id, title: workoutTitle(item) };
      }
    }
    return null;
  }, [activeTodayBlocks, todayDashboard]);
  const latestStepsRecord = todayDashboard?.garmin_summary?.latest_steps as Record<string, unknown> | null | undefined;
  const latestStepsText = typeof latestStepsRecord?.steps === "number" ? `${latestStepsRecord.steps.toLocaleString()} steps latest` : "Steps appear after Garmin sync";
  const latestVo2Record = todayDashboard?.garmin_summary?.latest_vo2_max as Record<string, unknown> | null | undefined;
  const latestVo2Text = typeof latestVo2Record?.vo2_max === "number" ? `${latestVo2Record.vo2_max} VO2 max` : "VO2 max appears when Garmin has it";
  const latestSleepRecord = todayDashboard?.garmin_summary?.latest_sleep as Record<string, unknown> | null | undefined;
  const sleepSeconds = numberValue(latestSleepRecord?.duration_seconds);
  const latestSleepText = sleepSeconds ? `${Math.round(sleepSeconds / 360) / 10}h sleep latest` : "Sleep appears after Garmin sync";

  const upcomingBlocks = useMemo(() => {
    const blocks = scheduleWeek?.days.flatMap((day) => day.time_blocks) ?? [];
    return blocks
      .filter((block) => block.date >= todayKey && isActiveScheduleStatus(block.status))
      .sort((a, b) => `${a.date} ${a.start_time}`.localeCompare(`${b.date} ${b.start_time}`))
      .slice(0, 5);
  }, [scheduleWeek, todayKey]);

  const failedImportOrSyncLogs = useMemo(
    () => coreSystemLogs.filter((log) => ["finance", "calendar"].includes(log.module)).slice(0, 4),
    [coreSystemLogs],
  );
  const moduleCardsSummary = `${todayDashboard?.meals_today.length ?? 0} meals · ${todayDashboard?.housework_today.length ?? 0} housework · ${todayDashboard?.finance_reminders.length ?? 0} finance · ${nextFitnessText}`;
  const systemSignalsSummary = criticalSystemIssueCount
    ? `${criticalSystemIssueCount} technical item${criticalSystemIssueCount === 1 ? "" : "s"} parked in System`
    : failedImportOrSyncLogs.length
      ? `${failedImportOrSyncLogs.length} sync/import note${failedImportOrSyncLogs.length === 1 ? "" : "s"} tucked away`
      : "System quiet";

  function isModuleEnabled(moduleKey: string) {
    const module = moduleSettings.find((item) => item.module_key === moduleKey);
    return module ? module.enabled : true;
  }

  function navCount(route: RouteMeta) {
    if (route.key === "inbox") return unprocessedInboxItems.length;
    if (route.key === "reminders") return visibleReminderNudges.length;
    if (route.key === "insights") return todayDashboard?.top_insights.length ?? 0;
    if (route.key === "settings") return todayDashboard?.setup_warnings.length ?? 0;
    if (route.key === "system") return criticalSystemIssueCount;
    return 0;
  }

  function isHabitCompleted(habitId: number, dateKey: string) {
    return habitLogLookup.get(`${habitId}:${dateKey}`)?.completed ?? false;
  }

  function storeHabitLog(updated: HabitLog) {
    setHabitLogs((current) => {
      const hasLog = current.some((log) => log.habit_id === updated.habit_id && log.log_date === updated.log_date);
      return hasLog
        ? current.map((log) => (log.habit_id === updated.habit_id && log.log_date === updated.log_date ? updated : log))
        : [updated, ...current];
    });
  }

  function updateScheduleBlock(updated: TimeBlock) {
    setScheduleWeek((current) =>
      current
        ? {
            ...current,
            days: current.days.map((day) => ({
              ...day,
              time_blocks:
                day.date === updated.date
                  ? (
                      day.time_blocks.some((block) => block.id === updated.id)
                        ? day.time_blocks.map((block) => (block.id === updated.id ? updated : block))
                        : [...day.time_blocks, updated]
                    ).sort((a, b) => a.start_time.localeCompare(b.start_time))
                  : day.time_blocks.filter((block) => block.id !== updated.id),
            })),
          }
        : current,
    );
  }

  function beginEditBlock(block: TimeBlock) {
    setEditingBlock(block);
    setBlockEditForm({
      title: block.title,
      category: block.category,
      date: block.date,
      start_time: formatTime(block.start_time),
      end_time: formatTime(block.end_time),
      status: block.status,
      sync_to_google_calendar: block.sync_to_google_calendar,
    });
  }

  function movePlannerWeek(dayOffset: number) {
    const nextDate = new Date(`${plannerWeekStart}T00:00:00`);
    nextDate.setDate(nextDate.getDate() + dayOffset);
    setPlannerWeekStart(getWeekDays(nextDate)[0].key);
    setEditingBlock(null);
  }

  function returnPlannerToToday() {
    setPlannerWeekStart(getWeekDays()[0].key);
    setEditingBlock(null);
  }

  async function handleCaptureSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    const content = capture.trim();
    if (!content) {
      setError("Capture text is required.");
      return;
    }

    setIsCapturing(true);
    setError(null);

    try {
      if (captureType === "action") {
        const created = await createCoreAction({
          title: content,
          description: null,
          source_module: "today",
          source_object_type: "quick_capture",
          source_object_id: null,
          status: "suggested",
          priority: "medium",
          estimated_minutes: null,
          due_date: todayKey,
          preferred_time_of_day: null,
          recurrence_rule: captureRecurrence === "none" ? null : captureRecurrence,
        });
        setCoreActions((current) => [created, ...current]);
        setCapture("");
        setCaptureRecurrence("none");
        showNotice(captureRecurrence === "none" ? "Captured. It is on today’s short list." : "Captured as a recurring action. The next copy appears after you finish or skip this one.");
        return;
      }
      if (captureType === "schedule") {
        await createScheduleRequest({
          title: content,
          description: null,
          source_module: "today",
          source_object_type: "quick_capture",
          source_object_id: null,
          requested_category: "admin",
          estimated_minutes: 30,
          priority: "medium",
          rigidity: "flexible",
          earliest_date: todayKey,
          latest_date: null,
          preferred_days: null,
          preferred_time_of_day: "afternoon",
          avoid_before_time: null,
          avoid_after_time: null,
          recurrence_rule: null,
          status: "pending",
          notes: null,
        });
        setCapture("");
        setCaptureRecurrence("none");
        showNotice("Captured as a schedule request. The Planner can place it when requests are processed.");
        return;
      }
      const created = await createInboxItem({
        content,
        item_type: captureType,
        status: "unprocessed",
      });
      setInboxItems((current) => [created, ...current]);
      setCapture("");
      setCaptureRecurrence("none");
      showNotice("Captured to the inbox.");
    } catch (caught) {
      setNotice(null);
      setError(friendlyErrorMessage(caught, "Unable to capture inbox item"));
    } finally {
      setIsCapturing(false);
    }
  }

  async function handleMarkProcessed(itemId: number) {
    setProcessingItemId(itemId);
    setError(null);

    try {
      const updated = await updateInboxItem(itemId, { status: "processed" });
      setInboxItems((current) => current.map((item) => (item.id === itemId ? updated : item)));
      showNotice("Inbox item marked processed.");
    } catch (caught) {
      setNotice(null);
      setError(friendlyErrorMessage(caught, "Unable to mark item as processed"));
    } finally {
      setProcessingItemId(null);
    }
  }

  async function handleTaskSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (!taskForm.title.trim()) {
      setError("Task title is required.");
      return;
    }

    setIsSavingTask(true);
    setError(null);

    try {
      const created = await createTask({
        ...taskForm,
        title: taskForm.title.trim(),
        description: taskForm.description?.trim() || null,
        area: taskForm.area?.trim() || null,
        due_date: taskForm.due_date || null,
      });
      setTasks((current) => [created, ...current]);
      setTaskForm(initialTask);
      showNotice("Task created.");
    } catch (caught) {
      setNotice(null);
      setError(friendlyErrorMessage(caught, "Unable to create task"));
    } finally {
      setIsSavingTask(false);
    }
  }

  async function handleHabitSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (!habitForm.name.trim()) {
      setError("Habit name is required.");
      return;
    }

    setIsSavingHabit(true);
    setError(null);

    try {
      const created = await createHabit({
        ...habitForm,
        name: habitForm.name.trim(),
        description: habitForm.description?.trim() || null,
        area: habitForm.area?.trim() || null,
        frequency: habitForm.frequency || "daily",
        is_active: true,
        unlocks_habit_id: habitForm.unlocks_habit_id ?? null,
      });
      setHabits((current) => [created, ...current]);
      setHabitForm(initialHabit);
      showNotice("Habit created.");
    } catch (caught) {
      setNotice(null);
      setError(friendlyErrorMessage(caught, "Unable to create habit"));
    } finally {
      setIsSavingHabit(false);
    }
  }

  async function handleLogHabit(habitId: number, logDate = todayKey) {
    const completed = !isHabitCompleted(habitId, logDate);
    setLoggingHabitId(habitId);
    setError(null);

    try {
      const updated = await logHabitCompletion(habitId, {
        log_date: logDate,
        completed,
      });
      storeHabitLog(updated);
      if (logDate === todayKey) {
        setTodayDashboard(await getTodayDashboard(todayKey));
      }
      showNotice(completed ? "Habit checked off. Nice." : "Habit checkoff removed.");
    } catch (caught) {
      setNotice(null);
      setError(friendlyErrorMessage(caught, "Unable to log habit"));
    } finally {
      setLoggingHabitId(null);
    }
  }

  async function handleWeeklyReviewSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSavingWeeklyReview(true);
    setError(null);

    try {
      const saved = await createWeeklyReview({
        week_start: weeklyReview?.week_start,
        reflection: weeklyReviewForm.reflection.trim(),
        priorities_next_week: weeklyReviewForm.priorities_next_week.trim(),
      });
      setWeeklyReview((current) => (current ? { ...current, latest_review: saved } : current));
      showNotice("Weekly review saved.");
    } catch (caught) {
      setNotice(null);
      setError(friendlyErrorMessage(caught, "Unable to save weekly review"));
    } finally {
      setIsSavingWeeklyReview(false);
    }
  }

  async function handleDailyCheckInSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSavingCheckIn(true);
    setError(null);
    try {
      const payload = {
        date: todayKey,
        mood_score: Number(checkInForm.mood_score),
        energy_score: Number(checkInForm.energy_score),
        sleep_quality_score: Number(checkInForm.sleep_quality_score),
        focus_text: checkInForm.focus_text.trim() || null,
        notes: checkInForm.notes.trim() || null,
        completed_at: new Date().toISOString(),
      };
      const saved = todayDashboard?.daily_check_in
        ? await updateDailyCheckIn(todayDashboard.daily_check_in.id, payload)
        : await createDailyCheckIn(payload);
      setTodayDashboard((current) => (current ? { ...current, daily_check_in: saved } : current));
      showNotice("Daily check-in saved.");
    } catch (caught) {
      setNotice(null);
      setError(friendlyErrorMessage(caught, "Unable to save daily check-in"));
    } finally {
      setIsSavingCheckIn(false);
    }
  }

  async function handleDailyCloseoutSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSavingCloseout(true);
    setError(null);
    try {
      const payload = {
        date: todayKey,
        went_well: closeoutForm.went_well.trim() || null,
        blockers: closeoutForm.blockers.trim() || null,
        carried_forward_notes: closeoutForm.carried_forward_notes.trim() || null,
        completed_at: new Date().toISOString(),
      };
      const saved = todayDashboard?.daily_closeout
        ? await updateDailyCloseout(todayDashboard.daily_closeout.id, payload)
        : await createDailyCloseout(payload);
      setTodayDashboard((current) => (current ? { ...current, daily_closeout: saved } : current));
      showNotice("Daily closeout saved.");
    } catch (caught) {
      setNotice(null);
      setError(friendlyErrorMessage(caught, "Unable to save daily closeout"));
    } finally {
      setIsSavingCloseout(false);
    }
  }

  async function handleActionStatus(action: ActionItem, nextStatus: "completed" | "skipped") {
    setError(null);
    try {
      const updated = nextStatus === "completed" ? await completeCoreAction(action.id) : await skipCoreAction(action.id);
      setCoreActions((current) => current.filter((item) => item.id !== updated.id));
      setTodayDashboard((current) =>
        current
          ? {
              ...current,
              top_priority_action_items: current.top_priority_action_items.filter((item) => item.id !== updated.id),
              overdue_action_items: current.overdue_action_items.filter((item) => item.id !== updated.id),
            }
          : current,
      );
      showNotice(nextStatus === "completed" ? "Done. One less thing." : "Skipped for now. No drama.");
    } catch (caught) {
      setNotice(null);
      setError(friendlyErrorMessage(caught, "Unable to update action item"));
    }
  }

  async function handleReviewStatus(item: ReviewItem, nextStatus: "resolved" | "dismissed") {
    setError(null);
    try {
      const updated = nextStatus === "resolved" ? await resolveCoreReviewItem(item.id) : await dismissCoreReviewItem(item.id);
      setCoreReviewItems((current) => current.filter((review) => review.id !== updated.id));
      setTodayDashboard((current) =>
        current ? { ...current, open_review_items: current.open_review_items.filter((review) => review.id !== updated.id) } : current,
      );
      showNotice(nextStatus === "resolved" ? "Marked handled." : "Dismissed from review.");
    } catch (caught) {
      setNotice(null);
      setError(friendlyErrorMessage(caught, "Unable to update review item"));
    }
  }

  async function handleGenerateDashboardWeeklySummary() {
    setIsSavingWeeklyReview(true);
    setError(null);
    try {
      await generateDashboardWeeklyReviewSummary(weekDays[0].key);
      setDashboardWeeklyReview(await getDashboardWeeklyReview(weekDays[0].key));
      showNotice("Weekly Review summary refreshed.");
    } catch (caught) {
      setNotice(null);
      setError(friendlyErrorMessage(caught, "Unable to generate weekly summary"));
    } finally {
      setIsSavingWeeklyReview(false);
    }
  }

  async function handleCompleteDashboardWeeklyReview() {
    const reviewId = dashboardWeeklyReview?.existing_weekly_review?.id;
    if (!reviewId) {
      return;
    }
    setIsSavingWeeklyReview(true);
    setError(null);
    try {
      await completeDashboardWeeklyReview(reviewId);
      setDashboardWeeklyReview(await getDashboardWeeklyReview(weekDays[0].key));
      showNotice("Weekly Review completed.");
    } catch (caught) {
      setNotice(null);
      setError(friendlyErrorMessage(caught, "Unable to complete weekly review"));
    } finally {
      setIsSavingWeeklyReview(false);
    }
  }

  async function handleSetupNextWeek() {
    setIsSettingUpWeek(true);
    setError(null);
    try {
      const summary = await setupNextWeek(weekDays[0].key);
      setSetupSummary(summary);
      setDashboardWeeklyReview(await getDashboardWeeklyReview(weekDays[0].key));
      setScheduleWeek(await getScheduleWeek(weekDays[0].key));
      showNotice("Next week setup is ready to review.");
    } catch (caught) {
      setNotice(null);
      setError(friendlyErrorMessage(caught, "Unable to set up next week"));
    } finally {
      setIsSettingUpWeek(false);
    }
  }

  async function handleWeeklyCalendarSync() {
    setIsSavingWeeklyReview(true);
    setError(null);
    try {
      await syncGoogleCalendar();
      setDashboardWeeklyReview(await getDashboardWeeklyReview(weekDays[0].key));
      setTodayDashboard(await getTodayDashboard(todayKey));
      showNotice("Google Calendar sync finished.");
    } catch (caught) {
      setNotice(null);
      setError(friendlyErrorMessage(caught, "Unable to sync Google Calendar"));
    } finally {
      setIsSavingWeeklyReview(false);
    }
  }

  async function handleWeeklyBusyImport() {
    setIsSavingWeeklyReview(true);
    setError(null);
    try {
      await importGoogleBusyEvents();
      setDashboardWeeklyReview(await getDashboardWeeklyReview(weekDays[0].key));
      setTodayDashboard(await getTodayDashboard(todayKey));
      showNotice("Google busy events import finished.");
    } catch (caught) {
      setNotice(null);
      setError(friendlyErrorMessage(caught, "Unable to refresh Google busy events"));
    } finally {
      setIsSavingWeeklyReview(false);
    }
  }

  async function handleGenerateWeek() {
    setIsGeneratingWeek(true);
    setError(null);

    try {
      setScheduleWeek(await generateScheduleWeek({ week_start: plannerWeekStart }));
      setEditingBlock(null);
      showNotice("Planner refreshed the week.");
    } catch (caught) {
      setNotice(null);
      setError(friendlyErrorMessage(caught, "Unable to generate weekly schedule"));
    } finally {
      setIsGeneratingWeek(false);
    }
  }

  async function handleGenerateDay() {
    setIsGeneratingDay(true);
    setError(null);

    try {
      const currentWeekStart = getWeekDays()[0].key;
      await generateScheduleDay({ date: todayKey });
      setPlannerWeekStart(currentWeekStart);
      setScheduleWeek(await getScheduleWeek(currentWeekStart));
      setEditingBlock(null);
      showNotice("Planner refreshed today.");
    } catch (caught) {
      setNotice(null);
      setError(friendlyErrorMessage(caught, "Unable to plan today"));
    } finally {
      setIsGeneratingDay(false);
    }
  }

  async function handleBlockEditSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!editingBlock) {
      return;
    }

    setIsSavingBlock(true);
    setError(null);
    setSlotRecoveryContext(null);

    try {
      const updated = await updateTimeBlock(editingBlock.id, {
        title: blockEditForm.title.trim(),
        category: blockEditForm.category.trim() || "general",
        date: blockEditForm.date,
        start_time: blockEditForm.start_time,
        end_time: blockEditForm.end_time,
        status: blockEditForm.status,
        sync_to_google_calendar: blockEditForm.sync_to_google_calendar,
      });
      updateScheduleBlock(updated);
      setEditingBlock(updated);
      showNotice("Block updated.");
    } catch (caught) {
      setNotice(null);
      const message = friendlyErrorMessage(caught, "Unable to update time block");
      setError(message);
      setSlotRecoveryContext(isOverlapRecoveryMessage(message) ? slotRecoveryFromBlock(editingBlock, blockEditForm) : null);
    } finally {
      setIsSavingBlock(false);
    }
  }

  function dateKeyOffset(baseDate: string, days: number) {
    const next = new Date(`${baseDate}T00:00:00`);
    next.setDate(next.getDate() + days);
    return formatDateKey(next);
  }

  function dateKeyForWeekdayOnOrAfter(baseDate: string, weekday: number) {
    const base = new Date(`${baseDate}T00:00:00`);
    const delta = (weekday - base.getDay() + 7) % 7;
    return dateKeyOffset(baseDate, delta);
  }

  async function moveSkippedLift(targetDate: string) {
    if (!liftingMoveFollowup) return;
    try {
      await rescheduleLiftingWorkout(liftingMoveFollowup.workoutId, {
        planned_date: targetDate,
        start_time: liftingMoveFollowup.start_time,
        end_time: liftingMoveFollowup.end_time,
        notes_for_change: "Moved after marking Not today.",
      });
      setLiftingMoveFollowup(null);
      await loadData();
      showNotice("Workout moved.");
    } catch (caught) {
      setNotice(null);
      setError(friendlyErrorMessage(caught, "Unable to move workout."));
    }
  }

  async function pickSkippedLiftDate() {
    if (!liftingMoveFollowup) return;
    const pickedDate = window.prompt("Move workout to date (YYYY-MM-DD)", dateKeyOffset(liftingMoveFollowup.baseDate, 1));
    if (pickedDate) {
      await moveSkippedLift(pickedDate);
    }
  }

  async function handleBlockStatus(block: TimeBlock, nextStatus: string) {
    setError(null);

    try {
      if (block.source_type === "LiftingWorkout" && block.source_id && nextStatus === "skipped") {
        await skipLiftingWorkout(block.source_id);
        await loadData();
        setLiftingMoveFollowup({
          workoutId: block.source_id,
          title: block.title,
          baseDate: block.date,
          start_time: block.start_time,
          end_time: block.end_time,
        });
        showNotice("Workout marked not today.");
        return;
      }
      if (isMealPlanEntryBlock(block) && block.source_id && nextStatus === "completed") {
        await markMealPlanEntryMade(block.source_id);
        await loadData();
        showNotice("Meal marked made. Pantry updated.");
        return;
      }
      const updated = await updateTimeBlock(block.id, { status: nextStatus });
      updateScheduleBlock(updated);
      setTodayDashboard((current) =>
        current
          ? {
              ...current,
              today_time_blocks:
                updated.date === current.date
                  ? current.today_time_blocks.some((item) => item.id === updated.id)
                    ? current.today_time_blocks.map((item) => (item.id === updated.id ? updated : item))
                    : [...current.today_time_blocks, updated].sort((a, b) => a.start_time.localeCompare(b.start_time))
                  : current.today_time_blocks.filter((item) => item.id !== updated.id),
            }
          : current,
      );
      if (editingBlock?.id === block.id) {
        setEditingBlock(updated);
        setBlockEditForm((current) => ({ ...current, status: updated.status }));
      }
      showNotice(block.source_type === "google_calendar" && nextStatus === "cancelled" ? "Calendar block hidden from Life Assistant." : nextStatus === "completed" ? "Marked done." : nextStatus === "skipped" ? "Marked not today." : `Block marked ${nextStatus}.`);
    } catch (caught) {
      setNotice(null);
      setError(friendlyErrorMessage(caught, "Unable to update time block status"));
    }
  }

  async function handleBlockSyncToggle(block: TimeBlock, syncToGoogle: boolean) {
    setError(null);

    try {
      const updated = await updateTimeBlock(block.id, { sync_to_google_calendar: syncToGoogle });
      updateScheduleBlock(updated);
      if (editingBlock?.id === block.id) {
        setEditingBlock(updated);
        setBlockEditForm((current) => ({ ...current, sync_to_google_calendar: updated.sync_to_google_calendar }));
      }
      showNotice(syncToGoogle ? "Google sync enabled for this block." : "Google sync disabled for this block.");
    } catch (caught) {
      setNotice(null);
      setError(friendlyErrorMessage(caught, "Unable to update Google Calendar sync setting"));
    }
  }

  async function handleSyncTimeBlock(block: TimeBlock) {
    setError(null);

    try {
      await syncGoogleTimeBlock(block.id);
      setScheduleWeek(await getScheduleWeek(plannerWeekStart));
      showNotice("Time block synced to Google Calendar.");
    } catch (caught) {
      setNotice(null);
      setError(friendlyErrorMessage(caught, "Unable to sync time block"));
    }
  }

  async function handleDeleteGoogleEvent(block: TimeBlock) {
    setError(null);

    try {
      const updated = await deleteGoogleCalendarEvent(block.id);
      updateScheduleBlock(updated);
      showNotice("Google Calendar event removed for this block.");
    } catch (caught) {
      setNotice(null);
      setError(friendlyErrorMessage(caught, "Unable to remove Google Calendar event"));
    }
  }

  async function refreshCurrentSchedule() {
    const [week, todaySummary] = await Promise.all([
      getScheduleWeek(plannerWeekStart),
      getTodayDashboard(todayKey),
    ]);
    setScheduleWeek(week);
    setTodayDashboard(todaySummary);
  }

  async function handleFindAnotherSlot() {
    if (!slotRecoveryContext) {
      return { found: false, reason: "I do not have enough details to search for another slot from here." };
    }
    return findScheduleSlot(slotRecoveryContext);
  }

  async function handlePlaceRecoveredSlot(proposal: ScheduleSlotProposal) {
    if (!slotRecoveryContext || !proposal.found || !proposal.target_date || !proposal.start_time || !proposal.end_time) {
      return;
    }
    if (slotRecoveryContext.existingBlockId) {
      const updated = await updateTimeBlock(slotRecoveryContext.existingBlockId, {
        date: proposal.target_date,
        start_time: proposal.start_time,
        end_time: proposal.end_time,
      });
      updateScheduleBlock(updated);
      setEditingBlock(updated);
    } else {
      const created = await placeScheduleSlot({
        ...slotRecoveryContext,
        target_date: proposal.target_date,
        start_time: proposal.start_time,
        end_time: proposal.end_time,
      });
      updateScheduleBlock(created);
    }
    await refreshCurrentSchedule();
    showNotice(`Placed it ${proposal.label ?? "in the open slot"}.`);
  }

  async function handleCreateFlexibleRecoveryRequest() {
    if (!slotRecoveryContext) return;
    await createScheduleRequest({
      title: slotRecoveryContext.title,
      description: "Created after a time overlap. The Planner can place this wherever it fits.",
      source_module: slotRecoveryContext.source_module ?? "planner",
      source_object_type: slotRecoveryContext.source_object_type ?? null,
      source_object_id: slotRecoveryContext.source_object_id ?? null,
      requested_category: slotRecoveryContext.requested_category ?? "general",
      estimated_minutes: slotRecoveryContext.estimated_minutes,
      priority: slotRecoveryContext.priority ?? "medium",
      rigidity: "flexible",
      earliest_date: slotRecoveryContext.earliest_date ?? todayKey,
      latest_date: slotRecoveryContext.latest_date ?? null,
      preferred_days: null,
      preferred_time_of_day: null,
      avoid_before_time: null,
      avoid_after_time: null,
      recurrence_rule: null,
      status: "pending",
      notes: "Created from overlap recovery.",
    });
    setSlotRecoveryContext(null);
    setError(null);
    showNotice("Created a flexible request. The Planner can place it when there is room.");
  }

  const totalHabitCompletions =
    weeklyReview?.habit_completion_counts.reduce((total, habit) => total + habit.completed_count, 0) ?? 0;
  const pageTitle = activeView === "not_found" ? "Page Not Found" : activeRoute?.label ?? "Fitness Planner";
  const activeRouteDisabled = activeRoute ? !isModuleRouteEnabled(activeRoute, enabledModuleKeys) : false;
  const workoutLoggerId = parseWorkoutLoggerId(window.location.pathname);
  const isWorkoutLoggerView = activeView === "workout_logger";
  const headerMetrics: HeaderMetricItem[] = [
    { label: "Tasks", value: tasks.length, helper: "Task workspace", onClick: () => navigate("today") },
    { label: "Open", value: openTaskCount, helper: "Open tasks", onClick: () => navigate("today") },
    { label: "Blocks", value: activeTodayBlocks.length, helper: "Today schedule", onClick: () => navigate("planner") },
    { label: "Gym", value: todayDashboard?.fitness_today.length ?? 0, helper: "Planned lifts", onClick: () => navigate("fitness") },
  ];
  const phoneHeaderMetrics = headerMetrics.filter((metric) => shouldShowPhoneHeaderMetric(metric.value));

  return (
    <main className="min-h-screen bg-[#0b1118] pb-24 text-slate-100 md:pb-0">
      <OfflineBanner />
      <CommandPalette
        isOpen={isCommandPaletteOpen}
        onClose={() => setIsCommandPaletteOpen(false)}
        enabledModules={enabledModuleKeys}
        onNavigate={navigate}
      />
      <InstallPrompt />
      <UpdateAvailablePrompt />
      <div className="mx-auto flex w-full max-w-6xl flex-col gap-6 px-4 py-5 sm:px-6 md:gap-8 md:py-8 lg:px-8">
        <header className="flex flex-col gap-3 border-b border-stone-200 pb-4 md:gap-5 md:pb-6">
          <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
            <div>
              {isWorkoutLoggerView ? (
                <button
                  type="button"
                  className="hidden min-h-10 items-center rounded-md text-sm font-semibold text-cyan-800 hover:text-cyan-950 md:mb-2 md:inline-flex"
                  onClick={() => navigate("planner")}
                >
                  &larr; Planner
                </button>
              ) : <p className="hidden text-sm font-medium uppercase tracking-wide text-cyan-300 md:block">Fitness Planner</p>}
              <h1 className="text-2xl font-semibold text-slate-100 md:mt-2 sm:text-3xl">{pageTitle}</h1>
            </div>
          </div>

          {!isWorkoutLoggerView ? (
            <nav className="hidden gap-4 md:grid" aria-label="Primary navigation">
              {desktopNavGroups.map((group) => (
                <div key={group.key} className="flex flex-wrap items-center gap-2">
                  <span className="mr-1 text-xs font-semibold uppercase tracking-wide text-stone-500">{group.label}</span>
                  {group.routes.map((route) => {
                    const Icon = route.icon;
                    const active = activeView === route.view;
                    const count = navCount(route);
                    return (
                      <button
                        key={route.key}
                        type="button"
                        className={`inline-flex min-h-10 items-center gap-2 rounded-md px-4 py-2 text-sm font-semibold transition ${
                          active
                            ? "bg-cyan-800 text-white"
                            : "border border-stone-300 bg-white text-slate-700 hover:border-cyan-700 hover:text-cyan-800"
                        }`}
                        onClick={() => navigate(route.view, route.mealsView ? { mealsView: route.mealsView } : undefined)}
                      >
                        <Icon className="h-4 w-4" aria-hidden="true" />
                        {route.label}
                        {count ? <span className="rounded-full bg-white/20 px-2 py-0.5 text-xs">{count}</span> : null}
                      </button>
                    );
                  })}
                </div>
              ))}
              <div className="flex flex-wrap items-center gap-2">
                <span className="mr-1 text-xs font-semibold uppercase tracking-wide text-stone-500">Tools</span>
                <button
                  type="button"
                  className="inline-flex min-h-10 items-center gap-2 rounded-md border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800"
                  onClick={() => setIsCommandPaletteOpen(true)}
                >
                  <Command className="h-4 w-4" aria-hidden="true" />
                  Search / Cmd K
                </button>
                <button
                  type="button"
                  className="inline-flex min-h-10 items-center gap-2 rounded-md border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800"
                  onClick={() => void auth.lock()}
                >
                  <LockKeyhole className="h-4 w-4" aria-hidden="true" />
                  Lock
                </button>
              </div>
            </nav>
          ) : null}
        </header>

        {activeBreadcrumbs.length > 1 && !isWorkoutLoggerView ? (
          <nav className="flex flex-wrap items-center gap-2 text-sm text-stone-500" aria-label="Breadcrumb">
            {activeBreadcrumbs.map((crumb, index) => (
              <span key={`${crumb.path}-${crumb.label}`} className="inline-flex items-center gap-2">
                {index > 0 ? <span aria-hidden="true">/</span> : null}
                <span className={index === activeBreadcrumbs.length - 1 ? "font-semibold text-slate-800" : ""}>{crumb.label}</span>
              </span>
            ))}
          </nav>
        ) : null}

        {error && activeView !== "today" ? (
          <ActionNotice
            message={error}
            onDismiss={() => {
              setError(null);
              setSlotRecoveryContext(null);
            }}
            onRefresh={() => void loadData()}
            isRefreshing={isLoading}
            onOpenPlanner={() => navigate("planner")}
            onFindAnotherSlot={slotRecoveryContext && isOverlapRecoveryMessage(error) ? handleFindAnotherSlot : undefined}
            onPlaceSlot={slotRecoveryContext && isOverlapRecoveryMessage(error) ? handlePlaceRecoveredSlot : undefined}
            onCreateFlexibleRequest={slotRecoveryContext && isOverlapRecoveryMessage(error) ? handleCreateFlexibleRecoveryRequest : undefined}
          />
        ) : null}
        {notice && !error ? <SuccessNotice message={notice} onDismiss={() => setNotice(null)} /> : null}

        {isLoading && !todayDashboard ? <LoadingState label="Loading Fitness Planner" /> : null}

        {activeView === "not_found" ? (
          <NotFoundPage onNavigate={navigate} />
        ) : activeRouteDisabled && activeRoute ? (
          <ModuleDisabledPage route={activeRoute} onNavigate={navigate} />
        ) : activeRoute?.key === "search" ? (
          <SearchPage onNavigate={navigate} onOpenCommandPalette={() => setIsCommandPaletteOpen(true)} />
        ) : activeRoute?.key === "command-palette" ? (
          <ComingSoonPage
            title="Search lives in the Command Palette"
            description="Use Cmd+K or the Search / Cmd K button to search routes, commands, and app data from anywhere."
            actionLabel="Open Command Palette"
            onAction={() => setIsCommandPaletteOpen(true)}
          />
        ) : activeView === "workout_logger" ? (
          <WorkoutLoggerPage
            workoutId={workoutLoggerId}
            onBackToPlanner={() => navigate("planner")}
            onBackToFitness={() => navigate("fitness")}
          />
        ) : activeView === "today" ? (
          <TrainingTodayPage
            dashboard={todayDashboard}
            isPlanning={isGeneratingDay}
            onPlanToday={() => void handleGenerateDay()}
            onOpenPlanner={() => navigate("planner")}
            onOpenFitness={() => navigate("fitness")}
            onStartWorkout={openWorkoutLogger}
            onBlockStatus={(block, status) => void handleBlockStatus(block, status)}
          />
        ) : activeView === "planner" ? (
          <PlannerCalendarPage
            scheduleWeek={scheduleWeek}
            weekDays={plannerWeekDays}
            isLoadingSchedule={isLoading && !scheduleWeek}
            isGeneratingWeek={isGeneratingWeek}
            isGeneratingDay={isGeneratingDay}
            isSavingBlock={isSavingBlock}
            editingBlock={editingBlock}
            blockEditForm={blockEditForm}
            onPreviousWeek={() => movePlannerWeek(-7)}
            onNextWeek={() => movePlannerWeek(7)}
            onTodayWeek={returnPlannerToToday}
            onGenerateWeek={handleGenerateWeek}
            onGenerateDay={handleGenerateDay}
            onRefreshSchedule={refreshCurrentSchedule}
            onBeginEditBlock={beginEditBlock}
            onCloseEditBlock={() => setEditingBlock(null)}
            onBlockEditFormChange={setBlockEditForm}
            onBlockEditSubmit={handleBlockEditSubmit}
            onBlockStatus={handleBlockStatus}
            onBlockSyncToggle={handleBlockSyncToggle}
            onSyncTimeBlock={handleSyncTimeBlock}
            onDeleteGoogleEvent={handleDeleteGoogleEvent}
            onNavigate={navigate}
            onStartWorkout={openWorkoutLogger}
          />
        ) : activeView === "fitness" ? (
          <FitnessSection onStartLiftingWorkout={openWorkoutLogger} onScheduleChanged={refreshCurrentSchedule} />
        ) : activeView === "calendar" ? (
          <CalendarSettings onAfterSync={refreshCurrentSchedule} />
        ) : activeView === "settings" ? (
          <SettingsSection
            initialTab={activeRoute?.settingsView ?? "profile"}
            onModulesChange={(modules) => {
              setModuleSettings(modules);
            }}
            openSystem={() => navigate("system")}
            openCalendar={() => navigate("calendar")}
            onDemoDataChange={loadData}
          />
        ) : (
          <NotFoundPage onNavigate={navigate} />
        )}
      </div>
      <MobileNavigation
        activeView={activeView}
        enabledModules={enabledModuleKeys}
        isMoreOpen={isMobileMoreOpen}
        reviewCount={todayFacingReviewItems.length}
        reminderCount={visibleReminderNudges.length}
        onNavigate={navigate}
        onMoreOpen={() => setIsMobileMoreOpen(true)}
        onMoreClose={() => setIsMobileMoreOpen(false)}
        onCommandOpen={() => setIsCommandPaletteOpen(true)}
      />
    </main>
  );
}

function SearchPage({
  onNavigate,
  onOpenCommandPalette,
}: {
  onNavigate: (view: string, options?: { mealsView?: MealsInitialView }) => void;
  onOpenCommandPalette: () => void;
}) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<GlobalSearchResult[]>([]);
  const [isSearching, setIsSearching] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const trimmed = query.trim();
    if (trimmed.length < 2) {
      setResults([]);
      setError(null);
      setIsSearching(false);
      return;
    }
    const timeout = window.setTimeout(() => {
      setIsSearching(true);
      setError(null);
      searchGlobal(trimmed)
        .then((response) => setResults(response.results))
        .catch((caught) => setError(friendlyErrorMessage(caught, "Unable to search Life Assistant")))
        .finally(() => setIsSearching(false));
    }, 180);
    return () => window.clearTimeout(timeout);
  }, [query]);

  function openResult(item: GlobalSearchResult) {
    const next = registryViewForPath(item.route);
    onNavigate(next.view, next.mealsView ? { mealsView: next.mealsView } : undefined);
    if (window.location.pathname !== item.route) {
      window.history.pushState({}, "", item.route);
    }
  }

  const groupedResults = results.reduce<Record<string, GlobalSearchResult[]>>((groups, item) => {
    groups[item.source_module] = groups[item.source_module] ?? [];
    groups[item.source_module].push(item);
    return groups;
  }, {});

  return (
    <section className="grid gap-6">
      <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div>
            <h2 className="text-2xl font-semibold">Search Life Assistant</h2>
            <p className="mt-1 text-sm text-stone-500">Search records, modules, settings, and routes without opening every page.</p>
          </div>
          <button type="button" className="inline-flex min-h-10 items-center gap-2 rounded-md border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 hover:border-cyan-700 hover:text-cyan-800" onClick={onOpenCommandPalette}>
            <Command className="h-4 w-4" aria-hidden="true" />
            Open Command Palette
          </button>
        </div>
        <label htmlFor="global-search-page-input" className="mt-5 grid gap-2 text-sm font-semibold text-slate-700">
          Search term
          <span className="relative">
            <Search className="pointer-events-none absolute left-3 top-3.5 h-4 w-4 text-stone-400" aria-hidden="true" />
            <input
              id="global-search-page-input"
              autoFocus
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Try a recipe, merchant, reminder, workout, setting, or review item"
              className="min-h-12 w-full rounded-md border border-stone-300 pl-10 pr-3 text-base outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
            />
          </span>
        </label>
      </section>

      {error ? <ErrorState title="Search could not refresh" message={error} /> : null}
      {isSearching ? <LoadingState label="Searching Life Assistant" /> : null}

      {!query.trim() ? (
        <EmptyState title="Start with a word or phrase." description="Search uses local app data and leaves secrets, raw tokens, and raw imported files out of results." className="bg-white" />
      ) : query.trim().length < 2 ? (
        <EmptyState title="Type at least two characters." description="A slightly longer search keeps the results useful." className="bg-white" />
      ) : !isSearching && !results.length ? (
        <EmptyState title="No matching items found." description="Try a broader word, a module name, or use the Command Palette for navigation commands." className="bg-white" />
      ) : (
        <section className="grid gap-4">
          {Object.entries(groupedResults).map(([module, items]) => (
            <section key={module} className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
              <div className="mb-3 flex items-center justify-between">
                <h3 className="text-sm font-semibold uppercase text-stone-500">{module.replace("_", " ")}</h3>
                <span className="text-sm text-stone-500">{items.length}</span>
              </div>
              <div className="grid gap-2">
                {items.map((item) => (
                  <button
                    key={`${item.source_module}-${item.source_object_type}-${item.source_object_id ?? item.route}`}
                    type="button"
                    className="flex min-h-14 items-start justify-between gap-4 rounded-md border border-stone-200 bg-stone-50 px-3 py-2 text-left hover:border-cyan-700 hover:bg-cyan-50"
                    onClick={() => openResult(item)}
                  >
                    <span>
                      <span className="block font-semibold text-slate-950">{item.title}</span>
                      <span className="mt-1 block text-sm text-stone-600">{item.subtitle ?? item.route}</span>
                    </span>
                    <span className="flex shrink-0 flex-col items-end gap-1">
                      <span className="rounded-full bg-white px-2 py-1 text-xs font-semibold text-stone-700 ring-1 ring-stone-200">{item.source_object_type}</span>
                      {item.status ? <span className="text-xs text-stone-500">{item.status}</span> : null}
                    </span>
                  </button>
                ))}
              </div>
            </section>
          ))}
        </section>
      )}
    </section>
  );
}

function HeaderMetric({ label, value, helper, onClick }: { label: string; value: string | number; helper: string; onClick: () => void }) {
  return (
    <button
      type="button"
      className="rounded-lg border border-stone-200 bg-white px-4 py-3 text-left transition hover:border-cyan-700 hover:bg-cyan-50 focus:outline-none focus:ring-2 focus:ring-cyan-700 focus:ring-offset-2"
      onClick={onClick}
    >
      <span className="block text-stone-500">{label}</span>
      <span className="mt-1 block text-2xl font-semibold text-slate-950">{value}</span>
      <span className="mt-1 block text-xs font-medium text-stone-500">{helper}</span>
    </button>
  );
}

function NotFoundPage({ onNavigate }: { onNavigate: (view: string) => void }) {
  return (
    <EmptyState
      title="This page does not exist."
      description="The route is not registered in Life Assistant. Use navigation, search, or go back to Today."
      actions={
        <>
        <button type="button" className="rounded-md bg-cyan-800 px-4 py-2 text-sm font-semibold text-white hover:bg-cyan-900" onClick={() => onNavigate("today")}>
          Go to Today
        </button>
        <button type="button" className="rounded-md border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 hover:border-cyan-700 hover:text-cyan-800" onClick={() => onNavigate("settings")}>
          Open Settings
        </button>
        </>
      }
      className="bg-white"
    />
  );
}

function BriefingCard({
  briefing,
  isRefreshing,
  onRefresh,
  compactOnMobile = false,
}: {
  briefing: DailyBriefing;
  isRefreshing: boolean;
  onRefresh: () => void;
  compactOnMobile?: boolean;
}) {
  const sentences = [
    briefing.weather_sentence,
    briefing.schedule_sentence,
    briefing.habit_sentence,
    briefing.meals_sentence,
    briefing.finance_sentence,
    briefing.closing_sentence,
  ].filter(Boolean);
  const [mobileExpanded, setMobileExpanded] = useState(() => {
    if (typeof window === "undefined") return false;
    return window.localStorage.getItem("lifeAssistant.briefing.expanded") === "1";
  });

  useEffect(() => {
    if (!compactOnMobile) return;
    try {
      window.localStorage.setItem("lifeAssistant.briefing.expanded", mobileExpanded ? "1" : "0");
    } catch {
      // A persisted briefing preference should never block Today from rendering.
    }
  }, [compactOnMobile, mobileExpanded]);

  if (!sentences.length) return null;

  const fullCard = (
    <section className="rounded-xl border border-stone-200 bg-white px-5 py-4 shadow-sm">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-cyan-700">Daily briefing</p>
          <p className="mt-1 max-w-4xl text-base leading-7 text-slate-800">{sentences.join(" ")}</p>
        </div>
        <button
          type="button"
          className="inline-flex min-h-10 shrink-0 items-center justify-center rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 hover:border-cyan-700 hover:text-cyan-800 disabled:opacity-60"
          onClick={onRefresh}
          disabled={isRefreshing}
        >
          {isRefreshing ? "Refreshing..." : "Refresh briefing"}
        </button>
      </div>
    </section>
  );

  if (!compactOnMobile) return fullCard;

  return (
    <>
      <div className="md:hidden">
        {mobileExpanded ? (
          <div className="grid gap-2">
            {fullCard}
            <button
              type="button"
              className="min-h-10 w-fit rounded-md px-2 py-2 text-sm font-semibold text-cyan-800"
              onClick={() => setMobileExpanded(false)}
            >
              Show less
            </button>
          </div>
        ) : (
          <section className="rounded-xl border border-stone-200 bg-white px-4 py-3 shadow-sm">
            <div className="flex items-center gap-3">
              <div className="min-w-0 flex-1">
                <p className="text-xs font-semibold uppercase tracking-wide text-cyan-700">Daily briefing</p>
                <p className="mt-1 truncate text-sm font-medium text-slate-800">{sentences[0]}</p>
              </div>
              <button
                type="button"
                className="min-h-10 shrink-0 rounded-md px-2 py-2 text-sm font-semibold text-cyan-800"
                onClick={() => setMobileExpanded(true)}
              >
                More
              </button>
            </div>
          </section>
        )}
      </div>
      <div className="hidden md:block">
        {fullCard}
      </div>
    </>
  );
}

function DailyAutopilotCard({
  autopilot,
  onOpenPlanner,
  onOpenReview,
  onOpenSystem,
}: {
  autopilot: DailyAutopilotSummary;
  onOpenPlanner: () => void;
  onOpenReview: () => void;
  onOpenSystem: () => void;
}) {
  const hasMainItems = autopilot.handled_today.length || autopilot.queued_or_pending.length || autopilot.needs_user_action.length;

  return (
    <section className="rounded-xl border border-cyan-100 bg-gradient-to-br from-white to-cyan-50/70 p-5 shadow-sm">
      <div className="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-cyan-700">Daily Autopilot</p>
          <h2 className="mt-1 text-xl font-semibold text-slate-950">The routine pieces are being handled.</h2>
          <p className="mt-1 max-w-3xl text-sm leading-6 text-stone-600">
            A calm snapshot of what Life Assistant already handled, what is queued, and what actually needs you.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" className="rounded-md border border-cyan-200 bg-white px-3 py-2 text-sm font-semibold text-cyan-900 hover:border-cyan-700" onClick={onOpenPlanner}>
            Open Planner
          </button>
          <button type="button" className="rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 hover:border-cyan-700" onClick={onOpenReview}>
            Review Queue
          </button>
        </div>
      </div>

      {!hasMainItems ? (
        <div className="mt-4 rounded-lg border border-emerald-100 bg-emerald-50 px-4 py-3 text-sm font-medium text-emerald-900">
          Nothing urgent. The app is keeping the routine pieces parked.
        </div>
      ) : (
        <div className="mt-5 grid gap-4 lg:grid-cols-3">
          <AutopilotList title="Already handled" items={autopilot.handled_today} empty="Nothing new yet today." tone="emerald" />
          <AutopilotList title="Queued up" items={autopilot.queued_or_pending} empty="No queued routine work." tone="cyan" />
          <AutopilotList
            title="Needs you"
            items={autopilot.needs_user_action}
            empty="No decisions needed right now."
            tone="amber"
            action={
              autopilot.needs_user_action.length ? (
                <button type="button" className="mt-3 text-sm font-semibold text-amber-900 underline underline-offset-2" onClick={onOpenReview}>
                  Triage personal items
                </button>
              ) : null
            }
          />
        </div>
      )}

      {autopilot.quiet_system_items.length ? (
        <details className="mt-4 rounded-lg border border-stone-200 bg-white px-4 py-3 text-sm text-stone-700">
          <summary className="cursor-pointer font-semibold text-slate-800">System quiet items ({autopilot.quiet_system_items.length})</summary>
          <ul className="mt-3 grid gap-2">
            {autopilot.quiet_system_items.slice(0, 6).map((item) => (
              <li key={item} className="rounded-md bg-stone-50 px-3 py-2">{item}</li>
            ))}
          </ul>
          <button type="button" className="mt-3 text-sm font-semibold text-cyan-800 underline underline-offset-2" onClick={onOpenSystem}>
            Open System Maintenance
          </button>
        </details>
      ) : null}
      <p className="mt-3 text-xs text-stone-500">Updated {new Date(autopilot.last_updated_at).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}</p>
    </section>
  );
}

function AutopilotList({
  title,
  items,
  empty,
  tone,
  action,
}: {
  title: string;
  items: string[];
  empty: string;
  tone: "emerald" | "cyan" | "amber";
  action?: ReactNode;
}) {
  const toneClass =
    tone === "emerald"
      ? "border-emerald-100 bg-emerald-50 text-emerald-950"
      : tone === "amber"
        ? "border-amber-100 bg-amber-50 text-amber-950"
        : "border-cyan-100 bg-cyan-50 text-cyan-950";

  return (
    <div className={`rounded-lg border p-4 ${toneClass}`}>
      <h3 className="font-semibold">{title}</h3>
      {items.length ? (
        <>
          <ul className="mt-3 grid gap-2 text-sm leading-5">
            {items.slice(0, 3).map((item) => (
              <li key={item} className="rounded-md bg-white/70 px-3 py-2">{item}</li>
            ))}
          </ul>
          {items.length > 3 ? <p className="mt-2 text-xs opacity-80">{items.length - 3} more tucked into the details.</p> : null}
        </>
      ) : (
        <p className="mt-3 text-sm leading-5 opacity-80">{empty}</p>
      )}
      {action}
    </div>
  );
}

function ActionNotice({
  message,
  onDismiss,
  onRefresh,
  isRefreshing = false,
  compact = false,
  onOpenPlanner,
  onFindAnotherSlot,
  onPlaceSlot,
  onCreateFlexibleRequest,
}: {
  message: string;
  onDismiss: () => void;
  onRefresh?: () => void;
  isRefreshing?: boolean;
  compact?: boolean;
  onOpenPlanner?: () => void;
  onFindAnotherSlot?: () => Promise<ScheduleSlotProposal>;
  onPlaceSlot?: (proposal: ScheduleSlotProposal) => Promise<void>;
  onCreateFlexibleRequest?: () => Promise<void>;
}) {
  const [showTechnicalDetails, setShowTechnicalDetails] = useState(false);
  const [slotProposal, setSlotProposal] = useState<ScheduleSlotProposal | null>(null);
  const [slotRecoveryMessage, setSlotRecoveryMessage] = useState<string | null>(null);
  const [isFindingSlot, setIsFindingSlot] = useState(false);
  const [isPlacingSlot, setIsPlacingSlot] = useState(false);
  useEffect(() => {
    setSlotProposal(null);
    setSlotRecoveryMessage(null);
    setIsFindingSlot(false);
    setIsPlacingSlot(false);
  }, [message]);
  const lower = message.toLowerCase();
  const canRecoverInPlanner = lower.includes("already has") || lower.includes("already taken") || lower.includes("overlaps with");
  const canFindAnotherSlot = canRecoverInPlanner && onFindAnotherSlot && onPlaceSlot;
  const isBackendIssue = lower.includes("backend") || lower.includes("api url") || lower.includes("cannot reach");
  const hasTechnicalBackendDetail = isBackendIssue && (lower.includes("api url") || lower.includes("cors_allowed_origins") || lower.includes("vite_api_base_url"));
  const displayMessage = hasTechnicalBackendDetail
    ? "That request did not make it to the server cleanly. Your page is safe; retry once, then open System if it keeps happening."
    : message;
  const title = canRecoverInPlanner
    ? "That time is already busy"
    : isBackendIssue
      ? "Server connection paused"
      : compact
        ? "Needs a quick look"
        : "That did not land";
  const toneClass = isBackendIssue
    ? "border-stone-200 bg-stone-50 text-stone-800"
    : canRecoverInPlanner
      ? "border-amber-200 bg-amber-50 text-amber-950"
      : "border-amber-200 bg-amber-50 text-amber-950";
  const iconClass = isBackendIssue ? "text-stone-500" : "text-amber-800";

  async function handleFindSlotClick() {
    if (!onFindAnotherSlot) return;
    setIsFindingSlot(true);
    setSlotProposal(null);
    setSlotRecoveryMessage(null);
    try {
      const proposal = await onFindAnotherSlot();
      if (proposal.found) {
        setSlotProposal(proposal);
      } else {
        setSlotRecoveryMessage(proposal.reason || "I could not find an open slot inside that date window.");
      }
    } catch (caught) {
      setSlotRecoveryMessage(friendlyErrorMessage(caught, "I could not check the calendar for another slot."));
    } finally {
      setIsFindingSlot(false);
    }
  }

  async function handleConfirmSlotClick() {
    if (!slotProposal || !onPlaceSlot) return;
    setIsPlacingSlot(true);
    setSlotRecoveryMessage(null);
    try {
      await onPlaceSlot(slotProposal);
    } catch (caught) {
      setSlotRecoveryMessage(friendlyErrorMessage(caught, "That slot is not available anymore."));
    } finally {
      setIsPlacingSlot(false);
    }
  }

  async function handleCreateFlexibleClick() {
    if (!onCreateFlexibleRequest) return;
    setIsPlacingSlot(true);
    setSlotRecoveryMessage(null);
    try {
      await onCreateFlexibleRequest();
    } catch (caught) {
      setSlotRecoveryMessage(friendlyErrorMessage(caught, "Unable to create a flexible request."));
    } finally {
      setIsPlacingSlot(false);
    }
  }

  return (
    <section className={`rounded-lg border shadow-sm ${toneClass} ${compact ? "px-3 py-2" : "p-4"}`} role="status" aria-live="polite">
      <div className="flex items-start gap-3">
        <AlertTriangle className={`mt-0.5 h-4 w-4 shrink-0 ${iconClass}`} aria-hidden="true" />
        <div className="min-w-0 flex-1">
          <p className="font-semibold">{title}</p>
          <p className="mt-1 text-sm leading-6">{displayMessage}</p>
          {canRecoverInPlanner ? <p className="mt-1 text-sm leading-6">Nothing changed. I can look for the next open pocket, or you can open Planner and choose one yourself.</p> : null}
          {slotRecoveryMessage ? <p className="mt-2 rounded-md border border-amber-200 bg-white/70 px-3 py-2 text-sm leading-5">{slotRecoveryMessage}</p> : null}
          {slotProposal?.found ? (
            <div className="mt-2 rounded-md border border-amber-200 bg-white/80 px-3 py-2 text-sm">
              <p className="font-semibold">Place it {slotProposal.label}?</p>
              <div className="mt-2 flex flex-wrap gap-2">
                <button
                  type="button"
                  className="inline-flex min-h-9 items-center gap-2 rounded-md bg-amber-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-amber-950 disabled:opacity-60"
                  onClick={() => void handleConfirmSlotClick()}
                  disabled={isPlacingSlot}
                >
                  {isPlacingSlot ? <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" /> : null}
                  Confirm
                </button>
                <button
                  type="button"
                  className="inline-flex min-h-9 items-center rounded-md border border-amber-300 bg-white px-3 py-1.5 text-xs font-semibold text-amber-950 hover:border-amber-500"
                  onClick={() => setSlotProposal(null)}
                >
                  Cancel
                </button>
              </div>
            </div>
          ) : null}
          {isBackendIssue ? <p className="mt-1 text-sm leading-6">The app is still open. Retry once; if it keeps happening, System has the technical details.</p> : null}
          {hasTechnicalBackendDetail ? (
            <div className="mt-2">
              <button
                type="button"
                className="text-xs font-semibold underline-offset-2 hover:underline"
                onClick={() => setShowTechnicalDetails((current) => !current)}
              >
                {showTechnicalDetails ? "Hide technical details" : "Show technical details"}
              </button>
              {showTechnicalDetails ? <p className="mt-2 rounded-md border border-stone-200 bg-white/70 px-3 py-2 text-xs leading-5 text-stone-700">{message}</p> : null}
            </div>
          ) : null}
          <div className="mt-2 flex flex-wrap gap-2">
            {canFindAnotherSlot ? (
              <button
                type="button"
                className="inline-flex min-h-9 items-center gap-2 rounded-md bg-amber-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-amber-950 disabled:opacity-60"
                onClick={() => void handleFindSlotClick()}
                disabled={isFindingSlot || isPlacingSlot}
              >
                {isFindingSlot ? <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" /> : null}
                Find another slot
              </button>
            ) : null}
            {canRecoverInPlanner && onOpenPlanner ? (
              <button
                type="button"
                className="inline-flex min-h-9 items-center gap-2 rounded-md border border-amber-300 bg-white px-3 py-1.5 text-xs font-semibold text-amber-950 hover:border-amber-500"
                onClick={onOpenPlanner}
              >
                Open Planner
              </button>
            ) : null}
            {slotRecoveryMessage && onCreateFlexibleRequest ? (
              <button
                type="button"
                className="inline-flex min-h-9 items-center gap-2 rounded-md border border-amber-300 bg-white px-3 py-1.5 text-xs font-semibold text-amber-950 hover:border-amber-500 disabled:opacity-60"
                onClick={() => void handleCreateFlexibleClick()}
                disabled={isPlacingSlot}
              >
                {isPlacingSlot ? <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" /> : null}
                Create flexible request instead
              </button>
            ) : null}
            {onRefresh ? (
              <button
                type="button"
                className="inline-flex min-h-9 items-center gap-2 rounded-md border border-amber-300 bg-white px-3 py-1.5 text-xs font-semibold text-amber-950 hover:border-amber-500 disabled:opacity-60"
                onClick={onRefresh}
                disabled={isRefreshing}
              >
                {isRefreshing ? <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" /> : null}
                Try again
              </button>
            ) : null}
          </div>
        </div>
        <button type="button" onClick={onDismiss} className="rounded-md p-1 text-amber-900 hover:bg-amber-100" aria-label="Dismiss notice">
          <X className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>
    </section>
  );
}

function SuccessNotice({ message, onDismiss }: { message: string; onDismiss: () => void }) {
  return (
    <section className="fixed bottom-24 left-3 right-3 z-50 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-emerald-950 shadow-lg sm:left-auto sm:right-4 sm:max-w-md md:bottom-4" role="status" aria-live="polite">
      <div className="flex items-start gap-3">
        <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
        <div className="min-w-0 flex-1">
          <p className="font-semibold">Done</p>
          <p className="mt-1 text-sm leading-6">{message}</p>
        </div>
        <button type="button" onClick={onDismiss} className="rounded-md p-1 text-emerald-900 hover:bg-emerald-100" aria-label="Dismiss status message">
          <X className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>
    </section>
  );
}

function ModuleDisabledPage({ route, onNavigate }: { route: RouteMeta; onNavigate: (view: string) => void }) {
  return (
    <ModuleDisabledState
      moduleName={route.label}
      description="This route still exists, but the module is hidden from navigation while disabled. Re-enable it from Settings to use this page again."
      onOpenSettings={() => onNavigate("settings")}
      onBack={() => onNavigate("today")}
    />
  );
}

function ComingSoonPage({
  title,
  description,
  actionLabel,
  onAction,
}: {
  title: string;
  description: string;
  actionLabel: string;
  onAction: () => void;
}) {
  return (
    <section className="rounded-lg border border-stone-200 bg-white p-8 text-center shadow-sm">
      <p className="text-sm font-semibold uppercase tracking-wide text-cyan-800">Not configured as a standalone page</p>
      <h2 className="mt-2 text-2xl font-semibold text-slate-950">{title}</h2>
      <p className="mx-auto mt-2 max-w-xl text-sm leading-6 text-stone-600">{description}</p>
      <button type="button" className="mt-5 rounded-md bg-cyan-800 px-4 py-2 text-sm font-semibold text-white hover:bg-cyan-900" onClick={onAction}>
        {actionLabel}
      </button>
    </section>
  );
}

function App() {
  return (
    <AuthProvider>
      <AuthGate>
        <AppContent />
      </AuthGate>
    </AuthProvider>
  );
}

export default App;
