import { FormEvent, useEffect, useMemo, useState } from "react";
import { Bell, Bot, CalendarCheck, CalendarDays, CheckCircle2, Circle, Command, DollarSign, Dumbbell, FileText, Home, Inbox, Lightbulb, ListTodo, Loader2, LockKeyhole, Plus, Send, Settings, ShieldCheck, Utensils } from "lucide-react";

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
  generateScheduleDay,
  generateScheduleWeek,
  generateDashboardWeeklyReviewSummary,
  getCurrentWeekHabitLogs,
  getCoreActions,
  getCoreReviewItems,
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
  resolveCoreReviewItem,
  setupNextWeek,
  skipCoreAction,
  syncGoogleCalendar,
  syncGoogleTimeBlock,
  updateDailyCheckIn,
  updateDailyCloseout,
  updateTimeBlock,
  updateInboxItem,
} from "./api";
import CalendarSettings from "./CalendarSettings";
import FinanceSection from "./FinanceSection";
import FitnessSection from "./FitnessSection";
import HouseworkSection from "./HouseworkSection";
import InsightsSection from "./InsightsSection";
import MealsSection from "./MealsSection";
import RemindersSection from "./RemindersSection";
import SchedulingPanel from "./SchedulingPanel";
import SettingsSection from "./SettingsSection";
import SystemSection from "./SystemSection";
import type {
  ActionItem,
  DashboardWeeklyReviewSummary,
  Habit,
  HabitLog,
  InboxItem,
  ModuleSetting,
  NewHabit,
  NewTask,
  ReviewItem,
  ScheduleWeek,
  SystemLog,
  Task,
  TimeBlock,
  TodayDashboardSummary,
  WeeklyReviewSetupSummary,
  WeeklyReviewSummary,
} from "./types";
import AssistantSection from "./AssistantSection";
import AuthGate from "./AuthGate";
import { AuthProvider, useAuth } from "./AuthContext";
import CommandPalette from "./CommandPalette";
import MobileNavigation from "./MobileNavigation";
import { InstallPrompt, OfflineBanner, UpdateAvailablePrompt } from "./PwaStatus";

type View = "today" | "inbox" | "habits" | "review" | "planner" | "finances" | "meals" | "housework" | "fitness" | "reminders" | "insights" | "assistant" | "calendar" | "settings" | "system";
type MealsInitialView = "dashboard" | "recipes" | "plan" | "grocery" | "pantry" | "shopping" | "imports" | "prep";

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

const priorityClass: Record<string, string> = {
  low: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  medium: "bg-amber-50 text-amber-700 ring-amber-200",
  high: "bg-rose-50 text-rose-700 ring-rose-200",
};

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

function formatDateKey(value = new Date()) {
  const localDate = new Date(value.getTime() - value.getTimezoneOffset() * 60_000);
  return localDate.toISOString().slice(0, 10);
}

function getWeekDays() {
  const today = new Date();
  const monday = new Date(today);
  const dayOffset = (today.getDay() + 6) % 7;
  monday.setDate(today.getDate() - dayOffset);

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

function isInboxItemProcessed(item: InboxItem) {
  const status = item.status.toLowerCase();
  return status === "processed" || status === "done" || Boolean(item.processed_at);
}

function viewFromPath(pathname: string): { view: View; mealsView?: MealsInitialView } {
  const normalized = pathname.replace(/\/+$/, "") || "/today";
  if (normalized === "/" || normalized === "/today") return { view: "today" };
  if (normalized === "/weekly-review" || normalized === "/review") return { view: "review" };
  if (normalized === "/planner") return { view: "planner" };
  if (normalized === "/assistant") return { view: "assistant" };
  if (normalized === "/meals/grocery") return { view: "meals", mealsView: "grocery" };
  if (normalized === "/meals") return { view: "meals" };
  if (normalized === "/housework") return { view: "housework" };
  if (normalized === "/fitness" || normalized === "/garmin") return { view: "fitness" };
  if (normalized === "/finance" || normalized === "/finances") return { view: "finances" };
  if (normalized === "/reminders") return { view: "reminders" };
  if (normalized === "/insights") return { view: "insights" };
  if (normalized === "/calendar" || normalized === "/settings/calendar") return { view: "calendar" };
  if (normalized === "/settings") return { view: "settings" };
  if (normalized === "/system") return { view: "system" };
  if (normalized === "/inbox") return { view: "inbox" };
  if (normalized === "/habits") return { view: "habits" };
  return { view: "today" };
}

function pathForView(view: View, mealsView?: MealsInitialView) {
  if (view === "review") return "/weekly-review";
  if (view === "finances") return "/finance";
  if (view === "meals" && mealsView === "grocery") return "/meals/grocery";
  return `/${view}`;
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
  const [isLoading, setIsLoading] = useState(true);
  const [isSavingTask, setIsSavingTask] = useState(false);
  const [isSavingHabit, setIsSavingHabit] = useState(false);
  const [isSavingWeeklyReview, setIsSavingWeeklyReview] = useState(false);
  const [isSavingCheckIn, setIsSavingCheckIn] = useState(false);
  const [isSavingCloseout, setIsSavingCloseout] = useState(false);
  const [isSettingUpWeek, setIsSettingUpWeek] = useState(false);
  const [isGeneratingWeek, setIsGeneratingWeek] = useState(false);
  const [isGeneratingDay, setIsGeneratingDay] = useState(false);
  const [isSavingBlock, setIsSavingBlock] = useState(false);
  const [isCapturing, setIsCapturing] = useState(false);
  const [isCommandPaletteOpen, setIsCommandPaletteOpen] = useState(false);
  const [isMobileMoreOpen, setIsMobileMoreOpen] = useState(false);
  const [processingItemId, setProcessingItemId] = useState<number | null>(null);
  const [loggingHabitId, setLoggingHabitId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const todayKey = formatDateKey();
  const weekDays = useMemo(() => getWeekDays(), []);
  const enabledModuleKeys = useMemo(() => new Set(moduleSettings.filter((module) => module.enabled).map((module) => module.module_key)), [moduleSettings]);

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
    function handleCommandShortcut(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setIsCommandPaletteOpen(true);
      }
    }

    window.addEventListener("keydown", handleCommandShortcut);
    return () => window.removeEventListener("keydown", handleCommandShortcut);
  }, []);

  async function loadData() {
    setIsLoading(true);
    setError(null);

    try {
      const [
        taskList,
        inboxList,
        habitList,
        weekLogs,
        reviewSummary,
        todaySummary,
        dashboardReviewSummary,
        scheduleSummary,
        actions,
        reviewItems,
        systemLogs,
        modules,
      ] = await Promise.all([
        getTasks(),
        getInboxItems(),
        getHabits(),
        getCurrentWeekHabitLogs(),
        getWeeklyReview(),
        getTodayDashboard(todayKey),
        getDashboardWeeklyReview(weekDays[0].key),
        getScheduleWeek(weekDays[0].key),
        getCoreActions({ status_filter: "suggested" }),
        getCoreReviewItems({ status_filter: "open" }),
        getSystemLog({ level: "error", limit: 10 }),
        getModuleSettings(),
      ]);
      setTasks(taskList);
      setInboxItems(inboxList);
      setHabits(habitList);
      setHabitLogs(weekLogs);
      setWeeklyReview(reviewSummary);
      setTodayDashboard(todaySummary);
      setDashboardWeeklyReview(dashboardReviewSummary);
      setScheduleWeek(scheduleSummary);
      setCoreActions(actions);
      setCoreReviewItems(reviewItems);
      setCoreSystemLogs(systemLogs);
      setModuleSettings(modules);
      setWeeklyReviewForm({
        reflection: dashboardReviewSummary.existing_weekly_review?.reflection ?? reviewSummary.latest_review?.reflection ?? "",
        priorities_next_week:
          dashboardReviewSummary.existing_weekly_review?.priorities_next_week ?? reviewSummary.latest_review?.priorities_next_week ?? "",
      });
      setCheckInForm({
        mood_score: String(todaySummary.daily_check_in?.mood_score ?? 7),
        energy_score: String(todaySummary.daily_check_in?.energy_score ?? 7),
        sleep_quality_score: String(todaySummary.daily_check_in?.sleep_quality_score ?? 7),
        focus_text: todaySummary.daily_check_in?.focus_text ?? "",
        notes: todaySummary.daily_check_in?.notes ?? "",
      });
      setCloseoutForm({
        went_well: todaySummary.daily_closeout?.went_well ?? "",
        blockers: todaySummary.daily_closeout?.blockers ?? "",
        carried_forward_notes: todaySummary.daily_closeout?.carried_forward_notes ?? "",
      });
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load your workspace");
    } finally {
      setIsLoading(false);
    }
  }

  useEffect(() => {
    void loadData();
  }, []);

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

  const upcomingBlocks = useMemo(() => {
    const blocks = scheduleWeek?.days.flatMap((day) => day.time_blocks) ?? [];
    return blocks
      .filter((block) => block.date >= todayKey && !["completed", "skipped", "cancelled"].includes(block.status))
      .sort((a, b) => `${a.date} ${a.start_time}`.localeCompare(`${b.date} ${b.start_time}`))
      .slice(0, 5);
  }, [scheduleWeek, todayKey]);

  const failedImportOrSyncLogs = useMemo(
    () => coreSystemLogs.filter((log) => ["finance", "calendar"].includes(log.module)).slice(0, 4),
    [coreSystemLogs],
  );

  function isModuleEnabled(moduleKey: string) {
    const module = moduleSettings.find((item) => item.module_key === moduleKey);
    return module ? module.enabled : true;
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
          recurrence_rule: null,
        });
        setCoreActions((current) => [created, ...current]);
        setCapture("");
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
        return;
      }
      const created = await createInboxItem({
        content,
        item_type: captureType,
        status: "unprocessed",
      });
      setInboxItems((current) => [created, ...current]);
      setCapture("");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to capture inbox item");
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
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to mark item as processed");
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
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to create task");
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
      });
      setHabits((current) => [created, ...current]);
      setHabitForm(initialHabit);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to create habit");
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
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to log habit");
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
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to save weekly review");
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
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to save daily check-in");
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
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to save daily closeout");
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
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to update action item");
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
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to update review item");
    }
  }

  async function handleGenerateDashboardWeeklySummary() {
    setIsSavingWeeklyReview(true);
    setError(null);
    try {
      await generateDashboardWeeklyReviewSummary(weekDays[0].key);
      setDashboardWeeklyReview(await getDashboardWeeklyReview(weekDays[0].key));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to generate weekly summary");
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
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to complete weekly review");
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
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to set up next week");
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
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to sync Google Calendar");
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
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to import Google busy events");
    } finally {
      setIsSavingWeeklyReview(false);
    }
  }

  async function handleGenerateWeek() {
    setIsGeneratingWeek(true);
    setError(null);

    try {
      setScheduleWeek(await generateScheduleWeek({ week_start: weekDays[0].key }));
      setEditingBlock(null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to generate weekly schedule");
    } finally {
      setIsGeneratingWeek(false);
    }
  }

  async function handleGenerateDay() {
    setIsGeneratingDay(true);
    setError(null);

    try {
      await generateScheduleDay({ date: todayKey });
      setScheduleWeek(await getScheduleWeek(weekDays[0].key));
      setEditingBlock(null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to plan today");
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
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to update time block");
    } finally {
      setIsSavingBlock(false);
    }
  }

  async function handleBlockStatus(block: TimeBlock, nextStatus: string) {
    setError(null);

    try {
      const updated = await updateTimeBlock(block.id, { status: nextStatus });
      updateScheduleBlock(updated);
      if (editingBlock?.id === block.id) {
        setEditingBlock(updated);
        setBlockEditForm((current) => ({ ...current, status: updated.status }));
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to update time block status");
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
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to update Google Calendar sync setting");
    }
  }

  async function handleSyncTimeBlock(block: TimeBlock) {
    setError(null);

    try {
      await syncGoogleTimeBlock(block.id);
      setScheduleWeek(await getScheduleWeek(weekDays[0].key));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to sync time block");
    }
  }

  async function handleDeleteGoogleEvent(block: TimeBlock) {
    setError(null);

    try {
      const updated = await deleteGoogleCalendarEvent(block.id);
      updateScheduleBlock(updated);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to remove Google Calendar event");
    }
  }

  async function refreshCurrentSchedule() {
    setScheduleWeek(await getScheduleWeek(weekDays[0].key));
  }

  const totalHabitCompletions =
    weeklyReview?.habit_completion_counts.reduce((total, habit) => total + habit.completed_count, 0) ?? 0;
  const pageTitle =
    activeView === "today"
      ? "Today"
      : activeView === "inbox"
        ? "Universal Inbox"
        : activeView === "habits"
          ? "Habits"
          : activeView === "review"
            ? "Weekly Review"
            : activeView === "planner"
              ? "Planner"
              : activeView === "finances"
                ? "Finances"
                : activeView === "meals"
                  ? "Meals"
                  : activeView === "housework"
                    ? "Housework"
                    : activeView === "fitness"
                      ? "Fitness"
                      : activeView === "reminders"
                        ? "Reminders"
                        : activeView === "insights"
                          ? "Insights"
                          : activeView === "assistant"
                            ? "Assistant"
                            : activeView === "calendar"
                              ? "Calendar"
                              : activeView === "settings"
                                ? "Settings"
                                : "System";

  return (
    <main className="min-h-screen bg-stone-50 pb-24 text-slate-950 md:pb-0">
      <OfflineBanner />
      <CommandPalette
        isOpen={isCommandPaletteOpen}
        onClose={() => setIsCommandPaletteOpen(false)}
        onNavigate={(view) => navigate(view)}
      />
      <InstallPrompt />
      <UpdateAvailablePrompt />
      <div className="mx-auto flex w-full max-w-6xl flex-col gap-6 px-4 py-5 sm:px-6 md:gap-8 md:py-8 lg:px-8">
        <header className="flex flex-col gap-5 border-b border-stone-200 pb-6">
          <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
            <div>
              <p className="text-sm font-medium uppercase text-cyan-700">Life Assistant</p>
              <h1 className="mt-2 text-3xl font-semibold text-slate-950">{pageTitle}</h1>
            </div>
            <div className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4 lg:min-w-[36rem]">
              <div className="rounded-lg border border-stone-200 bg-white px-4 py-3">
                <p className="text-stone-500">Tasks</p>
                <p className="mt-1 text-2xl font-semibold">{tasks.length}</p>
              </div>
              <div className="rounded-lg border border-stone-200 bg-white px-4 py-3">
                <p className="text-stone-500">Open</p>
                <p className="mt-1 text-2xl font-semibold">{openTaskCount}</p>
              </div>
              <div className="rounded-lg border border-stone-200 bg-white px-4 py-3">
                <p className="text-stone-500">Inbox</p>
                <p className="mt-1 text-2xl font-semibold">{unprocessedInboxItems.length}</p>
              </div>
              <div className="rounded-lg border border-stone-200 bg-white px-4 py-3">
                <p className="text-stone-500">Habits</p>
                <p className="mt-1 text-2xl font-semibold">
                  {todayHabitCount}/{habits.length}
                </p>
              </div>
            </div>
          </div>

          <nav className="hidden flex-wrap gap-2 md:flex">
            <button
              type="button"
              className={`inline-flex min-h-10 items-center gap-2 rounded-md px-4 py-2 text-sm font-semibold transition ${
                activeView === "today"
                  ? "bg-cyan-800 text-white"
                  : "border border-stone-300 bg-white text-slate-700 hover:border-cyan-700 hover:text-cyan-800"
              }`}
              onClick={() => navigate("today")}
            >
              <ListTodo className="h-4 w-4" aria-hidden="true" />
              Today
            </button>
            <button
              type="button"
              className={`inline-flex min-h-10 items-center gap-2 rounded-md px-4 py-2 text-sm font-semibold transition ${
                activeView === "inbox"
                  ? "bg-cyan-800 text-white"
                  : "border border-stone-300 bg-white text-slate-700 hover:border-cyan-700 hover:text-cyan-800"
              }`}
              onClick={() => navigate("inbox")}
            >
              <Inbox className="h-4 w-4" aria-hidden="true" />
              Inbox
              <span className="rounded-full bg-white/20 px-2 py-0.5 text-xs">{unprocessedInboxItems.length}</span>
            </button>
            <button
              type="button"
              className={`inline-flex min-h-10 items-center gap-2 rounded-md px-4 py-2 text-sm font-semibold transition ${
                activeView === "habits"
                  ? "bg-cyan-800 text-white"
                  : "border border-stone-300 bg-white text-slate-700 hover:border-cyan-700 hover:text-cyan-800"
              }`}
              onClick={() => navigate("habits")}
            >
              <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
              Habits
            </button>
            <button
              type="button"
              className={`inline-flex min-h-10 items-center gap-2 rounded-md px-4 py-2 text-sm font-semibold transition ${
                activeView === "review"
                  ? "bg-cyan-800 text-white"
                  : "border border-stone-300 bg-white text-slate-700 hover:border-cyan-700 hover:text-cyan-800"
              }`}
              onClick={() => navigate("review")}
            >
              <FileText className="h-4 w-4" aria-hidden="true" />
              Review
            </button>
            <button
              type="button"
              className={`inline-flex min-h-10 items-center gap-2 rounded-md px-4 py-2 text-sm font-semibold transition ${
                activeView === "planner"
                  ? "bg-cyan-800 text-white"
                  : "border border-stone-300 bg-white text-slate-700 hover:border-cyan-700 hover:text-cyan-800"
              }`}
              onClick={() => navigate("planner")}
            >
              <CalendarDays className="h-4 w-4" aria-hidden="true" />
              Planner
            </button>
            {isModuleEnabled("finance") ? (
              <button
                type="button"
                className={`inline-flex min-h-10 items-center gap-2 rounded-md px-4 py-2 text-sm font-semibold transition ${
                  activeView === "finances"
                    ? "bg-cyan-800 text-white"
                    : "border border-stone-300 bg-white text-slate-700 hover:border-cyan-700 hover:text-cyan-800"
                }`}
                onClick={() => navigate("finances")}
              >
                <DollarSign className="h-4 w-4" aria-hidden="true" />
                Finances
              </button>
            ) : null}
            {isModuleEnabled("meals") ? <button
              type="button"
              className={`inline-flex min-h-10 items-center gap-2 rounded-md px-4 py-2 text-sm font-semibold transition ${
                activeView === "meals"
                  ? "bg-cyan-800 text-white"
                  : "border border-stone-300 bg-white text-slate-700 hover:border-cyan-700 hover:text-cyan-800"
              }`}
              onClick={() => navigate("meals")}
            >
              <Utensils className="h-4 w-4" aria-hidden="true" />
              Meals
            </button> : null}
            {isModuleEnabled("housework") ? <button
              type="button"
              className={`inline-flex min-h-10 items-center gap-2 rounded-md px-4 py-2 text-sm font-semibold transition ${
                activeView === "housework"
                  ? "bg-cyan-800 text-white"
                  : "border border-stone-300 bg-white text-slate-700 hover:border-cyan-700 hover:text-cyan-800"
              }`}
              onClick={() => navigate("housework")}
            >
              <Home className="h-4 w-4" aria-hidden="true" />
              Housework
            </button> : null}
            {isModuleEnabled("fitness") ? <button
              type="button"
              className={`inline-flex min-h-10 items-center gap-2 rounded-md px-4 py-2 text-sm font-semibold transition ${
                activeView === "fitness"
                  ? "bg-cyan-800 text-white"
                  : "border border-stone-300 bg-white text-slate-700 hover:border-cyan-700 hover:text-cyan-800"
              }`}
              onClick={() => navigate("fitness")}
            >
              <Dumbbell className="h-4 w-4" aria-hidden="true" />
              Fitness
            </button> : null}
            {isModuleEnabled("reminders") ? <button
              type="button"
              className={`inline-flex min-h-10 items-center gap-2 rounded-md px-4 py-2 text-sm font-semibold transition ${
                activeView === "reminders"
                  ? "bg-cyan-800 text-white"
                  : "border border-stone-300 bg-white text-slate-700 hover:border-cyan-700 hover:text-cyan-800"
              }`}
              onClick={() => navigate("reminders")}
            >
              <Bell className="h-4 w-4" aria-hidden="true" />
              Reminders
              {todayDashboard?.overdue_reminders.length ? <span className="rounded-full bg-white/20 px-2 py-0.5 text-xs">{todayDashboard.overdue_reminders.length}</span> : null}
            </button> : null}
            <button
              type="button"
              className={`inline-flex min-h-10 items-center gap-2 rounded-md px-4 py-2 text-sm font-semibold transition ${
                activeView === "insights"
                  ? "bg-cyan-800 text-white"
                  : "border border-stone-300 bg-white text-slate-700 hover:border-cyan-700 hover:text-cyan-800"
              }`}
              onClick={() => navigate("insights")}
            >
              <Lightbulb className="h-4 w-4" aria-hidden="true" />
              Insights
              {todayDashboard?.top_insights.length ? <span className="rounded-full bg-white/20 px-2 py-0.5 text-xs">{todayDashboard.top_insights.length}</span> : null}
            </button>
            <button
              type="button"
              className={`inline-flex min-h-10 items-center gap-2 rounded-md px-4 py-2 text-sm font-semibold transition ${
                activeView === "assistant"
                  ? "bg-cyan-800 text-white"
                  : "border border-stone-300 bg-white text-slate-700 hover:border-cyan-700 hover:text-cyan-800"
              }`}
              onClick={() => navigate("assistant")}
            >
              <Bot className="h-4 w-4" aria-hidden="true" />
              Assistant
            </button>
            <button
              type="button"
              className="inline-flex min-h-10 items-center gap-2 rounded-md border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800"
              onClick={() => setIsCommandPaletteOpen(true)}
            >
              <Command className="h-4 w-4" aria-hidden="true" />
              Cmd K
            </button>
            {isModuleEnabled("calendar") ? <button
              type="button"
              className={`inline-flex min-h-10 items-center gap-2 rounded-md px-4 py-2 text-sm font-semibold transition ${
                activeView === "calendar"
                  ? "bg-cyan-800 text-white"
                  : "border border-stone-300 bg-white text-slate-700 hover:border-cyan-700 hover:text-cyan-800"
              }`}
              onClick={() => navigate("calendar")}
            >
              <CalendarCheck className="h-4 w-4" aria-hidden="true" />
              Calendar
            </button> : null}
            <button
              type="button"
              className={`inline-flex min-h-10 items-center gap-2 rounded-md px-4 py-2 text-sm font-semibold transition ${
                activeView === "settings"
                  ? "bg-cyan-800 text-white"
                  : "border border-stone-300 bg-white text-slate-700 hover:border-cyan-700 hover:text-cyan-800"
              }`}
              onClick={() => navigate("settings")}
            >
              <Settings className="h-4 w-4" aria-hidden="true" />
              Settings
              {todayDashboard?.setup_warnings.length ? <span className="rounded-full bg-white/20 px-2 py-0.5 text-xs">{todayDashboard.setup_warnings.length}</span> : null}
            </button>
            <button
              type="button"
              className={`inline-flex min-h-10 items-center gap-2 rounded-md px-4 py-2 text-sm font-semibold transition ${
                activeView === "system"
                  ? "bg-cyan-800 text-white"
                  : "border border-stone-300 bg-white text-slate-700 hover:border-cyan-700 hover:text-cyan-800"
              }`}
              onClick={() => navigate("system")}
            >
              <ShieldCheck className="h-4 w-4" aria-hidden="true" />
              System
              {coreReviewItems.length > 0 ? <span className="rounded-full bg-white/20 px-2 py-0.5 text-xs">{coreReviewItems.length}</span> : null}
            </button>
            <button
              type="button"
              className="inline-flex min-h-10 items-center gap-2 rounded-md border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800"
              onClick={() => void auth.lock()}
            >
              <LockKeyhole className="h-4 w-4" aria-hidden="true" />
              Lock
            </button>
          </nav>
        </header>

        {error ? (
          <div className="rounded-md border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">{error}</div>
        ) : null}

        {activeView === "today" ? (
          <>
            <form onSubmit={handleCaptureSubmit} className="rounded-lg border border-stone-200 bg-white p-4 shadow-sm">
              <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
                <label className="sr-only" htmlFor="quick-capture">
                  Quick capture
                </label>
                <input
                  id="quick-capture"
                  className="min-h-11 flex-1 rounded-md border border-stone-300 px-3 py-2 text-base outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                  value={capture}
                  onChange={(event) => setCapture(event.target.value)}
                  placeholder="Capture a thought, reminder, link, or decision"
                />
                <label className="sr-only" htmlFor="capture-type">
                  Capture type
                </label>
                <select
                  id="capture-type"
                  className="min-h-11 rounded-md border border-stone-300 px-3 py-2 text-base outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                  value={captureType}
                  onChange={(event) => setCaptureType(event.target.value)}
                >
                  <option value="note">Note</option>
                  <option value="action">Action</option>
                  <option value="schedule">Schedule request</option>
                  <option value="task">Task</option>
                  <option value="idea">Idea</option>
                  <option value="link">Link</option>
                </select>
                <button
                  type="submit"
                  className="inline-flex min-h-11 items-center justify-center gap-2 rounded-md bg-cyan-800 px-4 py-2 text-sm font-semibold text-white transition hover:bg-cyan-900 disabled:cursor-not-allowed disabled:bg-stone-400"
                  disabled={isCapturing}
                >
                  {isCapturing ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <Send className="h-4 w-4" aria-hidden="true" />}
                  Capture
                </button>
              </div>
            </form>

            <section className="rounded-lg border border-stone-200 bg-white p-4 shadow-sm">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <h2 className="text-lg font-semibold">Assistant and Commands</h2>
                  <p className="mt-1 text-sm text-stone-500">Ask about local app data or run deterministic commands from one place.</p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    className="inline-flex min-h-10 items-center gap-2 rounded-md bg-cyan-800 px-3 py-2 text-sm font-semibold text-white hover:bg-cyan-900"
                    onClick={() => navigate("assistant")}
                  >
                    <Bot className="h-4 w-4" aria-hidden="true" />
                    Ask Assistant
                  </button>
                  <button
                    type="button"
                    className="inline-flex min-h-10 items-center gap-2 rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 hover:border-cyan-700 hover:text-cyan-800"
                    onClick={() => setIsCommandPaletteOpen(true)}
                  >
                    <Command className="h-4 w-4" aria-hidden="true" />
                    Command Palette
                  </button>
                </div>
              </div>
            </section>

            <section className="sticky top-2 z-20 rounded-lg border border-cyan-100 bg-white/95 p-3 shadow-sm backdrop-blur md:hidden">
              <div className="grid grid-cols-3 gap-2 text-center text-xs">
                <div>
                  <p className="font-semibold text-slate-950">{todayDashboard?.today_time_blocks[0]?.title ?? "No block"}</p>
                  <p className="text-stone-500">next</p>
                </div>
                <div>
                  <p className="font-semibold text-slate-950">{todayDashboard?.open_review_items.length ?? 0}</p>
                  <p className="text-stone-500">review</p>
                </div>
                <div>
                  <p className="font-semibold text-slate-950">{todayDashboard?.overdue_reminders.length ?? 0}</p>
                  <p className="text-stone-500">overdue</p>
                </div>
              </div>
            </section>

            {todayDashboard?.setup_status && todayDashboard.setup_status.onboarding_status !== "completed" ? (
              <section className="rounded-lg border border-amber-200 bg-amber-50 p-4 shadow-sm">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                  <div>
                    <h2 className="text-lg font-semibold text-amber-950">Setup is still in progress</h2>
                    <p className="mt-1 text-sm text-amber-800">
                      {String(todayDashboard.setup_status.completion_percentage ?? 0)}% complete - current step: {String(todayDashboard.setup_status.current_step ?? "welcome")}
                    </p>
                  </div>
                  <button
                    type="button"
                    className="inline-flex min-h-10 items-center justify-center rounded-md bg-cyan-800 px-3 py-2 text-sm font-semibold text-white hover:bg-cyan-900"
                    onClick={() => navigate("settings")}
                  >
                    Continue Setup
                  </button>
                </div>
              </section>
            ) : null}

            {todayDashboard?.top_insights.length ? (
              <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
                <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                  <div>
                    <h2 className="text-xl font-semibold">Today Insights</h2>
                    <p className="mt-1 text-sm text-stone-500">Top rule-based signals for schedule, health, modules, and system state.</p>
                  </div>
                  <button
                    type="button"
                    className="inline-flex min-h-10 items-center gap-2 rounded-md border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800"
                    onClick={() => navigate("insights")}
                  >
                    <Lightbulb className="h-4 w-4" aria-hidden="true" />
                    Open Insights
                  </button>
                </div>
                <div className="grid gap-3 md:grid-cols-3">
                  {todayDashboard.top_insights.slice(0, 3).map((insight) => (
                    <article key={insight.id} className="rounded-lg border border-stone-200 bg-stone-50 px-4 py-3">
                      <div className="mb-2 flex flex-wrap items-center gap-2">
                        <span className="rounded-full bg-white px-2 py-0.5 text-xs font-semibold uppercase text-stone-600 ring-1 ring-stone-200">{insight.severity}</span>
                        <span className="text-xs capitalize text-stone-500">{insight.source_module.replace("_", " ")}</span>
                      </div>
                      <p className="font-semibold text-slate-950">{insight.title}</p>
                      {insight.description ? <p className="mt-1 text-sm leading-6 text-stone-600">{insight.description}</p> : null}
                    </article>
                  ))}
                </div>
              </section>
            ) : null}

            <section className="grid gap-6 lg:grid-cols-[360px_1fr]">
              <form onSubmit={handleDailyCheckInSubmit} className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
                <div className="mb-4">
                  <h2 className="text-xl font-semibold">Daily Check-In</h2>
                  <p className="mt-1 text-sm text-stone-500">{formatDate(todayKey)}</p>
                </div>
                <div className="grid gap-3">
                  <div className="grid grid-cols-3 gap-3">
                    <label className="grid gap-1 text-sm font-medium text-slate-700">
                      Mood
                      <input type="number" min={1} max={10} className="rounded-md border border-stone-300 px-3 py-2" value={checkInForm.mood_score} onChange={(event) => setCheckInForm((current) => ({ ...current, mood_score: event.target.value }))} />
                    </label>
                    <label className="grid gap-1 text-sm font-medium text-slate-700">
                      Energy
                      <input type="number" min={1} max={10} className="rounded-md border border-stone-300 px-3 py-2" value={checkInForm.energy_score} onChange={(event) => setCheckInForm((current) => ({ ...current, energy_score: event.target.value }))} />
                    </label>
                    <label className="grid gap-1 text-sm font-medium text-slate-700">
                      Sleep
                      <input type="number" min={1} max={10} className="rounded-md border border-stone-300 px-3 py-2" value={checkInForm.sleep_quality_score} onChange={(event) => setCheckInForm((current) => ({ ...current, sleep_quality_score: event.target.value }))} />
                    </label>
                  </div>
                  <label className="grid gap-1 text-sm font-medium text-slate-700">
                    Today focus
                    <input className="rounded-md border border-stone-300 px-3 py-2" value={checkInForm.focus_text} onChange={(event) => setCheckInForm((current) => ({ ...current, focus_text: event.target.value }))} placeholder="What matters most today?" />
                  </label>
                  <button type="submit" className="inline-flex min-h-10 items-center justify-center gap-2 rounded-md bg-cyan-800 px-3 py-2 text-sm font-semibold text-white disabled:bg-stone-400" disabled={isSavingCheckIn}>
                    {isSavingCheckIn ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <CheckCircle2 className="h-4 w-4" aria-hidden="true" />}
                    Save check-in
                  </button>
                </div>
              </form>

              <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
                <div className="mb-4 flex items-center justify-between">
                  <h2 className="text-xl font-semibold">Today's Schedule</h2>
                  <span className="text-sm text-stone-500">{todayDashboard?.conflicts_for_today.length ?? 0} conflicts</span>
                </div>
                {!todayDashboard?.today_time_blocks.length ? (
                  <div className="rounded-lg border border-dashed border-stone-300 bg-stone-50 px-4 py-8 text-center text-stone-600">
                    Nothing scheduled today.
                  </div>
                ) : (
                  <div className="grid gap-3">
                    {todayDashboard.today_time_blocks.map((block) => (
                      <article key={block.id} className="rounded-lg border border-stone-200 bg-stone-50 p-3">
                        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                          <div>
                            <p className="font-semibold text-slate-950">{block.title}</p>
                            <p className="mt-1 text-sm text-stone-600">{formatTime(block.start_time)}-{formatTime(block.end_time)} - {block.category} - {block.status}</p>
                          </div>
                          <div className="flex flex-wrap gap-2">
                            <button type="button" className="rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm font-semibold text-emerald-800" onClick={() => void handleBlockStatus(block, "completed")}>
                              Complete
                            </button>
                            <button type="button" className="rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700" onClick={() => void handleBlockStatus(block, "skipped")}>
                              Skip
                            </button>
                          </div>
                        </div>
                      </article>
                    ))}
                  </div>
                )}
              </section>
            </section>

            <section className="grid gap-6 lg:grid-cols-2">
              <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
                <h2 className="mb-4 text-xl font-semibold">Top Priorities</h2>
                {!todayDashboard?.top_priority_action_items.length ? (
                  <p className="rounded-lg border border-dashed border-stone-300 bg-stone-50 px-4 py-8 text-center text-stone-600">No priority actions queued.</p>
                ) : (
                  <div className="grid gap-3">
                    {todayDashboard.top_priority_action_items.map((action) => (
                      <article key={action.id} className="rounded-lg border border-stone-200 bg-stone-50 p-3">
                        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                          <div>
                            <p className="font-semibold text-slate-950">{action.title}</p>
                            <p className="mt-1 text-sm text-stone-600">{action.source_module} - {action.priority} - {action.estimated_minutes ?? "?"} min</p>
                          </div>
                          <div className="flex gap-2">
                            <button type="button" className="rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm font-semibold text-emerald-800" onClick={() => void handleActionStatus(action, "completed")}>Complete</button>
                            <button type="button" className="rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700" onClick={() => void handleActionStatus(action, "skipped")}>Skip</button>
                          </div>
                        </div>
                      </article>
                    ))}
                  </div>
                )}
              </section>

              <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
                <h2 className="mb-4 text-xl font-semibold">Needs Review</h2>
                {!todayDashboard?.open_review_items.length ? (
                  <p className="rounded-lg border border-dashed border-stone-300 bg-stone-50 px-4 py-8 text-center text-stone-600">Review queue is clear.</p>
                ) : (
                  <div className="grid gap-3">
                    {todayDashboard.open_review_items.slice(0, 5).map((item) => (
                      <article key={item.id} className="rounded-lg border border-stone-200 bg-stone-50 p-3">
                        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                          <div>
                            <p className="font-semibold text-slate-950">{item.title}</p>
                            <p className="mt-1 text-sm text-stone-600">{item.source_module} - {item.severity}</p>
                          </div>
                          <div className="flex gap-2">
                            <button type="button" className="rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm font-semibold text-emerald-800" onClick={() => void handleReviewStatus(item, "resolved")}>Resolve</button>
                            <button type="button" className="rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700" onClick={() => void handleReviewStatus(item, "dismissed")}>Dismiss</button>
                          </div>
                        </div>
                      </article>
                    ))}
                  </div>
                )}
              </section>
            </section>

            <section className="grid gap-6 lg:grid-cols-3">
              <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
                <h2 className="mb-4 text-xl font-semibold">Due Now</h2>
                {!todayDashboard?.reminders_today.length ? (
                  <p className="rounded-lg border border-dashed border-stone-300 bg-stone-50 px-4 py-8 text-center text-stone-600">No reminders due today.</p>
                ) : (
                  <div className="grid gap-3">
                    {todayDashboard.reminders_today.slice(0, 5).map((reminder) => (
                      <article key={reminder.id} className="rounded-lg border border-stone-200 bg-stone-50 p-3">
                        <p className="font-semibold text-slate-950">{reminder.title}</p>
                        <p className="mt-1 text-sm text-stone-600">{reminder.source_module} - {reminder.priority}</p>
                        <p className="mt-1 text-xs text-stone-500">{reminder.trigger_at ? formatDateTime(reminder.trigger_at) : "No trigger time"}</p>
                      </article>
                    ))}
                  </div>
                )}
              </section>

              <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
                <h2 className="mb-4 text-xl font-semibold">Overdue Reminders</h2>
                {!todayDashboard?.overdue_reminders.length ? (
                  <p className="rounded-lg border border-dashed border-stone-300 bg-stone-50 px-4 py-8 text-center text-stone-600">No overdue reminders.</p>
                ) : (
                  <div className="grid gap-3">
                    {todayDashboard.overdue_reminders.slice(0, 5).map((reminder) => (
                      <article key={reminder.id} className="rounded-lg border border-rose-100 bg-rose-50 p-3">
                        <p className="font-semibold text-rose-950">{reminder.title}</p>
                        <p className="mt-1 text-sm text-rose-700">{reminder.due_at ? formatDateTime(reminder.due_at) : "Past due"}</p>
                      </article>
                    ))}
                  </div>
                )}
              </section>

              <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
                <h2 className="mb-4 text-xl font-semibold">Snoozed</h2>
                {!todayDashboard?.snoozed_reminders.length ? (
                  <p className="rounded-lg border border-dashed border-stone-300 bg-stone-50 px-4 py-8 text-center text-stone-600">Nothing snoozed.</p>
                ) : (
                  <div className="grid gap-3">
                    {todayDashboard.snoozed_reminders.slice(0, 5).map((reminder) => (
                      <article key={reminder.id} className="rounded-lg border border-amber-100 bg-amber-50 p-3">
                        <p className="font-semibold text-amber-950">{reminder.title}</p>
                        <p className="mt-1 text-sm text-amber-700">Until {reminder.snoozed_until ? formatDateTime(reminder.snoozed_until) : "later"}</p>
                      </article>
                    ))}
                  </div>
                )}
              </section>
            </section>

            <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-7">
              <div className="rounded-lg border border-stone-200 bg-white p-4 shadow-sm">
                <p className="text-sm text-stone-500">Meals</p>
                <p className="mt-1 text-2xl font-semibold">{todayDashboard?.meals_today.length ?? 0}</p>
              </div>
              <div className="rounded-lg border border-stone-200 bg-white p-4 shadow-sm">
                <p className="text-sm text-stone-500">Housework</p>
                <p className="mt-1 text-2xl font-semibold">{todayDashboard?.housework_today.length ?? 0}</p>
              </div>
              <div className="rounded-lg border border-stone-200 bg-white p-4 shadow-sm">
                <p className="text-sm text-stone-500">Finance</p>
                <p className="mt-1 text-2xl font-semibold">{todayDashboard?.finance_reminders.length ?? 0}</p>
              </div>
              <div className="rounded-lg border border-stone-200 bg-white p-4 shadow-sm">
                <p className="text-sm text-stone-500">Fitness</p>
                <p className="mt-1 text-2xl font-semibold">{todayDashboard?.fitness_today.length ?? 0}</p>
                <p className="mt-1 text-xs text-stone-500">
                  {todayDashboard?.next_fitness_block ? `${todayDashboard.next_fitness_block.title} next` : "No next block"}
                </p>
                <p className="mt-1 text-xs text-stone-500">
                  Garmin steps week: {summaryValue(todayDashboard?.garmin_summary, "weekly_steps_total")} - VO2: {summaryValue(todayDashboard?.garmin_summary?.latest_vo2_max as Record<string, unknown> | null, "vo2_max", "No data")}
                </p>
              </div>
              <div className="rounded-lg border border-stone-200 bg-white p-4 shadow-sm">
                <p className="text-sm text-stone-500">Reminders</p>
                <p className="mt-1 text-2xl font-semibold">{todayDashboard?.reminders_today.length ?? 0}</p>
                <p className="mt-1 text-xs text-stone-500">{todayDashboard?.overdue_reminders.length ?? 0} overdue</p>
              </div>
              <div className="rounded-lg border border-stone-200 bg-white p-4 shadow-sm">
                <p className="text-sm text-stone-500">Calendar</p>
                <p className="mt-1 text-2xl font-semibold">{todayDashboard?.system_health_summary.calendar_sync_errors ?? 0}</p>
                <p className="mt-1 text-xs text-stone-500">
                  {summaryValue(todayDashboard?.calendar_sync_status, "unsynced_time_blocks_today")} unsynced - {summaryValue(todayDashboard?.calendar_sync_status, "google_busy_conflicts_today")} busy conflicts
                </p>
              </div>
              <div className="rounded-lg border border-stone-200 bg-white p-4 shadow-sm">
                <p className="text-sm text-stone-500">System Alerts</p>
                <p className="mt-1 text-2xl font-semibold">{todayDashboard?.system_health_summary.open_critical_review_items ?? 0}</p>
              </div>
            </section>

            <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
              <div className="mb-4 flex items-center justify-between">
                <h2 className="text-xl font-semibold">Today</h2>
                <span className="text-sm text-stone-500">
                  {todayHabitCount}/{habits.length}
                </span>
              </div>
              {!isLoading && habits.length === 0 ? (
                <div className="rounded-lg border border-dashed border-stone-300 bg-stone-50 px-4 py-8 text-center text-stone-600">
                  No habits yet.
                </div>
              ) : (
                <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                  {habits.map((habit) => {
                    const completed = isHabitCompleted(habit.id, todayKey);
                    return (
                      <button
                        key={habit.id}
                        type="button"
                        className={`flex min-h-12 items-center justify-between gap-3 rounded-md border px-3 py-2 text-left transition ${
                          completed
                            ? "border-emerald-200 bg-emerald-50 text-emerald-900"
                            : "border-stone-200 bg-stone-50 text-slate-800 hover:border-cyan-700"
                        }`}
                        disabled={loggingHabitId === habit.id}
                        onClick={() => void handleLogHabit(habit.id)}
                      >
                        <span className="min-w-0 truncate text-sm font-semibold">{habit.name}</span>
                        {completed ? (
                          <CheckCircle2 className="h-5 w-5 shrink-0 text-emerald-700" aria-hidden="true" />
                        ) : (
                          <Circle className="h-5 w-5 shrink-0 text-stone-400" aria-hidden="true" />
                        )}
                      </button>
                    );
                  })}
                </div>
              )}
            </section>

            <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
              <div className="mb-5 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <h2 className="text-xl font-semibold">System Check</h2>
                  <p className="mt-1 text-sm text-stone-500">Review items, suggested actions, and schedule signals</p>
                </div>
                <button
                  type="button"
                  className="inline-flex min-h-10 items-center justify-center rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800"
                  onClick={() => navigate("system")}
                >
                  Open System
                </button>
              </div>

              <div className="grid gap-4 lg:grid-cols-4">
                <div className="rounded-lg border border-stone-200 bg-stone-50 p-4">
                  <p className="text-sm font-semibold text-slate-700">Open Review</p>
                  <p className="mt-2 text-3xl font-semibold text-slate-950">{coreReviewItems.length}</p>
                  <div className="mt-3 grid gap-2">
                    {coreReviewItems.slice(0, 3).map((item) => (
                      <p key={item.id} className="truncate text-sm text-stone-600">{item.title}</p>
                    ))}
                    {coreReviewItems.length === 0 ? <p className="text-sm text-stone-500">Clear</p> : null}
                  </div>
                </div>

                <div className="rounded-lg border border-stone-200 bg-stone-50 p-4">
                  <p className="text-sm font-semibold text-slate-700">Suggested Actions</p>
                  <p className="mt-2 text-3xl font-semibold text-slate-950">{coreActions.length}</p>
                  <div className="mt-3 grid gap-2">
                    {coreActions.slice(0, 3).map((action) => (
                      <p key={action.id} className="truncate text-sm text-stone-600">{action.title}</p>
                    ))}
                    {coreActions.length === 0 ? <p className="text-sm text-stone-500">No suggestions</p> : null}
                  </div>
                </div>

                <div className="rounded-lg border border-stone-200 bg-stone-50 p-4">
                  <p className="text-sm font-semibold text-slate-700">Failed Imports/Syncs</p>
                  <p className="mt-2 text-3xl font-semibold text-slate-950">{failedImportOrSyncLogs.length}</p>
                  <div className="mt-3 grid gap-2">
                    {failedImportOrSyncLogs.slice(0, 3).map((log) => (
                      <p key={log.id} className="truncate text-sm text-stone-600">{log.message}</p>
                    ))}
                    {failedImportOrSyncLogs.length === 0 ? <p className="text-sm text-stone-500">No recent failures</p> : null}
                  </div>
                </div>

                <div className="rounded-lg border border-stone-200 bg-stone-50 p-4">
                  <p className="text-sm font-semibold text-slate-700">Upcoming Blocks</p>
                  <p className="mt-2 text-3xl font-semibold text-slate-950">{upcomingBlocks.length}</p>
                  <div className="mt-3 grid gap-2">
                    {upcomingBlocks.slice(0, 3).map((block) => (
                      <p key={block.id} className="truncate text-sm text-stone-600">
                        {block.title} - {formatDate(block.date)} {formatTime(block.start_time)}
                      </p>
                    ))}
                    {upcomingBlocks.length === 0 ? <p className="text-sm text-stone-500">Nothing scheduled</p> : null}
                  </div>
                </div>
              </div>
            </section>

            <form onSubmit={handleDailyCloseoutSubmit} className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
              <div className="mb-5">
                <h2 className="text-xl font-semibold">End-of-Day Closeout</h2>
                <p className="mt-1 text-sm text-stone-500">
                  {todayDashboard?.daily_closeout?.completed_at ? `Completed ${formatDateTime(todayDashboard.daily_closeout.completed_at)}` : "Open"}
                </p>
              </div>
              <div className="grid gap-4 lg:grid-cols-3">
                <label className="grid gap-2 text-sm font-medium text-slate-700">
                  Went well
                  <textarea className="min-h-24 rounded-md border border-stone-300 px-3 py-2" value={closeoutForm.went_well} onChange={(event) => setCloseoutForm((current) => ({ ...current, went_well: event.target.value }))} />
                </label>
                <label className="grid gap-2 text-sm font-medium text-slate-700">
                  Blockers
                  <textarea className="min-h-24 rounded-md border border-stone-300 px-3 py-2" value={closeoutForm.blockers} onChange={(event) => setCloseoutForm((current) => ({ ...current, blockers: event.target.value }))} />
                </label>
                <label className="grid gap-2 text-sm font-medium text-slate-700">
                  Carry forward
                  <textarea className="min-h-24 rounded-md border border-stone-300 px-3 py-2" value={closeoutForm.carried_forward_notes} onChange={(event) => setCloseoutForm((current) => ({ ...current, carried_forward_notes: event.target.value }))} />
                </label>
              </div>
              <button type="submit" className="mt-4 inline-flex min-h-10 items-center justify-center gap-2 rounded-md bg-cyan-800 px-4 py-2 text-sm font-semibold text-white disabled:bg-stone-400" disabled={isSavingCloseout}>
                {isSavingCloseout ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <CheckCircle2 className="h-4 w-4" aria-hidden="true" />}
                Complete day
              </button>
            </form>

            <section className="grid gap-6 lg:grid-cols-[380px_1fr]">
              <form onSubmit={handleTaskSubmit} className="h-fit rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
                <div className="mb-5">
                  <h2 className="text-xl font-semibold">Create Task</h2>
                </div>

                <div className="grid gap-4">
                  <label className="grid gap-2 text-sm font-medium text-slate-700">
                    Title
                    <input
                      className="rounded-md border border-stone-300 px-3 py-2 text-base outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                      value={taskForm.title}
                      onChange={(event) => setTaskForm((current) => ({ ...current, title: event.target.value }))}
                      placeholder="Pay rent, plan workout, call dentist"
                    />
                  </label>

                  <label className="grid gap-2 text-sm font-medium text-slate-700">
                    Description
                    <textarea
                      className="min-h-24 rounded-md border border-stone-300 px-3 py-2 text-base outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                      value={taskForm.description ?? ""}
                      onChange={(event) => setTaskForm((current) => ({ ...current, description: event.target.value }))}
                      placeholder="Add a note"
                    />
                  </label>

                  <div className="grid gap-4 sm:grid-cols-2">
                    <label className="grid gap-2 text-sm font-medium text-slate-700">
                      Priority
                      <select
                        className="rounded-md border border-stone-300 px-3 py-2 text-base outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                        value={taskForm.priority}
                        onChange={(event) => setTaskForm((current) => ({ ...current, priority: event.target.value }))}
                      >
                        <option value="low">Low</option>
                        <option value="medium">Medium</option>
                        <option value="high">High</option>
                      </select>
                    </label>

                    <label className="grid gap-2 text-sm font-medium text-slate-700">
                      Status
                      <select
                        className="rounded-md border border-stone-300 px-3 py-2 text-base outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                        value={taskForm.status}
                        onChange={(event) => setTaskForm((current) => ({ ...current, status: event.target.value }))}
                      >
                        <option value="todo">Todo</option>
                        <option value="in_progress">In progress</option>
                        <option value="completed">Completed</option>
                      </select>
                    </label>
                  </div>

                  <div className="grid gap-4 sm:grid-cols-2">
                    <label className="grid gap-2 text-sm font-medium text-slate-700">
                      Area
                      <input
                        className="rounded-md border border-stone-300 px-3 py-2 text-base outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                        value={taskForm.area ?? ""}
                        onChange={(event) => setTaskForm((current) => ({ ...current, area: event.target.value }))}
                        placeholder="Home"
                      />
                    </label>

                    <label className="grid gap-2 text-sm font-medium text-slate-700">
                      Due date
                      <input
                        type="date"
                        className="rounded-md border border-stone-300 px-3 py-2 text-base outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                        value={taskForm.due_date ?? ""}
                        onChange={(event) => setTaskForm((current) => ({ ...current, due_date: event.target.value }))}
                      />
                    </label>
                  </div>

                  <button
                    type="submit"
                    className="mt-2 inline-flex min-h-11 items-center justify-center gap-2 rounded-md bg-cyan-800 px-4 py-2 text-sm font-semibold text-white transition hover:bg-cyan-900 disabled:cursor-not-allowed disabled:bg-stone-400"
                    disabled={isSavingTask}
                  >
                    {isSavingTask ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <Plus className="h-4 w-4" aria-hidden="true" />}
                    {isSavingTask ? "Creating" : "Create task"}
                  </button>
                </div>
              </form>

              <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
                <div className="mb-5 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                  <h2 className="text-xl font-semibold">Tasks</h2>
                  {isLoading ? (
                    <span className="inline-flex items-center gap-2 text-sm text-stone-500">
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      Loading
                    </span>
                  ) : null}
                </div>

                {!isLoading && tasks.length === 0 ? (
                  <div className="rounded-lg border border-dashed border-stone-300 bg-stone-50 px-4 py-10 text-center text-stone-600">
                    No tasks yet.
                  </div>
                ) : (
                  <div className="grid gap-3">
                    {tasks.map((task) => (
                      <article key={task.id} className="rounded-lg border border-stone-200 bg-stone-50 p-4">
                        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                          <div>
                            <h3 className="text-base font-semibold text-slate-950">{task.title}</h3>
                            {task.description ? <p className="mt-2 text-sm leading-6 text-slate-600">{task.description}</p> : null}
                          </div>
                          <span
                            className={`w-fit rounded-full px-3 py-1 text-xs font-semibold capitalize ring-1 ${
                              priorityClass[task.priority] ?? "bg-slate-50 text-slate-700 ring-slate-200"
                            }`}
                          >
                            {task.priority}
                          </span>
                        </div>

                        <div className="mt-4 flex flex-wrap items-center gap-2 text-sm text-stone-600">
                          <span className="rounded-full bg-white px-3 py-1 capitalize ring-1 ring-stone-200">
                            {task.status.replace("_", " ")}
                          </span>
                          {task.area ? <span className="rounded-full bg-white px-3 py-1 ring-1 ring-stone-200">{task.area}</span> : null}
                          <span className="inline-flex items-center gap-1 rounded-full bg-white px-3 py-1 ring-1 ring-stone-200">
                            <CalendarDays className="h-4 w-4" aria-hidden="true" />
                            {formatDate(task.due_date)}
                          </span>
                        </div>
                      </article>
                    ))}
                  </div>
                )}
              </section>
            </section>
          </>
        ) : activeView === "inbox" ? (
          <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
            <div className="mb-5 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="text-xl font-semibold">Unprocessed Items</h2>
                <p className="mt-1 text-sm text-stone-500">{unprocessedInboxItems.length} waiting</p>
              </div>
              {isLoading ? (
                <span className="inline-flex items-center gap-2 text-sm text-stone-500">
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  Loading
                </span>
              ) : null}
            </div>

            {!isLoading && unprocessedInboxItems.length === 0 ? (
              <div className="rounded-lg border border-dashed border-stone-300 bg-stone-50 px-4 py-10 text-center text-stone-600">
                Inbox is clear.
              </div>
            ) : (
              <div className="grid gap-3">
                {unprocessedInboxItems.map((item) => (
                  <article key={item.id} className="rounded-lg border border-stone-200 bg-stone-50 p-4">
                    <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
                      <div>
                        <p className="text-base font-medium leading-7 text-slate-950">{item.content}</p>
                        <div className="mt-3 flex flex-wrap items-center gap-2 text-sm text-stone-600">
                          <span className="rounded-full bg-white px-3 py-1 capitalize ring-1 ring-stone-200">{item.item_type}</span>
                          <span className="rounded-full bg-white px-3 py-1 ring-1 ring-stone-200">{formatDateTime(item.created_at)}</span>
                        </div>
                      </div>
                      <button
                        type="button"
                        className="inline-flex min-h-10 items-center justify-center gap-2 rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm font-semibold text-emerald-800 transition hover:bg-emerald-100 disabled:cursor-not-allowed disabled:bg-stone-100 disabled:text-stone-500"
                        disabled={processingItemId === item.id}
                        onClick={() => void handleMarkProcessed(item.id)}
                      >
                        {processingItemId === item.id ? (
                          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                        ) : (
                          <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                        )}
                        Mark processed
                      </button>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </section>
        ) : activeView === "habits" ? (
          <section className="grid gap-6 lg:grid-cols-[360px_1fr]">
            <form onSubmit={handleHabitSubmit} className="h-fit rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
              <div className="mb-5">
                <h2 className="text-xl font-semibold">Create Habit</h2>
              </div>

              <div className="grid gap-4">
                <label className="grid gap-2 text-sm font-medium text-slate-700">
                  Name
                  <input
                    className="rounded-md border border-stone-300 px-3 py-2 text-base outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                    value={habitForm.name}
                    onChange={(event) => setHabitForm((current) => ({ ...current, name: event.target.value }))}
                    placeholder="Walk, read, stretch"
                  />
                </label>

                <label className="grid gap-2 text-sm font-medium text-slate-700">
                  Area
                  <input
                    className="rounded-md border border-stone-300 px-3 py-2 text-base outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                    value={habitForm.area ?? ""}
                    onChange={(event) => setHabitForm((current) => ({ ...current, area: event.target.value }))}
                    placeholder="Health"
                  />
                </label>

                <label className="grid gap-2 text-sm font-medium text-slate-700">
                  Description
                  <textarea
                    className="min-h-20 rounded-md border border-stone-300 px-3 py-2 text-base outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                    value={habitForm.description ?? ""}
                    onChange={(event) => setHabitForm((current) => ({ ...current, description: event.target.value }))}
                    placeholder="Optional note"
                  />
                </label>

                <button
                  type="submit"
                  className="mt-2 inline-flex min-h-11 items-center justify-center gap-2 rounded-md bg-cyan-800 px-4 py-2 text-sm font-semibold text-white transition hover:bg-cyan-900 disabled:cursor-not-allowed disabled:bg-stone-400"
                  disabled={isSavingHabit}
                >
                  {isSavingHabit ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <Plus className="h-4 w-4" aria-hidden="true" />}
                  {isSavingHabit ? "Creating" : "Create habit"}
                </button>
              </div>
            </form>

            <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
              <div className="mb-5 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                <h2 className="text-xl font-semibold">This Week</h2>
                {isLoading ? (
                  <span className="inline-flex items-center gap-2 text-sm text-stone-500">
                    <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                    Loading
                  </span>
                ) : null}
              </div>

              {!isLoading && habits.length === 0 ? (
                <div className="rounded-lg border border-dashed border-stone-300 bg-stone-50 px-4 py-10 text-center text-stone-600">
                  No habits yet.
                </div>
              ) : (
                <div className="grid gap-4">
                  {habits.map((habit) => (
                    <article key={habit.id} className="rounded-lg border border-stone-200 bg-stone-50 p-4">
                      <div className="mb-4 flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between">
                        <div>
                          <h3 className="text-base font-semibold text-slate-950">{habit.name}</h3>
                          {habit.area ? <p className="mt-1 text-sm text-stone-500">{habit.area}</p> : null}
                        </div>
                      </div>
                      <div className="grid grid-cols-7 gap-2">
                        {weekDays.map((day) => {
                          const completed = isHabitCompleted(habit.id, day.key);
                          return (
                            <button
                              key={day.key}
                              type="button"
                              className={`flex min-h-16 flex-col items-center justify-center rounded-md border text-xs font-semibold transition ${
                                completed
                                  ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                                  : "border-stone-200 bg-white text-stone-500 hover:border-cyan-700 hover:text-cyan-800"
                              }`}
                              disabled={loggingHabitId === habit.id}
                              onClick={() => void handleLogHabit(habit.id, day.key)}
                            >
                              <span>{day.label}</span>
                              <span className="mt-1 text-base">{day.day}</span>
                            </button>
                          );
                        })}
                      </div>
                    </article>
                  ))}
                </div>
              )}
            </section>
          </section>
        ) : activeView === "review" ? (
          <section className="grid gap-6">
            <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
              <div className="mb-5 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <h2 className="text-xl font-semibold">This Week</h2>
                  <p className="mt-1 text-sm text-stone-500">
                    {weeklyReview ? `${formatDate(weeklyReview.week_start)} to ${formatDate(weeklyReview.week_end)}` : "Loading summary"}
                  </p>
                </div>
                {isLoading ? (
                  <span className="inline-flex items-center gap-2 text-sm text-stone-500">
                    <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                    Loading
                  </span>
                ) : null}
              </div>

              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <div className="rounded-lg border border-stone-200 bg-stone-50 px-4 py-3">
                  <p className="text-sm text-stone-500">Completed tasks</p>
                  <p className="mt-1 text-2xl font-semibold">{weeklyReview?.tasks_completed.length ?? 0}</p>
                </div>
                <div className="rounded-lg border border-stone-200 bg-stone-50 px-4 py-3">
                  <p className="text-sm text-stone-500">Overdue tasks</p>
                  <p className="mt-1 text-2xl font-semibold">{weeklyReview?.tasks_overdue.length ?? 0}</p>
                </div>
                <div className="rounded-lg border border-stone-200 bg-stone-50 px-4 py-3">
                  <p className="text-sm text-stone-500">Inbox captured</p>
                  <p className="mt-1 text-2xl font-semibold">{weeklyReview?.inbox_items_captured.length ?? 0}</p>
                </div>
                <div className="rounded-lg border border-stone-200 bg-stone-50 px-4 py-3">
                  <p className="text-sm text-stone-500">Habit completions</p>
                  <p className="mt-1 text-2xl font-semibold">{totalHabitCompletions}</p>
                </div>
              </div>

              <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
                <div className="rounded-lg border border-stone-200 bg-stone-50 px-4 py-3">
                  <p className="text-sm text-stone-500">Next meal plan</p>
                  <p className="mt-1 text-lg font-semibold">{weeklyReview?.next_week_has_meal_plan ? "Ready" : "Missing"}</p>
                </div>
                <div className="rounded-lg border border-stone-200 bg-stone-50 px-4 py-3">
                  <p className="text-sm text-stone-500">Grocery list</p>
                  <p className="mt-1 text-lg font-semibold">{weeklyReview?.next_week_has_grocery_list ? "Ready" : "Missing"}</p>
                </div>
                <div className="rounded-lg border border-stone-200 bg-stone-50 px-4 py-3">
                  <p className="text-sm text-stone-500">Shopping</p>
                  <p className="mt-1 text-lg font-semibold">{weeklyReview?.grocery_shopping_scheduled ? "Scheduled" : "Open"}</p>
                </div>
                <div className="rounded-lg border border-stone-200 bg-stone-50 px-4 py-3">
                  <p className="text-sm text-stone-500">Meal prep</p>
                  <p className="mt-1 text-lg font-semibold">{weeklyReview?.meal_prep_scheduled ? "Scheduled" : "Open"}</p>
                </div>
                <div className="rounded-lg border border-stone-200 bg-stone-50 px-4 py-3">
                  <p className="text-sm text-stone-500">Low-stock staples</p>
                  <p className="mt-1 text-lg font-semibold">{weeklyReview?.pantry_low_stock_count ?? 0}</p>
                </div>
              </div>
            </section>

            <section className="grid gap-6 lg:grid-cols-[1.2fr_0.8fr]">
              <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
                <div className="mb-5 flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div>
                    <h2 className="text-xl font-semibold">Week Summary</h2>
                    <p className="mt-1 text-sm text-stone-500">
                      {dashboardWeeklyReview
                        ? `${formatDate(dashboardWeeklyReview.week_start_date)} to ${formatDate(dashboardWeeklyReview.week_end_date)}`
                        : "Loading weekly dashboard"}
                    </p>
                  </div>
                  <span className="w-fit rounded-full bg-stone-100 px-3 py-1 text-xs font-semibold uppercase text-stone-600">
                    {dashboardWeeklyReview?.existing_weekly_review?.status ?? "draft"}
                  </span>
                </div>

                <div className="grid gap-4">
                  <div className="rounded-lg border border-stone-200 bg-stone-50 px-4 py-3">
                    <p className="text-sm font-semibold text-slate-900">Generated summary</p>
                    <p className="mt-2 text-sm leading-6 text-stone-700">
                      {dashboardWeeklyReview?.existing_weekly_review?.summary ?? "Generate a deterministic summary when you are ready to review the week."}
                    </p>
                  </div>
                  <div className="grid gap-3 md:grid-cols-2">
                    <div className="rounded-lg border border-stone-200 bg-stone-50 px-4 py-3">
                      <p className="text-sm font-semibold text-slate-900">Wins</p>
                      <p className="mt-2 text-sm leading-6 text-stone-700">{dashboardWeeklyReview?.existing_weekly_review?.wins ?? "No wins recorded yet."}</p>
                    </div>
                    <div className="rounded-lg border border-stone-200 bg-stone-50 px-4 py-3">
                      <p className="text-sm font-semibold text-slate-900">Blockers</p>
                      <p className="mt-2 text-sm leading-6 text-stone-700">{dashboardWeeklyReview?.existing_weekly_review?.blockers ?? "No blockers recorded yet."}</p>
                    </div>
                  </div>
                </div>
              </section>

              <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
                <h2 className="text-xl font-semibold">Next Week Setup</h2>
                <p className="mt-1 text-sm text-stone-500">Process requests, detect conflicts, and verify default routines.</p>
                <div className="mt-5 grid gap-2">
                  <button
                    type="button"
                    className="inline-flex min-h-10 items-center justify-center gap-2 rounded-md bg-cyan-800 px-4 py-2 text-sm font-semibold text-white transition hover:bg-cyan-900 disabled:cursor-not-allowed disabled:bg-stone-400"
                    disabled={isSavingWeeklyReview}
                    onClick={() => void handleGenerateDashboardWeeklySummary()}
                  >
                    {isSavingWeeklyReview ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <FileText className="h-4 w-4" aria-hidden="true" />}
                    Generate summary
                  </button>
                  <button
                    type="button"
                    className="inline-flex min-h-10 items-center justify-center gap-2 rounded-md border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800 disabled:cursor-not-allowed disabled:bg-stone-100"
                    disabled={isSettingUpWeek}
                    onClick={() => void handleSetupNextWeek()}
                  >
                    {isSettingUpWeek ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <CalendarDays className="h-4 w-4" aria-hidden="true" />}
                    Setup next week
                  </button>
                  <button
                    type="button"
                    className="inline-flex min-h-10 items-center justify-center gap-2 rounded-md border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800 disabled:cursor-not-allowed disabled:bg-stone-100"
                    disabled={isSavingWeeklyReview}
                    onClick={() => void handleWeeklyCalendarSync()}
                  >
                    Sync Calendar
                  </button>
                  <button
                    type="button"
                    className="inline-flex min-h-10 items-center justify-center gap-2 rounded-md border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800 disabled:cursor-not-allowed disabled:bg-stone-100"
                    disabled={isSavingWeeklyReview}
                    onClick={() => void handleWeeklyBusyImport()}
                  >
                    Import Busy Events
                  </button>
                  <button
                    type="button"
                    className="inline-flex min-h-10 items-center justify-center gap-2 rounded-md border border-emerald-200 bg-emerald-50 px-4 py-2 text-sm font-semibold text-emerald-800 transition hover:bg-emerald-100 disabled:cursor-not-allowed disabled:bg-stone-100 disabled:text-stone-500"
                    disabled={isSavingWeeklyReview || !dashboardWeeklyReview?.existing_weekly_review}
                    onClick={() => void handleCompleteDashboardWeeklyReview()}
                  >
                    <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                    Complete weekly review
                  </button>
                </div>
                {setupSummary ? (
                  <div className="mt-5 rounded-lg border border-cyan-100 bg-cyan-50 px-4 py-3 text-sm text-cyan-950">
                    <p className="font-semibold">{setupSummary.message}</p>
                    <p className="mt-1">
                      {setupSummary.scheduled_requests} scheduled, {setupSummary.pending_requests} pending, {setupSummary.conflicts_found} conflicts.
                    </p>
                    <p className="mt-1 text-cyan-900">Verified: {setupSummary.routines_verified.join(", ")}</p>
                  </div>
                ) : null}
              </section>
            </section>

            <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
              <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <h2 className="text-lg font-semibold">Weekly Insights</h2>
                  <p className="mt-1 text-sm text-stone-500">Trends, missing setup, overload signals, and useful patterns from the rule engine.</p>
                </div>
                <button
                  type="button"
                  className="inline-flex min-h-10 items-center gap-2 rounded-md border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800"
                  onClick={() => navigate("insights")}
                >
                  <Lightbulb className="h-4 w-4" aria-hidden="true" />
                  Review Insights
                </button>
              </div>
              {!dashboardWeeklyReview?.weekly_insights.length ? (
                <p className="text-sm text-stone-500">Run weekly setup or open Insights to generate weekly signals.</p>
              ) : (
                <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
                  {dashboardWeeklyReview.weekly_insights.slice(0, 6).map((insight) => (
                    <article key={insight.id} className="rounded-lg border border-stone-200 bg-stone-50 px-4 py-3">
                      <div className="mb-2 flex flex-wrap items-center gap-2">
                        <span className="rounded-full bg-white px-2 py-0.5 text-xs font-semibold uppercase text-stone-600 ring-1 ring-stone-200">{insight.severity}</span>
                        <span className="text-xs capitalize text-stone-500">{insight.source_module.replace("_", " ")}</span>
                      </div>
                      <p className="font-semibold text-slate-950">{insight.title}</p>
                      {insight.description ? <p className="mt-1 text-sm leading-6 text-stone-600">{insight.description}</p> : null}
                    </article>
                  ))}
                </div>
              )}
            </section>

            <section className="grid gap-6 lg:grid-cols-2">
              <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
                <h2 className="mb-4 text-lg font-semibold">Category Load</h2>
                {!dashboardWeeklyReview?.scheduled_blocks_summary.length ? (
                  <p className="text-sm text-stone-500">No scheduled blocks to summarize.</p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-sm">
                      <thead className="border-b border-stone-200 text-stone-500">
                        <tr>
                          <th className="py-2 pr-3 font-medium">Category</th>
                          <th className="py-2 pr-3 font-medium">Planned</th>
                          <th className="py-2 pr-3 font-medium">Done</th>
                          <th className="py-2 pr-3 font-medium">Skipped</th>
                        </tr>
                      </thead>
                      <tbody>
                        {dashboardWeeklyReview.scheduled_blocks_summary.map((category) => (
                          <tr key={category.category} className="border-b border-stone-100 last:border-0">
                            <td className="py-2 pr-3 font-semibold text-slate-900">{category.category}</td>
                            <td className="py-2 pr-3">{category.planned_minutes} min</td>
                            <td className="py-2 pr-3">{category.completed_minutes} min</td>
                            <td className="py-2 pr-3">{category.skipped_minutes} min</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>

              <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
                <h2 className="mb-4 text-lg font-semibold">Module Summary</h2>
                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="rounded-lg border border-stone-200 bg-stone-50 px-4 py-3">
                    <p className="text-sm text-stone-500">Finance imports</p>
                    <p className="mt-1 text-lg font-semibold">{summaryValue(dashboardWeeklyReview?.finance_summary, "successful_imports")} successful</p>
                    <p className="text-sm text-stone-500">{summaryValue(dashboardWeeklyReview?.finance_summary, "failed_imports")} failed</p>
                  </div>
                  <div className="rounded-lg border border-stone-200 bg-stone-50 px-4 py-3">
                    <p className="text-sm text-stone-500">Meals</p>
                    <p className="mt-1 text-lg font-semibold">{summaryValue(dashboardWeeklyReview?.meals_summary, "planned")} planned</p>
                    <p className="text-sm text-stone-500">{summaryValue(dashboardWeeklyReview?.meals_summary, "skipped")} skipped</p>
                  </div>
                  <div className="rounded-lg border border-stone-200 bg-stone-50 px-4 py-3">
                    <p className="text-sm text-stone-500">Housework</p>
                    <p className="mt-1 text-lg font-semibold">{summaryValue(dashboardWeeklyReview?.housework_summary, "completed")} completed</p>
                    <p className="text-sm text-stone-500">{summaryValue(dashboardWeeklyReview?.housework_summary, "skipped")} skipped</p>
                  </div>
                  <div className="rounded-lg border border-stone-200 bg-stone-50 px-4 py-3">
                    <p className="text-sm text-stone-500">Fitness</p>
                    <p className="mt-1 text-lg font-semibold">{summaryValue(dashboardWeeklyReview?.fitness_summary, "total_mileage")} miles</p>
                    <p className="text-sm text-stone-500">{summaryValue(dashboardWeeklyReview?.fitness_summary, "completed_lifts")} lifts completed</p>
                  </div>
                  <div className="rounded-lg border border-stone-200 bg-stone-50 px-4 py-3">
                    <p className="text-sm text-stone-500">Reminders</p>
                    <p className="mt-1 text-lg font-semibold">{summaryValue(dashboardWeeklyReview?.reminders_summary, "completed_this_week")} completed</p>
                    <p className="text-sm text-stone-500">{summaryValue(dashboardWeeklyReview?.reminders_summary, "overdue")} overdue</p>
                  </div>
                  <div className="rounded-lg border border-stone-200 bg-stone-50 px-4 py-3">
                    <p className="text-sm text-stone-500">Calendar</p>
                    <p className="mt-1 text-lg font-semibold">{summaryValue(dashboardWeeklyReview?.calendar_sync_summary, "status", "disconnected")}</p>
                    <p className="text-sm text-stone-500">{summaryValue(dashboardWeeklyReview?.calendar_sync_summary, "sync_errors")} sync errors</p>
                  </div>
                </div>
              </section>
            </section>

            <section className="grid gap-6 lg:grid-cols-2">
              <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
                <h2 className="mb-4 text-lg font-semibold">Open Review Items</h2>
                {!dashboardWeeklyReview?.open_review_items.length ? (
                  <p className="text-sm text-stone-500">No open review items.</p>
                ) : (
                  <div className="grid gap-3">
                    {dashboardWeeklyReview.open_review_items.slice(0, 6).map((item) => (
                      <div key={item.id} className="rounded-md border border-stone-200 bg-stone-50 px-3 py-2">
                        <p className="font-medium text-slate-900">{item.title}</p>
                        <p className="mt-1 text-sm text-stone-500">{item.source_module} - {item.severity}</p>
                      </div>
                    ))}
                  </div>
                )}
              </section>

              <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
                <h2 className="mb-4 text-lg font-semibold">Schedule Conflicts</h2>
                {!dashboardWeeklyReview?.schedule_conflicts.length ? (
                  <p className="text-sm text-stone-500">No schedule conflicts for this week.</p>
                ) : (
                  <div className="grid gap-3">
                    {dashboardWeeklyReview.schedule_conflicts.slice(0, 6).map((conflict) => (
                      <div key={conflict.id} className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2">
                        <p className="font-medium text-amber-950">{conflict.title}</p>
                        <p className="mt-1 text-sm text-amber-900">{conflict.conflict_type} - {conflict.severity}</p>
                      </div>
                    ))}
                  </div>
                )}
              </section>
            </section>

            <section className="grid gap-6 lg:grid-cols-2">
              <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
                <h2 className="mb-4 text-lg font-semibold">Completed Blocks</h2>
                {!dashboardWeeklyReview?.completed_blocks.length ? (
                  <p className="text-sm text-stone-500">No completed schedule blocks this week.</p>
                ) : (
                  <div className="grid gap-3">
                    {dashboardWeeklyReview.completed_blocks.slice(0, 6).map((block) => (
                      <div key={block.id} className="rounded-md border border-stone-200 bg-stone-50 px-3 py-2">
                        <p className="font-medium text-slate-900">{block.title}</p>
                        <p className="mt-1 text-sm text-stone-500">{formatDate(block.date)} - {block.category}</p>
                      </div>
                    ))}
                  </div>
                )}
              </section>

              <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
                <h2 className="mb-4 text-lg font-semibold">Skipped / Missed</h2>
                {!dashboardWeeklyReview?.skipped_blocks.length && !dashboardWeeklyReview?.action_items_skipped.length ? (
                  <p className="text-sm text-stone-500">No skipped schedule blocks or action items.</p>
                ) : (
                  <div className="grid gap-3">
                    {dashboardWeeklyReview?.skipped_blocks.slice(0, 4).map((block) => (
                      <div key={`block-${block.id}`} className="rounded-md border border-stone-200 bg-stone-50 px-3 py-2">
                        <p className="font-medium text-slate-900">{block.title}</p>
                        <p className="mt-1 text-sm text-stone-500">{formatDate(block.date)} - skipped block</p>
                      </div>
                    ))}
                    {dashboardWeeklyReview?.action_items_skipped.slice(0, 4).map((action) => (
                      <div key={`action-${action.id}`} className="rounded-md border border-stone-200 bg-stone-50 px-3 py-2">
                        <p className="font-medium text-slate-900">{action.title}</p>
                        <p className="mt-1 text-sm text-stone-500">{action.source_module} - skipped action</p>
                      </div>
                    ))}
                  </div>
                )}
              </section>
            </section>

            <section className="grid gap-6 lg:grid-cols-2">
              <div className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
                <h2 className="mb-4 text-lg font-semibold">Tasks Completed</h2>
                {!weeklyReview?.tasks_completed.length ? (
                  <p className="text-sm text-stone-500">No completed tasks this week.</p>
                ) : (
                  <div className="grid gap-3">
                    {weeklyReview.tasks_completed.map((task) => (
                      <div key={task.id} className="rounded-md border border-stone-200 bg-stone-50 px-3 py-2">
                        <p className="font-medium text-slate-900">{task.title}</p>
                        {task.completed_at ? <p className="mt-1 text-sm text-stone-500">{formatDateTime(task.completed_at)}</p> : null}
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
                <h2 className="mb-4 text-lg font-semibold">Overdue Tasks</h2>
                {!weeklyReview?.tasks_overdue.length ? (
                  <p className="text-sm text-stone-500">No overdue tasks.</p>
                ) : (
                  <div className="grid gap-3">
                    {weeklyReview.tasks_overdue.map((task) => (
                      <div key={task.id} className="rounded-md border border-stone-200 bg-stone-50 px-3 py-2">
                        <p className="font-medium text-slate-900">{task.title}</p>
                        <p className="mt-1 text-sm text-stone-500">{formatDate(task.due_date)}</p>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </section>

            <section className="grid gap-6 lg:grid-cols-2">
              <div className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
                <h2 className="mb-4 text-lg font-semibold">Inbox Captured</h2>
                {!weeklyReview?.inbox_items_captured.length ? (
                  <p className="text-sm text-stone-500">No inbox items captured this week.</p>
                ) : (
                  <div className="grid gap-3">
                    {weeklyReview.inbox_items_captured.map((item) => (
                      <div key={item.id} className="rounded-md border border-stone-200 bg-stone-50 px-3 py-2">
                        <p className="font-medium text-slate-900">{item.content}</p>
                        <p className="mt-1 text-sm capitalize text-stone-500">{item.item_type}</p>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
                <h2 className="mb-4 text-lg font-semibold">Habit Counts</h2>
                {!weeklyReview?.habit_completion_counts.length ? (
                  <p className="text-sm text-stone-500">No habits to summarize.</p>
                ) : (
                  <div className="grid gap-3">
                    {weeklyReview.habit_completion_counts.map((habit) => (
                      <div key={habit.habit_id} className="flex items-center justify-between rounded-md border border-stone-200 bg-stone-50 px-3 py-2">
                        <span className="font-medium text-slate-900">{habit.habit_name}</span>
                        <span className="rounded-full bg-white px-3 py-1 text-sm font-semibold text-cyan-800 ring-1 ring-stone-200">
                          {habit.completed_count}/7
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </section>

            <section className="grid gap-6 lg:grid-cols-2">
              <div className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
                <h2 className="mb-4 text-lg font-semibold">Meals That Worked</h2>
                {!weeklyReview?.recipes_worked_well.length ? (
                  <p className="text-sm text-stone-500">No cooked meals logged this week.</p>
                ) : (
                  <div className="grid gap-3">
                    {weeklyReview.recipes_worked_well.map((recipe) => (
                      <div key={recipe} className="rounded-md border border-stone-200 bg-stone-50 px-3 py-2">
                        <p className="font-medium text-slate-900">{recipe}</p>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
                <h2 className="mb-4 text-lg font-semibold">Meals Skipped</h2>
                {!weeklyReview?.meals_skipped.length ? (
                  <p className="text-sm text-stone-500">No skipped meals logged this week.</p>
                ) : (
                  <div className="grid gap-3">
                    {weeklyReview.meals_skipped.map((meal) => (
                      <div key={meal} className="rounded-md border border-stone-200 bg-stone-50 px-3 py-2">
                        <p className="font-medium text-slate-900">{meal}</p>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </section>

            <section className="grid gap-6 lg:grid-cols-2">
              <div className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
                <h2 className="mb-4 text-lg font-semibold">Housework Progress</h2>
                {!weeklyReview?.housework_rooms_cleaned.length ? (
                  <p className="text-sm text-stone-500">No rooms marked complete this week.</p>
                ) : (
                  <div className="grid gap-3">
                    {weeklyReview.housework_rooms_cleaned.map((room) => (
                      <div key={room} className="rounded-md border border-stone-200 bg-stone-50 px-3 py-2">
                        <p className="font-medium text-slate-900">{room}</p>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
                <h2 className="mb-4 text-lg font-semibold">Next Week Housework</h2>
                <div className="grid gap-3">
                  <div className="rounded-md border border-stone-200 bg-stone-50 px-3 py-2">
                    <p className="text-sm text-stone-500">Suggested load</p>
                    <p className="mt-1 font-semibold">{weeklyReview?.housework_suggested_next_week_minutes ?? 0} minutes</p>
                  </div>
                  <div className="rounded-md border border-stone-200 bg-stone-50 px-3 py-2">
                    <p className="text-sm text-stone-500">Rooms building up</p>
                    <p className="mt-1 font-medium">
                      {weeklyReview?.housework_rooms_building_up.length ? weeklyReview.housework_rooms_building_up.join(", ") : "None"}
                    </p>
                  </div>
                  <div className="rounded-md border border-stone-200 bg-stone-50 px-3 py-2">
                    <p className="text-sm text-stone-500">Skipped jobs</p>
                    <p className="mt-1 font-medium">
                      {weeklyReview?.housework_jobs_skipped.length ? weeklyReview.housework_jobs_skipped.join(", ") : "None"}
                    </p>
                  </div>
                </div>
              </div>
            </section>

            <form onSubmit={handleWeeklyReviewSubmit} className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
              <div className="mb-5">
                <h2 className="text-xl font-semibold">Reflection</h2>
                {weeklyReview?.latest_review ? (
                  <p className="mt-1 text-sm text-stone-500">Last saved {formatDateTime(weeklyReview.latest_review.created_at)}</p>
                ) : null}
              </div>

              <div className="grid gap-4">
                <label className="grid gap-2 text-sm font-medium text-slate-700">
                  Weekly reflection
                  <textarea
                    className="min-h-32 rounded-md border border-stone-300 px-3 py-2 text-base outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                    value={weeklyReviewForm.reflection}
                    onChange={(event) => setWeeklyReviewForm((current) => ({ ...current, reflection: event.target.value }))}
                    placeholder="What worked, what felt stuck, what should change?"
                  />
                </label>

                <label className="grid gap-2 text-sm font-medium text-slate-700">
                  Priorities for next week
                  <textarea
                    className="min-h-32 rounded-md border border-stone-300 px-3 py-2 text-base outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                    value={weeklyReviewForm.priorities_next_week}
                    onChange={(event) => setWeeklyReviewForm((current) => ({ ...current, priorities_next_week: event.target.value }))}
                    placeholder="Choose the few things that would make next week easier."
                  />
                </label>

                <button
                  type="submit"
                  className="inline-flex min-h-11 w-fit items-center justify-center gap-2 rounded-md bg-cyan-800 px-4 py-2 text-sm font-semibold text-white transition hover:bg-cyan-900 disabled:cursor-not-allowed disabled:bg-stone-400"
                  disabled={isSavingWeeklyReview}
                >
                  {isSavingWeeklyReview ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <CheckCircle2 className="h-4 w-4" aria-hidden="true" />}
                  {isSavingWeeklyReview ? "Saving" : "Save review"}
                </button>
              </div>
            </form>
          </section>
        ) : activeView === "planner" ? (
          <section className="grid gap-6">
            <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
              <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
                <div>
                  <h2 className="text-xl font-semibold">Weekly Planner</h2>
                  <p className="mt-1 text-sm text-stone-500">
                    {scheduleWeek ? `${formatDate(scheduleWeek.week_start)} to ${formatDate(scheduleWeek.week_end)}` : "No draft schedule yet"}
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    className="inline-flex min-h-10 items-center justify-center gap-2 rounded-md bg-cyan-800 px-4 py-2 text-sm font-semibold text-white transition hover:bg-cyan-900 disabled:cursor-not-allowed disabled:bg-stone-400"
                    disabled={isGeneratingWeek}
                    onClick={() => void handleGenerateWeek()}
                  >
                    {isGeneratingWeek ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <CalendarDays className="h-4 w-4" aria-hidden="true" />}
                    Generate My Week
                  </button>
                  <button
                    type="button"
                    className="inline-flex min-h-10 items-center justify-center gap-2 rounded-md border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800 disabled:cursor-not-allowed disabled:bg-stone-100"
                    disabled={isGeneratingDay}
                    onClick={() => void handleGenerateDay()}
                  >
                    {isGeneratingDay ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <ListTodo className="h-4 w-4" aria-hidden="true" />}
                    Plan Today
                  </button>
                </div>
              </div>

              {scheduleWeek?.conflicts.length ? (
                <div className="mt-5 rounded-lg border border-amber-200 bg-amber-50 p-4">
                  <h3 className="text-sm font-semibold text-amber-900">Conflicts</h3>
                  <div className="mt-2 grid gap-2">
                    {scheduleWeek.conflicts.map((conflict) => (
                      <p key={conflict} className="text-sm text-amber-900">
                        {conflict}
                      </p>
                    ))}
                  </div>
                </div>
              ) : null}
            </section>

            <SchedulingPanel weekStart={weekDays[0].key} onScheduleChanged={refreshCurrentSchedule} />

            <section className="grid gap-4 xl:grid-cols-7">
              {(scheduleWeek?.days ?? weekDays.map((day) => ({ date: day.key, day_of_week: 0, daily_plan: null, time_blocks: [] }))).map((day) => (
                <article key={day.date} className="rounded-lg border border-stone-200 bg-white p-4 shadow-sm">
                  <div className="mb-4">
                    <p className="text-sm font-semibold text-slate-900">
                      {new Intl.DateTimeFormat(undefined, { weekday: "short" }).format(new Date(`${day.date}T00:00:00`))}
                    </p>
                    <p className="mt-1 text-sm text-stone-500">{formatDate(day.date)}</p>
                  </div>

                  <div className="grid gap-2">
                    {day.time_blocks.length === 0 ? (
                      <p className="rounded-md border border-dashed border-stone-300 bg-stone-50 px-3 py-6 text-center text-sm text-stone-500">
                        Empty
                      </p>
                    ) : (
                      day.time_blocks.map((block) => (
                        <div
                          key={block.id}
                          className={`rounded-md border p-3 text-sm ${
                            block.status === "completed"
                              ? "border-emerald-200 bg-emerald-50"
                              : block.status === "skipped"
                                ? "border-stone-200 bg-stone-100 text-stone-500"
                                : block.rigidity === "fixed"
                                  ? "border-slate-200 bg-slate-50"
                                  : block.rigidity === "anchored"
                                    ? "border-cyan-200 bg-cyan-50"
                                    : "border-stone-200 bg-stone-50"
                          }`}
                        >
                          <div className="flex items-start justify-between gap-2">
                            <div className="min-w-0">
                              <p className="font-semibold text-slate-900">{block.title}</p>
                              <p className="mt-1 text-xs text-stone-500">
                                {formatTime(block.start_time)}-{formatTime(block.end_time)}
                              </p>
                            </div>
                            <button
                              type="button"
                              className="rounded-md border border-stone-300 bg-white px-2 py-1 text-xs font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800"
                              onClick={() => beginEditBlock(block)}
                            >
                              Edit
                            </button>
                          </div>
                          <div className="mt-3 flex flex-wrap gap-1">
                            <span className="rounded-full bg-white px-2 py-0.5 text-xs capitalize ring-1 ring-stone-200">{block.rigidity}</span>
                            <span className="rounded-full bg-white px-2 py-0.5 text-xs capitalize ring-1 ring-stone-200">{block.status}</span>
                            <span
                              className={`rounded-full bg-white px-2 py-0.5 text-xs capitalize ring-1 ${
                                block.google_sync_status === "synced"
                                  ? "text-emerald-700 ring-emerald-200"
                                  : block.google_sync_status === "error"
                                    ? "text-rose-700 ring-rose-200"
                                    : "text-stone-600 ring-stone-200"
                              }`}
                            >
                              Google {block.sync_to_google_calendar ? block.google_sync_status.replace("_", " ") : "off"}
                            </span>
                            <span className="rounded-full bg-white px-2 py-0.5 text-xs capitalize text-cyan-700 ring-1 ring-cyan-200">Reminders</span>
                          </div>
                          <div className="mt-3 flex flex-wrap gap-1">
                            {["completed", "skipped", "moved"].map((statusValue) => (
                              <button
                                key={statusValue}
                                type="button"
                                className="rounded-md border border-stone-300 bg-white px-2 py-1 text-xs font-semibold capitalize text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800"
                                onClick={() => void handleBlockStatus(block, statusValue)}
                              >
                                {statusValue}
                              </button>
                            ))}
                            <button
                              type="button"
                              className="rounded-md border border-stone-300 bg-white px-2 py-1 text-xs font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800"
                              onClick={() => void handleBlockSyncToggle(block, !block.sync_to_google_calendar)}
                            >
                              {block.sync_to_google_calendar ? "Google off" : "Google on"}
                            </button>
                            {block.sync_to_google_calendar ? (
                              <button
                                type="button"
                                className="rounded-md border border-stone-300 bg-white px-2 py-1 text-xs font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800"
                                onClick={() => void handleSyncTimeBlock(block)}
                              >
                                Sync
                              </button>
                            ) : null}
                            {block.google_calendar_event_id ? (
                              <button
                                type="button"
                                className="rounded-md border border-stone-300 bg-white px-2 py-1 text-xs font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800"
                                onClick={() => void handleDeleteGoogleEvent(block)}
                              >
                                Remove event
                              </button>
                            ) : null}
                            <button
                              type="button"
                              className="rounded-md border border-stone-300 bg-white px-2 py-1 text-xs font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800"
                              onClick={() => navigate("reminders")}
                            >
                              Edit reminders
                            </button>
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                </article>
              ))}
            </section>

            {editingBlock ? (
              <form onSubmit={handleBlockEditSubmit} className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
                <div className="mb-5 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                  <h2 className="text-xl font-semibold">Edit Time Block</h2>
                  <button
                    type="button"
                    className="w-fit rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800"
                    onClick={() => setEditingBlock(null)}
                  >
                    Close
                  </button>
                </div>

                <div className="grid gap-4 md:grid-cols-2">
                  <label className="grid gap-2 text-sm font-medium text-slate-700">
                    Title
                    <input
                      className="rounded-md border border-stone-300 px-3 py-2 text-base outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                      value={blockEditForm.title}
                      onChange={(event) => setBlockEditForm((current) => ({ ...current, title: event.target.value }))}
                    />
                  </label>

                  <label className="grid gap-2 text-sm font-medium text-slate-700">
                    Category
                    <input
                      className="rounded-md border border-stone-300 px-3 py-2 text-base outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                      value={blockEditForm.category}
                      onChange={(event) => setBlockEditForm((current) => ({ ...current, category: event.target.value }))}
                    />
                  </label>

                  <label className="grid gap-2 text-sm font-medium text-slate-700">
                    Date
                    <input
                      type="date"
                      className="rounded-md border border-stone-300 px-3 py-2 text-base outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                      value={blockEditForm.date}
                      onChange={(event) => setBlockEditForm((current) => ({ ...current, date: event.target.value }))}
                    />
                  </label>

                  <label className="grid gap-2 text-sm font-medium text-slate-700">
                    Status
                    <select
                      className="rounded-md border border-stone-300 px-3 py-2 text-base outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                      value={blockEditForm.status}
                      onChange={(event) => setBlockEditForm((current) => ({ ...current, status: event.target.value }))}
                    >
                      <option value="scheduled">Scheduled</option>
                      <option value="completed">Completed</option>
                      <option value="skipped">Skipped</option>
                      <option value="moved">Moved</option>
                    </select>
                  </label>

                  <label className="flex min-h-11 items-center gap-2 rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-medium text-slate-700">
                    <input
                      type="checkbox"
                      className="h-4 w-4 rounded border-stone-300 text-cyan-800 focus:ring-cyan-700"
                      checked={blockEditForm.sync_to_google_calendar}
                      onChange={(event) => setBlockEditForm((current) => ({ ...current, sync_to_google_calendar: event.target.checked }))}
                    />
                    Sync to Google Calendar
                  </label>

                  <div className="rounded-md border border-stone-200 bg-stone-50 px-3 py-2 text-sm text-stone-600">
                    <span className="font-medium text-slate-800">Google status: </span>
                    {editingBlock.google_sync_status.replace("_", " ")}
                    {editingBlock.last_google_sync_at ? ` - ${formatDateTime(editingBlock.last_google_sync_at)}` : ""}
                  </div>

                  <label className="grid gap-2 text-sm font-medium text-slate-700">
                    Start
                    <input
                      type="time"
                      className="rounded-md border border-stone-300 px-3 py-2 text-base outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                      value={blockEditForm.start_time}
                      onChange={(event) => setBlockEditForm((current) => ({ ...current, start_time: event.target.value }))}
                    />
                  </label>

                  <label className="grid gap-2 text-sm font-medium text-slate-700">
                    End
                    <input
                      type="time"
                      className="rounded-md border border-stone-300 px-3 py-2 text-base outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                      value={blockEditForm.end_time}
                      onChange={(event) => setBlockEditForm((current) => ({ ...current, end_time: event.target.value }))}
                    />
                  </label>
                </div>

                <button
                  type="submit"
                  className="mt-5 inline-flex min-h-11 items-center justify-center gap-2 rounded-md bg-cyan-800 px-4 py-2 text-sm font-semibold text-white transition hover:bg-cyan-900 disabled:cursor-not-allowed disabled:bg-stone-400"
                  disabled={isSavingBlock}
                >
                  {isSavingBlock ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <CheckCircle2 className="h-4 w-4" aria-hidden="true" />}
                  {isSavingBlock ? "Saving" : "Save block"}
                </button>
              </form>
            ) : null}
          </section>
        ) : activeView === "finances" ? (
          <FinanceSection />
        ) : activeView === "meals" ? (
          <MealsSection initialView={mealsInitialView} />
        ) : activeView === "housework" ? (
          <HouseworkSection />
        ) : activeView === "fitness" ? (
          <FitnessSection />
        ) : activeView === "reminders" ? (
          <RemindersSection />
        ) : activeView === "insights" ? (
          <InsightsSection />
        ) : activeView === "assistant" ? (
          <AssistantSection />
        ) : activeView === "calendar" ? (
          <CalendarSettings onAfterSync={loadData} />
        ) : activeView === "settings" ? (
          <SettingsSection
            onModulesChange={(modules) => {
              setModuleSettings(modules);
            }}
            openSystem={() => navigate("system")}
            openCalendar={() => navigate("calendar")}
          />
        ) : (
          <SystemSection />
        )}
      </div>
      <MobileNavigation
        activeView={activeView}
        enabledModules={enabledModuleKeys}
        isMoreOpen={isMobileMoreOpen}
        reviewCount={coreReviewItems.length}
        reminderCount={todayDashboard?.overdue_reminders.length ?? 0}
        onNavigate={navigate}
        onMoreOpen={() => setIsMobileMoreOpen(true)}
        onMoreClose={() => setIsMobileMoreOpen(false)}
        onCommandOpen={() => setIsCommandPaletteOpen(true)}
      />
    </main>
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
