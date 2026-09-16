import type FullCalendar from "@fullcalendar/react";
import { friendlyErrorMessage } from "./errorHandling";
import type { DateSelectArg, DatesSetArg, EventClickArg, EventDropArg, EventInput } from "@fullcalendar/core";
import type { EventResizeDoneArg } from "@fullcalendar/interaction";
import { useEffect, useMemo, useRef, useState } from "react";
import type { Dispatch, FormEvent, SetStateAction } from "react";

import {
  createScheduleRequest,
  detectScheduleConflicts,
  dismissScheduleConflict,
  findScheduleSlot,
  generateScheduleWeek,
  getOpenScheduleConflicts,
  getScheduleRequests,
  getScheduleWeek,
  processPendingScheduleRequests,
  rescheduleLiftingWorkout,
  resolveScheduleConflict,
  updateTimeBlock,
} from "./api";
import { EmptyState, ErrorState, LoadingState, RetryButton, useConfirmDialog } from "./components/ui";
import {
  blockToEvent,
  dateToTime,
  formatDateKey,
  isEarlyGoogleCarryoverBlock,
  scheduleWeekToBlocks,
  startOfWeekKey,
  weekStartsForRange,
  type PlannerViewName,
} from "./components/planner/plannerUtils";
import { ConflictsDrawer } from "./components/planner/ConflictsDrawer";
import { PlannerCalendar } from "./components/planner/PlannerCalendar";
import { PlannerLegend } from "./components/planner/PlannerLegend";
import { PlannerSettingsDrawer } from "./components/planner/PlannerSettingsDrawer";
import { PlannerToolbar } from "./components/planner/PlannerToolbar";
import { RequestsDrawer } from "./components/planner/RequestsDrawer";
import { buildScheduleRequestPayload, ScheduleRequestDrawer, type ScheduleRequestForm } from "./components/planner/ScheduleRequestDrawer";
import { TimeBlockDetailDrawer } from "./components/planner/TimeBlockDetailDrawer";
import { TimeBlockEditDrawer, type TimeBlockEditForm } from "./components/planner/TimeBlockEditDrawer";
import type { ScheduleConflict, ScheduleRequest, ScheduleSlotProposal, ScheduleSlotSearchRequest, ScheduleWeek, TimeBlock } from "./types";

type WeekDay = {
  key: string;
  label: string;
  day: string;
};

type PlannerCalendarPageProps = {
  scheduleWeek: ScheduleWeek | null;
  weekDays: WeekDay[];
  isLoadingSchedule: boolean;
  isGeneratingWeek: boolean;
  isGeneratingDay: boolean;
  isSavingBlock: boolean;
  editingBlock: TimeBlock | null;
  blockEditForm: TimeBlockEditForm;
  onPreviousWeek: () => void;
  onNextWeek: () => void;
  onTodayWeek: () => void;
  onGenerateWeek: () => Promise<void>;
  onGenerateDay: () => Promise<void>;
  onRefreshSchedule: () => Promise<void>;
  onBeginEditBlock: (block: TimeBlock) => void;
  onCloseEditBlock: () => void;
  onBlockEditFormChange: Dispatch<SetStateAction<TimeBlockEditForm>>;
  onBlockEditSubmit: (event: FormEvent<HTMLFormElement>) => void | Promise<void>;
  onBlockStatus: (block: TimeBlock, nextStatus: string) => Promise<void>;
  onBlockSyncToggle: (block: TimeBlock, syncToGoogle: boolean) => Promise<void>;
  onSyncTimeBlock: (block: TimeBlock) => Promise<void>;
  onDeleteGoogleEvent: (block: TimeBlock) => Promise<void>;
  onNavigate: (view: string) => void;
  onStartWorkout: (workoutId: number) => void;
};

type PlannerSlotRecovery = {
  blockTitle: string;
  attemptedDate: string;
  attemptedTime: string;
  request: ScheduleSlotSearchRequest;
  existingBlockId: number;
  proposal?: ScheduleSlotProposal | null;
  reason?: string | null;
};

type PlannerLoadPhase = "initial" | "deferred" | "drawer" | "interaction";
type PlannerLoadTiming = {
  endpoint: string;
  phase: PlannerLoadPhase;
  started_at_ms: number;
  ended_at_ms: number;
  ms: number;
  ok: boolean;
};
type VisibleRangeLoadOptions = {
  force?: boolean;
};

function dayOfWeekForDateKey(dateKey: string) {
  return (new Date(`${dateKey}T00:00:00`).getDay() + 6) % 7;
}

function blockUpdatedAtMs(block: TimeBlock) {
  if (!block.updated_at) return 0;
  const value = new Date(block.updated_at).getTime();
  return Number.isFinite(value) ? value : 0;
}

function sortTimeBlocks(blocks: TimeBlock[]) {
  return [...blocks].sort((left, right) => {
    const start = left.start_time.localeCompare(right.start_time);
    if (start !== 0) return start;
    const end = left.end_time.localeCompare(right.end_time);
    if (end !== 0) return end;
    return left.id - right.id;
  });
}

function mergeScheduleWeekByFreshestBlocks(existing: ScheduleWeek | undefined, incoming: ScheduleWeek): ScheduleWeek {
  if (!existing) return incoming;
  const existingById = new Map<number, TimeBlock>();
  existing.days.forEach((day) => {
    day.time_blocks.forEach((block) => existingById.set(block.id, block));
  });
  const daysByDate = new Map(incoming.days.map((day) => [day.date, { ...day, time_blocks: [] as TimeBlock[] }]));
  incoming.days.forEach((day) => {
    day.time_blocks.forEach((incomingBlock) => {
      const existingBlock = existingById.get(incomingBlock.id);
      const block = existingBlock && blockUpdatedAtMs(existingBlock) > blockUpdatedAtMs(incomingBlock) ? existingBlock : incomingBlock;
      const targetDay = daysByDate.get(block.date);
      if (targetDay) targetDay.time_blocks.push(block);
    });
  });
  return {
    ...incoming,
    days: incoming.days.map((day) => {
      const mergedDay = daysByDate.get(day.date) ?? day;
      return { ...mergedDay, time_blocks: sortTimeBlocks(mergedDay.time_blocks) };
    }),
  };
}

function isPlannerLoadMeasurementEnabled() {
  try {
    const params = new URLSearchParams(window.location.search);
    return params.get("measurePlannerLoad") === "1" || window.localStorage.getItem("lifeAssistant.measurePlannerLoad") === "1";
  } catch {
    return false;
  }
}

function recordPlannerLoadTiming(entry: PlannerLoadTiming) {
  if (!isPlannerLoadMeasurementEnabled()) return;
  const target = window as Window & { __lifeAssistantPlannerTimings?: PlannerLoadTiming[] };
  target.__lifeAssistantPlannerTimings = [...(target.__lifeAssistantPlannerTimings ?? []), entry];
  console.info("life-assistant:planner-load", entry);
}

function activeLiftBlocksOnDate(blocks: TimeBlock[], targetDate: string, movingSourceId: number | null) {
  return blocks.filter(
    (candidate) =>
      candidate.source_type === "LiftingWorkout" &&
      candidate.source_id !== null &&
      candidate.source_id !== movingSourceId &&
      candidate.date === targetDate &&
      !["completed", "skipped", "cancelled", "archived"].includes(candidate.status.toLowerCase()),
  );
}

async function timedPlannerLoad<T>(endpoint: string, phase: PlannerLoadPhase, callback: () => Promise<T>): Promise<T> {
  const shouldMeasure = isPlannerLoadMeasurementEnabled();
  const startedAt = shouldMeasure ? performance.now() : 0;
  try {
    const result = await callback();
    if (shouldMeasure) {
      const endedAt = performance.now();
      recordPlannerLoadTiming({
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
      recordPlannerLoadTiming({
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

function schedulePlannerIdleWork(callback: () => void) {
  const requestIdle = (window as Window & { requestIdleCallback?: (cb: () => void, options?: { timeout: number }) => number }).requestIdleCallback;
  if (requestIdle) {
    requestIdle(callback, { timeout: 1400 });
    return;
  }
  window.setTimeout(callback, 300);
}

function mobileDefaultView(): PlannerViewName {
  return typeof window !== "undefined" && window.matchMedia("(max-width: 640px)").matches ? "timeGridDay" : "timeGridWeek";
}

function initialRequestForm(date = formatDateKey(), time = "09:00"): ScheduleRequestForm {
  return {
    title: "",
    requested_category: "admin",
    priority: "medium",
    rigidity: "flexible",
    estimated_minutes: "30",
    earliest_date: date,
    latest_date: date,
    preferred_days: "",
    preferred_time_of_day: time,
    repeat_mode: "none",
    repeat_weekly_days: "",
    repeat_month_day: String(Math.max(1, Number(date.slice(-2)) || 1)),
    notes: "",
  };
}

function timeToMinutes(value: string) {
  const [hours = "0", minutes = "0"] = value.slice(0, 5).split(":");
  return Number(hours) * 60 + Number(minutes);
}

function minutesToTime(value: number) {
  const clamped = Math.max(0, Math.min(24 * 60, value));
  const hours = Math.floor(clamped / 60);
  const minutes = clamped % 60;
  return `${String(hours).padStart(2, "0")}:${String(minutes).padStart(2, "0")}`;
}

function rangeEndKey(end: Date | null) {
  if (!end) return formatDateKey();
  const copy = new Date(end);
  copy.setDate(copy.getDate() - 1);
  return formatDateKey(copy);
}

function recoveryForMovedBlock(block: TimeBlock, start: Date, end: Date): PlannerSlotRecovery {
  const attemptedDate = formatDateKey(start);
  const estimatedMinutes = Math.max(15, Math.round((end.getTime() - start.getTime()) / 60_000) || block.estimated_minutes || 30);
  return {
    blockTitle: block.title,
    attemptedDate,
    attemptedTime: dateToTime(start),
    existingBlockId: block.id,
    request: {
      title: block.title,
      estimated_minutes: estimatedMinutes,
      requested_category: block.category || "general",
      rigidity: block.rigidity || "flexible",
      earliest_date: attemptedDate,
      latest_date: attemptedDate,
      preferred_window: "any",
      source_module: "planner",
      source_object_type: block.source_type,
      source_object_id: block.source_id,
      priority: block.priority || "medium",
    },
  };
}

export default function PlannerCalendarPage({
  scheduleWeek,
  weekDays,
  isLoadingSchedule,
  isGeneratingWeek,
  isGeneratingDay,
  isSavingBlock,
  editingBlock,
  blockEditForm,
  onPreviousWeek,
  onNextWeek,
  onTodayWeek,
  onGenerateDay,
  onRefreshSchedule,
  onBeginEditBlock,
  onCloseEditBlock,
  onBlockEditFormChange,
  onBlockEditSubmit,
  onBlockStatus,
  onBlockSyncToggle,
  onSyncTimeBlock,
  onDeleteGoogleEvent,
  onNavigate,
  onStartWorkout,
}: PlannerCalendarPageProps) {
  const { confirm, confirmationDialog } = useConfirmDialog();
  const calendarRef = useRef<FullCalendar>(null);
  const loadedWeeksRef = useRef<Record<string, ScheduleWeek>>({});
  const plannerSupportLoadedRef = useRef(false);
  const [view, setView] = useState<PlannerViewName>(mobileDefaultView);
  const [calendarTitle, setCalendarTitle] = useState("Planner");
  const [rangeStart, setRangeStart] = useState<Date | null>(null);
  const [rangeEnd, setRangeEnd] = useState<Date | null>(null);
  const [loadedWeeks, setLoadedWeeks] = useState<Record<string, ScheduleWeek>>({});
  const [requests, setRequests] = useState<ScheduleRequest[]>([]);
  const [conflicts, setConflicts] = useState<ScheduleConflict[]>([]);
  const [selectedBlock, setSelectedBlock] = useState<TimeBlock | null>(null);
  const [requestForm, setRequestForm] = useState<ScheduleRequestForm>(() => initialRequestForm(weekDays[0]?.key));
  const [showRequestDrawer, setShowRequestDrawer] = useState(false);
  const [showRequestsDrawer, setShowRequestsDrawer] = useState(false);
  const [showConflictsDrawer, setShowConflictsDrawer] = useState(false);
  const [showSettingsDrawer, setShowSettingsDrawer] = useState(false);
  const [requestStatusFilter, setRequestStatusFilter] = useState("");
  const [conflictSeverityFilter, setConflictSeverityFilter] = useState("");
  const [calendarLoading, setCalendarLoading] = useState(false);
  const [drawerLoading, setDrawerLoading] = useState(false);
  const [localGeneratingWeek, setLocalGeneratingWeek] = useState(false);
  const [schedulerRunning, setSchedulerRunning] = useState(false);
  const [calendarError, setCalendarError] = useState<string | null>(null);
  const [calendarMessage, setCalendarMessage] = useState<string | null>(null);
  const [calendarConstraint, setCalendarConstraint] = useState<PlannerSlotRecovery | null>(null);
  const [defaultView, setDefaultView] = useState<PlannerViewName>(mobileDefaultView);
  const [dayStart, setDayStart] = useState("06:00");
  const [dayEnd, setDayEnd] = useState("23:59");
  const [slotDuration, setSlotDuration] = useState("01:00:00");
  const [showWeekends, setShowWeekends] = useState(true);

  function cacheScheduleWeeks(weeks: ScheduleWeek[]) {
    setLoadedWeeks((current) => {
      const next = { ...current };
      weeks.forEach((week) => {
        next[week.week_start] = mergeScheduleWeekByFreshestBlocks(current[week.week_start], week);
      });
      loadedWeeksRef.current = next;
      return next;
    });
  }

  function applyLocalBlockMove(block: TimeBlock, targetDate: string, startTime: string, endTime: string) {
    const movedBlock: TimeBlock = {
      ...block,
      date: targetDate,
      day_of_week: dayOfWeekForDateKey(targetDate),
      start_time: startTime,
      end_time: endTime,
      status: "scheduled",
      updated_at: new Date().toISOString(),
    };
    setSelectedBlock((current) => (current?.id === block.id ? movedBlock : current));
    setLoadedWeeks((current) => {
      const next: Record<string, ScheduleWeek> = {};
      Object.entries(current).forEach(([weekStart, week]) => {
        next[weekStart] = {
          ...week,
          days: week.days.map((day) => {
            const withoutMoved = day.time_blocks.filter((candidate) => candidate.id !== block.id);
            const timeBlocks = day.date === targetDate ? sortTimeBlocks([...withoutMoved, movedBlock]) : withoutMoved;
            return timeBlocks === day.time_blocks ? day : { ...day, time_blocks: timeBlocks };
          }),
        };
      });
      loadedWeeksRef.current = next;
      return next;
    });
  }

  useEffect(() => {
    if (!scheduleWeek) return;
    cacheScheduleWeeks([scheduleWeek]);
  }, [scheduleWeek]);

  useEffect(() => {
    loadedWeeksRef.current = loadedWeeks;
  }, [loadedWeeks]);

  const visibleWeeks = useMemo(() => Object.values(loadedWeeks), [loadedWeeks]);
  const allBlocks = useMemo(() => scheduleWeekToBlocks(visibleWeeks), [visibleWeeks]);
  const calendarEvents = useMemo<EventInput[]>(() => allBlocks.map((block) => blockToEvent(block, conflicts)), [allBlocks, conflicts]);
  const hasOvernightCarryovers = useMemo(() => allBlocks.some(isEarlyGoogleCarryoverBlock), [allBlocks]);
  const effectiveDayStart = useMemo(() => {
    const configured = timeToMinutes(dayStart);
    const earliestVisibleBlock = allBlocks
      .filter((block) => !["cancelled", "skipped"].includes(block.status) && !isEarlyGoogleCarryoverBlock(block))
      .reduce<number | null>((earliest, block) => {
        const start = timeToMinutes(block.start_time);
        return earliest === null ? start : Math.min(earliest, start);
      }, null);
    if (earliestVisibleBlock === null || earliestVisibleBlock >= configured) return dayStart;
    return minutesToTime(Math.floor(earliestVisibleBlock / 60) * 60);
  }, [allBlocks, dayStart]);
  const openConflicts = useMemo(() => conflicts.filter((conflict) => conflict.status === "open"), [conflicts]);
  const pendingRequestCount = requests.filter((request) => request.status === "pending").length;
  const currentWeekStart = startOfWeekKey(rangeStart ?? new Date(`${weekDays[0]?.key ?? formatDateKey()}T00:00:00`));

  async function loadPlannerSupportData(phase: PlannerLoadPhase = "drawer") {
    setDrawerLoading(true);
    setCalendarError(null);
    setCalendarConstraint(null);
    try {
      const [requestRows, conflictRows] = await Promise.all([
        timedPlannerLoad("getScheduleRequests", phase, () => getScheduleRequests()),
        timedPlannerLoad("getOpenScheduleConflicts", phase, () => getOpenScheduleConflicts()),
      ]);
      setRequests(requestRows);
      setConflicts(conflictRows);
      plannerSupportLoadedRef.current = true;
    } catch (caught) {
      setCalendarError(friendlyErrorMessage(caught, "Unable to load planner requests or conflicts."));
    } finally {
      setDrawerLoading(false);
    }
  }

  async function loadVisibleRange(start = rangeStart, end = rangeEnd, phase: PlannerLoadPhase = "initial", options: VisibleRangeLoadOptions = {}) {
    if (!start || !end) return;
    setCalendarLoading(true);
    setCalendarError(null);
    setCalendarConstraint(null);
    try {
      const weekKeys = weekStartsForRange(start, end);
      const parentOwnedWeekStart = weekDays[0]?.key;
      const weekKeysToLoad = options.force
        ? weekKeys
        : weekKeys.filter((weekStart) => !loadedWeeksRef.current[weekStart] && !(isLoadingSchedule && weekStart === parentOwnedWeekStart));
      if (weekKeysToLoad.length) {
        const weeks = await Promise.all(weekKeysToLoad.map((weekStart) => timedPlannerLoad(`getScheduleWeek:${weekStart}`, phase, () => getScheduleWeek(weekStart))));
        cacheScheduleWeeks(weeks);
      }
    } catch (caught) {
      setCalendarError(friendlyErrorMessage(caught, "Unable to load planner calendar."));
    } finally {
      setCalendarLoading(false);
    }
  }

  useEffect(() => {
    schedulePlannerIdleWork(() => {
      if (!plannerSupportLoadedRef.current) void loadPlannerSupportData("deferred");
    });
  }, []);

  function ensurePlannerSupportData() {
    if (!plannerSupportLoadedRef.current) {
      void loadPlannerSupportData("drawer");
    }
  }

  function openRequestsDrawer() {
    setShowRequestsDrawer(true);
    ensurePlannerSupportData();
  }

  function openConflictsDrawer() {
    setShowConflictsDrawer(true);
    ensurePlannerSupportData();
  }

  function handleDatesSet(arg: DatesSetArg) {
    setCalendarTitle(arg.view.title);
    setRangeStart(arg.start);
    setRangeEnd(arg.end);
    void loadVisibleRange(arg.start, arg.end, "initial");
  }

  function calendarApi() {
    return calendarRef.current?.getApi() ?? null;
  }

  function handlePrevious() {
    calendarApi()?.prev();
    onPreviousWeek();
  }

  function handleNext() {
    calendarApi()?.next();
    onNextWeek();
  }

  function handleToday() {
    calendarApi()?.today();
    onTodayWeek();
  }

  function handleViewChange(nextView: PlannerViewName) {
    setView(nextView);
    calendarApi()?.changeView(nextView);
  }

  function openNewRequest(date = formatDateKey(), time = "09:00") {
    setRequestForm(initialRequestForm(date, time));
    setShowRequestDrawer(true);
  }

  function handleSelect(arg: DateSelectArg) {
    const date = formatDateKey(arg.start);
    const minutes = Math.max(15, Math.round(((arg.end.getTime() - arg.start.getTime()) / 60_000) / 5) * 5);
    setRequestForm({ ...initialRequestForm(date, dateToTime(arg.start)), estimated_minutes: String(minutes) });
    setShowRequestDrawer(true);
    calendarApi()?.unselect();
  }

  function handleEventClick(arg: EventClickArg) {
    const block = arg.event.extendedProps.block as TimeBlock | undefined;
    if (block) setSelectedBlock(block);
  }

  async function handleEventMove(arg: EventDropArg | EventResizeDoneArg) {
    const block = arg.event.extendedProps.block as TimeBlock | undefined;
    if (!block || !arg.event.start) {
      arg.revert();
      return;
    }
    if (block.rigidity === "fixed" || block.rigidity === "anchored") {
      const confirmed = await confirm({
        title: "Move anchored block?",
        description: `"${block.title}" is ${block.rigidity}. Moving it may affect the plan for that day.`,
        confirmLabel: "Move block",
      });
      if (!confirmed) {
        arg.revert();
        return;
      }
    }

    const end = arg.event.end ?? new Date(arg.event.start.getTime() + Math.max(15, block.estimated_minutes) * 60_000);
    setCalendarMessage(null);
    setCalendarConstraint(null);
    const targetDate = formatDateKey(arg.event.start);
    const startTime = dateToTime(arg.event.start);
    const endTime = dateToTime(end);
    try {
      if (block.source_type === "LiftingWorkout" && block.source_id) {
        const targetLiftBlocks = activeLiftBlocksOnDate(allBlocks, targetDate, block.source_id);
        let targetDateConflictStrategy: "keep" | "swap" = "keep";
        let swapWithLiftingWorkoutId: number | null = null;
        if (targetLiftBlocks.length === 1) {
          const targetLift = targetLiftBlocks[0];
          const shouldSwap = await confirm({
            title: "Swap lift days?",
            description: `${targetLift.title} is already on ${targetDate}. Swap will move it into "${block.title}"'s old slot; cancel will only move "${block.title}" if the time is free.`,
            confirmLabel: "Swap workouts",
          });
          if (shouldSwap) {
            targetDateConflictStrategy = "swap";
            swapWithLiftingWorkoutId = targetLift.source_id;
          }
        }
        await rescheduleLiftingWorkout(block.source_id, {
          planned_date: targetDate,
          start_time: startTime,
          end_time: endTime,
          notes_for_change: "Moved from Planner drag-and-drop.",
          target_date_conflict_strategy: targetDateConflictStrategy,
          swap_with_lifting_workout_id: swapWithLiftingWorkoutId,
        });
        applyLocalBlockMove(block, targetDate, startTime, endTime);
      } else {
        const updatedBlock = await updateTimeBlock(block.id, {
          date: targetDate,
          start_time: startTime,
          end_time: endTime,
        });
        applyLocalBlockMove(updatedBlock, targetDate, startTime, endTime);
      }
    } catch (caught) {
      const message = friendlyErrorMessage(caught, "Unable to move time block.");
      setCalendarError(message);
      if (message.toLowerCase().includes("already has") || message.toLowerCase().includes("already taken")) {
        setCalendarConstraint(recoveryForMovedBlock(block, arg.event.start, end));
      }
      arg.revert();
      return;
    }

    try {
      await loadVisibleRange(undefined, undefined, "interaction", { force: true });
      await onRefreshSchedule();
      setCalendarError(null);
    } catch (caught) {
      setCalendarError(friendlyErrorMessage(caught, "Moved, but the Planner could not refresh. Sign in again if prompted, then refresh the page."));
    }
    setCalendarMessage(`Moved "${block.title}" to ${targetDate} at ${startTime}.`);
  }

  async function handleFindConstraintSlot() {
    if (!calendarConstraint) return;
    try {
      const proposal = await findScheduleSlot(calendarConstraint.request);
      setCalendarConstraint((current) => (current ? { ...current, proposal, reason: proposal.found ? null : proposal.reason || "No open slot fits inside that allowed date window." } : current));
    } catch (caught) {
      setCalendarConstraint((current) => (current ? { ...current, proposal: null, reason: friendlyErrorMessage(caught, "I could not check the calendar for another slot.") } : current));
    }
  }

  async function handleConfirmConstraintSlot() {
    const proposal = calendarConstraint?.proposal;
    const targetDate = proposal?.target_date;
    const startTime = proposal?.start_time;
    const endTime = proposal?.end_time;
    if (!proposal?.found || !targetDate || !startTime || !endTime || !calendarConstraint) return;
    try {
      const sourceObjectId = calendarConstraint.request.source_object_id;
      if (calendarConstraint.request.source_object_type === "LiftingWorkout" && sourceObjectId) {
        await rescheduleLiftingWorkout(sourceObjectId, {
          planned_date: targetDate,
          start_time: startTime,
          end_time: endTime,
          notes_for_change: "Moved from Planner overlap recovery.",
          target_date_conflict_strategy: "keep",
          swap_with_lifting_workout_id: null,
        });
      } else {
        await updateTimeBlock(calendarConstraint.existingBlockId, {
          date: targetDate,
          start_time: startTime,
          end_time: endTime,
        });
      }
      await loadVisibleRange(undefined, undefined, "interaction", { force: true });
      await onRefreshSchedule();
      setCalendarMessage(`Placed "${calendarConstraint.blockTitle}" ${proposal.label ?? "in the open slot"}.`);
      setCalendarError(null);
      setCalendarConstraint(null);
    } catch (caught) {
      setCalendarConstraint((current) => (current ? { ...current, reason: friendlyErrorMessage(caught, "That slot is not available anymore.") } : current));
    }
  }

  async function handleCreateFlexibleFromConstraint() {
    if (!calendarConstraint) return;
    try {
      await createScheduleRequest({
        title: calendarConstraint.request.title,
        description: "Created after a time overlap. The Planner can place this wherever it fits.",
        source_module: calendarConstraint.request.source_module ?? "planner",
        source_object_type: calendarConstraint.request.source_object_type ?? null,
        source_object_id: calendarConstraint.request.source_object_id ?? null,
        requested_category: calendarConstraint.request.requested_category ?? "general",
        estimated_minutes: calendarConstraint.request.estimated_minutes,
        priority: calendarConstraint.request.priority ?? "medium",
        rigidity: "flexible",
        earliest_date: calendarConstraint.request.earliest_date ?? calendarConstraint.attemptedDate,
        latest_date: calendarConstraint.request.latest_date ?? calendarConstraint.attemptedDate,
        preferred_days: null,
        preferred_time_of_day: null,
        avoid_before_time: null,
        avoid_after_time: null,
        recurrence_rule: null,
        status: "pending",
        notes: "Created from overlap recovery.",
      });
      await loadPlannerSupportData("interaction");
      setCalendarMessage("Created a flexible request. The Planner can place it when there is room.");
      setCalendarError(null);
      setCalendarConstraint(null);
    } catch (caught) {
      setCalendarConstraint((current) => (current ? { ...current, reason: friendlyErrorMessage(caught, "Unable to create a flexible request.") } : current));
    }
  }

  async function handleGenerateVisibleWeek() {
    setLocalGeneratingWeek(true);
    setCalendarError(null);
    setCalendarMessage(null);
    setCalendarConstraint(null);
    try {
      const week = await generateScheduleWeek({ week_start: currentWeekStart });
      cacheScheduleWeeks([week]);
      await Promise.all([loadVisibleRange(undefined, undefined, "interaction", { force: true }), loadPlannerSupportData("interaction")]);
      setCalendarMessage("This week has been refreshed.");
    } catch (caught) {
      setCalendarError(friendlyErrorMessage(caught, "Unable to generate week."));
    } finally {
      setLocalGeneratingWeek(false);
    }
  }

  async function handlePlanToday() {
    await onGenerateDay();
    calendarApi()?.today();
    await loadVisibleRange(undefined, undefined, "interaction", { force: true });
  }

  async function handleCreateRequest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSchedulerRunning(true);
    setCalendarError(null);
    setCalendarMessage(null);
    setCalendarConstraint(null);
    try {
      await createScheduleRequest(buildScheduleRequestPayload(requestForm));
      let placementAttempted = true;
      try {
        await processPendingScheduleRequests({
          start_date: rangeStart ? formatDateKey(rangeStart) : currentWeekStart,
          end_date: rangeEndKey(rangeEnd),
        });
      } catch {
        placementAttempted = false;
      }
      setShowRequestDrawer(false);
      await Promise.all([loadVisibleRange(undefined, undefined, "interaction", { force: true }), loadPlannerSupportData("interaction"), onRefreshSchedule()]);
      setCalendarMessage(placementAttempted ? "Request saved. The Planner tried to place it right away." : "Request saved. It is parked in Requests until the Planner can place it.");
    } catch (caught) {
      setCalendarError(friendlyErrorMessage(caught, "Unable to create schedule request."));
    } finally {
      setSchedulerRunning(false);
    }
  }

  async function handleProcessPending() {
    setSchedulerRunning(true);
    setCalendarError(null);
    setCalendarMessage(null);
    setCalendarConstraint(null);
    try {
      await processPendingScheduleRequests({
        start_date: rangeStart ? formatDateKey(rangeStart) : currentWeekStart,
        end_date: rangeEndKey(rangeEnd),
      });
      await Promise.all([loadVisibleRange(undefined, undefined, "interaction", { force: true }), loadPlannerSupportData("interaction"), onRefreshSchedule()]);
      setCalendarMessage("The Planner placed the requests it could fit.");
    } catch (caught) {
      setCalendarError(friendlyErrorMessage(caught, "Unable to process pending requests."));
    } finally {
      setSchedulerRunning(false);
    }
  }

  async function handleDetectConflicts() {
    setSchedulerRunning(true);
    setCalendarError(null);
    setCalendarMessage(null);
    setCalendarConstraint(null);
    try {
      const detected = await detectScheduleConflicts({ start_date: rangeStart ? formatDateKey(rangeStart) : currentWeekStart, end_date: rangeEndKey(rangeEnd) });
      setConflicts(detected);
      setShowConflictsDrawer(true);
      setCalendarMessage(detected.length ? `Found ${detected.length} schedule note${detected.length === 1 ? "" : "s"} to review.` : "No schedule notes found in this range.");
    } catch (caught) {
      setCalendarError(friendlyErrorMessage(caught, "Unable to detect schedule conflicts."));
    } finally {
      setSchedulerRunning(false);
    }
  }

  async function handleResolveConflict(conflict: ScheduleConflict) {
    try {
      await resolveScheduleConflict(conflict.id);
      await loadPlannerSupportData("interaction");
      setCalendarMessage("Schedule note marked handled.");
    } catch (caught) {
      setCalendarError(friendlyErrorMessage(caught, "Unable to resolve conflict."));
    }
  }

  async function handleDismissConflict(conflict: ScheduleConflict) {
    try {
      await dismissScheduleConflict(conflict.id);
      await loadPlannerSupportData("interaction");
      setCalendarMessage("Schedule note dismissed.");
    } catch (caught) {
      setCalendarError(friendlyErrorMessage(caught, "Unable to dismiss conflict."));
    }
  }

  async function refreshAfterBlockAction(action: () => Promise<void>) {
    await action();
    await loadVisibleRange(undefined, undefined, "interaction", { force: true });
  }

  async function handleEditSubmit(event: FormEvent<HTMLFormElement>) {
    await onBlockEditSubmit(event);
    await loadVisibleRange(undefined, undefined, "interaction", { force: true });
  }

  return (
    <section className="grid gap-4">
      {confirmationDialog}
      <PlannerToolbar
        title={calendarTitle}
        view={view}
        conflictCount={openConflicts.length}
        pendingRequestCount={pendingRequestCount}
        isGeneratingWeek={isGeneratingWeek || localGeneratingWeek}
        isGeneratingDay={isGeneratingDay}
        isRunningScheduler={schedulerRunning}
        onPrevious={handlePrevious}
        onToday={handleToday}
        onNext={handleNext}
        onViewChange={handleViewChange}
        onGenerateWeek={() => void handleGenerateVisibleWeek()}
        onPlanToday={() => void handlePlanToday()}
        onNewRequest={() => openNewRequest(rangeStart ? formatDateKey(rangeStart) : formatDateKey(), "09:00")}
        onOpenRequests={openRequestsDrawer}
        onOpenConflicts={openConflictsDrawer}
        onOpenSettings={() => setShowSettingsDrawer(true)}
        onProcessPending={() => void handleProcessPending()}
        onDetectConflicts={() => void handleDetectConflicts()}
      />

      {calendarError ? (
        <ErrorState
          title="Planner needs a quick adjustment"
          message={calendarError}
          actions={
            <>
              {calendarConstraint ? (
                <button
                  type="button"
                  className="rounded-md bg-amber-900 px-3 py-2 text-sm font-semibold text-white hover:bg-amber-950"
                  onClick={() => void handleFindConstraintSlot()}
                >
                  Find another slot
                </button>
              ) : null}
              {calendarConstraint?.proposal?.found ? (
                <>
                  <span className="inline-flex items-center rounded-md border border-amber-200 bg-white px-3 py-2 text-sm font-semibold text-amber-950">
                    Place it {calendarConstraint.proposal.label}?
                  </span>
                  <button type="button" className="rounded-md bg-amber-900 px-3 py-2 text-sm font-semibold text-white hover:bg-amber-950" onClick={() => void handleConfirmConstraintSlot()}>
                    Confirm
                  </button>
                  <button type="button" className="rounded-md border border-amber-300 bg-white px-3 py-2 text-sm font-semibold text-amber-950 hover:border-amber-500" onClick={() => setCalendarConstraint((current) => (current ? { ...current, proposal: null } : current))}>
                    Cancel
                  </button>
                </>
              ) : null}
              {calendarConstraint?.reason ? (
                <>
                  <span className="inline-flex items-center rounded-md border border-amber-200 bg-white px-3 py-2 text-sm font-semibold text-amber-950">{calendarConstraint.reason}</span>
                  <button type="button" className="rounded-md border border-amber-300 bg-white px-3 py-2 text-sm font-semibold text-amber-950 hover:border-amber-500" onClick={() => void handleCreateFlexibleFromConstraint()}>
                    Create flexible request instead
                  </button>
                </>
              ) : null}
              {calendarConstraint ? (
                <button type="button" className="rounded-md border border-amber-300 bg-white px-3 py-2 text-sm font-semibold text-amber-950 hover:border-amber-500" onClick={openConflictsDrawer}>
                  Open schedule notes
                </button>
              ) : null}
              <RetryButton onRetry={() => void loadVisibleRange(undefined, undefined, "interaction", { force: true })} isLoading={calendarLoading} label="Refresh calendar" />
              <button
                type="button"
                className="rounded-md border border-amber-300 bg-white px-3 py-2 text-sm font-semibold text-amber-950 hover:border-amber-500"
                onClick={() => {
                  setCalendarError(null);
                  setCalendarConstraint(null);
                }}
              >
                Dismiss
              </button>
            </>
          }
          className="border-amber-300 bg-amber-50 text-amber-950"
        />
      ) : null}
      {calendarMessage && !calendarError ? (
        <div className="inline-flex w-fit items-center gap-2 rounded-md border border-emerald-100 bg-emerald-50 px-3 py-2 text-sm text-emerald-900" role="status" aria-live="polite">
          {calendarMessage}
        </div>
      ) : null}
      {calendarLoading || isLoadingSchedule ? <LoadingState label="Loading planner calendar" /> : null}

      <div className="relative">
        <PlannerCalendar
          calendarRef={calendarRef}
          events={calendarEvents}
          initialView={defaultView}
          dayStart={effectiveDayStart}
          dayEnd={dayEnd}
          slotDuration={slotDuration}
          showWeekends={showWeekends}
          showAllDaySlot={hasOvernightCarryovers}
          onDatesSet={handleDatesSet}
          onEventClick={handleEventClick}
          onSelect={handleSelect}
          onEventDrop={(arg) => void handleEventMove(arg)}
          onEventResize={(arg) => void handleEventMove(arg)}
        />
        {!calendarLoading && calendarEvents.length === 0 ? (
          <div className="absolute right-3 top-3 z-10 max-w-sm">
            <EmptyState
              title="No scheduled blocks in this view."
              description="The calendar grid is still ready for schedule requests."
              actions={
                <>
                  <button type="button" className="rounded-md bg-cyan-800 px-3 py-2 text-sm font-semibold text-white hover:bg-cyan-900" onClick={() => void handleGenerateVisibleWeek()}>
                    Generate My Week
                  </button>
                  <button type="button" className="rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 hover:border-cyan-700 hover:text-cyan-800" onClick={() => openNewRequest(rangeStart ? formatDateKey(rangeStart) : formatDateKey(), "09:00")}>
                    New Schedule Request
                  </button>
                </>
              }
              className="bg-white/95 py-3 text-left shadow-sm backdrop-blur"
            />
          </div>
        ) : null}
      </div>

      <div className="rounded-lg border border-stone-200 bg-white p-3 shadow-sm">
        <PlannerLegend />
      </div>

      {selectedBlock ? (
        <TimeBlockDetailDrawer
          block={selectedBlock}
          conflicts={openConflicts.filter((conflict) => conflict.related_time_block_id === selectedBlock.id || conflict.date === selectedBlock.date)}
          onClose={() => setSelectedBlock(null)}
          onEdit={() => {
            onBeginEditBlock(selectedBlock);
            setSelectedBlock(null);
          }}
          onBlockStatus={(block, status) => refreshAfterBlockAction(() => onBlockStatus(block, status))}
          onBlockSyncToggle={(block, sync) => refreshAfterBlockAction(() => onBlockSyncToggle(block, sync))}
          onSyncTimeBlock={(block) => refreshAfterBlockAction(() => onSyncTimeBlock(block))}
          onDeleteGoogleEvent={(block) => refreshAfterBlockAction(() => onDeleteGoogleEvent(block))}
          onNavigate={onNavigate}
          onStartWorkout={(workoutId) => {
            setSelectedBlock(null);
            onStartWorkout(workoutId);
          }}
        />
      ) : null}

      {editingBlock ? (
        <TimeBlockEditDrawer
          block={editingBlock}
          form={blockEditForm}
          isSaving={isSavingBlock}
          onClose={onCloseEditBlock}
          onSubmit={handleEditSubmit}
          onChange={onBlockEditFormChange}
        />
      ) : null}

      {showRequestDrawer ? (
        <ScheduleRequestDrawer
          form={requestForm}
          isSaving={schedulerRunning}
          onClose={() => setShowRequestDrawer(false)}
          onSubmit={handleCreateRequest}
          onChange={setRequestForm}
        />
      ) : null}

      {showRequestsDrawer ? (
        <RequestsDrawer
          requests={requests}
          isLoading={drawerLoading}
          isProcessing={schedulerRunning}
          statusFilter={requestStatusFilter}
          onStatusFilterChange={setRequestStatusFilter}
          onClose={() => setShowRequestsDrawer(false)}
          onNewRequest={() => openNewRequest(rangeStart ? formatDateKey(rangeStart) : formatDateKey(), "09:00")}
          onProcessPending={() => void handleProcessPending()}
        />
      ) : null}

      {showConflictsDrawer ? (
        <ConflictsDrawer
          conflicts={openConflicts}
          severityFilter={conflictSeverityFilter}
          onSeverityFilterChange={setConflictSeverityFilter}
          onClose={() => setShowConflictsDrawer(false)}
          onResolve={(conflict) => void handleResolveConflict(conflict)}
          onDismiss={(conflict) => void handleDismissConflict(conflict)}
        />
      ) : null}

      <PlannerSettingsDrawer
        open={showSettingsDrawer}
        weekStart={currentWeekStart}
        defaultView={defaultView}
        dayStart={dayStart}
        dayEnd={dayEnd}
        slotDuration={slotDuration}
        showWeekends={showWeekends}
        onClose={() => setShowSettingsDrawer(false)}
        onDefaultViewChange={(nextView) => {
          setDefaultView(nextView);
          handleViewChange(nextView);
        }}
        onDayStartChange={setDayStart}
        onDayEndChange={setDayEnd}
        onSlotDurationChange={setSlotDuration}
        onShowWeekendsChange={setShowWeekends}
        onScheduleChanged={async () => {
          await Promise.all([loadVisibleRange(undefined, undefined, "interaction", { force: true }), onRefreshSchedule()]);
        }}
      />
    </section>
  );
}
