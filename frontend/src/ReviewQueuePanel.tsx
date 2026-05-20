import { useEffect, useMemo, useRef, useState } from "react";
import { friendlyErrorMessage } from "./errorHandling";
import { ArrowUpRight, CheckCircle2, Clock3, Loader2, Pin, Search, XCircle } from "lucide-react";

import {
  bulkDismissReviewItems,
  bulkResolveReviewItems,
  bulkSnoozeReviewItems,
  createActionFromReviewItem,
  createScheduleRequestFromReviewItem,
  dismissCoreReviewItem,
  getGroupedReviewItems,
  getReviewQueueSummary,
  pinCoreReviewItem,
  resolveCoreReviewItem,
  snoozeCoreReviewItem,
  unpinCoreReviewItem,
} from "./api";
import { BulkActionBar } from "./components/data/BulkActionBar";
import { ActionButtonGroup, Button, CategoryBadge, EmptyState, ErrorState, LoadingState, RetryButton, SectionCard, SeverityBadge, useConfirmDialog, useTextPromptDialog } from "./components/ui";
import type { ReviewBulkActionSummary, ReviewItem, ReviewQueueGrouped, ReviewQueueSummary } from "./types";

type Props = {
  onChanged?: () => void | Promise<void>;
};

const SEVERITIES = ["critical", "important", "warning", "info", "low"];
const GROUPS = [
  { value: "source_module", label: "Source module" },
  { value: "severity", label: "Severity" },
  { value: "date", label: "Date" },
  { value: "none", label: "No grouping" },
];
const SORTS = [
  { value: "priority_score", label: "Priority score" },
  { value: "newest", label: "Newest" },
  { value: "oldest", label: "Oldest" },
  { value: "severity", label: "Severity" },
  { value: "source_module", label: "Source module" },
];
const PRESETS = [
  { value: "personal_today", label: "Personal Today", description: "The small set of life items that actually need a decision today." },
  { value: "personal_this_week", label: "Personal This Week", description: "Non-urgent personal planning items worth clearing during the week." },
  { value: "system_maintenance", label: "System Maintenance", description: "App maintenance items, not personal tasks." },
  { value: "all_open", label: "All Open", description: "Everything active in one place." },
  { value: "snoozed_parked", label: "Snoozed / Parked", description: "Items deliberately moved out of the way." },
];

function formatAge(value: string) {
  const created = new Date(value).getTime();
  const diff = Date.now() - created;
  const days = Math.floor(diff / 86_400_000);
  if (days <= 0) return "Today";
  if (days === 1) return "1 day old";
  return `${days} days old`;
}

function laterToday() {
  const date = new Date();
  date.setHours(20, 0, 0, 0);
  if (date.getTime() < Date.now()) date.setDate(date.getDate() + 1);
  return date.toISOString();
}

function tomorrowMorning() {
  const date = new Date();
  date.setDate(date.getDate() + 1);
  date.setHours(9, 0, 0, 0);
  return date.toISOString();
}

function nextWeek() {
  const date = new Date();
  date.setDate(date.getDate() + 7);
  date.setHours(9, 0, 0, 0);
  return date.toISOString();
}

function nextMonth() {
  const date = new Date();
  date.setMonth(date.getMonth() + 1);
  date.setHours(9, 0, 0, 0);
  return date.toISOString();
}

function snoozeDateForChoice(choice: string) {
  if (choice === "one_week") return nextWeek();
  if (choice === "next_month") return nextMonth();
  return tomorrowMorning();
}

function openInternalRoute(route: string) {
  if (!route) return;
  if (route.startsWith("/")) {
    window.history.pushState({}, "", route);
    window.dispatchEvent(new PopStateEvent("popstate"));
    return;
  }
  window.open(route, "_blank", "noopener,noreferrer");
}

function completedLabel(label: string) {
  if (label.toLowerCase().startsWith("pinning")) return "Pinned review item.";
  if (label.toLowerCase().startsWith("unpinning")) return "Unpinned review item.";
  return `${label.replace(/ing\b/i, "ed")}.`;
}

export default function ReviewQueuePanel({ onChanged }: Props) {
  const { prompt, promptDialog } = useTextPromptDialog();
  const { confirm, confirmationDialog } = useConfirmDialog();
  const selectAllVisibleRef = useRef<HTMLInputElement>(null);
  const [summary, setSummary] = useState<ReviewQueueSummary | null>(null);
  const [grouped, setGrouped] = useState<ReviewQueueGrouped | null>(null);
  const [selectedIds, setSelectedIds] = useState<Set<number>>(new Set());
  const [bulkSnoozeChoice, setBulkSnoozeChoice] = useState("one_day");
  const [sourceModule, setSourceModule] = useState("");
  const [severity, setSeverity] = useState("");
  const [status, setStatus] = useState("open");
  const [preset, setPreset] = useState("personal_today");
  const [groupBy, setGroupBy] = useState("source_module");
  const [sortBy, setSortBy] = useState("priority_score");
  const [textSearch, setTextSearch] = useState("");
  const [pinnedOnly, setPinnedOnly] = useState(false);
  const [showSnoozed, setShowSnoozed] = useState(false);
  const [hasActionUrl, setHasActionUrl] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [busyLabel, setBusyLabel] = useState<string | null>(null);

  async function load() {
    setIsLoading(true);
    setError(null);
    try {
      const [nextSummary, nextGrouped] = await Promise.all([
        getReviewQueueSummary(preset),
        getGroupedReviewItems({
          group_by: groupBy,
          status_filter: status || undefined,
          source_module: sourceModule || undefined,
          severity: severity || undefined,
          pinned: pinnedOnly ? true : undefined,
          snoozed: preset === "snoozed_parked" || showSnoozed ? undefined : false,
          has_action_url: hasActionUrl ? true : undefined,
          q: textSearch || undefined,
          sort_by: sortBy,
          preset,
        }),
      ]);
      setSummary(nextSummary);
      setGrouped(nextGrouped);
      setSelectedIds(new Set());
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to load review queue"));
    } finally {
      setIsLoading(false);
    }
  }

  useEffect(() => {
    const timeout = window.setTimeout(() => void load(), 150);
    return () => window.clearTimeout(timeout);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [groupBy, sortBy, sourceModule, severity, status, preset, pinnedOnly, showSnoozed, hasActionUrl, textSearch]);

  const groups = grouped?.groups ?? {};
  const visibleItems = useMemo(() => Object.values(groups).flat(), [groups]);
  const sourceModules = useMemo(() => Object.keys(summary?.by_source_module ?? {}).sort(), [summary]);
  const allVisibleSelected = visibleItems.length > 0 && visibleItems.every((item) => selectedIds.has(item.id));
  const someVisibleSelected = visibleItems.some((item) => selectedIds.has(item.id));

  useEffect(() => {
    if (selectAllVisibleRef.current) {
      selectAllVisibleRef.current.indeterminate = someVisibleSelected && !allVisibleSelected;
    }
  }, [allVisibleSelected, someVisibleSelected]);

  async function afterMutation() {
    await load();
    await onChanged?.();
  }

  async function runAction(label: string, action: () => Promise<unknown>) {
    setBusyLabel(label);
    setError(null);
    setFeedback(null);
    try {
      await action();
      await afterMutation();
      setFeedback(completedLabel(label));
    } catch (caught) {
      setFeedback(null);
      setError(friendlyErrorMessage(caught, `${label} failed`));
    } finally {
      setBusyLabel(null);
    }
  }

  async function runBulkAction(label: string, action: () => Promise<ReviewBulkActionSummary>, countKey: "resolved" | "dismissed" | "snoozed") {
    setBusyLabel(label);
    setError(null);
    setFeedback(null);
    try {
      const summary = await action();
      const updatedCount = summary[countKey];
      const failureNote = summary.failed.length ? ` ${summary.failed.length} could not be updated.` : "";
      await afterMutation();
      setFeedback(`${updatedCount} review item${updatedCount === 1 ? "" : "s"} ${countKey}.${failureNote}`);
    } catch (caught) {
      setFeedback(null);
      setError(friendlyErrorMessage(caught, `${label} failed`));
    } finally {
      setBusyLabel(null);
    }
  }

  async function selectedReason(defaultReason: string) {
    return prompt({
      title: "Add an optional reason",
      description: "This is just a breadcrumb for later, not another chore.",
      label: "Reason",
      defaultValue: defaultReason,
      confirmLabel: "Continue",
    });
  }

  function toggleSelected(item: ReviewItem) {
    setSelectedIds((current) => {
      const next = new Set(current);
      if (next.has(item.id)) next.delete(item.id);
      else next.add(item.id);
      return next;
    });
  }

  function toggleAllVisible(checked: boolean) {
    setSelectedIds((current) => {
      const next = new Set(current);
      for (const item of visibleItems) {
        if (checked) next.add(item.id);
        else next.delete(item.id);
      }
      return next;
    });
  }

  function clearFilters() {
    setSourceModule("");
    setSeverity("");
    setStatus("open");
    setPreset("personal_today");
    setGroupBy("source_module");
    setSortBy("priority_score");
    setTextSearch("");
    setPinnedOnly(false);
    setShowSnoozed(false);
    setHasActionUrl(false);
  }

  async function confirmBulkAction(actionLabel: string, count: number, destructive = false) {
    return confirm({
      title: `${actionLabel} ${count} selected review item${count === 1 ? "" : "s"}?`,
      description: "This only changes the review queue items you selected. Source records stay unchanged unless you open them and act there.",
      confirmLabel: actionLabel,
      destructive,
    });
  }

  async function bulkSnoozeUntil(when: string) {
    const ids = [...selectedIds];
    if (!ids.length) return;
    if (!(await confirmBulkAction("Snooze selected", ids.length))) return;
    await runBulkAction("Snoozing selected review items", () => bulkSnoozeReviewItems(ids, when, "Bulk snoozed from Review Queue"), "snoozed");
  }

  async function bulkResolveSelected() {
    const ids = [...selectedIds];
    if (!ids.length) return;
    if (!(await confirmBulkAction("Resolve selected", ids.length))) return;
    await runBulkAction("Resolving selected review items", () => bulkResolveReviewItems(ids, "Bulk resolved from Review Queue"), "resolved");
  }

  async function bulkDismissSelected() {
    const ids = [...selectedIds];
    if (!ids.length) return;
    if (!(await confirmBulkAction("Dismiss selected", ids.length, true))) return;
    await runBulkAction("Dismissing selected review items", () => bulkDismissReviewItems(ids, "Bulk dismissed from Review Queue"), "dismissed");
  }

  async function resolveItem(item: ReviewItem) {
    const reason = await selectedReason("Handled");
    await runAction("Resolving review item", () => resolveCoreReviewItem(item.id, reason));
  }

  async function dismissItem(item: ReviewItem) {
    const reason = await selectedReason("Not relevant");
    await runAction("Dismissing review item", () => dismissCoreReviewItem(item.id, reason));
  }

  return (
    <SectionCard
      title="Review Queue"
      description="A parking lot for things that need a decision. It is not meant to run your day."
      actions={
        <ActionButtonGroup>
          <Button onClick={() => void load()}>Refresh</Button>
          <Button onClick={clearFilters}>Clear filters</Button>
        </ActionButtonGroup>
      }
      bodyClassName="grid gap-5"
    >
      {promptDialog}
      {confirmationDialog}
      {error ? <ErrorState title="Review Queue could not refresh" message={error} actions={<RetryButton onRetry={() => void load()} isLoading={isLoading} />} /> : null}
      {feedback && !error ? (
        <div className="inline-flex w-fit items-center gap-2 rounded-md border border-emerald-100 bg-emerald-50 px-3 py-2 text-sm text-emerald-900" role="status" aria-live="polite">
          <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
          {feedback}
        </div>
      ) : null}
      {busyLabel ? (
        <div className="inline-flex w-fit items-center gap-2 rounded-md border border-cyan-100 bg-cyan-50 px-3 py-2 text-sm text-cyan-900">
          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
          {busyLabel}
        </div>
      ) : null}

      <div className="rounded-lg border border-cyan-100 bg-cyan-50 p-3">
        <div className="flex flex-wrap gap-2">
          {PRESETS.map((item) => (
            <button
              key={item.value}
              type="button"
              className={`rounded-md px-3 py-2 text-sm font-semibold transition ${
                preset === item.value ? "bg-cyan-800 text-white shadow-sm" : "border border-cyan-200 bg-white text-cyan-950 hover:border-cyan-700"
              }`}
              onClick={() => setPreset(item.value)}
            >
              {item.label}
            </button>
          ))}
        </div>
        <p className="mt-2 text-sm leading-5 text-cyan-950">{PRESETS.find((item) => item.value === preset)?.description}</p>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6">
        <SummaryCard label="Needs attention" value={summary?.critical_open ?? 0} tone="rose" />
        <SummaryCard label="Worth checking" value={summary?.important_open ?? 0} tone="amber" />
        <SummaryCard label="Snoozed" value={summary?.snoozed_count ?? 0} />
        <SummaryCard label="Waiting" value={summary?.total_open ?? 0} />
        <SummaryCard label="Oldest" value={summary?.oldest_open_item ? formatAge(summary.oldest_open_item.created_at) : "None"} />
        <SummaryCard label="Start here" value={summary?.suggested_next_item?.title ?? "Nothing urgent"} compact />
      </div>

      <div className="grid gap-3 lg:grid-cols-4">
        <label className="grid gap-1 text-sm font-semibold text-slate-700">
          Search review items
          <span className="relative">
            <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-stone-400" aria-hidden="true" />
            <input
              value={textSearch}
              onChange={(event) => setTextSearch(event.target.value)}
              className="min-h-10 w-full rounded-md border border-stone-300 pl-9 pr-3 text-sm"
              placeholder="imports, Garmin, backup..."
            />
          </span>
        </label>
        <Select label="Source module" value={sourceModule} onChange={setSourceModule} options={["", ...sourceModules]} emptyLabel="All modules" />
        <Select label="Severity" value={severity} onChange={setSeverity} options={["", ...SEVERITIES]} emptyLabel="All severities" />
        <Select label="Status" value={status} onChange={setStatus} options={["open", "resolved", "dismissed", ""]} emptyLabel="All statuses" />
        <Select label="Group by" value={groupBy} onChange={setGroupBy} options={GROUPS.map((item) => item.value)} labels={Object.fromEntries(GROUPS.map((item) => [item.value, item.label]))} />
        <Select label="Sort by" value={sortBy} onChange={setSortBy} options={SORTS.map((item) => item.value)} labels={Object.fromEntries(SORTS.map((item) => [item.value, item.label]))} />
        <label className="flex min-h-10 items-center gap-2 rounded-md border border-stone-200 bg-stone-50 px-3 text-sm font-semibold text-slate-700">
          <input type="checkbox" checked={pinnedOnly} onChange={(event) => setPinnedOnly(event.target.checked)} />
          Pinned only
        </label>
        <label className="flex min-h-10 items-center gap-2 rounded-md border border-stone-200 bg-stone-50 px-3 text-sm font-semibold text-slate-700">
          <input type="checkbox" checked={showSnoozed} onChange={(event) => setShowSnoozed(event.target.checked)} />
          Include snoozed
        </label>
        <label className="flex min-h-10 items-center gap-2 rounded-md border border-stone-200 bg-stone-50 px-3 text-sm font-semibold text-slate-700">
          <input type="checkbox" checked={hasActionUrl} onChange={(event) => setHasActionUrl(event.target.checked)} />
          Has action link
        </label>
      </div>

      <div className="flex flex-col gap-3 rounded-md border border-stone-200 bg-stone-50 p-3 lg:flex-row lg:items-center lg:justify-between">
        <label className="flex min-h-10 items-center gap-2 text-sm font-semibold text-slate-800">
          <input
            ref={selectAllVisibleRef}
            type="checkbox"
            className="h-5 w-5"
            checked={allVisibleSelected}
            disabled={!visibleItems.length}
            onChange={(event) => toggleAllVisible(event.target.checked)}
          />
          Select all visible
        </label>
        <p className="text-sm text-stone-600">
          {visibleItems.length} visible in this preset
          {selectedIds.size ? ` • ${selectedIds.size} selected` : ""}
        </p>
      </div>

      {isLoading ? (
        <LoadingState label="Loading review queue" />
      ) : visibleItems.length === 0 ? (
        <EmptyState
          title={textSearch || severity || sourceModule || pinnedOnly || hasActionUrl ? "No items match these filters." : "No open review items."}
          description={textSearch || severity || sourceModule || pinnedOnly || hasActionUrl ? "Clear filters to widen the queue." : "The parking lot is clear. Go back to Today and follow the plan."}
          actions={
            <>
              <Button onClick={clearFilters}>Clear filters</Button>
              <Button variant="primary" onClick={() => openInternalRoute("/insights")}>Run Insights</Button>
            </>
          }
        />
      ) : (
        <div className="grid gap-5">
          {Object.entries(groups).map(([group, items]) => (
            <section key={group} className="grid gap-3">
              <div className="flex items-center justify-between border-b border-stone-200 pb-2">
                <h3 className="text-sm font-semibold uppercase tracking-wide text-stone-500">{group}</h3>
                <span className="text-sm text-stone-500">{items.length}</span>
              </div>
              <div className="grid gap-3">
                {items.map((item) => (
                  <article key={item.id} className={`rounded-lg border p-4 ${item.pinned ? "border-cyan-200 bg-cyan-50" : "border-stone-200 bg-white"}`}>
                    <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
                      <div className="flex gap-3">
                        <input className="mt-1 h-5 w-5" type="checkbox" checked={selectedIds.has(item.id)} onChange={() => toggleSelected(item)} aria-label={`Select ${item.title}`} />
                        <div>
                          <div className="flex flex-wrap items-center gap-2">
                            <h4 className="font-semibold text-slate-950">{item.title}</h4>
                            {item.pinned ? <Pin className="h-4 w-4 text-cyan-800" aria-label="Pinned" /> : null}
                            <SeverityBadge severity={item.severity} />
                            <CategoryBadge category={item.source_module} />
                          </div>
                          {item.description ? <p className="mt-2 max-w-3xl text-sm leading-6 text-stone-700">{item.description}</p> : null}
                          <p className="mt-2 text-xs text-stone-500">
                            {formatAge(item.created_at)} • {item.status} • score {item.priority_score}
                            {item.snoozed_until ? ` • snoozed until ${new Date(item.snoozed_until).toLocaleString()}` : ""}
                          </p>
                        </div>
                      </div>
                      <div className="flex flex-wrap gap-2 lg:justify-end">
                        {item.action_url ? (
                          <Button onClick={() => openInternalRoute(item.action_url || "/review")}>
                            <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
                            Open source
                          </Button>
                        ) : null}
                        <Button variant="success" onClick={() => void resolveItem(item)}>
                          <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                          Handled
                        </Button>
                        <Button onClick={() => void dismissItem(item)}>
                          <XCircle className="h-4 w-4" aria-hidden="true" />
                          Not needed
                        </Button>
                        <Button onClick={() => void runAction("Snoozing review item", () => snoozeCoreReviewItem(item.id, laterToday(), "Later today"))}>
                          <Clock3 className="h-4 w-4" aria-hidden="true" />
                          Later today
                        </Button>
                        <Button onClick={() => void runAction(item.pinned ? "Unpinning review item" : "Pinning review item", () => (item.pinned ? unpinCoreReviewItem(item.id) : pinCoreReviewItem(item.id)))}>
                          {item.pinned ? "Unpin" : "Pin"}
                        </Button>
                        <Button onClick={() => void runAction("Creating action item", () => createActionFromReviewItem(item.id))}>
                          Make action
                        </Button>
                        <Button onClick={() => void runAction("Creating schedule request", () => createScheduleRequestFromReviewItem(item.id))}>
                          Ask Planner
                        </Button>
                      </div>
                    </div>
                  </article>
                ))}
              </div>
            </section>
          ))}
        </div>
      )}
      <div className="sticky bottom-4 z-30">
        <BulkActionBar selectedCount={selectedIds.size} onClearSelection={() => setSelectedIds(new Set())}>
          <Button size="sm" variant="success" onClick={() => void bulkResolveSelected()} disabled={Boolean(busyLabel)}>
            Resolve selected
          </Button>
          <Button size="sm" onClick={() => void bulkDismissSelected()} disabled={Boolean(busyLabel)}>
            Dismiss selected
          </Button>
          <label className="flex min-h-10 items-center gap-2 rounded-md border border-cyan-200 bg-white px-3 text-sm font-semibold text-cyan-950">
            Snooze
            <select
              aria-label="Bulk snooze duration"
              className="rounded border border-cyan-200 bg-white px-2 py-1 text-sm"
              value={bulkSnoozeChoice}
              onChange={(event) => setBulkSnoozeChoice(event.target.value)}
            >
              <option value="one_day">1 day</option>
              <option value="one_week">1 week</option>
              <option value="next_month">Next month</option>
            </select>
          </label>
          <Button size="sm" onClick={() => void bulkSnoozeUntil(snoozeDateForChoice(bulkSnoozeChoice))} disabled={Boolean(busyLabel)}>
            Snooze selected
          </Button>
        </BulkActionBar>
      </div>
    </SectionCard>
  );
}

function SummaryCard({ label, value, tone, compact = false }: { label: string; value: string | number; tone?: "rose" | "amber"; compact?: boolean }) {
  const toneClass = tone === "rose" ? "border-rose-200 bg-rose-50" : tone === "amber" ? "border-amber-200 bg-amber-50" : "border-stone-200 bg-stone-50";
  return (
    <div className={`rounded-lg border px-4 py-3 ${toneClass}`}>
      <p className="text-sm text-stone-500">{label}</p>
      <p className={`mt-1 font-semibold text-slate-950 ${compact ? "text-sm" : "text-2xl"}`}>{value}</p>
    </div>
  );
}

function Select({
  label,
  value,
  onChange,
  options,
  labels = {},
  emptyLabel,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: string[];
  labels?: Record<string, string>;
  emptyLabel?: string;
}) {
  return (
    <label className="grid gap-1 text-sm font-semibold text-slate-700">
      {label}
      <select value={value} onChange={(event) => onChange(event.target.value)} className="min-h-10 rounded-md border border-stone-300 bg-white px-3 text-sm">
        {options.map((option) => (
          <option key={option || "empty"} value={option}>
            {option ? labels[option] || option : emptyLabel || "Any"}
          </option>
        ))}
      </select>
    </label>
  );
}
