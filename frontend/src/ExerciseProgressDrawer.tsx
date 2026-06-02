import { useEffect, useMemo, useState } from "react";
import { Loader2, X } from "lucide-react";

import { getLiftingExerciseHistory, getLiftingExerciseWeekly } from "./api";
import { friendlyErrorMessage } from "./errorHandling";
import type { ExerciseHistoryPoint, LiftingProgressWeek } from "./types";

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
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let isMounted = true;
    setIsLoading(true);
    setError(null);
    Promise.all([getLiftingExerciseWeekly(exerciseName, weeks), getLiftingExerciseHistory(exerciseName, weeks)])
      .then(([weeklyData, historyData]) => {
        if (!isMounted) return;
        setWeekly(weeklyData);
        setHistory(historyData);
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
              <section className="rounded-xl border border-stone-200 bg-white p-4">
                <h3 className="text-sm font-semibold uppercase tracking-wide text-stone-500">e1RM trend</h3>
                <LineChart weekly={weekly} valueKey="top_e1rm" label={`${exerciseName} e1RM trend`} />
              </section>
              <section className="rounded-xl border border-stone-200 bg-white p-4">
                <h3 className="text-sm font-semibold uppercase tracking-wide text-stone-500">Weekly tonnage</h3>
                <BarChart weekly={weekly} />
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

function LineChart({ weekly, valueKey, label }: { weekly: LiftingProgressWeek[]; valueKey: "top_e1rm"; label: string }) {
  const values = weekly.map((week) => week[valueKey] ?? 0);
  const max = Math.max(...values, 1);
  const minNonZero = Math.min(...values.filter(Boolean), max);
  const min = minNonZero === max ? 0 : minNonZero * 0.95;
  const width = 560;
  const height = 150;
  const points = weekly.map((week, index) => {
    const x = weekly.length <= 1 ? width / 2 : (index / (weekly.length - 1)) * width;
    const raw = week[valueKey] ?? min;
    const y = height - ((raw - min) / Math.max(1, max - min)) * 110 - 20;
    return { x, y, week, raw };
  });
  const path = points.map((point, index) => `${index === 0 ? "M" : "L"}${point.x},${point.y}`).join(" ");
  return (
    <svg className="mt-4 h-44 w-full overflow-visible" viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label}>
      <path d={path} fill="none" stroke="#0e7490" strokeWidth="3" strokeLinecap="round" />
      {points.map((point) => (
        <g key={point.week.week_start}>
          <circle cx={point.x} cy={point.y} r="4" className={point.week[valueKey] ? "fill-cyan-800" : "fill-stone-300"} />
          <text x={point.x} y={height - 2} textAnchor="middle" className="fill-stone-500 text-[10px] font-semibold">{formatWeekLabel(point.week.week_start)}</text>
        </g>
      ))}
    </svg>
  );
}

function BarChart({ weekly }: { weekly: LiftingProgressWeek[] }) {
  const max = Math.max(...weekly.map((week) => week.tonnage), 1);
  const width = 560;
  const height = 150;
  const gap = 8;
  const barWidth = (width - gap * (weekly.length - 1)) / Math.max(weekly.length, 1);
  return (
    <svg className="mt-4 h-44 w-full overflow-visible" viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Weekly tonnage bars">
      {weekly.map((week, index) => {
        const barHeight = week.tonnage ? Math.max(6, (week.tonnage / max) * 108) : 3;
        const x = index * (barWidth + gap);
        const y = 122 - barHeight;
        return (
          <g key={week.week_start}>
            <rect x={x} y={y} width={barWidth} height={barHeight} rx="5" className={week.tonnage ? "fill-cyan-700" : "fill-stone-300"} />
            <text x={x + barWidth / 2} y={y - 5} textAnchor="middle" className="fill-slate-700 text-[10px] font-semibold">{week.tonnage ? `${Math.round(week.tonnage / 100) / 10}k` : ""}</text>
            <text x={x + barWidth / 2} y={height - 2} textAnchor="middle" className="fill-stone-500 text-[10px] font-semibold">{formatWeekLabel(week.week_start)}</text>
          </g>
        );
      })}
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
