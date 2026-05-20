import { CalendarDays, ChevronLeft, ChevronRight, Clock3, Loader2, MoreHorizontal, RefreshCw, SearchCheck, Settings2, TriangleAlert } from "lucide-react";
import { useState } from "react";
import type { ReactNode } from "react";

import type { PlannerViewName } from "./plannerUtils";

export function PlannerMoreMenu({
  view,
  isGeneratingWeek = false,
  isGeneratingDay = false,
  isRunningScheduler = false,
  onPrevious,
  onNext,
  onViewChange,
  onGenerateWeek,
  onPlanToday,
  onOpenRequests,
  onOpenConflicts,
  onOpenSettings,
  onProcessPending,
  onDetectConflicts,
}: {
  view?: PlannerViewName;
  isGeneratingWeek?: boolean;
  isGeneratingDay?: boolean;
  isRunningScheduler?: boolean;
  onPrevious?: () => void;
  onNext?: () => void;
  onViewChange?: (view: PlannerViewName) => void;
  onGenerateWeek?: () => void;
  onPlanToday?: () => void;
  onOpenRequests: () => void;
  onOpenConflicts: () => void;
  onOpenSettings: () => void;
  onProcessPending?: () => void;
  onDetectConflicts: () => void;
}) {
  const [open, setOpen] = useState(false);

  function run(action: () => void) {
    action();
    setOpen(false);
  }

  function MenuButton({
    action,
    disabled,
    icon,
    children,
  }: {
    action: () => void;
    disabled?: boolean;
    icon: ReactNode;
    children: ReactNode;
  }) {
    return (
      <button
        type="button"
        className="flex min-h-11 w-full items-center gap-2 rounded-md px-3 py-2 text-left font-semibold text-slate-700 hover:bg-stone-50 disabled:cursor-not-allowed disabled:text-stone-400"
        onClick={() => run(action)}
        disabled={disabled}
      >
        {icon}
        {children}
      </button>
    );
  }

  return (
    <div className="relative">
      <button
        type="button"
        className="inline-flex min-h-10 w-10 items-center justify-center rounded-md border border-stone-300 bg-white text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800"
        onClick={() => setOpen((current) => !current)}
        aria-label="Planner more menu"
        aria-expanded={open}
      >
        <MoreHorizontal className="h-5 w-5" aria-hidden="true" />
      </button>
      {open ? (
        <div className="absolute right-0 z-30 mt-2 w-56 rounded-lg border border-stone-200 bg-white p-2 text-sm shadow-lg">
          {onPrevious ? (
            <MenuButton action={onPrevious} icon={<ChevronLeft className="h-4 w-4" aria-hidden="true" />}>
              Previous range
            </MenuButton>
          ) : null}
          {onNext ? (
            <MenuButton action={onNext} icon={<ChevronRight className="h-4 w-4" aria-hidden="true" />}>
              Next range
            </MenuButton>
          ) : null}
          {onViewChange ? (
            <>
              <MenuButton action={() => onViewChange("dayGridMonth")} icon={<CalendarDays className="h-4 w-4" aria-hidden="true" />} disabled={view === "dayGridMonth"}>
                Month view
              </MenuButton>
              <MenuButton action={() => onViewChange("listWeek")} icon={<CalendarDays className="h-4 w-4" aria-hidden="true" />} disabled={view === "listWeek"}>
                Agenda view
              </MenuButton>
            </>
          ) : null}
          {onGenerateWeek ? (
            <MenuButton action={onGenerateWeek} disabled={isGeneratingWeek} icon={isGeneratingWeek ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <CalendarDays className="h-4 w-4" aria-hidden="true" />}>
              Generate my week
            </MenuButton>
          ) : null}
          {onPlanToday ? (
            <MenuButton action={onPlanToday} disabled={isGeneratingDay} icon={isGeneratingDay ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <Clock3 className="h-4 w-4" aria-hidden="true" />}>
              Plan today
            </MenuButton>
          ) : null}
          <MenuButton action={onOpenRequests} icon={<SearchCheck className="h-4 w-4" aria-hidden="true" />}>
            Requests
          </MenuButton>
          <MenuButton action={onOpenConflicts} icon={<TriangleAlert className="h-4 w-4" aria-hidden="true" />}>
            Schedule notes
          </MenuButton>
          {onProcessPending ? (
            <MenuButton action={onProcessPending} disabled={isRunningScheduler} icon={isRunningScheduler ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <RefreshCw className="h-4 w-4" aria-hidden="true" />}>
              Place requests
            </MenuButton>
          ) : null}
          <MenuButton action={onDetectConflicts} icon={<TriangleAlert className="h-4 w-4" aria-hidden="true" />}>
            Check schedule notes
          </MenuButton>
          <MenuButton action={onOpenSettings} icon={<Settings2 className="h-4 w-4" aria-hidden="true" />}>
            Planner settings
          </MenuButton>
        </div>
      ) : null}
    </div>
  );
}
