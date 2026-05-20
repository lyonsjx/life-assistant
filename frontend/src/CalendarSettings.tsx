import { useEffect, useMemo, useState } from "react";
import { friendlyErrorMessage } from "./errorHandling";
import type { ReactNode } from "react";
import { CalendarCheck, CalendarPlus, CheckCircle2, ExternalLink, Loader2, RefreshCw, Unplug } from "lucide-react";

import {
  archiveStalePrivateGoogleEvents,
  cleanupGoogleCalendarImportedBlocks,
  createGoogleCalendarImportFilter,
  deleteGoogleCalendarImportFilter,
  disconnectGoogleCalendar,
  fixGoogleLifeAssistantCalendar,
  getGoogleBusyEvents,
  getGoogleCalendarCleanupSummary,
  getGoogleCalendarImportFilters,
  getGoogleCalendarConnectUrl,
  getGoogleCalendarStatus,
  getGoogleCalendarSyncLog,
  importGoogleBusyEventAsTimeBlock,
  importGoogleBusyEvents,
  importGoogleExternalEventsToPlanner,
  runGoogleCalendarCleanup,
  syncGoogleCalendar,
  updateGoogleCalendarImportFilter,
} from "./api";
import { EmptyState, ErrorState, LoadingState, RetryButton, useConfirmDialog } from "./components/ui";
import type {
  CalendarSyncMapping,
  GoogleBusyEvent,
  GoogleCalendarCleanupSummary,
  GoogleBusyImportResult,
  GoogleCalendarImportFilter,
  GoogleCalendarStatus,
  GoogleCalendarSyncResult,
  GooglePlannerImportResult,
} from "./types";

const buttonClass =
  "inline-flex min-h-10 items-center justify-center gap-2 rounded-md bg-cyan-800 px-4 py-2 text-sm font-semibold text-white transition hover:bg-cyan-900 disabled:cursor-not-allowed disabled:bg-stone-400";
const secondaryButtonClass =
  "inline-flex min-h-10 items-center justify-center gap-2 rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800 disabled:cursor-not-allowed disabled:bg-stone-100 disabled:text-stone-400";

function formatDateTime(value: string | null) {
  if (!value) return "Never";
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(new Date(value));
}

function formatCalendarError(value: string) {
  const lower = value.toLowerCase();
  if (lower.includes('"reason":"notfound"') || lower.includes("not found")) {
    return "Google could not find the saved calendar or event. Use Repair app calendar if the Life Assistant calendar was deleted, then retry the action.";
  }
  if (lower.includes("invalid_grant") || lower.includes("reauth")) {
    return "Google says the saved authorization needs to be refreshed. Use Reconnect / repair Google, then retry the action.";
  }
  if (lower.includes("permission") || lower.includes("forbidden")) {
    return "Google denied access to that calendar or event. Check the calendar sharing settings, then retry the pull.";
  }
  try {
    const parsed = JSON.parse(value) as { detail?: unknown; error?: { message?: string } };
    if (typeof parsed.detail === "string") return parsed.detail;
    if (parsed.error?.message) return parsed.error.message;
  } catch {
    // Fall back to the raw backend message below.
  }
  return value;
}

function splitCalendarMessage(value: string) {
  const [first, ...rest] = value.split(": ");
  const reason = rest.length ? rest.join(": ").trim() : value.trim();
  const label = rest.length ? first.trim() : null;
  return { label, reason: reason || value };
}

function groupCalendarMessages(messages: string[]) {
  const groups = new Map<string, { reason: string; labels: string[]; messages: string[] }>();
  for (const message of messages) {
    const { label, reason } = splitCalendarMessage(message);
    const current = groups.get(reason) ?? { reason, labels: [], messages: [] };
    if (label) current.labels.push(label);
    current.messages.push(message);
    groups.set(reason, current);
  }
  return Array.from(groups.values()).sort((a, b) => b.messages.length - a.messages.length || a.reason.localeCompare(b.reason));
}

export default function CalendarSettings({ onAfterSync }: { onAfterSync?: () => void | Promise<void> }) {
  const { confirm, confirmationDialog } = useConfirmDialog();
  const [status, setStatus] = useState<GoogleCalendarStatus | null>(null);
  const [syncLog, setSyncLog] = useState<CalendarSyncMapping[]>([]);
  const [busyEvents, setBusyEvents] = useState<GoogleBusyEvent[]>([]);
  const [cleanupSummary, setCleanupSummary] = useState<GoogleCalendarCleanupSummary | null>(null);
  const [importFilters, setImportFilters] = useState<GoogleCalendarImportFilter[]>([]);
  const [syncResult, setSyncResult] = useState<GoogleCalendarSyncResult | null>(null);
  const [busyImportResult, setBusyImportResult] = useState<GoogleBusyImportResult | null>(null);
  const [plannerImportResult, setPlannerImportResult] = useState<GooglePlannerImportResult | null>(null);
  const [filterCalendarName, setFilterCalendarName] = useState("");
  const [filterTitleContains, setFilterTitleContains] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  async function loadCalendar() {
    setIsLoading(true);
    setError(null);
    try {
      const [statusResult, logResult, busyResult, filterResult, cleanupResult] = await Promise.all([
        getGoogleCalendarStatus(),
        getGoogleCalendarSyncLog(),
        getGoogleBusyEvents(),
        getGoogleCalendarImportFilters(),
        getGoogleCalendarCleanupSummary(),
      ]);
      setStatus(statusResult);
      setSyncLog(logResult);
      setBusyEvents(busyResult);
      setImportFilters(filterResult);
      setCleanupSummary(cleanupResult);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to load calendar settings"));
    } finally {
      setIsLoading(false);
    }
  }

  useEffect(() => {
    void loadCalendar();
  }, []);

  async function handleDisconnect() {
    const confirmed = await confirm({
      title: "Disconnect Google Calendar?",
      description: "Life Assistant will stop syncing new calendar changes until you connect again. Existing local Planner data stays intact.",
      confirmLabel: "Disconnect",
      destructive: true,
    });
    if (!confirmed) return;
    setIsSaving(true);
    setError(null);
    setMessage(null);
    try {
      await disconnectGoogleCalendar();
      await loadCalendar();
      setMessage("Google Calendar disconnected. Existing Planner blocks stayed in Life Assistant.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to disconnect Google Calendar"));
    } finally {
      setIsSaving(false);
    }
  }

  async function handleSyncNow() {
    setIsSaving(true);
    setError(null);
    setMessage(null);
    try {
      const result = await syncGoogleCalendar();
      setSyncResult(result);
      await loadCalendar();
      await onAfterSync?.();
      setMessage("Planner blocks synced to the Life Assistant Google calendar.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to sync Google Calendar"));
    } finally {
      setIsSaving(false);
    }
  }

  async function handleImportBusy() {
    setIsSaving(true);
    setError(null);
    setMessage(null);
    try {
      const result = await importGoogleBusyEvents();
      setBusyImportResult(result);
      await loadCalendar();
      await onAfterSync?.();
      setMessage("Read-only Google busy cache refreshed. Use Pull Google Events to Planner when you want fixed blocks.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to import Google busy events"));
    } finally {
      setIsSaving(false);
    }
  }

  async function handlePullExternalEventsToPlanner() {
    setIsSaving(true);
    setError(null);
    setMessage(null);
    try {
      const result = await importGoogleExternalEventsToPlanner();
      setPlannerImportResult(result);
      await loadCalendar();
      await onAfterSync?.();
      setMessage("Google events pulled into Planner. Existing imported blocks were updated instead of duplicated.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to pull Google events into Planner"));
    } finally {
      setIsSaving(false);
    }
  }

  async function handleImportBusyEventToPlanner(event: GoogleBusyEvent) {
    const confirmed = await confirm({
      title: "Add Google event to Planner?",
      description: `"${event.summary ?? "Google calendar event"}" will be added as a fixed TimeBlock. It will not be synced back to Google automatically.`,
      confirmLabel: "Add to Planner",
    });
    if (!confirmed) return;
    setIsSaving(true);
    setError(null);
    setMessage(null);
    try {
      await importGoogleBusyEventAsTimeBlock(event.id);
      await loadCalendar();
      await onAfterSync?.();
      setMessage(`"${event.summary ?? "Google calendar event"}" was added to Planner.`);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to add Google event to Planner"));
    } finally {
      setIsSaving(false);
    }
  }

  async function handleFixCalendar() {
    setIsSaving(true);
    setError(null);
    setMessage(null);
    try {
      await fixGoogleLifeAssistantCalendar();
      await loadCalendar();
      setMessage("Life Assistant Google calendar checked and repaired if needed.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to verify the Life Assistant calendar"));
    } finally {
      setIsSaving(false);
    }
  }

  async function handleCreateImportFilter() {
    setIsSaving(true);
    setError(null);
    setMessage(null);
    try {
      await createGoogleCalendarImportFilter({
        calendar_name: filterCalendarName.trim(),
        title_contains: filterTitleContains.trim(),
        enabled: true,
      });
      setFilterCalendarName("");
      setFilterTitleContains("");
      await loadCalendar();
      setMessage("Import filter saved. Existing non-matching imported Planner blocks were hidden, and future pulls will use this filter.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to create Google Calendar import filter"));
    } finally {
      setIsSaving(false);
    }
  }

  async function handleToggleImportFilter(importFilter: GoogleCalendarImportFilter) {
    setIsSaving(true);
    setError(null);
    setMessage(null);
    try {
      await updateGoogleCalendarImportFilter(importFilter.id, { enabled: !importFilter.enabled });
      await loadCalendar();
      setMessage(`Import filter ${importFilter.enabled ? "disabled" : "enabled"}. Existing imported Planner blocks were rechecked against the updated filter list.`);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to update Google Calendar import filter"));
    } finally {
      setIsSaving(false);
    }
  }

  async function handleDeleteImportFilter(importFilter: GoogleCalendarImportFilter) {
    const confirmed = await confirm({
      title: "Delete import filter?",
      description: `Future pulls will import all events from "${importFilter.calendar_name ?? importFilter.calendar_id}" again.`,
      confirmLabel: "Delete filter",
      destructive: true,
    });
    if (!confirmed) return;
    setIsSaving(true);
    setError(null);
    setMessage(null);
    try {
      await deleteGoogleCalendarImportFilter(importFilter.id);
      await loadCalendar();
      setMessage("Import filter deleted. Future pulls may import more events from that calendar.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to delete Google Calendar import filter"));
    } finally {
      setIsSaving(false);
    }
  }

  async function handleCleanupImportedBlocks() {
    setIsSaving(true);
    setError(null);
    setMessage(null);
    try {
      const result = await cleanupGoogleCalendarImportedBlocks();
      await loadCalendar();
      if (onAfterSync) await onAfterSync();
      setMessage(
        result.blocks_cancelled
          ? `Cleaned up ${result.blocks_cancelled} imported Planner block${result.blocks_cancelled === 1 ? "" : "s"} that current rules say should be hidden.`
          : "Imported Planner blocks already match the current calendar rules.",
      );
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to clean up imported Google Calendar blocks"));
    } finally {
      setIsSaving(false);
    }
  }

  async function handleArchiveStalePrivateEvents() {
    const confirmed = await confirm({
      title: "Hide stale private Google events?",
      description: "This only hides stale imported Google busy events inside Life Assistant. It does not delete anything from Google Calendar.",
      confirmLabel: "Hide stale private events",
    });
    if (!confirmed) return;
    setIsSaving(true);
    setError(null);
    setMessage(null);
    try {
      const result = await archiveStalePrivateGoogleEvents();
      setCleanupSummary(result.summary);
      await loadCalendar();
      await onAfterSync?.();
      setMessage(`Archived ${result.archived_private_events} stale private event${result.archived_private_events === 1 ? "" : "s"} locally.`);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to hide stale private Google events"));
    } finally {
      setIsSaving(false);
    }
  }

  async function handleRunCalendarCleanup() {
    setIsSaving(true);
    setError(null);
    setMessage(null);
    try {
      const result = await runGoogleCalendarCleanup();
      setCleanupSummary(result.summary);
      await loadCalendar();
      await onAfterSync?.();
      setMessage(`Calendar cleanup finished. ${result.archived_private_events} stale private event${result.archived_private_events === 1 ? "" : "s"} archived locally.`);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to run calendar cleanup"));
    } finally {
      setIsSaving(false);
    }
  }

  async function handleConnect() {
    setIsSaving(true);
    setError(null);
    setMessage(null);
    try {
      const authorizationUrl = await getGoogleCalendarConnectUrl();
      window.location.assign(authorizationUrl);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to start Google Calendar connection"));
      setIsSaving(false);
    }
  }

  const integration = status?.integration ?? null;
  const connected = integration?.status === "connected" || integration?.status === "error";
  const importedBusyEventBlocks = useMemo(() => {
    const imported = new Map<string, number>();
    syncLog.forEach((row) => {
      if (row.sync_direction === "google_to_app" && ["imported", "active"].includes(row.status)) {
        imported.set(`${row.google_calendar_id}:${row.google_event_id}`, row.local_object_id);
      }
    });
    return imported;
  }, [syncLog]);
  const calendarFilterOptions = useMemo(() => {
    const names = new Set<string>();
    for (const event of busyEvents) {
      if (event.calendar_name) names.add(event.calendar_name);
    }
    for (const result of [busyImportResult, plannerImportResult]) {
      result?.calendars.forEach((calendar) => {
        if (calendar.calendar_name) names.add(calendar.calendar_name);
      });
    }
    importFilters.forEach((filter) => {
      if (filter.calendar_name) names.add(filter.calendar_name);
    });
    return Array.from(names).sort((a, b) => a.localeCompare(b)).slice(0, 12);
  }, [busyEvents, busyImportResult, plannerImportResult, importFilters]);

  return (
    <section className="grid gap-6">
      {confirmationDialog}
      <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <h2 className="text-xl font-semibold">Google Calendar</h2>
            <p className="mt-1 text-sm text-stone-500">
              Life Assistant can push Planner blocks to its own Google Calendar and pull external Google events into Planner as fixed time blocks.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" className={buttonClass} onClick={handleConnect} disabled={isSaving}>
              <ExternalLink className="h-4 w-4" aria-hidden="true" />
              {connected ? "Reconnect / repair Google" : "Connect Google Calendar"}
            </button>
            <button type="button" className={secondaryButtonClass} onClick={handleDisconnect} disabled={!connected || isSaving}>
              <Unplug className="h-4 w-4" aria-hidden="true" />
              Disconnect
            </button>
            <button type="button" className={secondaryButtonClass} onClick={handleSyncNow} disabled={!connected || isSaving}>
              {isSaving ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <RefreshCw className="h-4 w-4" aria-hidden="true" />}
              Sync Planner to Google
            </button>
            <button type="button" className={buttonClass} onClick={handlePullExternalEventsToPlanner} disabled={!connected || isSaving}>
              {isSaving ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <CalendarPlus className="h-4 w-4" aria-hidden="true" />}
              Bring Google events into Planner
            </button>
            <button type="button" className={secondaryButtonClass} onClick={handleImportBusy} disabled={!connected || isSaving}>
              Refresh Google availability
            </button>
            <button type="button" className={secondaryButtonClass} onClick={handleFixCalendar} disabled={!connected || isSaving}>
              Repair app calendar
            </button>
            <button type="button" className={secondaryButtonClass} onClick={() => void handleCleanupImportedBlocks()} disabled={isSaving}>
              Clean up imported blocks
            </button>
          </div>
        </div>

        {!status?.configured ? (
          <div className="mt-5 rounded-md border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
            Google Calendar OAuth is not configured. Set the Google Calendar environment variables on the backend.
          </div>
        ) : null}
        {error ? <ErrorState title="Calendar could not refresh" message={error} actions={<RetryButton onRetry={() => void loadCalendar()} isLoading={isLoading} />} className="mt-5" /> : null}
        {message && !error ? (
          <div className="mt-5 inline-flex max-w-3xl items-start gap-2 rounded-md border border-emerald-100 bg-emerald-50 px-3 py-2 text-sm text-emerald-900" role="status" aria-live="polite">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{message}</span>
            <button type="button" className="ml-2 font-semibold underline underline-offset-2" onClick={() => setMessage(null)}>Dismiss</button>
          </div>
        ) : null}
        {integration?.status === "error" ? (
          <div className="mt-5 rounded-md border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
            Google Calendar is still connected. The last action did not finish, but you can retry without reconnecting.
          </div>
        ) : null}
      </section>

      <CalendarActionGuide connected={connected} filterCount={importFilters.length} />

      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <Metric label="Connection" value={integration?.status ?? "disconnected"} />
        <Metric label="Google account" value={integration?.google_account_email ?? "Not connected"} />
        <Metric label="Calendar" value={integration?.life_assistant_calendar_name ?? "Not selected"} />
        <Metric label="Last sync" value={formatDateTime(integration?.last_sync_at ?? null)} />
        <Metric label="Last busy import" value={formatDateTime(integration?.last_busy_import_at ?? null)} />
        <Metric label="Sync status" value={integration?.last_sync_status ?? "none"} />
        <Metric label="Redirect URI" value={status?.redirect_uri ?? "Not configured"} />
      </section>

      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Metric label="Life Assistant calendar ID" value={integration?.life_assistant_calendar_id ?? "Not created"} />
        <Metric label="Busy events" value={String(busyEvents.length)} />
        <Metric label="Token expiry" value={formatDateTime(integration?.token_expiry ?? null)} />
        <Metric label="App sync target" value="Life Assistant calendar only" />
      </section>

      <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
        <div className="flex flex-col gap-2">
          <h3 className="text-lg font-semibold">Calendar Import Filters</h3>
          <p className="text-sm text-stone-600">
            Limit noisy shared calendars before they become Planner blocks. Calendars without filters still import normally. If a calendar has a filter, only matching event titles are pulled in.
            Google private placeholder events are filtered automatically.
          </p>
        </div>
        <div className="mt-4 grid gap-3 lg:grid-cols-[1fr_1fr_auto] lg:items-end">
          <label className="grid gap-1 text-sm font-semibold text-slate-700">
            Calendar name
            <input
              className="min-h-10 rounded-md border border-stone-300 px-3 py-2 font-normal text-slate-900"
              value={filterCalendarName}
              onChange={(event) => setFilterCalendarName(event.target.value)}
              placeholder="City Pool Schedule"
              list="google-calendar-filter-options"
              disabled={isSaving}
            />
            {calendarFilterOptions.length ? (
              <datalist id="google-calendar-filter-options">
                {calendarFilterOptions.map((name) => (
                  <option key={name} value={name} />
                ))}
              </datalist>
            ) : null}
            <span className="text-xs font-normal text-stone-500">Use the exact Google calendar name shown in the import summary.</span>
          </label>
          <label className="grid gap-1 text-sm font-semibold text-slate-700">
            Event title contains
            <input
              className="min-h-10 rounded-md border border-stone-300 px-3 py-2 font-normal text-slate-900"
              value={filterTitleContains}
              onChange={(event) => setFilterTitleContains(event.target.value)}
              placeholder="Lumps"
              disabled={isSaving}
            />
            <span className="text-xs font-normal text-stone-500">Matching is case-insensitive, so "lumps" and "Lumps" both work.</span>
          </label>
          <button
            type="button"
            className={buttonClass}
            onClick={() => void handleCreateImportFilter()}
            disabled={isSaving || !filterCalendarName.trim() || !filterTitleContains.trim()}
          >
            Add Filter
          </button>
        </div>
        {calendarFilterOptions.length ? (
          <div className="mt-3 flex flex-wrap gap-2 text-xs">
            <span className="py-1 font-semibold text-stone-600">Known calendars:</span>
            {calendarFilterOptions.slice(0, 6).map((name) => (
              <button
                key={name}
                type="button"
                className="rounded-full border border-stone-200 bg-stone-50 px-2.5 py-1 font-semibold text-slate-700 hover:border-cyan-600 hover:text-cyan-800"
                onClick={() => setFilterCalendarName(name)}
                disabled={isSaving}
              >
                {name}
              </button>
            ))}
          </div>
        ) : null}
        {importFilters.length ? (
          <div className="mt-4 grid gap-2">
            {importFilters.map((importFilter) => (
              <div key={importFilter.id} className="flex flex-col gap-3 rounded-md border border-stone-200 bg-stone-50 px-3 py-2 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <p className="font-semibold text-slate-900">
                    {importFilter.calendar_name ?? importFilter.calendar_id} - title contains "{importFilter.title_contains}"
                  </p>
                  <p className="mt-1 text-sm text-stone-500">{importFilter.enabled ? "Enabled" : "Disabled"}</p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button type="button" className={secondaryButtonClass} onClick={() => void handleToggleImportFilter(importFilter)} disabled={isSaving}>
                    {importFilter.enabled ? "Disable" : "Enable"}
                  </button>
                  <button type="button" className={secondaryButtonClass} onClick={() => void handleDeleteImportFilter(importFilter)} disabled={isSaving}>
                    Delete
                  </button>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <EmptyState
            title="No calendar filters yet."
            description='Add one for a shared calendar like "City Pool Schedule" if only one event type should be pulled into Planner.'
            className="mt-4 py-5"
          />
        )}
      </section>

      <section className="rounded-lg border border-cyan-100 bg-cyan-50 p-5 shadow-sm">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
          <div>
            <h3 className="text-lg font-semibold text-cyan-950">Calendar Cleanup</h3>
            <p className="mt-1 max-w-3xl text-sm leading-6 text-cyan-900">
              Hide stale imported private Google placeholders inside Life Assistant without touching Google Calendar.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" className={secondaryButtonClass} onClick={() => void handleArchiveStalePrivateEvents()} disabled={isSaving}>
              Archive stale private events
            </button>
            <button type="button" className={secondaryButtonClass} onClick={() => void handleRunCalendarCleanup()} disabled={isSaving}>
              Run cleanup
            </button>
          </div>
        </div>
        <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Metric label="Stale private" value={String(cleanupSummary?.stale_private_events_count ?? 0)} />
          <Metric label="Ignored locally" value={String(cleanupSummary?.ignored_events_count ?? 0)} />
          <Metric label="Old busy events" value={String(cleanupSummary?.old_busy_events_count ?? 0)} />
          <Metric label="Visible busy events" value={String(cleanupSummary?.visible_busy_events_count ?? busyEvents.length)} />
        </div>
        <p className="mt-3 text-sm text-cyan-900">
          Cleanup is local-only: it marks stale imported busy events as ignored/archived, excludes them from Planner warnings, and leaves remote calendars alone.
        </p>
      </section>

      {integration?.last_error ? (
        <section className="rounded-lg border border-amber-200 bg-amber-50 p-5 text-sm text-amber-950">
          <h3 className="mb-2 font-semibold">Saved Google notice</h3>
          <p>{formatCalendarError(integration.last_error)}</p>
          <details className="mt-3">
            <summary className="cursor-pointer font-semibold">Technical details</summary>
            <pre className="mt-2 max-h-40 overflow-auto whitespace-pre-wrap rounded-md bg-white/70 p-3 text-xs">{integration.last_error}</pre>
          </details>
        </section>
      ) : null}

      {syncResult ? (
        <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
          <h3 className="mb-4 text-lg font-semibold">Planner Sent to Google</h3>
          <p className="mb-4 text-sm text-stone-600">Planner blocks pushed to the Life Assistant calendar in Google.</p>
          <div className="flex flex-wrap gap-2 text-sm">
            <Pill>Synced {syncResult.synced}</Pill>
            <Pill>Ignored {syncResult.skipped}</Pill>
            <Pill>Deleted {syncResult.deleted}</Pill>
            <Pill>Notices {syncResult.errors.length}</Pill>
          </div>
          {syncResult.errors.length ? <GroupedCalendarMessages messages={syncResult.errors} tone="error" /> : null}
        </section>
      ) : null}

      {plannerImportResult ? (
        <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
          <h3 className="mb-4 text-lg font-semibold">Google Events Added to Planner</h3>
          <p className="mb-4 text-sm text-stone-600">
            External Google Calendar events were refreshed, then added to Planner as fixed TimeBlocks. Existing imported blocks are updated instead of duplicated.
          </p>
          <div className="flex flex-wrap gap-2 text-sm">
            <Pill>Added {plannerImportResult.imported}</Pill>
            <Pill>Updated {plannerImportResult.updated}</Pill>
            <Pill>Ignored {plannerImportResult.skipped}</Pill>
            <Pill>Notices {plannerImportResult.errors.length}</Pill>
          </div>
          {plannerImportResult.errors.length ? <GroupedCalendarMessages messages={plannerImportResult.errors} tone="warning" /> : null}
          {plannerImportResult.calendars.length ? <CalendarImportSummaries calendars={plannerImportResult.calendars} /> : null}
        </section>
      ) : null}

      {busyImportResult ? (
        <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
          <h3 className="mb-4 text-lg font-semibold">Google Availability Refreshed</h3>
          <p className="mb-4 text-sm text-stone-600">External Google events were refreshed as read-only availability. Use Bring Google events into Planner to place them on the Planner calendar.</p>
          <div className="flex flex-wrap gap-2 text-sm">
            <Pill>Imported {busyImportResult.imported}</Pill>
            <Pill>Updated {busyImportResult.updated}</Pill>
            <Pill>Cancelled {busyImportResult.cancelled}</Pill>
            <Pill>Ignored {busyImportResult.skipped}</Pill>
            {busyImportResult.full_sync ? <Pill>Full sync</Pill> : null}
            <Pill>Notices {busyImportResult.errors.length}</Pill>
          </div>
          {busyImportResult.calendars.length ? <CalendarImportSummaries calendars={busyImportResult.calendars} /> : null}
        </section>
      ) : null}

      <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
        <div className="mb-4 flex items-center gap-2">
          <CalendarCheck className="h-5 w-5 text-cyan-800" aria-hidden="true" />
          <h3 className="text-lg font-semibold">Recent Sync Log</h3>
        </div>
        {isLoading ? (
          <LoadingState label="Loading calendar settings" className="py-5" />
        ) : syncLog.length === 0 ? (
          <EmptyState title="No synced time blocks yet." description="Planner blocks that sync to Google Calendar will appear here after Sync Planner to Google runs." className="py-5" />
        ) : (
          <div className="grid gap-3">
            {syncLog.map((row) => (
              <div key={row.id} className="rounded-md border border-stone-200 bg-stone-50 px-3 py-2">
                <p className="font-medium text-slate-900">
                  {row.local_object_type} #{row.local_object_id}
                </p>
                <p className="mt-1 text-sm text-stone-500">
                  {row.status} - {formatDateTime(row.last_synced_at)} - {row.google_event_id}
                </p>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
        <h3 className="mb-4 text-lg font-semibold">Imported Busy Events</h3>
        <p className="mb-4 text-sm text-stone-600">
          Busy events are read-only until you choose one to add to Planner. Imported events become fixed TimeBlocks and are not pushed back to Google automatically.
        </p>
        {busyEvents.length === 0 ? (
          <EmptyState title="No external Google busy events imported yet." description="Use Refresh read-only busy cache after connecting Google Calendar." className="py-5" />
        ) : (
          <div className="grid gap-3">
            {busyEvents.slice(0, 8).map((event) => {
              const importedBlockId = importedBusyEventBlocks.get(`${event.google_calendar_id}:${event.google_event_id}`);
              const cannotImport = event.status === "cancelled";
              return (
                <div key={event.id} className="flex flex-col gap-3 rounded-md border border-stone-200 bg-stone-50 px-3 py-2 sm:flex-row sm:items-center sm:justify-between">
                  <div className="min-w-0">
                    <p className="font-medium text-slate-900">{event.summary ?? "Busy"}</p>
                    <p className="mt-1 text-sm text-stone-500">
                      {event.calendar_name ?? event.google_calendar_id} - {formatDateTime(event.start_time)} - {event.transparency}
                    </p>
                    {importedBlockId ? <p className="mt-1 text-sm font-semibold text-cyan-800">Added to Planner as TimeBlock #{importedBlockId}</p> : null}
                  </div>
                  <button
                    type="button"
                    className={secondaryButtonClass}
                    disabled={isSaving || Boolean(importedBlockId) || cannotImport}
                    onClick={() => void handleImportBusyEventToPlanner(event)}
                  >
                    <CalendarPlus className="h-4 w-4" aria-hidden="true" />
                    {importedBlockId ? "Added" : "Add to Planner"}
                  </button>
                </div>
              );
            })}
          </div>
        )}
      </section>
    </section>
  );
}

function CalendarImportSummaries({ calendars }: { calendars: GooglePlannerImportResult["calendars"] }) {
  return (
    <div className="mt-4 grid gap-2">
      {calendars.map((calendar) => (
        <div key={calendar.calendar_id} className="rounded-md border border-stone-200 bg-stone-50 px-3 py-2 text-sm">
          <p className="font-semibold text-slate-900">{calendar.calendar_name}</p>
          <p className="mt-1 text-stone-600">
            Added {calendar.imported}, updated {calendar.updated}, cancelled {calendar.cancelled}, skipped {calendar.skipped}
            {calendar.filtered ? `, filtered ${calendar.filtered}` : ""}
            {calendar.access_role ? ` - ${calendar.access_role}` : ""}
            {calendar.hidden ? " - hidden" : ""}
          </p>
          {calendar.skipped ? <CalendarSkippedReasonSummary calendar={calendar} /> : null}
          {calendar.errors.length ? (
            <details className="mt-2 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-amber-950">
              <summary className="cursor-pointer font-semibold">
                {calendar.errors.length} calendar notice{calendar.errors.length === 1 ? "" : "s"}
              </summary>
              <GroupedCalendarMessages messages={calendar.errors} tone="warning" compact />
            </details>
          ) : null}
        </div>
      ))}
    </div>
  );
}

function CalendarSkippedReasonSummary({ calendar }: { calendar: GooglePlannerImportResult["calendars"][number] }) {
  const filtered = calendar.filtered ?? 0;
  const otherSkipped = Math.max(0, calendar.skipped - filtered);
  const groups = [
    ...(filtered
      ? [
          {
            reason: "current import filters hide them",
            count: filtered,
            detail: "These events matched a calendar filter or did not match the required title filter.",
          },
        ]
      : []),
    ...(otherSkipped
      ? [
          {
            reason: "they were not importable busy updates",
            count: otherSkipped,
            detail: "These were unchanged, transparent, cancelled, or otherwise skipped by the Google busy-cache refresh.",
          },
        ]
      : []),
  ];
  if (!groups.length) return null;
  return (
    <details className="mt-2 rounded-md border border-stone-200 bg-white px-3 py-2 text-sm text-slate-800">
      <summary className="cursor-pointer font-semibold">
        {calendar.skipped} event{calendar.skipped === 1 ? "" : "s"} skipped — {groups.map((group) => `${group.count} because ${group.reason}`).join("; ")}
      </summary>
      <div className="mt-2 grid gap-2">
        {groups.map((group) => (
          <div key={group.reason} className="rounded border border-stone-200 bg-stone-50 px-2 py-1 text-xs leading-5">
            <span className="font-semibold">{group.count} skipped:</span> {group.detail}
          </div>
        ))}
      </div>
    </details>
  );
}

function GroupedCalendarMessages({ messages, tone, compact = false }: { messages: string[]; tone: "warning" | "error"; compact?: boolean }) {
  const groups = groupCalendarMessages(messages);
  const toneClass = tone === "error" ? "border-rose-200 bg-rose-50 text-rose-900" : "border-amber-200 bg-amber-50 text-amber-950";
  return (
    <div className={`${compact ? "mt-2" : "mt-4"} grid gap-2`}>
      {groups.map((group) => (
        <details key={group.reason} open={!compact && groups.length === 1} className={`rounded-md border px-3 py-2 text-sm ${compact ? "bg-white/70" : toneClass}`}>
          <summary className="cursor-pointer font-semibold">
            {group.messages.length} notice{group.messages.length === 1 ? "" : "s"}: {group.reason}
          </summary>
          {group.labels.length ? (
            <p className="mt-2 leading-5 opacity-85">
              Examples: {group.labels.slice(0, 4).join(", ")}
              {group.labels.length > 4 ? `, and ${group.labels.length - 4} more` : ""}
            </p>
          ) : null}
          <div className="mt-2 grid gap-1">
            {group.messages.slice(0, 12).map((message) => (
              <p key={message} className="rounded border border-current/15 bg-white/60 px-2 py-1 text-xs leading-5">
                {message}
              </p>
            ))}
            {group.messages.length > 12 ? <p className="text-xs opacity-75">{group.messages.length - 12} more similar messages hidden.</p> : null}
          </div>
        </details>
      ))}
    </div>
  );
}

function CalendarActionGuide({ connected, filterCount }: { connected: boolean; filterCount: number }) {
  return (
    <section className="rounded-lg border border-cyan-100 bg-cyan-50 p-5 text-sm text-cyan-950 shadow-sm">
      <div className="grid gap-4 lg:grid-cols-3">
        <div>
          <p className="font-semibold">Bring Google events into Planner</p>
          <p className="mt-1 leading-5">
            Use <strong>Pull Google Events to Planner</strong>. This reads connected calendars, applies filters, and creates fixed Planner blocks.
          </p>
        </div>
        <div>
          <p className="font-semibold">Send Planner blocks to Google</p>
          <p className="mt-1 leading-5">
            Use <strong>Sync Planner to Google</strong>. This only writes Life Assistant Planner blocks to the Life Assistant Google calendar.
          </p>
        </div>
        <div>
          <p className="font-semibold">Reduce noisy calendars</p>
          <p className="mt-1 leading-5">
            {filterCount
              ? `${filterCount} import filter${filterCount === 1 ? " is" : "s are"} active. Filters also recheck existing imported Planner blocks.`
              : "Add an import filter below when a shared calendar should only bring in specific event titles."}
          </p>
        </div>
      </div>
      {!connected ? <p className="mt-4 rounded-md border border-cyan-200 bg-white px-3 py-2 font-medium">Connect once first. Normal sync and import actions should not require reconnecting every time.</p> : null}
    </section>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-stone-200 bg-white px-4 py-3 shadow-sm">
      <p className="text-sm text-stone-500">{label}</p>
      <p className="mt-1 break-words text-lg font-semibold text-slate-900">{value}</p>
    </div>
  );
}

function Pill({ children }: { children: ReactNode }) {
  return <span className="rounded-full bg-stone-50 px-3 py-1 font-semibold text-slate-700 ring-1 ring-stone-200">{children}</span>;
}
