import { CalendarDays, ChevronLeft, ChevronRight, Clock3, Loader2, Plus, RefreshCw, SearchCheck, Settings2, TriangleAlert } from "lucide-react";

import { Button } from "../ui";
import { PlannerMoreMenu } from "./PlannerMoreMenu";
import type { PlannerViewName } from "./plannerUtils";
import { viewLabels } from "./plannerUtils";

export function PlannerToolbar({
  title,
  view,
  conflictCount,
  pendingRequestCount,
  isGeneratingWeek,
  isGeneratingDay,
  isRunningScheduler,
  onPrevious,
  onToday,
  onNext,
  onViewChange,
  onGenerateWeek,
  onPlanToday,
  onNewRequest,
  onOpenRequests,
  onOpenConflicts,
  onOpenSettings,
  onProcessPending,
  onDetectConflicts,
}: {
  title: string;
  view: PlannerViewName;
  conflictCount: number;
  pendingRequestCount: number;
  isGeneratingWeek: boolean;
  isGeneratingDay: boolean;
  isRunningScheduler: boolean;
  onPrevious: () => void;
  onToday: () => void;
  onNext: () => void;
  onViewChange: (view: PlannerViewName) => void;
  onGenerateWeek: () => void;
  onPlanToday: () => void;
  onNewRequest: () => void;
  onOpenRequests: () => void;
  onOpenConflicts: () => void;
  onOpenSettings: () => void;
  onProcessPending: () => void;
  onDetectConflicts: () => void;
}) {
  return (
    <header className="rounded-xl border border-stone-200 bg-white px-4 py-3 shadow-sm">
      <div className="flex flex-col gap-3 xl:flex-row xl:items-center xl:justify-between">
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <Button size="icon" variant="ghost" className="hidden md:inline-flex" onClick={onPrevious} aria-label="Previous date range">
            <ChevronLeft className="h-5 w-5" aria-hidden="true" />
          </Button>
          <Button variant="secondary" onClick={onToday}>
            Today
          </Button>
          <Button size="icon" variant="ghost" className="hidden md:inline-flex" onClick={onNext} aria-label="Next date range">
            <ChevronRight className="h-5 w-5" aria-hidden="true" />
          </Button>
          <h2 className="min-w-0 px-2 text-xl font-semibold text-slate-950 md:text-2xl">{title || "Planner"}</h2>
          {conflictCount ? (
            <button type="button" className="hidden min-h-8 items-center gap-1 rounded-full bg-amber-50 px-3 py-1 text-xs font-semibold text-amber-900 ring-1 ring-amber-200 md:inline-flex" onClick={onOpenConflicts}>
              <TriangleAlert className="h-3.5 w-3.5" aria-hidden="true" />
              {conflictCount} schedule note{conflictCount === 1 ? "" : "s"}
            </button>
          ) : null}
          {pendingRequestCount ? (
            <button type="button" className="hidden min-h-8 items-center gap-1 rounded-full bg-cyan-50 px-3 py-1 text-xs font-semibold text-cyan-800 ring-1 ring-cyan-200 md:inline-flex" onClick={onOpenRequests}>
              {pendingRequestCount} request{pendingRequestCount === 1 ? "" : "s"}
            </button>
          ) : null}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-md border border-stone-300 bg-stone-50 p-1 md:hidden" aria-label="Calendar view">
            {(["timeGridDay", "timeGridWeek"] as PlannerViewName[]).map((option) => (
              <button
                key={option}
                type="button"
                className={`min-h-9 rounded px-3 text-sm font-semibold transition ${
                  view === option ? "bg-white text-cyan-900 shadow-sm" : "text-stone-600 hover:text-cyan-800"
                }`}
                onClick={() => onViewChange(option)}
              >
                {viewLabels[option]}
              </button>
            ))}
          </div>
          <div className="hidden rounded-md border border-stone-300 bg-stone-50 p-1 md:inline-flex" aria-label="Calendar view">
            {(Object.keys(viewLabels) as PlannerViewName[]).map((option) => (
              <button
                key={option}
                type="button"
                className={`min-h-9 rounded px-3 text-sm font-semibold transition ${
                  view === option ? "bg-white text-cyan-900 shadow-sm" : "text-stone-600 hover:text-cyan-800"
                }`}
                onClick={() => onViewChange(option)}
              >
                {viewLabels[option]}
              </button>
            ))}
          </div>
          <Button className="hidden md:inline-flex" variant="primary" icon={isGeneratingWeek ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <CalendarDays className="h-4 w-4" aria-hidden="true" />} disabled={isGeneratingWeek} onClick={onGenerateWeek}>
            Generate My Week
          </Button>
          <Button className="hidden md:inline-flex" icon={isGeneratingDay ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <Clock3 className="h-4 w-4" aria-hidden="true" />} disabled={isGeneratingDay} onClick={onPlanToday}>
            Plan Today
          </Button>
          <Button variant="primary" className="min-w-10 px-3 md:px-4" icon={<Plus className="h-4 w-4" aria-hidden="true" />} onClick={onNewRequest} aria-label="New schedule request">
            <span className="hidden md:inline">New</span>
          </Button>
          <Button className="hidden md:inline-flex" icon={<SearchCheck className="h-4 w-4" aria-hidden="true" />} onClick={onOpenRequests}>
            Requests{pendingRequestCount ? ` (${pendingRequestCount})` : ""}
          </Button>
          <Button className="hidden md:inline-flex" icon={<TriangleAlert className="h-4 w-4" aria-hidden="true" />} onClick={onOpenConflicts}>
            Notes{conflictCount ? ` (${conflictCount})` : ""}
          </Button>
          <Button className="hidden md:inline-flex" icon={isRunningScheduler ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <RefreshCw className="h-4 w-4" aria-hidden="true" />} disabled={isRunningScheduler} onClick={onProcessPending}>
            Place Requests
          </Button>
          <Button className="hidden md:inline-flex" size="icon" variant="secondary" onClick={onOpenSettings} aria-label="Planner settings">
            <Settings2 className="h-4 w-4" aria-hidden="true" />
          </Button>
          <PlannerMoreMenu
            view={view}
            isGeneratingWeek={isGeneratingWeek}
            isGeneratingDay={isGeneratingDay}
            isRunningScheduler={isRunningScheduler}
            onPrevious={onPrevious}
            onNext={onNext}
            onViewChange={onViewChange}
            onGenerateWeek={onGenerateWeek}
            onPlanToday={onPlanToday}
            onOpenRequests={onOpenRequests}
            onOpenConflicts={onOpenConflicts}
            onOpenSettings={onOpenSettings}
            onProcessPending={onProcessPending}
            onDetectConflicts={onDetectConflicts}
          />
        </div>
      </div>
    </header>
  );
}
