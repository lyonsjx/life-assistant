import { CheckCircle2, Dumbbell, ExternalLink, RefreshCw, SkipForward, Trash2, X } from "lucide-react";

import { Button, CategoryBadge, StatusBadge } from "../ui";
import type { ScheduleConflict, TimeBlock } from "../../types";
import { formatDate, formatDateTime, formatTimeRange } from "./plannerUtils";

export function TimeBlockDetailDrawer({
  block,
  conflicts,
  onClose,
  onEdit,
  onBlockStatus,
  onBlockSyncToggle,
  onSyncTimeBlock,
  onDeleteGoogleEvent,
  onNavigate,
  onStartWorkout,
}: {
  block: TimeBlock;
  conflicts: ScheduleConflict[];
  onClose: () => void;
  onEdit: () => void;
  onBlockStatus: (block: TimeBlock, nextStatus: string) => Promise<void>;
  onBlockSyncToggle: (block: TimeBlock, syncToGoogle: boolean) => Promise<void>;
  onSyncTimeBlock: (block: TimeBlock) => Promise<void>;
  onDeleteGoogleEvent: (block: TimeBlock) => Promise<void>;
  onNavigate: (view: string) => void;
  onStartWorkout: (workoutId: number) => void;
}) {
  const isImportedGoogleBlock = block.source_type === "google_calendar";
  const liftingWorkoutId = block.source_type === "LiftingWorkout" && block.source_id ? block.source_id : null;
  const isCompleted = block.status === "completed";

  return (
    <aside className="fixed inset-y-0 right-0 z-40 w-full max-w-md overflow-y-auto border-l border-stone-200 bg-white p-5 shadow-2xl">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-cyan-700">{isImportedGoogleBlock ? "Google Calendar block" : "Planned block"}</p>
          <h2 className="mt-1 text-2xl font-semibold text-slate-950">{block.title}</h2>
          <p className="mt-1 text-sm text-stone-600">{formatDate(block.date)} · {formatTimeRange(block)}</p>
        </div>
        <button type="button" className="rounded-md p-2 text-stone-500 hover:bg-stone-100 hover:text-slate-900" onClick={onClose} aria-label="Close time block details">
          <X className="h-5 w-5" aria-hidden="true" />
        </button>
      </div>

      <div className="mt-4 flex flex-wrap gap-2">
        <CategoryBadge category={block.category} />
        <StatusBadge status={block.status} />
        <StatusBadge status={block.google_sync_status || "not synced"} />
      </div>

      <div className="mt-5 grid gap-3 rounded-lg border border-stone-200 bg-stone-50 p-4 text-sm">
        <p><span className="font-semibold text-slate-800">Priority:</span> {block.priority}</p>
        <p><span className="font-semibold text-slate-800">Rigidity:</span> {block.rigidity}</p>
        <p><span className="font-semibold text-slate-800">Estimated:</span> {block.estimated_minutes} min</p>
        <p><span className="font-semibold text-slate-800">Google sync:</span> {block.sync_to_google_calendar ? "enabled" : "disabled"}</p>
        {block.last_google_sync_at ? <p><span className="font-semibold text-slate-800">Last synced:</span> {formatDateTime(block.last_google_sync_at)}</p> : null}
        {block.google_sync_error ? <p className="text-rose-700">{block.google_sync_error}</p> : null}
      </div>

      {conflicts.length ? (
        <div className="mt-5 rounded-lg border border-amber-200 bg-amber-50 p-4">
          <h3 className="font-semibold text-amber-950">Schedule notes</h3>
          <div className="mt-3 grid gap-2">
            {conflicts.map((conflict) => (
              <div key={conflict.id} className="rounded-md bg-white/70 p-3 text-sm text-amber-950">
                <p className="font-semibold">{conflict.title}</p>
                {conflict.description ? <p className="mt-1">{conflict.description}</p> : null}
              </div>
            ))}
          </div>
        </div>
      ) : null}

      <div className="mt-5 grid gap-2 sm:grid-cols-2">
        {isImportedGoogleBlock ? (
          <>
            <Button variant="primary" onClick={() => void onBlockStatus(block, "cancelled")}>
              Hide from Planner
            </Button>
            <Button onClick={() => onNavigate("calendar")}>
              Calendar import settings
            </Button>
          </>
        ) : (
          <>
            {liftingWorkoutId && !isCompleted ? (
              <Button variant="primary" icon={<Dumbbell className="h-4 w-4" aria-hidden="true" />} onClick={() => onStartWorkout(liftingWorkoutId)}>
                Start workout
              </Button>
            ) : liftingWorkoutId ? (
              <div className="inline-flex min-h-11 items-center justify-center gap-2 rounded-md border border-emerald-700/80 bg-emerald-950/50 px-3 text-sm font-semibold text-emerald-200">
                <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                Workout completed
              </div>
            ) : null}
            <Button variant="primary" onClick={onEdit}>Edit</Button>
            {!isCompleted ? (
              <Button variant="success" icon={<CheckCircle2 className="h-4 w-4" aria-hidden="true" />} onClick={() => void onBlockStatus(block, "completed")}>
                Done
              </Button>
            ) : null}
            <Button icon={<SkipForward className="h-4 w-4" aria-hidden="true" />} onClick={() => void onBlockStatus(block, "skipped")}>
              Not today
            </Button>
            <Button icon={<RefreshCw className="h-4 w-4" aria-hidden="true" />} onClick={() => void onSyncTimeBlock(block)}>
              Sync to Google
            </Button>
            <Button onClick={() => void onBlockSyncToggle(block, !block.sync_to_google_calendar)}>
              {block.sync_to_google_calendar ? "Disable Google sync" : "Enable Google sync"}
            </Button>
          </>
        )}
        {block.google_calendar_event_id && block.sync_to_google_calendar ? (
          <Button variant="destructive" icon={<Trash2 className="h-4 w-4" aria-hidden="true" />} onClick={() => void onDeleteGoogleEvent(block)}>
            Remove Google event
          </Button>
        ) : null}
      </div>

      {block.source_type && !isImportedGoogleBlock ? (
        <Button className="mt-3 w-full" icon={<ExternalLink className="h-4 w-4" aria-hidden="true" />} onClick={() => onNavigate(block.source_type ?? "planner")}>
          Open Source
        </Button>
      ) : null}
    </aside>
  );
}
