import FullCalendar from "@fullcalendar/react";
import dayGridPlugin from "@fullcalendar/daygrid";
import interactionPlugin, { type EventResizeDoneArg } from "@fullcalendar/interaction";
import listPlugin from "@fullcalendar/list";
import timeGridPlugin from "@fullcalendar/timegrid";
import type { DateSelectArg, DatesSetArg, EventClickArg, EventDropArg, EventInput } from "@fullcalendar/core";
import type { RefObject } from "react";

import { TimeBlockEventContent } from "./TimeBlockEventContent";
import type { PlannerViewName } from "./plannerUtils";

export function PlannerCalendar({
  calendarRef,
  events,
  initialView,
  dayStart,
  dayEnd,
  slotDuration,
  showWeekends,
  showAllDaySlot,
  onDatesSet,
  onEventClick,
  onSelect,
  onEventDrop,
  onEventResize,
}: {
  calendarRef: RefObject<FullCalendar>;
  events: EventInput[];
  initialView: PlannerViewName;
  dayStart: string;
  dayEnd: string;
  slotDuration: string;
  showWeekends: boolean;
  showAllDaySlot: boolean;
  onDatesSet: (arg: DatesSetArg) => void;
  onEventClick: (arg: EventClickArg) => void;
  onSelect: (arg: DateSelectArg) => void;
  onEventDrop: (arg: EventDropArg) => void;
  onEventResize: (arg: EventResizeDoneArg) => void;
}) {
  const normalizedDayStart = dayStart.length === 5 ? `${dayStart}:00` : dayStart;
  const normalizedDayEnd = dayEnd === "23:59" ? "24:00:00" : dayEnd.length === 5 ? `${dayEnd}:00` : dayEnd;

  return (
    <div className="planner-calendar min-h-[640px] rounded-xl border border-stone-200 bg-white shadow-sm">
      <FullCalendar
        ref={calendarRef}
        plugins={[timeGridPlugin, dayGridPlugin, listPlugin, interactionPlugin]}
        initialView={initialView}
        headerToolbar={false}
        height="calc(100vh - 260px)"
        expandRows
        nowIndicator
        selectable
        selectMirror
        editable
        eventResizableFromStart
        eventDurationEditable
        eventStartEditable
        allDaySlot={showAllDaySlot}
        slotMinTime={normalizedDayStart}
        slotMaxTime={normalizedDayEnd}
        slotDuration={slotDuration}
        snapDuration="00:15:00"
        scrollTime="08:00:00"
        dayMaxEvents={3}
        weekends={showWeekends}
        events={events}
        datesSet={onDatesSet}
        eventClick={onEventClick}
        select={onSelect}
        eventDrop={onEventDrop}
        eventResize={onEventResize}
        eventContent={(arg) => <TimeBlockEventContent {...arg} />}
      />
    </div>
  );
}
