import { CalendarDays, Check, ChevronRight, Clock3, Dumbbell, ListTodo, SkipForward } from "lucide-react";

import type { TimeBlock, TodayDashboardSummary } from "./types";

type Props = {
  dashboard: TodayDashboardSummary | null;
  isPlanning: boolean;
  onPlanToday: () => void;
  onOpenPlanner: () => void;
  onOpenFitness: () => void;
  onStartWorkout: (workoutId: number) => void;
  onBlockStatus: (block: TimeBlock, status: "completed" | "skipped") => void;
};

const hiddenLegacyTokens = ["meal", "grocery", "pantry", "finance", "housework", "cleaning", "reminder", "review", "habit"];
const structuralCategories = new Set(["sleep", "rest", "routine"]);
const structuralTitles = new Set(["sleep", "am routine", "pm routine", "morning routine", "evening routine", "wind down", "wake up"]);

function isLegacyBlock(block: TimeBlock) {
  const signature = `${block.source_type ?? ""} ${block.category ?? ""} ${block.title ?? ""}`.toLowerCase();
  return hiddenLegacyTokens.some((token) => signature.includes(token));
}

function isStructuralBlock(block: TimeBlock) {
  const source = (block.source_type ?? "").toLowerCase();
  const category = (block.category ?? "").toLowerCase();
  const title = block.title.trim().toLowerCase();
  return source.includes("google") || structuralCategories.has(category) || structuralTitles.has(title);
}

function isLiftingBlock(block: TimeBlock) {
  return (block.source_type ?? "").toLowerCase() === "liftingworkout";
}

function isActive(block: TimeBlock) {
  return !["completed", "cancelled", "skipped", "archived"].includes((block.status ?? "").toLowerCase());
}

function formatTime(value: string | null | undefined) {
  if (!value) return "";
  const [hours, minutes] = value.slice(0, 5).split(":").map(Number);
  if (!Number.isFinite(hours) || !Number.isFinite(minutes)) return value.slice(0, 5);
  return new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit" }).format(new Date(2000, 0, 1, hours, minutes));
}

function blockTime(block: TimeBlock) {
  const start = formatTime(block.start_time);
  const end = formatTime(block.end_time);
  return start && end ? `${start} - ${end}` : start || end || "Any time";
}

export default function TrainingTodayPage({
  dashboard,
  isPlanning,
  onPlanToday,
  onOpenPlanner,
  onOpenFitness,
  onStartWorkout,
  onBlockStatus,
}: Props) {
  const blocks = (dashboard?.today_time_blocks ?? [])
    .filter((block) => !isLegacyBlock(block))
    .sort((left, right) => `${left.start_time}-${left.id}`.localeCompare(`${right.start_time}-${right.id}`));
  const activeBlocks = blocks.filter(isActive);
  const activeWorkout = activeBlocks.find((block) => isLiftingBlock(block) && typeof block.source_id === "number") ?? null;
  const completedWorkout = blocks.find(
    (block) => isLiftingBlock(block) && (block.status ?? "").toLowerCase() === "completed" && typeof block.source_id === "number",
  ) ?? null;
  const workout = activeWorkout ?? completedWorkout;
  const workoutIsComplete = (workout?.status ?? "").toLowerCase() === "completed";
  const pendingRequests = (dashboard?.pending_schedule_requests_due_soon ?? []).filter((request) => {
    const source = (request.source_module ?? "").toLowerCase();
    return !hiddenLegacyTokens.some((token) => source.includes(token));
  });

  return (
    <div className="grid gap-5 md:gap-6">
      <section className="rounded-lg border border-cyan-900/70 bg-cyan-950/35 p-5 shadow-sm">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="min-w-0">
            <p className="text-xs font-semibold uppercase tracking-wide text-cyan-300">Training</p>
            <h2 className="mt-1 text-xl font-bold text-slate-50">{workout?.title ?? "No workout scheduled today"}</h2>
            <p className="mt-1 text-sm text-cyan-100/80">
              {workout
                ? workoutIsComplete
                  ? `Done today · ${blockTime(workout)}`
                  : `${blockTime(workout)} · ${workout.category || "lifting"}`
                : "Use Planner to place a lift, or open Fitness to manage your program."}
            </p>
          </div>
          {workout?.source_id && !workoutIsComplete ? (
            <button
              type="button"
              className="inline-flex min-h-11 shrink-0 items-center justify-center gap-2 rounded-md bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400"
              onClick={() => onStartWorkout(workout.source_id as number)}
            >
              <Dumbbell className="h-4 w-4" aria-hidden="true" />
              Start workout
            </button>
          ) : workoutIsComplete ? (
            <div className="inline-flex min-h-11 shrink-0 items-center justify-center gap-2 rounded-md border border-emerald-700/80 bg-emerald-950/50 px-4 py-2 text-sm font-semibold text-emerald-200">
              <Check className="h-4 w-4" aria-hidden="true" />
              Done
            </div>
          ) : (
            <button
              type="button"
              className="inline-flex min-h-11 shrink-0 items-center justify-center gap-2 rounded-md border border-cyan-700 px-4 py-2 text-sm font-semibold text-cyan-100 transition hover:border-cyan-400 hover:text-white"
              onClick={onOpenFitness}
            >
              <Dumbbell className="h-4 w-4" aria-hidden="true" />
              Open Fitness
            </button>
          )}
        </div>
      </section>

      <section className="rounded-lg border border-stone-200 bg-white shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-stone-200 px-5 py-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-stone-500">Schedule</p>
            <h2 className="mt-1 text-xl font-bold text-slate-950">Today</h2>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              className="inline-flex min-h-11 items-center justify-center gap-2 rounded-md border border-stone-300 px-3 py-2 text-sm font-semibold text-slate-100 transition hover:border-cyan-600 hover:text-cyan-200"
              onClick={() => onPlanToday()}
              disabled={isPlanning}
            >
              <CalendarDays className="h-4 w-4" aria-hidden="true" />
              {isPlanning ? "Planning" : "Plan today"}
            </button>
            <button
              type="button"
              className="inline-flex min-h-11 items-center justify-center gap-2 rounded-md bg-slate-100 px-3 py-2 text-sm font-semibold text-slate-950 transition hover:bg-white"
              onClick={onOpenPlanner}
            >
              Open Planner
              <ChevronRight className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        </div>

        {blocks.length ? (
          <ol className="divide-y divide-stone-200">
            {blocks.map((block) => {
              const structural = isStructuralBlock(block);
              const lifting = isLiftingBlock(block);
              const complete = (block.status ?? "").toLowerCase() === "completed";
              return (
                <li key={block.id} className={`flex min-h-16 items-center gap-3 px-4 py-3 sm:px-5 ${complete ? "opacity-55" : ""}`}>
                  <div className="w-20 shrink-0 text-xs font-semibold tabular-nums text-stone-500 sm:w-28">{blockTime(block)}</div>
                  <div className="min-w-0 flex-1">
                    <p className={`truncate text-sm font-semibold ${complete ? "line-through" : "text-slate-950"}`}>{block.title}</p>
                    <p className="mt-0.5 truncate text-xs capitalize text-stone-500">{structural ? "Calendar context" : block.category || "Planned"}</p>
                  </div>
                  {complete ? (
                    <span className="inline-flex min-h-11 shrink-0 items-center gap-2 text-sm font-semibold text-emerald-300">
                      <Check className="h-4 w-4" aria-hidden="true" />
                      Done
                    </span>
                  ) : lifting && isActive(block) && typeof block.source_id === "number" ? (
                    <button
                      type="button"
                      className="inline-flex min-h-11 shrink-0 items-center gap-2 rounded-md bg-emerald-600 px-3 py-2 text-sm font-semibold text-white hover:bg-emerald-500"
                      onClick={() => onStartWorkout(block.source_id as number)}
                    >
                      <Dumbbell className="h-4 w-4" aria-hidden="true" />
                      Start
                    </button>
                  ) : !structural && isActive(block) ? (
                    <div className="flex shrink-0 items-center gap-2">
                      <button
                        type="button"
                        className="inline-flex min-h-11 items-center gap-1 px-1 text-xs font-semibold text-emerald-300 underline underline-offset-4 hover:text-emerald-200"
                        onClick={() => onBlockStatus(block, "completed")}
                      >
                        <Check className="h-4 w-4" aria-hidden="true" />
                        Done
                      </button>
                      <button
                        type="button"
                        className="inline-flex min-h-11 items-center gap-1 px-1 text-xs font-semibold text-stone-400 underline underline-offset-4 hover:text-stone-200"
                        onClick={() => onBlockStatus(block, "skipped")}
                      >
                        <SkipForward className="h-4 w-4" aria-hidden="true" />
                        Skip
                      </button>
                    </div>
                  ) : null}
                </li>
              );
            })}
          </ol>
        ) : (
          <div className="grid min-h-36 place-items-center px-5 py-8 text-center">
            <div>
              <Clock3 className="mx-auto h-5 w-5 text-stone-500" aria-hidden="true" />
              <p className="mt-2 text-sm font-semibold text-slate-100">Nothing is scheduled yet.</p>
              <p className="mt-1 text-sm text-stone-500">Plan the day or add a block in Planner.</p>
            </div>
          </div>
        )}
      </section>

      {pendingRequests.length ? (
        <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
          <div className="flex items-start gap-3">
            <ListTodo className="mt-0.5 h-5 w-5 shrink-0 text-cyan-300" aria-hidden="true" />
            <div className="min-w-0 flex-1">
              <h2 className="text-lg font-semibold text-slate-950">Needs a place on your calendar</h2>
              <p className="mt-1 text-sm text-stone-500">
                {pendingRequests.length} planning item{pendingRequests.length === 1 ? "" : "s"} is waiting for a time slot.
              </p>
            </div>
            <button type="button" className="inline-flex min-h-11 shrink-0 items-center text-sm font-semibold text-cyan-300 underline underline-offset-4 hover:text-cyan-200" onClick={onOpenPlanner}>
              Review
            </button>
          </div>
        </section>
      ) : null}
    </div>
  );
}
