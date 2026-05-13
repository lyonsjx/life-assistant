import type { EventContentArg } from "@fullcalendar/core";
import { CheckCircle2, TriangleAlert, WifiOff } from "lucide-react";

import type { TimeBlock } from "../../types";
import { formatTimeRange } from "./plannerUtils";

export function TimeBlockEventContent({ event, timeText }: EventContentArg) {
  const block = event.extendedProps.block as TimeBlock | undefined;
  const hasConflict = Boolean(event.extendedProps.has_conflict);
  const syncError = event.extendedProps.google_sync_status === "error" || Boolean(block?.google_sync_error);

  return (
    <div className="planner-event-inner">
      <div className="planner-event-title-row">
        {block?.status === "completed" ? <CheckCircle2 className="h-3 w-3 shrink-0" aria-hidden="true" /> : null}
        {hasConflict ? <TriangleAlert className="h-3 w-3 shrink-0" aria-hidden="true" /> : null}
        {syncError ? <WifiOff className="h-3 w-3 shrink-0" aria-hidden="true" /> : null}
        <span className="planner-event-title truncate">{event.title}</span>
      </div>
      <div className="planner-event-time">{block ? formatTimeRange(block) : timeText}</div>
    </div>
  );
}
