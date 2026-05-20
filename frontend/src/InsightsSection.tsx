import { useEffect, useMemo, useState } from "react";
import { friendlyErrorMessage } from "./errorHandling";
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
  runAIWeeklyInsights,
  resolveInsight,
  runInsights,
  runTodayInsights,
  runWeeklyInsights,
  seedInsightRules,
  updateInsightRule,
} from "./api";
import { DataTable, DataToolbar } from "./components/data";
import { EmptyState, ErrorState, LoadingState, RetryButton, SeverityBadge, StatusBadge } from "./components/ui";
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
  return value.replace(/_/g, " ");
}

function evidenceItems(insight: Insight): Array<{ source?: string; key?: string; value?: unknown }> {
  const raw: unknown = insight.evidence_json;
  if (!raw) return [];
  if (Array.isArray(raw)) return raw as Array<{ source?: string; key?: string; value?: unknown }>;
  if (typeof raw === "string") {
    try {
      const parsed = JSON.parse(raw);
      return Array.isArray(parsed) ? parsed : [];
    } catch {
      return [];
    }
  }
  return [];
}

function formatEvidenceValue(value: unknown): string {
  if (value === null || value === undefined) return "No value";
  if (typeof value === "string" || typeof value === "number" || typeof value === "boolean") return String(value);
  try {
    return JSON.stringify(value);
  } catch {
    return String(value);
  }
}

export default function InsightsSection() {
  const [activeInsights, setActiveInsights] = useState<Insight[]>([]);
  const [recentInsights, setRecentInsights] = useState<Insight[]>([]);
  const [rules, setRules] = useState<InsightRule[]>([]);
  const [runs, setRuns] = useState<InsightRun[]>([]);
  const [trends, setTrends] = useState<TrendMetric[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isRunning, setIsRunning] = useState(false);
  const [isRunningAI, setIsRunningAI] = useState(false);
  const [aiRunNotice, setAiRunNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [insightQuery, setInsightQuery] = useState("");
  const [insightSeverityFilter, setInsightSeverityFilter] = useState("");
  const [insightSourceFilter, setInsightSourceFilter] = useState("");
  const [insightSort, setInsightSort] = useState("severity");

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
      setError(friendlyErrorMessage(caught, "Unable to load insights"));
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
    setAiRunNotice(null);
    try {
      if (kind === "today") await runTodayInsights();
      if (kind === "weekly") await runWeeklyInsights();
      if (kind === "full") await runInsights();
      if (kind === "trends") await recalculateInsightTrends();
      if (kind === "seed") await seedInsightRules();
      await load();
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Insight action failed"));
    } finally {
      setIsRunning(false);
    }
  }

  async function runAIAndReload() {
    setIsRunningAI(true);
    setError(null);
    setAiRunNotice(null);
    try {
      const result = await runAIWeeklyInsights();
      if (result.skipped) {
        setAiRunNotice(`Already ran today — next available at ${formatDateTime(result.next_available_at)}.`);
      } else {
        setAiRunNotice(result.insights_created ? `Added ${result.insights_created} AI pattern ${result.insights_created === 1 ? "hypothesis" : "hypotheses"}.` : "AI insights ran, but did not find a supported pattern this week.");
      }
      await load();
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "AI insights did not run"));
    } finally {
      setIsRunningAI(false);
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
      setError(friendlyErrorMessage(caught, "Unable to update insight"));
    }
  }

  async function toggleRule(rule: InsightRule) {
    setError(null);
    try {
      const saved = await updateInsightRule(rule.id, { enabled: !rule.enabled });
      setRules((current) => current.map((item) => (item.id === saved.id ? saved : item)));
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to update rule"));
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
  const insightSources = useMemo(() => Array.from(new Set(activeInsights.map((insight) => insight.source_module))).sort(), [activeInsights]);
  const filteredActiveInsights = useMemo(() => {
    const severityWeights: Record<string, number> = { critical: 5, high: 4, medium: 3, low: 2, info: 1 };
    const query = insightQuery.toLowerCase();
    const filtered = activeInsights.filter((insight) => {
      const queryMatches = query
        ? [insight.title, insight.description, insight.source_module, insight.insight_type].some((value) => (value ?? "").toLowerCase().includes(query))
        : true;
      const severityMatches = insightSeverityFilter ? insight.severity === insightSeverityFilter : true;
      const sourceMatches = insightSourceFilter ? insight.source_module === insightSourceFilter : true;
      return queryMatches && severityMatches && sourceMatches;
    });

    return [...filtered].sort((left, right) => {
      if (insightSort === "newest") return right.created_at.localeCompare(left.created_at);
      if (insightSort === "oldest") return left.created_at.localeCompare(right.created_at);
      if (insightSort === "source") return left.source_module.localeCompare(right.source_module);
      return (severityWeights[right.severity] ?? 0) - (severityWeights[left.severity] ?? 0);
    });
  }, [activeInsights, insightQuery, insightSeverityFilter, insightSourceFilter, insightSort]);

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
              className="inline-flex min-h-10 items-center gap-2 rounded-md border border-indigo-200 bg-indigo-50 px-4 py-2 text-sm font-semibold text-indigo-900 transition hover:border-indigo-500 disabled:cursor-not-allowed disabled:bg-stone-100 disabled:text-stone-500"
              disabled={isRunning || isRunningAI}
              onClick={() => void runAIAndReload()}
            >
              {isRunningAI ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : null}
              Run AI insights for this week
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
        {aiRunNotice ? <div className="mt-4 rounded-md border border-indigo-100 bg-indigo-50 px-3 py-2 text-sm text-indigo-900">{aiRunNotice}</div> : null}
        {error ? <ErrorState title="Insights need attention" message={error} actions={<RetryButton onRetry={() => void load()} isLoading={isLoading} />} className="mt-4" /> : null}
      </section>

      {isLoading ? <LoadingState label="Loading insights" /> : null}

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
          <DataToolbar
            searchValue={insightQuery}
            onSearchChange={setInsightQuery}
            searchLabel="Search insights"
            searchPlaceholder="Title, module, or insight type"
            filters={[
              {
                key: "severity",
                label: "Severity",
                value: insightSeverityFilter,
                onChange: setInsightSeverityFilter,
                options: [
                  { value: "", label: "All severities" },
                  { value: "critical", label: "Critical" },
                  { value: "high", label: "High" },
                  { value: "medium", label: "Medium" },
                  { value: "low", label: "Low" },
                  { value: "info", label: "Info" },
                ],
              },
              {
                key: "source",
                label: "Source",
                value: insightSourceFilter,
                onChange: setInsightSourceFilter,
                options: [{ value: "", label: "All modules" }, ...insightSources.map((source) => ({ value: source, label: sourceLabel(source) }))],
              },
            ]}
            sortValue={insightSort}
            onSortChange={setInsightSort}
            sortOptions={[
              { value: "severity", label: "Highest severity" },
              { value: "newest", label: "Newest" },
              { value: "oldest", label: "Oldest" },
              { value: "source", label: "Source module" },
            ]}
            resultCount={filteredActiveInsights.length}
            totalCount={activeInsights.length}
          />
          {!activeInsights.length ? (
            <EmptyState title="No active insights right now." description="Run Today, Weekly, or All insights when you want the rule engine to check for new signals." className="py-5" />
          ) : !filteredActiveInsights.length ? (
            <EmptyState title="No insights match these filters." description="Clear the search or filters to see active insights again." className="py-5" />
          ) : (
            <div className="grid gap-3">
              {filteredActiveInsights.map((insight) => (
                <article
                  key={insight.id}
                  className={`rounded-lg border px-4 py-3 ${
                    insight.source_module === "ai_insights" ? "border-indigo-200 bg-indigo-50 text-slate-900" : severityClass(insight.severity)
                  }`}
                >
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        {insight.source_module === "ai_insights" ? (
                          <span className="rounded-full bg-white px-2 py-0.5 text-xs font-semibold uppercase text-indigo-800 ring-1 ring-indigo-200">Pattern (AI)</span>
                        ) : (
                          <span className="rounded-full bg-white/70 px-2 py-0.5 text-xs font-semibold uppercase">{insight.severity}</span>
                        )}
                        <span className="text-xs font-medium capitalize">{sourceLabel(insight.source_module)}</span>
                        <span className="text-xs capitalize">{insight.insight_type.replace("_", " ")}</span>
                      </div>
                      <h3 className="mt-2 font-semibold text-slate-950">{insight.title}</h3>
                      {insight.description ? <p className="mt-1 text-sm leading-6">{insight.description}</p> : null}
                      <p className="mt-2 text-xs">
                        Data: {formatDate(insight.data_start_date)} to {formatDate(insight.data_end_date)}
                      </p>
                      {insight.source_module === "ai_insights" ? (
                        <details className="mt-3 rounded-md border border-indigo-100 bg-white/70 px-3 py-2 text-sm">
                          <summary className="cursor-pointer font-semibold text-indigo-900">Evidence</summary>
                          {evidenceItems(insight).length ? (
                            <dl className="mt-2 grid gap-2">
                              {evidenceItems(insight).map((item, index) => (
                                <div key={`${item.key ?? "evidence"}-${index}`} className="rounded-md bg-indigo-50 px-2 py-1.5">
                                  <dt className="text-xs font-semibold text-indigo-900">{item.key ?? "Evidence"}</dt>
                                  <dd className="mt-0.5 text-xs text-slate-700">{formatEvidenceValue(item.value)}</dd>
                                </div>
                              ))}
                            </dl>
                          ) : (
                            <p className="mt-2 text-xs text-stone-600">No evidence details were saved for this pattern.</p>
                          )}
                        </details>
                      ) : null}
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
            <EmptyState title="No trend metrics yet." description="Recalculate trends after modules have enough history to summarize." className="py-5" />
          ) : (
            <DataTable
              rows={trends}
              getRowKey={(trend) => trend.id}
              emptyTitle="No trend metrics yet."
              mobileTitle={(trend) => trend.metric_key.replace(/_/g, " ")}
              mobileMeta={(trend) => `${sourceLabel(trend.source_module)} · ${trend.window}`}
              columns={[
                {
                  key: "metric",
                  header: "Metric",
                  render: (trend) => (
                    <div>
                      <p className="font-semibold text-slate-900">{trend.metric_key.replace(/_/g, " ")}</p>
                      <p className="text-xs capitalize text-stone-500">{sourceLabel(trend.source_module)} · {trend.window}</p>
                    </div>
                  ),
                },
                { key: "value", header: "Value", render: (trend) => `${trend.value.toLocaleString()} ${trend.unit ?? ""}` },
                { key: "date", header: "Date", render: (trend) => <span className="text-stone-500">{formatDate(trend.date)}</span> },
              ]}
            />
          )}
        </section>

        <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
          <h2 className="mb-4 text-lg font-semibold">Recent Runs</h2>
          {!runs.length ? (
            <EmptyState title="No insight runs yet." description="Run insights to create a deterministic run history." className="py-5" />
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
        <DataTable
          rows={rules}
          getRowKey={(rule) => rule.id}
          emptyTitle="No insight rules yet."
          emptyDescription="Seed defaults to enable deterministic rule checks."
          mobileTitle={(rule) => rule.name}
          mobileMeta={(rule) => sourceLabel(rule.source_module)}
          mobileBadges={(rule) => (
            <>
              <SeverityBadge severity={rule.severity} />
              <StatusBadge status={rule.enabled ? "enabled" : "disabled"} />
            </>
          )}
          columns={[
            {
              key: "rule",
              header: "Rule",
              render: (rule) => (
                <div>
                  <p className="font-semibold text-slate-900">{rule.name}</p>
                  <p className="text-xs text-stone-500">{rule.description}</p>
                </div>
              ),
            },
            { key: "source", header: "Source", render: (rule) => <span className="capitalize">{sourceLabel(rule.source_module)}</span> },
            { key: "severity", header: "Severity", render: (rule) => <SeverityBadge severity={rule.severity} /> },
            { key: "cooldown", header: "Cooldown", render: (rule) => `${rule.cooldown_days} days` },
            {
              key: "enabled",
              header: "Enabled",
              render: (rule) => (
                <button
                  type="button"
                  className={`inline-flex min-h-8 items-center rounded-md px-3 py-1 text-xs font-semibold ${
                    rule.enabled ? "bg-emerald-50 text-emerald-800 ring-1 ring-emerald-200" : "bg-stone-100 text-stone-600 ring-1 ring-stone-200"
                  }`}
                  onClick={() => void toggleRule(rule)}
                >
                  {rule.enabled ? "Enabled" : "Disabled"}
                </button>
              ),
            },
          ]}
        />
      </section>
    </section>
  );
}
