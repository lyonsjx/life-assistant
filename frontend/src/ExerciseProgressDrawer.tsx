import { useEffect, useMemo, useState } from "react";
import { Loader2, X } from "lucide-react";

import { getLiftingAllTimePrs, getLiftingExerciseHistory, getLiftingExerciseWeekly } from "./api";
import { friendlyErrorMessage } from "./errorHandling";
import type { AllTimePR, ExerciseHistoryPoint, LiftingProgressWeek } from "./types";

type Props = {
  exerciseName: string;
  onClose: () => void;
};

const weekOptions = [4, 8, 12, 26];
const buttonClass = "inline-flex min-h-11 items-center justify-center rounded-lg px-3 py-2 text-sm font-semibold transition";

export default function ExerciseProgressDrawer({ exerciseName, onClose }: Props) {
  const [weeks, setWeeks] = useState(12);
  const [weekly, setWeekly] = useState<LiftingProgressWeek[]>([]);
  const [history, setHistory] = useState<ExerciseHistoryPoint[]>([]);
  const [allTimePrs, setAllTimePrs] = useState<AllTimePR[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let isMounted = true;
    setIsLoading(true);
    setError(null);
    const rangeWeeks = Math.max(weeks, 8);
    Promise.all([getLiftingExerciseWeekly(exerciseName, rangeWeeks), getLiftingExerciseHistory(exerciseName, rangeWeeks), getLiftingAllTimePrs(50)])
      .then(([weeklyData, historyData, allTimeData]) => {
        if (!isMounted) return;
        setWeekly(weeklyData);
        setHistory(historyData);
        setAllTimePrs(allTimeData);
      })
      .catch((caught) => {
        if (!isMounted) return;
        setError(friendlyErrorMessage(caught, "Unable to load exercise progress."));
      })
      .finally(() => {
        if (isMounted) setIsLoading(false);
      });
    return () => {
      isMounted = false;
    };
  }, [exerciseName, weeks]);

  const displayWeekly = useMemo(() => weekly.slice(-weeks), [weekly, weeks]);
  const allTimePr = useMemo(() => allTimePrs.find((pr) => pr.exercise_name.toLowerCase() === exerciseName.toLowerCase()) ?? allTimePrs.find((pr) => sameExerciseFamily(pr.exercise_name, exerciseName)) ?? null, [allTimePrs, exerciseName]);
  const comparison = useMemo(() => {
    const last4 = weekly.slice(-4);
    const prior4 = weekly.slice(-8, -4);
    return {
      e1rm: compareNumber(maxValue(last4.map((week) => week.top_e1rm ?? 0)), maxValue(prior4.map((week) => week.top_e1rm ?? 0))),
      tonnage: compareNumber(sum(last4.map((week) => week.tonnage)), sum(prior4.map((week) => week.tonnage))),
      sessions: compareNumber(sum(last4.map((week) => week.session_count)), sum(prior4.map((week) => week.session_count))),
    };
  }, [weekly]);

  const recentSessions = useMemo(() => {
    const grouped = new Map<string, ExerciseHistoryPoint[]>();
    for (const point of history) {
      const key = `${point.date}-${point.workout_id ?? "manual"}`;
      grouped.set(key, [...(grouped.get(key) ?? []), point]);
    }
    return Array.from(grouped.values())
      .map((points) => {
        const top = [...points].sort((left, right) => (right.e1rm ?? 0) - (left.e1rm ?? 0))[0];
        return { date: top.date, top, pr: points.some((point) => point.is_pr) };
      })
      .sort((left, right) => right.date.localeCompare(left.date));
  }, [history]);

  return (
    <div className="fixed inset-0 z-50 bg-slate-950/40 backdrop-blur-sm" role="dialog" aria-modal="true" aria-labelledby="exercise-progress-title">
      <aside className="ml-auto flex h-full w-full max-w-3xl flex-col overflow-y-auto bg-white shadow-2xl">
        <header className="sticky top-0 z-10 border-b border-stone-200 bg-white px-5 py-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-cyan-700">Exercise progress</p>
              <h2 id="exercise-progress-title" className="mt-1 text-2xl font-bold text-slate-950">{exerciseName}</h2>
            </div>
            <button type="button" className={`${buttonClass} border border-stone-300 bg-white text-slate-700`} onClick={onClose} aria-label="Close exercise progress">
              <X className="h-5 w-5" aria-hidden="true" />
            </button>
          </div>
          <div className="mt-4 flex flex-wrap gap-2" role="group" aria-label="Progress range">
            {weekOptions.map((option) => (
              <button
                key={option}
                type="button"
                className={weeks === option ? `${buttonClass} bg-cyan-800 text-white` : `${buttonClass} border border-stone-300 bg-white text-slate-700`}
                onClick={() => setWeeks(option)}
              >
                {option} weeks
              </button>
            ))}
          </div>
        </header>

        <div className="grid gap-5 px-5 py-5">
          {isLoading ? (
            <div className="flex min-h-40 items-center justify-center rounded-xl border border-stone-200 bg-stone-50 text-sm font-semibold text-stone-600">
              <Loader2 className="mr-2 h-4 w-4 animate-spin" aria-hidden="true" />
              Loading progress
            </div>
          ) : error ? (
            <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm font-semibold text-rose-900">{error}</div>
          ) : (
            <>
              <section className="grid gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-amber-950 md:grid-cols-[1fr_auto] md:items-center">
                <div>
                  <h3 className="text-sm font-semibold uppercase tracking-wide text-amber-700">All-time PR</h3>
                  <p className="mt-1 text-xl font-bold text-slate-950">
                    {allTimePr ? `${formatNumber(allTimePr.weight)} × ${allTimePr.reps}` : "No PR yet"}
                  </p>
                  <p className="mt-1 text-sm font-semibold text-amber-800">
                    {allTimePr ? `${formatDate(allTimePr.achieved_on)} · e1RM ${formatNumber(allTimePr.e1rm)} lb` : "Complete a few sets and the top mark will appear here."}
                  </p>
                </div>
                {allTimePr ? <span className="rounded-full bg-white px-3 py-2 text-sm font-bold text-amber-700">{allTimePr.weeks_since}w ago</span> : null}
              </section>
              <section className="rounded-xl border border-stone-200 bg-stone-50 p-4">
                <h3 className="text-sm font-semibold uppercase tracking-wide text-stone-500">Compare: last 4w vs prior 4w</h3>
                <div className="mt-3 grid gap-3 sm:grid-cols-3">
                  <CompareMetric label="e1RM" comparison={comparison.e1rm} suffix=" lb" />
                  <CompareMetric label="Tonnage" comparison={comparison.tonnage} suffix=" lb" />
                  <CompareMetric label="Sessions" comparison={comparison.sessions} suffix="" />
                </div>
              </section>
              <section className="rounded-xl border border-stone-200 bg-white p-4">
                <h3 className="text-sm font-semibold uppercase tracking-wide text-stone-500">e1RM trend</h3>
                <MetricAreaChart weekly={displayWeekly} values={displayWeekly.map((week) => week.top_e1rm ?? 0)} label={`${exerciseName} e1RM trend`} />
              </section>
              <section className="rounded-xl border border-stone-200 bg-white p-4">
                <h3 className="text-sm font-semibold uppercase tracking-wide text-stone-500">Weekly tonnage</h3>
                <MetricAreaChart weekly={displayWeekly} values={displayWeekly.map((week) => week.tonnage)} label={`${exerciseName} weekly tonnage trend`} />
              </section>
              <section className="rounded-xl border border-stone-200 bg-white p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold uppercase tracking-wide text-stone-500">Recent sessions</h3>
                  {weeks !== 26 ? <button type="button" className="text-sm font-semibold text-cyan-800 underline underline-offset-2" onClick={() => setWeeks(26)}>View full history</button> : null}
                </div>
                <div className="mt-3 overflow-x-auto">
                  <table className="min-w-full text-left text-sm">
                    <thead className="text-xs uppercase tracking-wide text-stone-500">
                      <tr>
                        <th className="py-2 pr-3">Date</th>
                        <th className="py-2 pr-3">Top set</th>
                        <th className="py-2 pr-3">e1RM</th>
                        <th className="py-2 pr-3">PR</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-stone-100">
                      {recentSessions.map((session) => (
                        <tr key={`${session.date}-${session.top.log_id}`}>
                          <td className="py-2 pr-3 font-semibold text-slate-900">{formatDate(session.date)}</td>
                          <td className="py-2 pr-3 text-stone-700">{formatSet(session.top.weight, session.top.reps)}</td>
                          <td className="py-2 pr-3 text-stone-700">{formatNumber(session.top.e1rm)} lb</td>
                          <td className="py-2 pr-3">{session.pr ? <span className="rounded-full bg-emerald-100 px-2 py-1 text-xs font-bold text-emerald-800">PR</span> : <span className="text-stone-400">-</span>}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            </>
          )}
        </div>
      </aside>
    </div>
  );
}

function CompareMetric({ label, comparison, suffix }: { label: string; comparison: Comparison; suffix: string }) {
  const tone = comparison.deltaPct === null || Math.abs(comparison.deltaPct) <= 2 ? "text-stone-600" : comparison.deltaPct > 0 ? "text-emerald-700" : "text-rose-700";
  return (
    <div className="rounded-lg border border-stone-200 bg-white px-3 py-3">
      <p className="text-xs font-semibold uppercase tracking-wide text-stone-500">{label}</p>
      <p className="mt-1 text-xl font-bold text-slate-950">{formatNumber(comparison.current)}{suffix}</p>
      <p className={`mt-1 text-sm font-semibold ${tone}`}>{formatComparison(comparison.deltaPct)}</p>
    </div>
  );
}

type Comparison = {
  current: number;
  prior: number;
  deltaPct: number | null;
};

function MetricAreaChart({ weekly, values, label }: { weekly: LiftingProgressWeek[]; values: number[]; label: string }) {
  const max = Math.max(...values, 1);
  const minNonZero = Math.min(...values.filter(Boolean), max);
  const min = minNonZero === max ? 0 : minNonZero * 0.95;
  const width = 560;
  const height = 150;
  const gradientId = `drawer-gradient-${label.replace(/[^a-z0-9]/gi, "-")}`;
  const points = weekly.map((week, index) => {
    const x = weekly.length <= 1 ? width / 2 : (index / (weekly.length - 1)) * width;
    const raw = values[index] || min;
    const y = height - ((raw - min) / Math.max(1, max - min)) * 110 - 20;
    return { x, y, week, raw };
  });
  const path = points.map((point, index) => `${index === 0 ? "M" : "L"}${point.x},${point.y}`).join(" ");
  const areaPath = points.length ? `${path} L${points[points.length - 1].x},${height - 18} L${points[0].x},${height - 18} Z` : "";
  return (
    <svg className="mt-4 h-44 w-full overflow-visible" viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label}>
      <defs>
        <linearGradient id={gradientId} x1="0" x2="0" y1="0" y2="1">
          <stop offset="0%" stopColor="#bae6fd" stopOpacity="0.85" />
          <stop offset="100%" stopColor="#bae6fd" stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={areaPath} fill={`url(#${gradientId})`} />
      <path d={path} fill="none" stroke="#0e7490" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
      {points.map((point) => (
        <g key={point.week.week_start}>
          <circle cx={point.x} cy={point.y} r="4" className={point.raw > min ? "fill-cyan-800" : "fill-stone-300"} />
          <text x={point.x} y={height - 2} textAnchor="middle" className="fill-stone-500 text-[10px] font-semibold">{formatWeekLabel(point.week.week_start)}</text>
        </g>
      ))}
    </svg>
  );
}

function formatDate(value: string) {
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric" }).format(new Date(`${value}T00:00:00`));
}

function formatWeekLabel(value: string) {
  return new Intl.DateTimeFormat(undefined, { month: "numeric", day: "numeric" }).format(new Date(`${value}T00:00:00`));
}

function formatNumber(value: number | null | undefined) {
  if (value === null || value === undefined) return "--";
  return Number.isInteger(value) ? String(value) : String(Math.round(value * 10) / 10);
}

function formatSet(weight: number | null, reps: number | null) {
  return `${formatNumber(weight)} x ${reps ?? "?"}`;
}

function sameExerciseFamily(left: string, right: string) {
  const a = left.toLowerCase();
  const b = right.toLowerCase();
  return a.includes(b) || b.includes(a);
}

function sum(values: number[]) {
  return values.reduce((total, value) => total + value, 0);
}

function maxValue(values: number[]) {
  return values.length ? Math.max(...values) : 0;
}

function compareNumber(current: number, prior: number): Comparison {
  return {
    current,
    prior,
    deltaPct: prior > 0 ? ((current - prior) / prior) * 100 : null,
  };
}

function formatComparison(value: number | null) {
  if (value === null) return "No prior data";
  const arrow = value > 2 ? "↑" : value < -2 ? "↓" : "→";
  return `${arrow} ${value > 0 ? "+" : ""}${Math.round(value)}% vs prior`;
}
