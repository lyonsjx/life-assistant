import { MoreHorizontal, SearchCheck, Settings2, TriangleAlert } from "lucide-react";
import { useState } from "react";

export function PlannerMoreMenu({
  onOpenRequests,
  onOpenConflicts,
  onOpenSettings,
  onDetectConflicts,
}: {
  onOpenRequests: () => void;
  onOpenConflicts: () => void;
  onOpenSettings: () => void;
  onDetectConflicts: () => void;
}) {
  const [open, setOpen] = useState(false);

  function run(action: () => void) {
    action();
    setOpen(false);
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
          <button type="button" className="flex w-full items-center gap-2 rounded-md px-3 py-2 text-left font-semibold text-slate-700 hover:bg-stone-50" onClick={() => run(onOpenRequests)}>
            <SearchCheck className="h-4 w-4" aria-hidden="true" />
            Requests
          </button>
          <button type="button" className="flex w-full items-center gap-2 rounded-md px-3 py-2 text-left font-semibold text-slate-700 hover:bg-stone-50" onClick={() => run(onOpenConflicts)}>
            <TriangleAlert className="h-4 w-4" aria-hidden="true" />
            Schedule notes
          </button>
          <button type="button" className="flex w-full items-center gap-2 rounded-md px-3 py-2 text-left font-semibold text-slate-700 hover:bg-stone-50" onClick={() => run(onDetectConflicts)}>
            <TriangleAlert className="h-4 w-4" aria-hidden="true" />
            Check schedule notes
          </button>
          <button type="button" className="flex w-full items-center gap-2 rounded-md px-3 py-2 text-left font-semibold text-slate-700 hover:bg-stone-50" onClick={() => run(onOpenSettings)}>
            <Settings2 className="h-4 w-4" aria-hidden="true" />
            Planner Settings
          </button>
        </div>
      ) : null}
    </div>
  );
}
