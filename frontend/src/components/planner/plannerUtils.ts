import type { EventInput } from "@fullcalendar/core";

import type { ScheduleConflict, ScheduleDay, ScheduleWeek, TimeBlock } from "../../types";

export type PlannerViewName = "timeGridDay" | "timeGridWeek" | "dayGridMonth" | "listWeek";

export const viewLabels: Record<PlannerViewName, string> = {
  timeGridDay: "Day",
  timeGridWeek: "Week",
  dayGridMonth: "Month",
  listWeek: "Agenda",
};

export function formatDateKey(value = new Date()) {
  const localDate = new Date(value.getTime() - value.getTimezoneOffset() * 60_000);
  return localDate.toISOString().slice(0, 10);
}

export function formatDate(value: string | null | undefined) {
  if (!value) return "No date";
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric" }).format(new Date(`${value}T00:00:00`));
}

export function formatDateTime(value: string | null | undefined) {
  if (!value) return "Not set";
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }).format(new Date(value));
}

export function formatTime(value: string | null | undefined) {
  if (!value) return "";
  const [hours = "0", minutes = "0"] = value.slice(0, 5).split(":");
  const date = new Date();
  date.setHours(Number(hours), Number(minutes), 0, 0);
  return new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit" }).format(date);
}

export function formatTimeRange(block: TimeBlock) {
  return `${formatTime(block.start_time)} - ${formatTime(block.end_time)}`;
}

export function toDateTime(date: string, time: string) {
  return `${date}T${time.length === 5 ? `${time}:00` : time}`;
}

export function dateToTime(value: Date | null) {
  if (!value) return "09:00";
  return `${String(value.getHours()).padStart(2, "0")}:${String(value.getMinutes()).padStart(2, "0")}`;
}

export function startOfWeekKey(date: Date) {
  const copy = new Date(date);
  copy.setHours(0, 0, 0, 0);
  copy.setDate(copy.getDate() - ((copy.getDay() + 6) % 7));
  return formatDateKey(copy);
}

export function weekStartsForRange(start: Date, end: Date) {
  const keys: string[] = [];
  const cursor = new Date(start);
  cursor.setHours(0, 0, 0, 0);
  cursor.setDate(cursor.getDate() - ((cursor.getDay() + 6) % 7));
  const finish = new Date(end);
  finish.setHours(0, 0, 0, 0);

  while (cursor <= finish) {
    keys.push(formatDateKey(cursor));
    cursor.setDate(cursor.getDate() + 7);
  }
  return Array.from(new Set(keys));
}

export function scheduleWeekToBlocks(weeks: ScheduleWeek[]) {
  const byId = new Map<number, TimeBlock>();
  weeks.forEach((week) => {
    week.days.forEach((day: ScheduleDay) => {
      day.time_blocks.forEach((block) => byId.set(block.id, block));
    });
  });
  return Array.from(byId.values());
}

export function conflictMatchesBlock(conflict: ScheduleConflict, block: TimeBlock) {
  return conflict.related_time_block_id === block.id || (conflict.date === block.date && conflict.status === "open");
}

export function blockHasConflict(block: TimeBlock, conflicts: ScheduleConflict[]) {
  return conflicts.some((conflict) => conflictMatchesBlock(conflict, block));
}

export function isEarlyGoogleCarryoverBlock(block: TimeBlock) {
  return block.source_type === "google_calendar" && block.start_time.slice(0, 5) === "00:00" && block.end_time.slice(0, 5) <= "06:00";
}

export function categoryClass(category: string | null | undefined) {
  const value = (category || "other").toLowerCase();
  if (value === "fitness") return "planner-event-fitness";
  if (value === "meals" || value === "meal") return "planner-event-meals";
  if (value === "housework") return "planner-event-housework";
  if (value === "finance") return "planner-event-finance";
  if (value === "admin") return "planner-event-admin";
  if (value === "planning") return "planner-event-admin";
  if (value === "rest" || value === "sleep") return "planner-event-sleep";
  if (value === "routine") return "planner-event-sleep";
  if (value === "training") return "planner-event-fitness";
  if (value === "work") return "planner-event-work";
  if (value === "school") return "planner-event-school";
  if (value === "reminders" || value === "reminder") return "planner-event-reminders";
  if (value === "review") return "planner-event-review";
  if (value === "sleep") return "planner-event-sleep";
  if (value === "calendar" || value === "google_calendar") return "planner-event-calendar";
  return "planner-event-other";
}

export function blockToEvent(block: TimeBlock, conflicts: ScheduleConflict[]): EventInput {
  const hasConflict = blockHasConflict(block, conflicts);
  const syncError = block.google_sync_status === "error" || Boolean(block.google_sync_error);
  const isCarryover = isEarlyGoogleCarryoverBlock(block);
  return {
    id: String(block.id),
    title: isCarryover ? `${block.title} until ${formatTime(block.end_time)}` : block.title,
    start: isCarryover ? block.date : toDateTime(block.date, block.start_time),
    end: isCarryover ? undefined : toDateTime(block.date, block.end_time),
    allDay: isCarryover,
    classNames: [
      "planner-event",
      categoryClass(block.category),
      `planner-event-status-${block.status}`,
      isCarryover ? "planner-event-overnight-carryover" : "",
      block.rigidity === "fixed" ? "planner-event-fixed" : "",
      block.rigidity === "anchored" ? "planner-event-anchored" : "",
      hasConflict ? "planner-event-conflict" : "",
      syncError ? "planner-event-sync-error" : "",
    ].filter(Boolean),
    extendedProps: {
      block,
      category: block.category,
      status: block.status,
      rigidity: block.rigidity,
      source_module: block.source_type,
      source_object_type: block.source_type,
      source_object_id: block.source_id,
      google_sync_status: block.google_sync_status,
      has_conflict: hasConflict,
      schedule_request_id: block.source_schedule_request_id,
    },
  };
}
