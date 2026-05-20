import { FormEvent, useEffect, useMemo, useState } from "react";
import { friendlyErrorMessage } from "./errorHandling";
import { Bell, CheckCircle2, Clock3, EyeOff, Loader2, Moon, Plus, RotateCw, Settings, TimerReset } from "lucide-react";

import {
  completeReminder,
  bulkArchiveReminders,
  bulkCompleteReminders,
  bulkSnoozeReminders,
  archiveStaleGeneratedReminders,
  createReminder,
  createReminderRule,
  completeResolvedSourceReminders,
  dedupeReminders,
  dismissReminder,
  getReminderHygieneSummary,
  getNotificationEvents,
  getOverdueReminders,
  getReminderRules,
  getReminderSettings,
  getReminders,
  getTodayReminders,
  getUpcomingReminders,
  seedReminderRules,
  runReminderHygiene,
  snoozeOldReminders,
  snoozeReminder,
  triggerDueReminders,
  updateReminderRule,
  updateReminderSettings,
} from "./api";
import { BulkActionBar, DataCardList, DataToolbar, PaginationControls, paginate } from "./components/data";
import { FormField, fieldDescribedBy } from "./components/forms";
import { EmptyState, ErrorState, LoadingState, RetryButton, StatusBadge, useConfirmDialog } from "./components/ui";
import type { BulkActionSummary, NewReminder, NewReminderRule, NotificationEvent, Reminder, ReminderHygieneSummary, ReminderRule, ReminderSettings } from "./types";

const emptyReminder: NewReminder = {
  title: "",
  description: "",
  source_module: "core",
  source_object_type: "manual",
  source_object_id: null,
  reminder_type: "time_based",
  trigger_at: "",
  due_at: "",
  recurrence_rule: "",
  priority: "medium",
  status: "pending",
  snoozed_until: null,
  action_url: "",
  category: "general",
};

const emptyRule: NewReminderRule = {
  name: "",
  source_module: "",
  source_object_type: "TimeBlock",
  category: "",
  offset_minutes: 15,
  offset_direction: "before",
  default_priority: "medium",
  enabled: true,
};

function formatDateTime(value: string | null) {
  if (!value) return "Not set";
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }).format(new Date(value));
}

function badgeClass(value: string) {
  if (["completed", "delivered", "enabled", "low"].includes(value)) return "bg-emerald-50 text-emerald-700 ring-emerald-200";
  if (["dismissed", "snoozed", "medium"].includes(value)) return "bg-amber-50 text-amber-700 ring-amber-200";
  if (["overdue", "failed", "high", "triggered"].includes(value)) return "bg-rose-50 text-rose-700 ring-rose-200";
  return "bg-stone-50 text-stone-700 ring-stone-200";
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

function snoozeLabelForChoice(choice: string) {
  if (choice === "one_week") return "1 week";
  if (choice === "next_month") return "next month";
  return "1 day";
}

function reminderPayload(form: NewReminder): NewReminder {
  return {
    ...form,
    description: form.description || null,
    source_object_type: form.source_object_type || null,
    source_object_id: form.source_object_id ? Number(form.source_object_id) : null,
    trigger_at: form.trigger_at || null,
    due_at: form.due_at || null,
    recurrence_rule: form.recurrence_rule || null,
    action_url: form.action_url || null,
    category: form.category || null,
  };
}

function ReminderCard({ reminder, onAction }: { reminder: Reminder; onAction: (reminder: Reminder, action: "snooze" | "dismiss" | "complete", minutes?: number) => void }) {
  return (
    <article className="rounded-lg border border-stone-200 bg-stone-50 p-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="font-semibold text-slate-950">{reminder.title}</h3>
            <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ${badgeClass(reminder.priority)}`}>{reminder.priority}</span>
            <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ${badgeClass(reminder.status)}`}>{reminder.status}</span>
          </div>
          {reminder.description ? <p className="mt-2 text-sm leading-6 text-slate-600">{reminder.description}</p> : null}
          <p className="mt-2 text-sm text-stone-500">
            Appears {formatDateTime(reminder.trigger_at)} · Due {formatDateTime(reminder.due_at)}
          </p>
          <p className="mt-1 text-xs uppercase tracking-wide text-stone-500">{reminder.source_module} · {reminder.reminder_type}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" className="inline-flex min-h-11 items-center gap-2 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm font-semibold text-amber-800" onClick={() => onAction(reminder, "snooze", 15)}>
            <Moon className="h-4 w-4" aria-hidden="true" />
            Snooze 15 min
          </button>
          <button type="button" className="inline-flex min-h-11 items-center gap-2 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm font-semibold text-amber-800" onClick={() => onAction(reminder, "snooze", 60)}>
            <Clock3 className="h-4 w-4" aria-hidden="true" />
            Snooze 1 hour
          </button>
          <button type="button" className="inline-flex min-h-11 items-center gap-2 rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm font-semibold text-emerald-800" onClick={() => onAction(reminder, "complete")}>
            <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
            Done
          </button>
          <button type="button" className="inline-flex min-h-11 items-center gap-2 rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700" onClick={() => onAction(reminder, "dismiss")}>
            <EyeOff className="h-4 w-4" aria-hidden="true" />
            Not needed
          </button>
          {reminder.action_url ? <a className="inline-flex min-h-9 items-center rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700" href={reminder.action_url}>Open</a> : null}
        </div>
      </div>
    </article>
  );
}

function HygieneMetric({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-lg border border-cyan-100 bg-white/80 px-3 py-2">
      <p className="text-xs font-semibold uppercase tracking-wide text-cyan-700">{label}</p>
      <p className="mt-1 text-2xl font-semibold text-cyan-950">{value}</p>
    </div>
  );
}

export default function RemindersSection() {
  const { confirm, confirmationDialog } = useConfirmDialog();
  const [today, setToday] = useState<Reminder[]>([]);
  const [upcoming, setUpcoming] = useState<Reminder[]>([]);
  const [overdue, setOverdue] = useState<Reminder[]>([]);
  const [allReminders, setAllReminders] = useState<Reminder[]>([]);
  const [rules, setRules] = useState<ReminderRule[]>([]);
  const [settings, setSettings] = useState<ReminderSettings | null>(null);
  const [hygiene, setHygiene] = useState<ReminderHygieneSummary | null>(null);
  const [events, setEvents] = useState<NotificationEvent[]>([]);
  const [reminderForm, setReminderForm] = useState<NewReminder>(emptyReminder);
  const [ruleForm, setRuleForm] = useState<NewReminderRule>(emptyRule);
  const [reminderQuery, setReminderQuery] = useState("");
  const [reminderStatusFilter, setReminderStatusFilter] = useState("");
  const [reminderSourceFilter, setReminderSourceFilter] = useState("");
  const [reminderSort, setReminderSort] = useState("trigger-asc");
  const [reminderPage, setReminderPage] = useState(1);
  const [selectedReminderIds, setSelectedReminderIds] = useState<Set<number>>(new Set());
  const [bulkSnoozeChoice, setBulkSnoozeChoice] = useState("one_day");
  const [bulkBusyLabel, setBulkBusyLabel] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const snoozed = useMemo(() => allReminders.filter((reminder) => reminder.status === "snoozed"), [allReminders]);
  const completedOrDismissed = useMemo(() => allReminders.filter((reminder) => ["completed", "dismissed"].includes(reminder.status)).slice(0, 10), [allReminders]);
  const failedEvents = useMemo(() => events.filter((event) => event.status === "failed"), [events]);
  const reminderPageSize = 12;
  const reminderSources = useMemo(() => Array.from(new Set(allReminders.map((reminder) => reminder.source_module))).filter(Boolean).sort(), [allReminders]);
  const filteredReminders = useMemo(() => {
    const query = reminderQuery.toLowerCase();
    const filtered = allReminders.filter((reminder) => {
      const queryMatches = query
        ? [reminder.title, reminder.description, reminder.source_module, reminder.category, reminder.reminder_type].some((value) => (value ?? "").toLowerCase().includes(query))
        : true;
      const statusMatches = reminderStatusFilter ? reminder.status === reminderStatusFilter : true;
      const sourceMatches = reminderSourceFilter ? reminder.source_module === reminderSourceFilter : true;
      return queryMatches && statusMatches && sourceMatches;
    });

    return [...filtered].sort((left, right) => {
      if (reminderSort === "trigger-desc") return (right.trigger_at ?? "").localeCompare(left.trigger_at ?? "");
      if (reminderSort === "priority") {
        const weights: Record<string, number> = { high: 3, medium: 2, low: 1 };
        return (weights[right.priority] ?? 0) - (weights[left.priority] ?? 0);
      }
      if (reminderSort === "status") return left.status.localeCompare(right.status);
      return (left.trigger_at ?? "").localeCompare(right.trigger_at ?? "");
    });
  }, [allReminders, reminderQuery, reminderStatusFilter, reminderSourceFilter, reminderSort]);
  const reminderSafePage = Math.min(reminderPage, Math.max(1, Math.ceil(filteredReminders.length / reminderPageSize)));
  const pagedReminders = paginate(filteredReminders, reminderSafePage, reminderPageSize);
  const allVisibleSelected = pagedReminders.length > 0 && pagedReminders.every((reminder) => selectedReminderIds.has(reminder.id));

  async function loadReminders() {
    setIsLoading(true);
    setError(null);
    try {
      const [todayRows, upcomingRows, overdueRows, reminders, ruleRows, settingsRow, eventRows, hygieneSummary] = await Promise.all([
        getTodayReminders(),
        getUpcomingReminders(),
        getOverdueReminders(),
        getReminders(),
        getReminderRules(),
        getReminderSettings(),
        getNotificationEvents(),
        getReminderHygieneSummary(),
      ]);
      setToday(todayRows);
      setUpcoming(upcomingRows);
      setOverdue(overdueRows);
      setAllReminders(reminders);
      setRules(ruleRows);
      setSettings(settingsRow);
      setEvents(eventRows);
      setHygiene(hygieneSummary);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to load reminders"));
    } finally {
      setIsLoading(false);
    }
  }

  useEffect(() => {
    void loadReminders();
  }, []);

  async function handleTriggerDue() {
    setError(null);
    setMessage(null);
    try {
      await triggerDueReminders();
      await loadReminders();
      setMessage("Reminder check finished. Anything ready now is available here and on Today.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to check due reminders"));
    }
  }

  async function handleHygieneAction(label: string, action: () => Promise<unknown>) {
    setError(null);
    setMessage(null);
    try {
      await action();
      await loadReminders();
      setMessage(`${label} finished. Today will stay focused on personal nudges.`);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, `${label} failed`));
    }
  }

  async function handleReminderAction(reminder: Reminder, action: "snooze" | "dismiss" | "complete", minutes?: number) {
    setError(null);
    setMessage(null);
    try {
      if (action === "snooze") await snoozeReminder(reminder.id, { minutes: minutes ?? settings?.default_snooze_minutes ?? 30 });
      if (action === "dismiss") await dismissReminder(reminder.id);
      if (action === "complete") await completeReminder(reminder.id);
      await loadReminders();
      setMessage(action === "snooze" ? `"${reminder.title}" is out of the way for now.` : action === "dismiss" ? `"${reminder.title}" was dismissed.` : `"${reminder.title}" is done.`);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, `Unable to ${action} reminder`));
    }
  }

  function toggleReminderSelection(reminderId: number) {
    setSelectedReminderIds((current) => {
      const next = new Set(current);
      if (next.has(reminderId)) next.delete(reminderId);
      else next.add(reminderId);
      return next;
    });
  }

  function toggleAllVisibleReminders(checked: boolean) {
    setSelectedReminderIds((current) => {
      const next = new Set(current);
      for (const reminder of pagedReminders) {
        if (checked) next.add(reminder.id);
        else next.delete(reminder.id);
      }
      return next;
    });
  }

  async function confirmReminderBulkAction(actionLabel: string, count: number, destructive = false) {
    return confirm({
      title: `${actionLabel} ${count} selected reminder${count === 1 ? "" : "s"}?`,
      description: "This only changes the reminders you selected.",
      confirmLabel: actionLabel,
      destructive,
    });
  }

  async function runReminderBulkAction(label: string, action: () => Promise<BulkActionSummary>, doneWord: string) {
    setBulkBusyLabel(label);
    setError(null);
    setMessage(null);
    try {
      const summary = await action();
      const failureNote = summary.failed.length ? ` ${summary.failed.length} could not be updated.` : "";
      await loadReminders();
      setSelectedReminderIds(new Set());
      setMessage(`${summary.resolved} reminder${summary.resolved === 1 ? "" : "s"} ${doneWord}.${failureNote}`);
    } catch (caught) {
      setMessage(null);
      setError(friendlyErrorMessage(caught, `${label} failed`));
    } finally {
      setBulkBusyLabel(null);
    }
  }

  async function bulkSnoozeSelected() {
    const ids = [...selectedReminderIds];
    if (!ids.length) return;
    const label = snoozeLabelForChoice(bulkSnoozeChoice);
    if (!(await confirmReminderBulkAction(`Snooze for ${label}`, ids.length))) return;
    await runReminderBulkAction(`Snoozing reminders for ${label}`, () => bulkSnoozeReminders(ids, snoozeDateForChoice(bulkSnoozeChoice)), "snoozed");
  }

  async function bulkCompleteSelected() {
    const ids = [...selectedReminderIds];
    if (!ids.length) return;
    if (!(await confirmReminderBulkAction("Mark complete", ids.length))) return;
    await runReminderBulkAction("Completing reminders", () => bulkCompleteReminders(ids), "completed");
  }

  async function bulkArchiveSelected() {
    const ids = [...selectedReminderIds];
    if (!ids.length) return;
    if (!(await confirmReminderBulkAction("Archive", ids.length, true))) return;
    await runReminderBulkAction("Archiving reminders", () => bulkArchiveReminders(ids), "archived");
  }

  async function handleCreateReminder(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setMessage(null);
    try {
      await createReminder(reminderPayload(reminderForm));
      setReminderForm(emptyReminder);
      await loadReminders();
      setMessage("Reminder created.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to create reminder"));
    }
  }

  async function handleCreateRule(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setMessage(null);
    try {
      await createReminderRule({
        ...ruleForm,
        source_module: ruleForm.source_module || null,
        source_object_type: ruleForm.source_object_type || null,
        category: ruleForm.category || null,
      });
      setRuleForm(emptyRule);
      await loadReminders();
      setMessage("Reminder rule created.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to create rule"));
    }
  }

  async function handleToggleRule(rule: ReminderRule) {
    setError(null);
    setMessage(null);
    try {
      const updated = await updateReminderRule(rule.id, { enabled: !rule.enabled });
      setRules((current) => current.map((item) => (item.id === updated.id ? updated : item)));
      setMessage(`Reminder rule ${updated.enabled ? "enabled" : "disabled"}.`);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to update rule"));
    }
  }

  async function handleSeedRules() {
    setError(null);
    setMessage(null);
    try {
      setRules(await seedReminderRules());
      setMessage("Default reminder rules are ready.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to seed rules"));
    }
  }

  async function handleSettingsChange(update: Partial<ReminderSettings>) {
    setError(null);
    setMessage(null);
    try {
      setSettings(await updateReminderSettings(update));
      setMessage("Reminder settings updated.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to update settings"));
    }
  }

  const renderList = (items: Reminder[], empty: string) =>
    items.length === 0 ? (
      <EmptyState title={empty} description="Create a reminder or let modules add time-based nudges when they schedule work." className="py-5" />
    ) : (
      <div className="grid gap-3">{items.map((reminder) => <ReminderCard key={reminder.id} reminder={reminder} onAction={handleReminderAction} />)}</div>
    );

  return (
    <div className="grid gap-6">
      {error ? <ErrorState title="Reminders could not refresh" message={error} actions={<RetryButton onRetry={() => void loadReminders()} isLoading={isLoading} />} /> : null}
      {message ? (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-medium text-emerald-900" role="status">
          {message}
        </div>
      ) : null}

      <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-xl font-semibold">Reminders</h2>
            <p className="mt-1 text-sm text-stone-500">{today.length} today · {overdue.length} waiting from earlier · {snoozed.length} tucked away</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="inline-flex min-h-10 items-center gap-2 rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700" onClick={() => void loadReminders()} disabled={isLoading}>
              {isLoading ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <RotateCw className="h-4 w-4" aria-hidden="true" />}
              Refresh
            </button>
            <button type="button" className="inline-flex min-h-10 items-center gap-2 rounded-md bg-cyan-800 px-3 py-2 text-sm font-semibold text-white" onClick={() => void handleTriggerDue()}>
              <Bell className="h-4 w-4" aria-hidden="true" />
              Check due reminders
            </button>
          </div>
        </div>
        <div className="mt-4 rounded-md border border-cyan-100 bg-cyan-50 px-4 py-3 text-sm text-cyan-950">
          <p className="font-semibold">How this page works</p>
          <p className="mt-1 leading-5">
            Reminders are gentle nudges. Done means finished, Not needed hides the nudge, and Snooze moves it out of your way until later.
          </p>
        </div>
      </section>

      {isLoading ? <LoadingState label="Loading reminders" /> : null}

      {hygiene ? (
        <section className="rounded-lg border border-cyan-100 bg-cyan-50 p-5 shadow-sm">
          <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
            <div>
              <h2 className="text-lg font-semibold text-cyan-950">Reminder Hygiene</h2>
              <p className="mt-1 max-w-3xl text-sm leading-6 text-cyan-900">
                Keeps old generated nudges, duplicates, and technical reminders from turning Today into a wall of red boxes.
              </p>
            </div>
            <button type="button" className="inline-flex min-h-10 items-center justify-center gap-2 rounded-md bg-cyan-800 px-3 py-2 text-sm font-semibold text-white" onClick={() => void handleHygieneAction("Reminder hygiene", runReminderHygiene)}>
              <RotateCw className="h-4 w-4" aria-hidden="true" />
              Run Hygiene
            </button>
          </div>
          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <HygieneMetric label="Stale generated" value={hygiene.stale_generated_count} />
            <HygieneMetric label="Duplicates" value={hygiene.duplicate_count} />
            <HygieneMetric label="Resolved-source" value={hygiene.resolved_source_count} />
            <HygieneMetric label="Technical hidden" value={hygiene.technical_suppressed_from_today_count} />
            <HygieneMetric label="Parked" value={hygiene.parked_count} />
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            <button type="button" className="rounded-md border border-cyan-200 bg-white px-3 py-2 text-sm font-semibold text-cyan-900" onClick={() => void handleHygieneAction("Archive stale generated reminders", archiveStaleGeneratedReminders)}>
              Archive stale generated
            </button>
            <button type="button" className="rounded-md border border-cyan-200 bg-white px-3 py-2 text-sm font-semibold text-cyan-900" onClick={() => void handleHygieneAction("Snooze old reminders", snoozeOldReminders)}>
              Snooze old
            </button>
            <button type="button" className="rounded-md border border-cyan-200 bg-white px-3 py-2 text-sm font-semibold text-cyan-900" onClick={() => void handleHygieneAction("Complete resolved-source reminders", completeResolvedSourceReminders)}>
              Complete resolved-source
            </button>
            <button type="button" className="rounded-md border border-cyan-200 bg-white px-3 py-2 text-sm font-semibold text-cyan-900" onClick={() => void handleHygieneAction("Dedupe reminders", dedupeReminders)}>
              Dedupe
            </button>
          </div>
        </section>
      ) : null}

      <section className="grid gap-6 lg:grid-cols-[1fr_24rem]">
        <div className="grid gap-6">
          <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
            <h2 className="mb-4 flex items-center gap-2 text-lg font-semibold"><Clock3 className="h-5 w-5" aria-hidden="true" />Today</h2>
            {renderList(today, "No nudges for today.")}
          </section>

          <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
            <h2 className="mb-4 flex items-center gap-2 text-lg font-semibold"><TimerReset className="h-5 w-5" aria-hidden="true" />Waiting from earlier</h2>
            {renderList(overdue, "Nothing waiting from earlier.")}
          </section>

          <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
            <h2 className="mb-4 text-lg font-semibold">Upcoming</h2>
            {renderList(upcoming.slice(0, 10), "No upcoming nudges.")}
          </section>

          <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
            <h2 className="text-lg font-semibold">All Reminders</h2>
            <p className="mt-1 text-sm text-stone-500">Search, sort, and filter every reminder without hunting through status sections.</p>
            <DataToolbar
              searchValue={reminderQuery}
              onSearchChange={(value) => {
                setReminderQuery(value);
                setReminderPage(1);
              }}
              searchLabel="Search reminders"
              searchPlaceholder="Title, module, category, or description"
              filters={[
                {
                  key: "status",
                  label: "Status",
                  value: reminderStatusFilter,
                  onChange: (value) => {
                    setReminderStatusFilter(value);
                    setReminderPage(1);
                  },
                  options: [
                    { value: "", label: "All statuses" },
                    ...Array.from(new Set(allReminders.map((reminder) => reminder.status))).sort().map((status) => ({ value: status, label: status.split("_").join(" ") })),
                  ],
                },
                {
                  key: "source",
                  label: "Source",
                  value: reminderSourceFilter,
                  onChange: (value) => {
                    setReminderSourceFilter(value);
                    setReminderPage(1);
                  },
                  options: [{ value: "", label: "All modules" }, ...reminderSources.map((source) => ({ value: source, label: source }))],
                },
              ]}
              sortValue={reminderSort}
              onSortChange={(value) => {
                setReminderSort(value);
                setReminderPage(1);
              }}
              sortOptions={[
                { value: "trigger-asc", label: "Soonest first" },
                { value: "trigger-desc", label: "Latest first" },
                { value: "priority", label: "Priority" },
                { value: "status", label: "Status" },
              ]}
              resultCount={filteredReminders.length}
              totalCount={allReminders.length}
            />
            {pagedReminders.length > 0 ? (
              <label className="mb-3 inline-flex min-h-10 items-center gap-2 rounded-md border border-stone-200 bg-stone-50 px-3 py-2 text-sm font-semibold text-slate-700">
                <input
                  type="checkbox"
                  checked={allVisibleSelected}
                  onChange={(event) => toggleAllVisibleReminders(event.target.checked)}
                  aria-label="Select all visible reminders"
                />
                Select all visible
              </label>
            ) : null}
            <DataCardList
              emptyTitle="No nudges match these filters."
              emptyDescription="Try clearing filters or creating a nudge."
              rows={pagedReminders.map((reminder) => ({
                id: reminder.id,
                title: (
                  <label className="flex min-h-10 items-center gap-2">
                    <input
                      type="checkbox"
                      checked={selectedReminderIds.has(reminder.id)}
                      onChange={() => toggleReminderSelection(reminder.id)}
                      aria-label={`Select reminder ${reminder.title}`}
                    />
                    <span>{reminder.title}</span>
                  </label>
                ),
                subtitle: `Appears ${formatDateTime(reminder.trigger_at)} · Due ${formatDateTime(reminder.due_at)}`,
                meta: `${reminder.source_module} · ${reminder.reminder_type}`,
                description: reminder.description,
                badges: (
                  <>
                    <StatusBadge status={reminder.priority} />
                    <StatusBadge status={reminder.status} />
                  </>
                ),
                actions: (
                  <>
                    <button type="button" className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm font-semibold text-amber-800" onClick={() => handleReminderAction(reminder, "snooze", 60)}>
                      Snooze
                    </button>
                    <button type="button" className="rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm font-semibold text-emerald-800" onClick={() => handleReminderAction(reminder, "complete")}>
                      Done
                    </button>
                  </>
                ),
              }))}
            />
            <PaginationControls page={reminderSafePage} pageSize={reminderPageSize} totalItems={filteredReminders.length} onPageChange={setReminderPage} />
            <div className="sticky bottom-4 z-30">
              <BulkActionBar selectedCount={selectedReminderIds.size} onClearSelection={() => setSelectedReminderIds(new Set())}>
                <button type="button" className="rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2 font-semibold text-emerald-800 disabled:cursor-not-allowed disabled:opacity-60" onClick={() => void bulkCompleteSelected()} disabled={Boolean(bulkBusyLabel)}>
                  Mark complete selected
                </button>
                <button type="button" className="rounded-md border border-stone-300 bg-white px-3 py-2 font-semibold text-slate-700 disabled:cursor-not-allowed disabled:opacity-60" onClick={() => void bulkArchiveSelected()} disabled={Boolean(bulkBusyLabel)}>
                  Archive selected
                </button>
                <label className="flex min-h-10 items-center gap-2 rounded-md border border-cyan-200 bg-white px-3 text-sm font-semibold text-cyan-950">
                  Snooze
                  <select
                    aria-label="Bulk reminder snooze duration"
                    className="rounded border border-cyan-200 bg-white px-2 py-1 text-sm"
                    value={bulkSnoozeChoice}
                    onChange={(event) => setBulkSnoozeChoice(event.target.value)}
                  >
                    <option value="one_day">1 day</option>
                    <option value="one_week">1 week</option>
                    <option value="next_month">Next month</option>
                  </select>
                </label>
                <button type="button" className="rounded-md border border-cyan-300 bg-white px-3 py-2 font-semibold text-cyan-900 disabled:cursor-not-allowed disabled:opacity-60" onClick={() => void bulkSnoozeSelected()} disabled={Boolean(bulkBusyLabel)}>
                  Snooze selected
                </button>
              </BulkActionBar>
            </div>
          </section>

          <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
            <h2 className="mb-4 text-lg font-semibold">Snoozed</h2>
            {renderList(snoozed, "Nothing is snoozed right now.")}
          </section>

          <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
            <h2 className="mb-4 text-lg font-semibold">Done / dismissed</h2>
            {renderList(completedOrDismissed, "Nothing has been dismissed or completed yet.")}
          </section>
        </div>

        <aside className="grid content-start gap-6">
          <form onSubmit={handleCreateReminder} className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
            <h2 className="text-lg font-semibold">Create a nudge</h2>
            <div className="mt-4 grid gap-3">
              <FormField id="reminder-title" label="Reminder title" required helperText="Name the nudge you want to see in Today and Reminders.">
                <input id="reminder-title" aria-describedby={fieldDescribedBy("reminder-title", "Name the nudge you want to see in Today and Reminders.")} className="rounded-md border border-stone-300 px-3 py-2" placeholder="Example: Take out recycling" value={reminderForm.title} onChange={(event) => setReminderForm((current) => ({ ...current, title: event.target.value }))} required />
              </FormField>
              <FormField id="reminder-description" label="Description" optional>
                <textarea id="reminder-description" className="min-h-20 rounded-md border border-stone-300 px-3 py-2" placeholder="Example: Bring the bins back in after pickup" value={reminderForm.description ?? ""} onChange={(event) => setReminderForm((current) => ({ ...current, description: event.target.value }))} />
              </FormField>
              <FormField id="reminder-priority" label="Priority">
                <select id="reminder-priority" className="rounded-md border border-stone-300 px-3 py-2" value={reminderForm.priority} onChange={(event) => setReminderForm((current) => ({ ...current, priority: event.target.value }))}>
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                </select>
              </FormField>
              <FormField id="reminder-trigger" label="Show me at" helperText="When the reminder should appear in the app.">
                <input id="reminder-trigger" aria-describedby={fieldDescribedBy("reminder-trigger", "When the reminder should appear in the app.")} className="rounded-md border border-stone-300 px-3 py-2" type="datetime-local" value={reminderForm.trigger_at ?? ""} onChange={(event) => setReminderForm((current) => ({ ...current, trigger_at: event.target.value }))} />
              </FormField>
              <FormField id="reminder-due" label="Preferably done by" optional helperText="After this time, the reminder waits in the earlier list until completed or dismissed.">
                <input id="reminder-due" aria-describedby={fieldDescribedBy("reminder-due", "After this time, the reminder waits in the earlier list until completed or dismissed.")} className="rounded-md border border-stone-300 px-3 py-2" type="datetime-local" value={reminderForm.due_at ?? ""} onChange={(event) => setReminderForm((current) => ({ ...current, due_at: event.target.value }))} />
              </FormField>
              <details className="rounded-md border border-stone-200 bg-stone-50 px-3 py-2">
                <summary className="cursor-pointer text-sm font-semibold text-slate-800">Advanced options</summary>
                <p className="mt-1 text-xs text-stone-500">Manual reminders can usually keep these defaults.</p>
                <div className="mt-3 grid gap-3 sm:grid-cols-2">
                  <FormField id="reminder-source-module" label="Source module" helperText="Use core for manual reminders. Modules set this automatically when they create reminders.">
                    <input id="reminder-source-module" aria-describedby={fieldDescribedBy("reminder-source-module", "Use core for manual reminders. Modules set this automatically when they create reminders.")} className="rounded-md border border-stone-300 px-3 py-2" placeholder="core" value={reminderForm.source_module} onChange={(event) => setReminderForm((current) => ({ ...current, source_module: event.target.value }))} />
                  </FormField>
                  <FormField id="reminder-category" label="Category" optional helperText="Leave as general unless this reminder belongs to a specific routine.">
                    <input id="reminder-category" aria-describedby={fieldDescribedBy("reminder-category", "Leave as general unless this reminder belongs to a specific routine.")} className="rounded-md border border-stone-300 px-3 py-2" placeholder="general" value={reminderForm.category ?? ""} onChange={(event) => setReminderForm((current) => ({ ...current, category: event.target.value }))} />
                  </FormField>
                </div>
              </details>
              <button type="submit" className="inline-flex min-h-10 items-center justify-center gap-2 rounded-md bg-cyan-800 px-3 py-2 text-sm font-semibold text-white">
                <Plus className="h-4 w-4" aria-hidden="true" />
                Add nudge
              </button>
            </div>
          </form>

          <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
            <h2 className="flex items-center gap-2 text-lg font-semibold"><Settings className="h-5 w-5" aria-hidden="true" />Settings</h2>
            {settings ? (
              <div className="mt-4 grid gap-3">
                <label className="flex items-start justify-between gap-3 rounded-md border border-stone-200 bg-stone-50 px-3 py-2 text-sm">
                  <span>
                    <span className="block font-semibold text-slate-800">In-app reminders</span>
                    <span className="mt-1 block text-xs text-stone-500">Show reminders inside Life Assistant. This does not send push, email, or SMS.</span>
                  </span>
                  <input className="mt-1" type="checkbox" checked={settings.in_app_enabled} onChange={(event) => void handleSettingsChange({ in_app_enabled: event.target.checked })} />
                </label>
                <FormField id="reminder-default-snooze" label="Default snooze minutes" helperText="Used when you snooze without choosing a custom time.">
                  <input id="reminder-default-snooze" className="rounded-md border border-stone-300 px-3 py-2" type="number" value={settings.default_snooze_minutes} onChange={(event) => void handleSettingsChange({ default_snooze_minutes: Number(event.target.value) })} />
                </FormField>
                <label className="flex items-start justify-between gap-3 rounded-md border border-stone-200 bg-stone-50 px-3 py-2 text-sm">
                  <span>
                    <span className="block font-semibold text-slate-800">Daily digest</span>
                    <span className="mt-1 block text-xs text-stone-500">Group due reminders into a daily summary when the scheduler runs.</span>
                  </span>
                  <input className="mt-1" type="checkbox" checked={settings.daily_digest_enabled} onChange={(event) => void handleSettingsChange({ daily_digest_enabled: event.target.checked })} />
                </label>
                <label className="flex items-start justify-between gap-3 rounded-md border border-stone-200 bg-stone-50 px-3 py-2 text-sm">
                  <span>
                    <span className="block font-semibold text-slate-800">Weekly digest</span>
                    <span className="mt-1 block text-xs text-stone-500">Include reminder status in weekly planning and review summaries.</span>
                  </span>
                  <input className="mt-1" type="checkbox" checked={settings.weekly_digest_enabled} onChange={(event) => void handleSettingsChange({ weekly_digest_enabled: event.target.checked })} />
                </label>
              </div>
            ) : null}
          </section>
        </aside>
      </section>

      <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
        <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-lg font-semibold">Automatic nudges</h2>
            <p className="mt-1 text-sm text-stone-500">{rules.length} rules</p>
          </div>
          <button type="button" className="inline-flex min-h-10 items-center gap-2 rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700" onClick={() => void handleSeedRules()}>
            <RotateCw className="h-4 w-4" aria-hidden="true" />
            Seed Defaults
          </button>
        </div>

        <form onSubmit={handleCreateRule} className="mb-5 grid gap-3 rounded-lg border border-stone-200 bg-stone-50 p-4 md:grid-cols-6">
          <FormField id="reminder-rule-name" label="Rule name" required className="md:col-span-2" helperText="Example: Fitness block reminder">
            <input id="reminder-rule-name" className="rounded-md border border-stone-300 px-3 py-2" placeholder="Fitness block reminder" value={ruleForm.name} onChange={(event) => setRuleForm((current) => ({ ...current, name: event.target.value }))} required />
          </FormField>
          <FormField id="reminder-rule-module" label="Module" optional>
            <input id="reminder-rule-module" className="rounded-md border border-stone-300 px-3 py-2" placeholder="fitness" value={ruleForm.source_module ?? ""} onChange={(event) => setRuleForm((current) => ({ ...current, source_module: event.target.value }))} />
          </FormField>
          <FormField id="reminder-rule-category" label="Category" optional>
            <input id="reminder-rule-category" className="rounded-md border border-stone-300 px-3 py-2" placeholder="fitness" value={ruleForm.category ?? ""} onChange={(event) => setRuleForm((current) => ({ ...current, category: event.target.value }))} />
          </FormField>
          <FormField id="reminder-rule-offset" label="Offset minutes" helperText="Positive number of minutes before or after the source time.">
            <input id="reminder-rule-offset" aria-describedby={fieldDescribedBy("reminder-rule-offset", "Positive number of minutes before or after the source time.")} className="rounded-md border border-stone-300 px-3 py-2" type="number" value={ruleForm.offset_minutes} onChange={(event) => setRuleForm((current) => ({ ...current, offset_minutes: Number(event.target.value) }))} />
          </FormField>
          <button type="submit" className="inline-flex min-h-10 items-center justify-center gap-2 self-end rounded-md bg-cyan-800 px-3 py-2 text-sm font-semibold text-white">
            <Plus className="h-4 w-4" aria-hidden="true" />
            Add Rule
          </button>
        </form>

        <div className="grid gap-3">
          {rules.map((rule) => (
            <article key={rule.id} className="rounded-lg border border-stone-200 bg-stone-50 p-3">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <p className="font-semibold text-slate-950">{rule.name}</p>
                  <p className="mt-1 text-sm text-stone-600">{rule.source_module ?? "any"} · {rule.source_object_type ?? "any"} · {rule.category ?? "any"} · {rule.offset_minutes} min {rule.offset_direction}</p>
                </div>
                <button type="button" className="rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700" onClick={() => void handleToggleRule(rule)}>
                  {rule.enabled ? "Disable" : "Enable"}
                </button>
              </div>
            </article>
          ))}
        </div>
      </section>

      <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
        <h2 className="text-lg font-semibold">Notification Events</h2>
        <p className="mt-1 text-sm text-stone-500">{failedEvents.length} delivery hiccup{failedEvents.length === 1 ? "" : "s"}</p>
        <div className="mt-4 grid gap-3">
          {events.slice(0, 12).map((event) => (
            <article key={event.id} className="rounded-lg border border-stone-200 bg-stone-50 p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ${badgeClass(event.status)}`}>{event.event_type} · {event.status}</span>
                <span className="text-xs text-stone-500">{formatDateTime(event.delivered_at ?? event.created_at)}</span>
              </div>
              {event.message ? <p className="mt-2 text-sm text-slate-700">{event.message}</p> : null}
              {event.error_message ? <p className="mt-2 text-sm text-rose-700">{event.error_message}</p> : null}
            </article>
          ))}
        </div>
      </section>

      {confirmationDialog}
    </div>
  );
}
