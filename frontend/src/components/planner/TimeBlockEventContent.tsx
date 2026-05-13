import type { EventContentArg } from "@fullcalendar/core";
import { CheckCircle2, TriangleAlert, WifiOff } from "lucide-react";

import type { TimeBlock } from "../../types";
import { formatTime, formatTimeRange } from "./plannerUtils";

function minutesFromTime(value: string | null | undefined) {
  if (!value) return 0;
  const [hours = "0", minutes = "0"] = value.slice(0, 5).split(":");
  return Number(hours) * 60 + Number(minutes);
}

function durationMinutes(block: TimeBlock) {
  const start = minutesFromTime(block.start_time);
  let end = minutesFromTime(block.end_time);
  if (end < start) end += 24 * 60;
  return Math.max(0, end - start);
}

export function TimeBlockEventContent({ event, timeText }: EventContentArg) {
  const block = event.extendedProps.block as TimeBlock | undefined;
  const hasConflict = Boolean(event.extendedProps.has_conflict);
  const syncError = event.extendedProps.google_sync_status === "error" || Boolean(block?.google_sync_error);
  const compact = block ? durationMinutes(block) < 35 : false;

  return (
    <div className={`planner-event-inner${compact ? " planner-event-inner-compact" : ""}`}>
      <div className="planner-event-title-row">
        {block?.status === "completed" ? <CheckCircle2 className="h-3 w-3 shrink-0" aria-hidden="true" /> : null}
        {hasConflict ? <TriangleAlert className="h-3 w-3 shrink-0" aria-hidden="true" /> : null}
        {syncError ? <WifiOff className="h-3 w-3 shrink-0" aria-hidden="true" /> : null}
        {compact && block ? <span className="planner-event-time-inline">{formatTime(block.start_time)}</span> : null}
        <span className="planner-event-title truncate">{event.title}</span>
      </div>
      {!compact ? <div className="planner-event-time">{block ? formatTimeRange(block) : timeText}</div> : null}
    </div>
  );
}
