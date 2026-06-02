import type { LiftingWorkoutSummary } from "./types";

type Props = {
  summary: LiftingWorkoutSummary;
  closeLabel?: string;
  onClose: () => void;
  onViewProgress?: (exerciseName: string) => void;
};

const primaryButtonClass = "inline-flex min-h-11 items-center justify-center rounded-lg bg-cyan-800 px-4 py-2 text-sm font-semibold text-white transition hover:bg-cyan-900";
const secondaryButtonClass = "inline-flex min-h-11 items-center justify-center rounded-lg border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 transition hover:border-cyan-800 hover:text-cyan-900";

export default function PostWorkoutSummary({ summary, closeLabel = "Close", onClose, onViewProgress }: Props) {
  const mainLift = summary.per_exercise[0]?.exercise_name;
  const prExercises = summary.per_exercise.filter((exercise) => exercise.pr_flags.length > 0);
  const missedPrescriptions = summary.prescription_deltas.filter((delta) => Math.abs(delta.delta_lbs ?? 0) > 0.01);
  const tonnageDelta = summary.tonnage_vs_last_week ?? 0;
  const previousTonnage = summary.total_tonnage - tonnageDelta;
  const tonnagePct = previousTonnage > 0 ? (tonnageDelta / previousTonnage) * 100 : null;
  const toneClass = tonnagePct === null || Math.abs(tonnagePct) <= 2 ? "text-amber-700" : tonnagePct > 2 ? "text-emerald-700" : "text-rose-700";

  return (
    <div className="fixed inset-0 z-50 overflow-y-auto bg-slate-950/40 px-3 py-5 backdrop-blur-sm" role="dialog" aria-modal="true" aria-labelledby="post-workout-summary-title">
      <article className="mx-auto grid w-full max-w-3xl gap-5 rounded-2xl border border-emerald-200 bg-white p-5 shadow-2xl sm:p-7">
        <header className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div>
            <p className="text-sm font-semibold uppercase tracking-wide text-emerald-700">Workout complete</p>
            <h2 id="post-workout-summary-title" className="mt-2 text-3xl font-bold text-slate-950">{summary.title}</h2>
            <p className="mt-1 text-sm text-stone-600">{formatDate(summary.planned_date)} · completed {formatDateTime(summary.completed_at)}</p>
          </div>
          <button type="button" className={secondaryButtonClass} onClick={onClose}>{closeLabel}</button>
        </header>

        {prExercises.length ? (
          <section className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-emerald-950">
            <h3 className="text-sm font-semibold uppercase tracking-wide text-emerald-700">New PRs</h3>
            <p className="mt-1 text-base font-semibold">
              {prExercises.map((exercise) => `${exercise.exercise_name} ${exercise.pr_flags.slice(0, 2).join(", ")}`).join(" · ")}
            </p>
          </section>
        ) : null}

        <section className="grid gap-3 sm:grid-cols-3">
          <SummaryMetric label="Tonnage" value={`${Math.round(summary.total_tonnage).toLocaleString()} lb`} />
          <SummaryMetric label="Sets" value={`${summary.set_count} across ${summary.exercise_count}`} />
          <SummaryMetric label="Elapsed" value={formatElapsed(summary.elapsed_seconds)} />
        </section>

        <section className="rounded-xl border border-stone-200 bg-stone-50 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold uppercase tracking-wide text-stone-500">Tonnage comparison</h3>
            <p className={`text-sm font-bold ${toneClass}`}>
              {tonnageDelta === 0 ? "No comparable change" : `${tonnageDelta > 0 ? "+" : ""}${Math.round(tonnageDelta).toLocaleString()} lb${tonnagePct !== null ? ` (${tonnagePct > 0 ? "+" : ""}${Math.round(tonnagePct)}%)` : ""} vs last week`}
            </p>
          </div>
        </section>

        <section className="grid gap-3">
          <h3 className="text-sm font-semibold uppercase tracking-wide text-stone-500">Top sets by exercise</h3>
          <div className="grid gap-2">
            {summary.per_exercise.map((exercise) => {
              const delta = summary.top_e1rm_vs_last_week[exercise.exercise_name];
              return (
                <div key={exercise.exercise_name} className="flex flex-col gap-1 rounded-lg border border-stone-200 bg-white px-3 py-3 sm:flex-row sm:items-center sm:justify-between">
                  <div>
                    <p className="font-semibold text-slate-950">{exercise.exercise_name}</p>
                    <p className="text-sm text-stone-600">{formatSet(exercise.top_weight, exercise.top_reps, exercise.weight_unit, exercise.rpe)} · e1RM {formatNumber(exercise.e1rm)} lb</p>
                  </div>
                  <p className={`text-sm font-semibold ${delta === null || delta === undefined ? "text-stone-500" : delta >= 0 ? "text-emerald-700" : "text-rose-700"}`}>
                    {delta === null || delta === undefined ? "No prior match" : `e1RM ${delta >= 0 ? "+" : ""}${formatNumber(delta)} lb`}
                  </p>
                </div>
              );
            })}
          </div>
        </section>

        {missedPrescriptions.length ? (
          <section className="rounded-xl border border-amber-200 bg-amber-50 p-4">
            <h3 className="text-sm font-semibold uppercase tracking-wide text-amber-800">Prescription adherence</h3>
            <div className="mt-2 grid gap-2">
              {missedPrescriptions.slice(0, 6).map((delta) => (
                <p key={`${delta.exercise_name}-${delta.set_number}`} className="text-sm font-semibold text-amber-950">
                  {delta.exercise_name} set {delta.set_number}: {formatNumber(delta.actual_weight)} vs {formatNumber(delta.prescribed_weight)} prescribed ({formatSigned(delta.delta_lbs)} lb, {formatSigned(delta.delta_pct)}%)
                </p>
              ))}
            </div>
          </section>
        ) : null}

        <div className="grid gap-3 sm:grid-cols-2">
          <button type="button" className={secondaryButtonClass} onClick={onClose}>{closeLabel}</button>
          <button type="button" className={primaryButtonClass} disabled={!mainLift || !onViewProgress} onClick={() => mainLift && onViewProgress?.(mainLift)}>
            View progress for this lift
          </button>
        </div>
      </article>
    </div>
  );
}

function SummaryMetric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-stone-200 bg-white px-4 py-3">
      <p className="text-xs font-semibold uppercase tracking-wide text-stone-500">{label}</p>
      <p className="mt-1 text-xl font-bold text-slate-950">{value}</p>
    </div>
  );
}

function formatDate(value: string | null | undefined) {
  if (!value) return "No date";
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric" }).format(new Date(`${value}T00:00:00`));
}

function formatDateTime(value: string | null | undefined) {
  if (!value) return "just now";
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }).format(new Date(value));
}

function formatElapsed(seconds: number) {
  const minutes = Math.floor(seconds / 60);
  const remainder = seconds % 60;
  if (minutes < 60) return `${minutes}m ${remainder}s`;
  const hours = Math.floor(minutes / 60);
  return `${hours}h ${minutes % 60}m`;
}

function formatNumber(value: number | null | undefined) {
  if (value === null || value === undefined) return "--";
  return Number.isInteger(value) ? String(value) : String(Math.round(value * 10) / 10);
}

function formatSigned(value: number | null | undefined) {
  if (value === null || value === undefined) return "--";
  return `${value > 0 ? "+" : ""}${formatNumber(value)}`;
}

function formatSet(weight: number | null, reps: number | null, unit: string, rpe: number | null) {
  const rpeText = rpe ? ` @ ${rpe}` : "";
  return `${formatNumber(weight)} ${unit} x ${reps ?? "?"}${rpeText}`;
}
