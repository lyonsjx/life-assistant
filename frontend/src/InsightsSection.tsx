import { useEffect, useMemo, useState } from "react";
import { CheckCircle2, Lightbulb, Loader2, Plus, RefreshCw, SlidersHorizontal, TrendingUp, XCircle } from "lucide-react";

import {
  createActionFromInsight,
  dismissInsight,
  getActiveInsights,
  getInsightRules,
  getInsightRuns,
  getInsights,
  getTrendMetrics,
  recalculateInsightTrends,
  resolveInsight,
  runInsights,
  runTodayInsights,
  runWeeklyInsights,
  seedInsightRules,
  updateInsightRule,
} from "./api";
import type { Insight, InsightRule, InsightRun, TrendMetric } from "./types";

function severityClass(severity: Insight["severity"]): string {
  if (severity === "critical" || severity === "high") return "border-rose-200 bg-rose-50 text-rose-900";
  if (severity === "medium") return "border-amber-200 bg-amber-50 text-amber-900";
  if (severity === "low") return "border-cyan-100 bg-cyan-50 text-cyan-900";
  return "border-stone-200 bg-stone-50 text-stone-700";
}

function formatDate(value: string | null): string {
  if (!value) return "Not set";
  return new Date(value).toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

function formatDateTime(value: string | null): string {
  if (!value) return "Not run";
  return new Date(value).toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

function sourceLabel(value: string): string {
  return value.replace("_", " ");
}

export default function InsightsSection() {
  const [activeInsights, setActiveInsights] = useState<Insight[]>([]);
  const [recentInsights, setRecentInsights] = useState<Insight[]>([]);
  const [rules, setRules] = useState<InsightRule[]>([]);
  const [runs, setRuns] = useState<InsightRun[]>([]);
  const [trends, setTrends] = useState<TrendMetric[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isRunning, setIsRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    setIsLoading(true);
    setError(null);
    try {
      const [active, recent, ruleList, runList, trendList] = await Promise.all([
        getActiveInsights({ limit: 20 }),
        getInsights({ limit: 30 }),
        getInsightRules(),
        getInsightRuns(),
        getTrendMetrics({ limit: 24 }),
      ]);
      setActiveInsights(active);
      setRecentInsights(recent);
      setRules(ruleList);
      setRuns(runList);
      setTrends(trendList);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load insights");
    } finally {
      setIsLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  async function runAndReload(kind: "full" | "today" | "weekly" | "trends" | "seed") {
    setIsRunning(true);
    setError(null);
    try {
      if (kind === "today") await runTodayInsights();
      if (kind === "weekly") await runWeeklyInsights();
      if (kind === "full") await runInsights();
      if (kind === "trends") await recalculateInsightTrends();
      if (kind === "seed") await seedInsightRules();
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Insight action failed");
    } finally {
      setIsRunning(false);
    }
  }

  async function updateInsight(insight: Insight, action: "dismiss" | "resolve" | "action") {
    setError(null);
    try {
      if (action === "dismiss") await dismissInsight(insight.id);
      if (action === "resolve") await resolveInsight(insight.id);
      if (action === "action") await createActionFromInsight(insight.id);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to update insight");
    }
  }

  async function toggleRule(rule: InsightRule) {
    setError(null);
    try {
      const saved = await updateInsightRule(rule.id, { enabled: !rule.enabled });
      setRules((current) => current.map((item) => (item.id === saved.id ? saved : item)));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to update rule");
    }
  }

  const highPriority = useMemo(
    () => activeInsights.filter((insight) => ["critical", "high"].includes(insight.severity)),
    [activeInsights],
  );
  const achievements = useMemo(
    () => recentInsights.filter((insight) => insight.insight_type === "achievement").slice(0, 6),
    [recentInsights],
  );
  const missingData = useMemo(
    () => activeInsights.filter((insight) => insight.insight_type === "missing_data"),
    [activeInsights],
  );

  return (
    <section className="grid gap-6">
      <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div>
            <p className="text-sm font-medium uppercase text-cyan-700">Rule-based</p>
            <h2 className="mt-1 text-2xl font-semibold text-slate-950">Insights Engine</h2>
            <p className="mt-2 max-w-3xl text-sm leading-6 text-stone-600">
              Deterministic checks across schedule, fitness, Garmin, meals, finance, housework, reminders, and system health. Insights explain what data triggered them and stay separate from reminders, conflicts, and review items.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              className="inline-flex min-h-10 items-center gap-2 rounded-md bg-cyan-800 px-4 py-2 text-sm font-semibold text-white transition hover:bg-cyan-900 disabled:cursor-not-allowed disabled:bg-stone-400"
              disabled={isRunning}
              onClick={() => void runAndReload("today")}
            >
              {isRunning ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <Lightbulb className="h-4 w-4" aria-hidden="true" />}
              Run Today
            </button>
            <button
              type="button"
              className="inline-flex min-h-10 items-center gap-2 rounded-md border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800 disabled:cursor-not-allowed disabled:bg-stone-100"
              disabled={isRunning}
              onClick={() => void runAndReload("weekly")}
            >
              Run Weekly
            </button>
            <button
              type="button"
              className="inline-flex min-h-10 items-center gap-2 rounded-md border border-stone-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800 disabled:cursor-not-allowed disabled:bg-stone-100"
              disabled={isRunning}
              onClick={() => void runAndReload("full")}
            >
              <RefreshCw className="h-4 w-4" aria-hidden="true" />
              Run All
            </button>
          </div>
        </div>
        {error ? <div className="mt-4 rounded-md border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">{error}</div> : null}
      </section>

      <section className="grid gap-4 md:grid-cols-4">
        <div className="rounded-lg border border-stone-200 bg-white px-4 py-3 shadow-sm">
          <p className="text-sm text-stone-500">Active</p>
          <p className="mt-1 text-2xl font-semibold">{activeInsights.length}</p>
        </div>
        <div className="rounded-lg border border-stone-200 bg-white px-4 py-3 shadow-sm">
          <p className="text-sm text-stone-500">High priority</p>
          <p className="mt-1 text-2xl font-semibold">{highPriority.length}</p>
        </div>
        <div className="rounded-lg border border-stone-200 bg-white px-4 py-3 shadow-sm">
          <p className="text-sm text-stone-500">Achievements</p>
          <p className="mt-1 text-2xl font-semibold">{achievements.length}</p>
        </div>
        <div className="rounded-lg border border-stone-200 bg-white px-4 py-3 shadow-sm">
          <p className="text-sm text-stone-500">Rules enabled</p>
          <p className="mt-1 text-2xl font-semibold">
            {rules.filter((rule) => rule.enabled).length}/{rules.length}
          </p>
        </div>
      </section>

      <section className="grid gap-6 lg:grid-cols-[1.2fr_0.8fr]">
        <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
          <div className="mb-4 flex items-center justify-between gap-3">
            <h2 className="text-xl font-semibold">Active Insights</h2>
            {isLoading ? <Loader2 className="h-4 w-4 animate-spin text-stone-500" aria-hidden="true" /> : null}
          </div>
          {!activeInsights.length ? (
            <p className="text-sm text-stone-500">No active insights right now.</p>
          ) : (
            <div className="grid gap-3">
              {activeInsights.map((insight) => (
                <article key={insight.id} className={`rounded-lg border px-4 py-3 ${severityClass(insight.severity)}`}>
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="rounded-full bg-white/70 px-2 py-0.5 text-xs font-semibold uppercase">{insight.severity}</span>
                        <span className="text-xs font-medium capitalize">{sourceLabel(insight.source_module)}</span>
                        <span className="text-xs capitalize">{insight.insight_type.replace("_", " ")}</span>
                      </div>
                      <h3 className="mt-2 font-semibold text-slate-950">{insight.title}</h3>
                      {insight.description ? <p className="mt-1 text-sm leading-6">{insight.description}</p> : null}
                      <p className="mt-2 text-xs">
                        Data: {formatDate(insight.data_start_date)} to {formatDate(insight.data_end_date)}
                      </p>
                    </div>
                    <div className="flex flex-wrap gap-2 sm:justify-end">
                      <button
                        type="button"
                        className="inline-flex min-h-9 items-center gap-2 rounded-md bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 ring-1 ring-stone-200 transition hover:text-cyan-800"
                        onClick={() => void updateInsight(insight, "action")}
                      >
                        <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                        Action
                      </button>
                      <button
                        type="button"
                        className="inline-flex min-h-9 items-center gap-2 rounded-md bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 ring-1 ring-stone-200 transition hover:text-cyan-800"
                        onClick={() => void updateInsight(insight, "resolve")}
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                        Resolve
                      </button>
                      <button
                        type="button"
                        className="inline-flex min-h-9 items-center gap-2 rounded-md bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 ring-1 ring-stone-200 transition hover:text-rose-700"
                        onClick={() => void updateInsight(insight, "dismiss")}
                      >
                        <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                        Dismiss
                      </button>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>

        <section className="grid gap-6">
          <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
            <h2 className="mb-4 text-lg font-semibold">High Priority</h2>
            {!highPriority.length ? (
              <p className="text-sm text-stone-500">No high-priority insights.</p>
            ) : (
              <div className="grid gap-2">
                {highPriority.slice(0, 5).map((insight) => (
                  <div key={insight.id} className="rounded-md border border-rose-100 bg-rose-50 px-3 py-2 text-sm text-rose-900">
                    <p className="font-semibold">{insight.title}</p>
                    <p className="mt-1 text-xs capitalize">{sourceLabel(insight.source_module)}</p>
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
            <h2 className="mb-4 text-lg font-semibold">Missing Data</h2>
            {!missingData.length ? (
              <p className="text-sm text-stone-500">Nothing missing that needs attention.</p>
            ) : (
              <div className="grid gap-2">
                {missingData.slice(0, 5).map((insight) => (
                  <div key={insight.id} className="rounded-md border border-stone-200 bg-stone-50 px-3 py-2 text-sm">
                    <p className="font-semibold text-slate-900">{insight.title}</p>
                    <p className="mt-1 text-stone-500">{insight.description}</p>
                  </div>
                ))}
              </div>
            )}
          </section>
        </section>
      </section>

      <section className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
          <div className="mb-4 flex items-center justify-between gap-3">
            <div>
              <h2 className="text-lg font-semibold">Trends</h2>
              <p className="mt-1 text-sm text-stone-500">Recent deterministic metric snapshots.</p>
            </div>
            <button
              type="button"
              className="inline-flex min-h-9 items-center gap-2 rounded-md border border-stone-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800"
              disabled={isRunning}
              onClick={() => void runAndReload("trends")}
            >
              <TrendingUp className="h-3.5 w-3.5" aria-hidden="true" />
              Recalculate
            </button>
          </div>
          {!trends.length ? (
            <p className="text-sm text-stone-500">No trend metrics yet.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-stone-200 text-stone-500">
                  <tr>
                    <th className="py-2 pr-3 font-medium">Metric</th>
                    <th className="py-2 pr-3 font-medium">Value</th>
                    <th className="py-2 pr-3 font-medium">Date</th>
                  </tr>
                </thead>
                <tbody>
                  {trends.map((trend) => (
                    <tr key={trend.id} className="border-b border-stone-100 last:border-0">
                      <td className="py-2 pr-3">
                        <p className="font-semibold text-slate-900">{trend.metric_key.replace(/_/g, " ")}</p>
                        <p className="text-xs capitalize text-stone-500">{sourceLabel(trend.source_module)} - {trend.window}</p>
                      </td>
                      <td className="py-2 pr-3">{trend.value.toLocaleString()} {trend.unit ?? ""}</td>
                      <td className="py-2 pr-3 text-stone-500">{formatDate(trend.date)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
          <h2 className="mb-4 text-lg font-semibold">Recent Runs</h2>
          {!runs.length ? (
            <p className="text-sm text-stone-500">No insight runs yet.</p>
          ) : (
            <div className="grid gap-2">
              {runs.slice(0, 8).map((run) => (
                <div key={run.id} className="rounded-md border border-stone-200 bg-stone-50 px-3 py-2 text-sm">
                  <div className="flex items-center justify-between gap-3">
                    <p className="font-semibold capitalize text-slate-900">{run.run_type}</p>
                    <span className="rounded-full bg-white px-2 py-0.5 text-xs font-semibold uppercase text-stone-600 ring-1 ring-stone-200">{run.status}</span>
                  </div>
                  <p className="mt-1 text-xs text-stone-500">
                    {run.insights_created} created, {run.insights_updated} updated, {run.insights_resolved} resolved
                  </p>
                  <p className="mt-1 text-xs text-stone-500">{formatDateTime(run.finished_at ?? run.started_at)}</p>
                </div>
              ))}
            </div>
          )}
        </section>
      </section>

      <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
        <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-lg font-semibold">Insight Rules</h2>
            <p className="mt-1 text-sm text-stone-500">Disable noisy rules or reseed the defaults.</p>
          </div>
          <button
            type="button"
            className="inline-flex min-h-9 items-center gap-2 rounded-md border border-stone-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800"
            disabled={isRunning}
            onClick={() => void runAndReload("seed")}
          >
            <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
            Seed Defaults
          </button>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-stone-200 text-stone-500">
              <tr>
                <th className="py-2 pr-3 font-medium">Rule</th>
                <th className="py-2 pr-3 font-medium">Source</th>
                <th className="py-2 pr-3 font-medium">Severity</th>
                <th className="py-2 pr-3 font-medium">Cooldown</th>
                <th className="py-2 pr-3 font-medium">Enabled</th>
              </tr>
            </thead>
            <tbody>
              {rules.map((rule) => (
                <tr key={rule.id} className="border-b border-stone-100 last:border-0">
                  <td className="py-2 pr-3">
                    <p className="font-semibold text-slate-900">{rule.name}</p>
                    <p className="text-xs text-stone-500">{rule.description}</p>
                  </td>
                  <td className="py-2 pr-3 capitalize">{sourceLabel(rule.source_module)}</td>
                  <td className="py-2 pr-3 capitalize">{rule.severity}</td>
                  <td className="py-2 pr-3">{rule.cooldown_days} days</td>
                  <td className="py-2 pr-3">
                    <button
                      type="button"
                      className={`inline-flex min-h-8 items-center rounded-md px-3 py-1 text-xs font-semibold ${
                        rule.enabled ? "bg-emerald-50 text-emerald-800 ring-1 ring-emerald-200" : "bg-stone-100 text-stone-600 ring-1 ring-stone-200"
                      }`}
                      onClick={() => void toggleRule(rule)}
                    >
                      {rule.enabled ? "Enabled" : "Disabled"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </section>
  );
}
