import { useEffect, useMemo, useState } from "react";
import { friendlyErrorMessage } from "./errorHandling";
import { AlertTriangle, Archive, CheckCircle2, EyeOff, Loader2, RotateCw, ToggleLeft, ToggleRight } from "lucide-react";

import {
  archiveStalePrivateGoogleEvents,
  cleanupBackups,
  clearDemoData,
  createJsonExport,
  createPreMigrationBackup,
  dismissCoreReviewItem,
  getBackupSettings,
  getGoogleCalendarStatus,
  getAuditLog,
  getAssistantActionLogs,
  getAssistantProposals,
  getBackups,
  getFitnessPlacementSmoke,
  getGoogleCalendarCleanupSummary,
  getCoreHealth,
  getCoreDevHealth,
  getProductionHealth,
  getCoreReviewItems,
  getReviewQueueSummary,
  getExports,
  getFeatureFlags,
  getMigrationRuns,
  getMigrationStatus,
  getNotificationEvents,
  getOverdueReminders,
  getReminderHygieneSummary,
  getRestores,
  getSystemLog,
  resolveCoreReviewItem,
  runFitnessPlacementSmoke,
  runReminderHygiene,
  runDatabaseBackup,
  runFilesBackup,
  runFullBackup,
  restoreBackup,
  runSmokeCheck,
  syncGoogleCalendar,
  seedDemoData,
  triggerDueReminders,
  updateFeatureFlag,
  validateRestore,
} from "./api";
import { DataTable, DataToolbar, PaginationControls, paginate } from "./components/data";
import { Button, EmptyState, ErrorState, LoadingState, RetryButton, StatusBadge, useConfirmDialog } from "./components/ui";
import ModuleInsightsPanel from "./ModuleInsightsPanel";
import type {
  AuditLog,
  AssistantActionLog,
  AssistantProposal,
  BackupSettings,
  BackupValidationSummary,
  BackupRun,
  ExportRun,
  DemoDataResult,
  FeatureFlag,
  DevHealthSummary,
  GoogleCalendarStatus,
  GoogleCalendarCleanupSummary,
  FitnessPlacementSmokeResult,
  MigrationRun,
  MigrationStatus,
  NotificationEvent,
  ProductionHealthSummary,
  Reminder,
  ReminderHygieneSummary,
  RestoreRun,
  ReviewItem,
  ReviewQueueSummary,
  SmokeCheckResult,
  SystemHealthDetail,
  SystemLog,
} from "./types";

function formatDateTime(value: string | null) {
  if (!value) return "Not yet";
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(new Date(value));
}

function badgeClass(value: string) {
  if (["completed", "resolved", "connected", "success", "info", "ok"].includes(value)) {
    return "bg-emerald-50 text-emerald-700 ring-emerald-200";
  }
  if (["failed", "error", "important"].includes(value)) {
    return "bg-rose-50 text-rose-700 ring-rose-200";
  }
  if (["warning", "running", "open"].includes(value)) {
    return "bg-amber-50 text-amber-700 ring-amber-200";
  }
  return "bg-stone-50 text-stone-700 ring-stone-200";
}

function formatBytes(value: number | null | undefined) {
  if (!value) return "0 B";
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;
  if (value < 1024 * 1024 * 1024) return `${(value / (1024 * 1024)).toFixed(1)} MB`;
  return `${(value / (1024 * 1024 * 1024)).toFixed(1)} GB`;
}

function MaintenanceMetric({ label, value, helper }: { label: string; value: string | number; helper: string }) {
  return (
    <div className="rounded-lg border border-cyan-100 bg-white/80 p-3">
      <p className="text-sm text-cyan-700">{label}</p>
      <p className="mt-1 text-2xl font-semibold text-cyan-950">{value}</p>
      <p className="mt-1 text-xs leading-5 text-cyan-800">{helper}</p>
    </div>
  );
}

function formatCalendarSystemError(value: string) {
  const lower = value.toLowerCase();
  if (lower.includes('"reason":"notfound"') || lower.includes("not found")) {
    return "Google could not find the saved calendar or event. Open Calendar settings, repair the app calendar, then retry the sync.";
  }
  if (lower.includes("invalid_grant") || lower.includes("reauth")) {
    return "Google authorization needs to be refreshed. Open Calendar settings and reconnect/repair Google.";
  }
  if (lower.includes("permission") || lower.includes("forbidden")) {
    return "Google denied access to a calendar or event. Check the calendar sharing settings, then retry.";
  }
  return value;
}

function parseValidationSummary(run: RestoreRun | null): BackupValidationSummary | null {
  if (!run?.validation_summary_json) return null;
  try {
    return JSON.parse(run.validation_summary_json) as BackupValidationSummary;
  } catch {
    return null;
  }
}

export default function SystemSection() {
  const { confirm, confirmationDialog } = useConfirmDialog();
  const [reviewItems, setReviewItems] = useState<ReviewItem[]>([]);
  const [systemLogs, setSystemLogs] = useState<SystemLog[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLog[]>([]);
  const [featureFlags, setFeatureFlags] = useState<FeatureFlag[]>([]);
  const [backups, setBackups] = useState<BackupRun[]>([]);
  const [backupSettings, setBackupSettings] = useState<BackupSettings | null>(null);
  const [exportRuns, setExportRuns] = useState<ExportRun[]>([]);
  const [restoreRuns, setRestoreRuns] = useState<RestoreRun[]>([]);
  const [migrationStatus, setMigrationStatus] = useState<MigrationStatus | null>(null);
  const [migrationRuns, setMigrationRuns] = useState<MigrationRun[]>([]);
  const [health, setHealth] = useState<SystemHealthDetail | null>(null);
  const [devHealth, setDevHealth] = useState<DevHealthSummary | null>(null);
  const [productionHealth, setProductionHealth] = useState<ProductionHealthSummary | null>(null);
  const [smokeResult, setSmokeResult] = useState<SmokeCheckResult | null>(null);
  const [demoResult, setDemoResult] = useState<DemoDataResult | null>(null);
  const [calendarStatus, setCalendarStatus] = useState<GoogleCalendarStatus | null>(null);
  const [calendarCleanup, setCalendarCleanup] = useState<GoogleCalendarCleanupSummary | null>(null);
  const [reminderHygiene, setReminderHygiene] = useState<ReminderHygieneSummary | null>(null);
  const [fitnessPlacement, setFitnessPlacement] = useState<FitnessPlacementSmokeResult | null>(null);
  const [systemReviewSummary, setSystemReviewSummary] = useState<ReviewQueueSummary | null>(null);
  const [overdueReminders, setOverdueReminders] = useState<Reminder[]>([]);
  const [notificationEvents, setNotificationEvents] = useState<NotificationEvent[]>([]);
  const [assistantProposals, setAssistantProposals] = useState<AssistantProposal[]>([]);
  const [assistantActionLogs, setAssistantActionLogs] = useState<AssistantActionLog[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [activeJob, setActiveJob] = useState<string | null>(null);
  const [restorePath, setRestorePath] = useState("");
  const [restoreType, setRestoreType] = useState("full");
  const [restoreConfirmed, setRestoreConfirmed] = useState(false);
  const [restoreValidation, setRestoreValidation] = useState<RestoreRun | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [showAdvancedDemoTools, setShowAdvancedDemoTools] = useState(false);
  const [backupStatusFilter, setBackupStatusFilter] = useState("");
  const [backupTypeFilter, setBackupTypeFilter] = useState("");
  const [backupSort, setBackupSort] = useState("newest");
  const [backupPage, setBackupPage] = useState(1);
  const [auditQuery, setAuditQuery] = useState("");
  const [auditModuleFilter, setAuditModuleFilter] = useState("");

  const recentErrors = useMemo(() => systemLogs.filter((log) => log.level === "error").slice(0, 6), [systemLogs]);
  const validationSummary = useMemo(() => parseValidationSummary(restoreValidation), [restoreValidation]);
  const filteredBackups = useMemo(() => {
    const filtered = backups.filter((backup) => {
      const statusMatches = backupStatusFilter ? backup.status === backupStatusFilter : true;
      const typeMatches = backupTypeFilter ? backup.backup_type === backupTypeFilter : true;
      return statusMatches && typeMatches;
    });
    return [...filtered].sort((left, right) => {
      if (backupSort === "oldest") return left.started_at.localeCompare(right.started_at);
      if (backupSort === "size-desc") return (right.file_size_bytes ?? 0) - (left.file_size_bytes ?? 0);
      if (backupSort === "type") return left.backup_type.localeCompare(right.backup_type);
      return right.started_at.localeCompare(left.started_at);
    });
  }, [backups, backupStatusFilter, backupTypeFilter, backupSort]);
  const filteredAuditLogs = useMemo(() => {
    const query = auditQuery.toLowerCase();
    return auditLogs.filter((log) => {
      const queryMatches = query ? [log.action, log.actor, log.module, log.object_type].some((value) => value.toLowerCase().includes(query)) : true;
      const moduleMatches = auditModuleFilter ? log.module === auditModuleFilter : true;
      return queryMatches && moduleMatches;
    });
  }, [auditLogs, auditQuery, auditModuleFilter]);
  const backupPageSize = 8;
  const backupSafePage = Math.min(backupPage, Math.max(1, Math.ceil(filteredBackups.length / backupPageSize)));
  const pagedBackups = paginate(filteredBackups, backupSafePage, backupPageSize);
  const auditModules = useMemo(() => Array.from(new Set(auditLogs.map((log) => log.module))).sort(), [auditLogs]);
  const assistantFlags = useMemo(
    () => ({
      console: featureFlags.find((flag) => flag.key === "assistant_console_enabled")?.enabled ?? false,
      ai: featureFlags.find((flag) => flag.key === "ai_assistant_enabled")?.enabled ?? false,
      writes: featureFlags.find((flag) => flag.key === "assistant_write_actions_enabled")?.enabled ?? false,
    }),
    [featureFlags],
  );

  async function loadSystem() {
    setIsLoading(true);
    setError(null);
    try {
      const [
        reviews,
        logs,
        audit,
        flags,
        backupRuns,
        settings,
        exports,
        restores,
        migration,
        migrationHistory,
        healthSummary,
        devHealthSummary,
        productionSummary,
        calendar,
        calendarCleanupSummary,
        reminderHygieneSummary,
        fitnessPlacementSummary,
        systemMaintenanceSummary,
        reminders,
        events,
        proposals,
        assistantLogs,
      ] = await Promise.all([
        getCoreReviewItems({ status_filter: "open" }),
        getSystemLog({ limit: 25 }),
        getAuditLog(25),
        getFeatureFlags(),
        getBackups(),
        getBackupSettings(),
        getExports(),
        getRestores(),
        getMigrationStatus(),
        getMigrationRuns(),
        getCoreHealth(),
        getCoreDevHealth().catch(() => null),
        getProductionHealth().catch(() => null),
        getGoogleCalendarStatus(),
        getGoogleCalendarCleanupSummary().catch(() => null),
        getReminderHygieneSummary().catch(() => null),
        getFitnessPlacementSmoke().catch(() => null),
        getReviewQueueSummary("system_maintenance").catch(() => null),
        getOverdueReminders(),
        getNotificationEvents(),
        getAssistantProposals(),
        getAssistantActionLogs(),
      ]);
      setReviewItems(reviews);
      setSystemLogs(logs);
      setAuditLogs(audit);
      setFeatureFlags(flags);
      setBackups(backupRuns);
      setBackupSettings(settings);
      setExportRuns(exports);
      setRestoreRuns(restores);
      setMigrationStatus(migration);
      setMigrationRuns(migrationHistory);
      setHealth(healthSummary);
      setDevHealth(devHealthSummary);
      setProductionHealth(productionSummary);
      setCalendarStatus(calendar);
      setCalendarCleanup(calendarCleanupSummary);
      setReminderHygiene(reminderHygieneSummary);
      setFitnessPlacement(fitnessPlacementSummary);
      setSystemReviewSummary(systemMaintenanceSummary);
      setOverdueReminders(reminders);
      setNotificationEvents(events);
      setAssistantProposals(proposals);
      setAssistantActionLogs(assistantLogs);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to load system data"));
    } finally {
      setIsLoading(false);
    }
  }

  useEffect(() => {
    void loadSystem();
  }, []);

  async function handleResolve(reviewId: number) {
    setError(null);
    setMessage(null);
    try {
      const updated = await resolveCoreReviewItem(reviewId);
      setReviewItems((items) => items.filter((item) => item.id !== updated.id));
      setMessage("Review item resolved. Source records were not changed automatically.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to resolve review item"));
    }
  }

  async function handleDismiss(reviewId: number) {
    setError(null);
    setMessage(null);
    try {
      const updated = await dismissCoreReviewItem(reviewId);
      setReviewItems((items) => items.filter((item) => item.id !== updated.id));
      setMessage("Review item dismissed. The underlying source item is still available if you need it later.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to dismiss review item"));
    }
  }

  async function handleToggleFlag(flag: FeatureFlag) {
    setError(null);
    setMessage(null);
    try {
      const updated = await updateFeatureFlag(flag.id, { enabled: !flag.enabled });
      setFeatureFlags((flags) => flags.map((current) => (current.id === updated.id ? updated : current)));
      setMessage(`${updated.key} is now ${updated.enabled ? "enabled" : "disabled"}.`);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to update feature flag"));
    }
  }

  async function handleRunBackup(backupType: "database" | "files" | "full") {
    setActiveJob(`backup-${backupType}`);
    setError(null);
    setMessage(null);
    try {
      const runner = backupType === "database" ? runDatabaseBackup : backupType === "files" ? runFilesBackup : runFullBackup;
      const created = await runner({ backup_type: backupType });
      setBackups((current) => [created, ...current]);
      await loadSystem();
      setMessage(`${backupType === "database" ? "Database" : backupType === "files" ? "Files" : "Full"} backup finished and was added to backup history.`);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to run backup"));
    } finally {
      setActiveJob(null);
    }
  }

  async function handleCleanupBackups() {
    setActiveJob("cleanup");
    setError(null);
    setMessage(null);
    try {
      await cleanupBackups({});
      await loadSystem();
      setMessage("Backup cleanup finished. Old backups were removed only if they matched retention rules.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to clean up backups"));
    } finally {
      setActiveJob(null);
    }
  }

  async function handleCreateExport() {
    setActiveJob("export");
    setError(null);
    setMessage(null);
    try {
      const created = await createJsonExport();
      setExportRuns((current) => [created, ...current]);
      await loadSystem();
      setMessage("JSON export created. Secrets, tokens, and raw keys are excluded.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to create export"));
    } finally {
      setActiveJob(null);
    }
  }

  async function handleValidateRestore() {
    if (!restorePath.trim()) return;
    setActiveJob("validate-restore");
    setError(null);
    setMessage(null);
    try {
      const validated = await validateRestore({ file_path: restorePath.trim() });
      setRestoreValidation(validated);
      setRestoreRuns((current) => [validated, ...current]);
      setMessage("Backup validation finished. Review the validation result before restoring.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to validate backup"));
    } finally {
      setActiveJob(null);
    }
  }

  async function handleRestore() {
    if (!restorePath.trim()) return;
    const confirmed = await confirm({
      title: "Restore backup?",
      description: `Restore ${restoreType} backup from "${restorePath.trim()}"? This will replace current local data after creating a pre-restore safety backup.`,
      confirmLabel: "Restore backup",
      destructive: true,
    });
    if (!confirmed) return;
    setActiveJob("restore");
    setError(null);
    setMessage(null);
    try {
      const restored = await restoreBackup({
        file_path: restorePath.trim(),
        restore_type: restoreType,
        dry_run: false,
        confirm: restoreConfirmed,
      });
      setRestoreRuns((current) => [restored, ...current]);
      await loadSystem();
      setMessage("Restore was recorded. A pre-restore backup was created first; restart the app if the restored data does not appear immediately.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to restore backup"));
    } finally {
      setActiveJob(null);
    }
  }

  async function handlePreMigrationBackup() {
    setActiveJob("migration-backup");
    setError(null);
    setMessage(null);
    try {
      const created = await createPreMigrationBackup();
      setMigrationRuns((current) => [created, ...current]);
      await loadSystem();
      setMessage("Pre-migration backup created. You can now run the migration with a safety backup in place.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to create migration backup"));
    } finally {
      setActiveJob(null);
    }
  }

  async function handleCalendarSync() {
    setError(null);
    setMessage(null);
    try {
      await syncGoogleCalendar();
      await loadSystem();
      setMessage("Planner blocks synced to Google Calendar.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to sync Google Calendar"));
    }
  }

  async function handleTriggerReminders() {
    setError(null);
    setMessage(null);
    try {
      await triggerDueReminders();
      await loadSystem();
      setMessage("Due reminder check finished. Any due in-app reminders are now reflected in Reminders and Review.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to check due reminders"));
    }
  }

  async function handleRunReminderHygiene() {
    setActiveJob("reminder-hygiene");
    setError(null);
    setMessage(null);
    try {
      const result = await runReminderHygiene();
      setReminderHygiene(result.summary);
      await loadSystem();
      setMessage("Reminder hygiene finished. Technical and stale generated nudges stay out of Today.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to run reminder hygiene"));
    } finally {
      setActiveJob(null);
    }
  }

  async function handleArchiveStalePrivateCalendarEvents() {
    setActiveJob("calendar-cleanup");
    setError(null);
    setMessage(null);
    try {
      const result = await archiveStalePrivateGoogleEvents();
      setCalendarCleanup(result.summary);
      await loadSystem();
      setMessage(`Archived ${result.archived_private_events} stale private Google event${result.archived_private_events === 1 ? "" : "s"} locally.`);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to clean up stale private Google events"));
    } finally {
      setActiveJob(null);
    }
  }

  async function handleRunFitnessPlacementCheck() {
    setActiveJob("fitness-placement");
    setError(null);
    setMessage(null);
    try {
      setFitnessPlacement(await runFitnessPlacementSmoke());
      await loadSystem();
      setMessage("Fitness placement check finished.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to run fitness placement check"));
    } finally {
      setActiveJob(null);
    }
  }

  async function handleRunSmokeCheck() {
    setActiveJob("smoke");
    setError(null);
    setMessage(null);
    try {
      setSmokeResult(await runSmokeCheck());
      setMessage("Smoke checks finished. Review any warning or error rows below.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to run smoke checks"));
    } finally {
      setActiveJob(null);
    }
  }

  async function handleSeedDemoData() {
    const confirmed = await confirm({
      title: "Seed demo data?",
      description: "This adds safe fake records for testing. It will not overwrite existing user data, and demo rows are clearly marked.",
      confirmLabel: "Seed demo data",
    });
    if (!confirmed) return;
    setActiveJob("seed-demo");
    setError(null);
    setMessage(null);
    try {
      const result = await seedDemoData(true);
      setDemoResult(result);
      await loadSystem();
      setMessage(result.message || "Demo data seeded.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to seed demo data"));
    } finally {
      setActiveJob(null);
    }
  }

  async function handleClearDemoData() {
    const confirmed = await confirm({
      title: "Clear demo data?",
      description: "Only demo-marked data will be removed. A database backup will be created before anything is deleted.",
      confirmLabel: "Clear demo data",
      destructive: true,
    });
    if (!confirmed) return;
    setActiveJob("clear-demo");
    setError(null);
    setMessage(null);
    try {
      const result = await clearDemoData(true);
      setDemoResult(result);
      await loadSystem();
      setMessage(result.message || "Demo data cleared.");
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to clear demo data"));
    } finally {
      setActiveJob(null);
    }
  }

  return (
    <div className="grid gap-6">
      {confirmationDialog}
      {error ? <ErrorState title="System could not refresh" message={error} actions={<RetryButton onRetry={() => void loadSystem()} isLoading={isLoading} />} /> : null}
      {message && !error ? (
        <div className="inline-flex w-fit items-start gap-2 rounded-md border border-emerald-100 bg-emerald-50 px-3 py-2 text-sm font-medium text-emerald-900" role="status" aria-live="polite">
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{message}</span>
        </div>
      ) : null}
      {isLoading ? <LoadingState label="Loading system health, backups, and logs" /> : null}

      <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
        <div className="mb-5 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-xl font-semibold">System Health</h2>
            <p className="mt-1 text-sm text-stone-500">Backstage checks for backups, storage, sync, and deployment.</p>
          </div>
          <StatusBadge status={health?.database_reachable ? "database reachable" : "database issue"} />
        </div>
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          <div className="rounded-lg border border-stone-200 bg-stone-50 p-3">
            <p className="text-sm text-stone-500">Last successful backup</p>
            <p className="mt-1 font-semibold">{formatDateTime(health?.last_successful_backup?.finished_at ?? null)}</p>
          </div>
          <div className="rounded-lg border border-stone-200 bg-stone-50 p-3">
            <p className="text-sm text-stone-500">Backup hiccups</p>
            <p className="mt-1 font-semibold">{health?.failed_backup_count ?? 0}</p>
          </div>
          <div className="rounded-lg border border-stone-200 bg-stone-50 p-3">
            <p className="text-sm text-stone-500">Technical items needing a look</p>
            <p className="mt-1 font-semibold">{health?.open_critical_review_items ?? 0}</p>
          </div>
          <div className="rounded-lg border border-stone-200 bg-stone-50 p-3">
            <p className="text-sm text-stone-500">Free disk space</p>
            <p className="mt-1 font-semibold">{formatBytes(health?.disk_free_bytes)}</p>
          </div>
        </div>
        {health?.warnings.length ? (
          <div className="mt-4 grid gap-2">
            {health.warnings.slice(0, 4).map((warning) => (
              <p key={warning} className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
                {warning}
              </p>
            ))}
          </div>
        ) : null}
        <div className="mt-5 rounded-lg border border-cyan-100 bg-cyan-50 p-4">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <h3 className="font-semibold text-cyan-950">Developer access</h3>
              <p className="mt-1 text-sm text-cyan-900">Local startup and phone testing live here when you are working on the app.</p>
            </div>
            <span className={`w-fit rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ${badgeClass(devHealth?.app_status === "ok" ? "completed" : "warning")}`}>
              {devHealth?.app_status ?? "unknown"}
            </span>
          </div>
          <div className="mt-3 grid gap-3 md:grid-cols-3">
            <div className="rounded-md bg-white/70 p-3">
              <p className="text-xs font-semibold uppercase text-cyan-700">Backend</p>
              <p className="mt-1 text-sm text-cyan-950">http://localhost:8000</p>
            </div>
            <div className="rounded-md bg-white/70 p-3">
              <p className="text-xs font-semibold uppercase text-cyan-700">Frontend</p>
              <p className="mt-1 text-sm text-cyan-950">http://localhost:5173</p>
            </div>
            <div className="rounded-md bg-white/70 p-3">
              <p className="text-xs font-semibold uppercase text-cyan-700">LAN access</p>
              <p className="mt-1 text-sm text-cyan-950">{devHealth?.local_network_access_enabled ? "enabled" : "disabled"}</p>
            </div>
          </div>
          <button
            type="button"
            className="mt-3 rounded-md border border-cyan-200 bg-white px-3 py-2 text-sm font-semibold text-cyan-900"
            onClick={() => void navigator.clipboard?.writeText("http://localhost:5173")}
          >
            Copy local frontend URL
          </button>
        </div>

        <div className="mt-5 rounded-lg border border-indigo-100 bg-indigo-50 p-4">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <h3 className="font-semibold text-indigo-950">Production / Railway</h3>
              <p className="mt-1 text-sm text-indigo-900">Deployment health uses env-driven database, storage, CORS, auth, and scheduler settings.</p>
            </div>
            <span className={`w-fit rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ${badgeClass(productionHealth?.app_status === "ok" ? "completed" : "warning")}`}>
              {productionHealth?.app_env ?? "unknown"}
            </span>
          </div>
          <div className="mt-3 grid gap-3 md:grid-cols-4">
            <div className="rounded-md bg-white/70 p-3">
              <p className="text-xs font-semibold uppercase text-indigo-700">Database</p>
              <p className="mt-1 text-sm text-indigo-950">{productionHealth?.database_type ?? "unknown"} / {productionHealth?.database_status ?? "unknown"}</p>
            </div>
            <div className="rounded-md bg-white/70 p-3">
              <p className="text-xs font-semibold uppercase text-indigo-700">Storage</p>
              <p className="mt-1 text-sm text-indigo-950">{productionHealth?.storage_writable ? "writable" : "not writable"}</p>
            </div>
            <div className="rounded-md bg-white/70 p-3">
              <p className="text-xs font-semibold uppercase text-indigo-700">Scheduler</p>
              <p className="mt-1 text-sm text-indigo-950">{productionHealth?.scheduler_enabled ? "enabled" : "disabled"}</p>
            </div>
            <div className="rounded-md bg-white/70 p-3">
              <p className="text-xs font-semibold uppercase text-indigo-700">Auth</p>
              <p className="mt-1 text-sm text-indigo-950">{productionHealth?.auth_enabled ? "enabled" : productionHealth?.auth_required ? "required / needs setup" : "optional"}</p>
            </div>
            <div className="rounded-md bg-white/70 p-3">
              <p className="text-xs font-semibold uppercase text-indigo-700">CORS</p>
              <p className="mt-1 text-sm text-indigo-950">{productionHealth?.cors_configured ? "locked to frontend" : "needs review"}</p>
            </div>
            <div className="rounded-md bg-white/70 p-3">
              <p className="text-xs font-semibold uppercase text-indigo-700">Finance watcher</p>
              <p className="mt-1 text-sm text-indigo-950">{productionHealth?.finance_watcher_enabled ? "enabled" : "disabled"}</p>
            </div>
            <div className="rounded-md bg-white/70 p-3">
              <p className="text-xs font-semibold uppercase text-indigo-700">Google redirect</p>
              <p className="mt-1 text-sm text-indigo-950">{productionHealth?.google_redirect_matches_backend === false ? "mismatch" : productionHealth?.google_calendar_configured ? "configured" : "not configured"}</p>
            </div>
          </div>
          <div className="mt-3 grid gap-2 text-sm text-indigo-950">
            <p className="break-all">Storage: {productionHealth?.storage_base_path ?? productionHealth?.data_dir ?? "not reported"}</p>
            {productionHealth?.frontend_public_url ? <p className="break-all">Frontend: {productionHealth.frontend_public_url}</p> : null}
            {productionHealth?.backend_public_url ? <p className="break-all">Backend: {productionHealth.backend_public_url}</p> : null}
            {productionHealth?.google_redirect_uri ? <p className="break-all">Google redirect URI: {productionHealth.google_redirect_uri}</p> : null}
            <p>Backups: {productionHealth?.backup_dir_writable ?? productionHealth?.backup_folder_writable ? "writable" : "not writable"} - Railway volume backups are not offsite backups.</p>
          </div>
          {productionHealth?.warnings.length ? (
            <div className="mt-3 grid gap-2">
              {productionHealth.warnings.slice(0, 4).map((warning) => (
                <p key={warning} className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
                  {warning}
                </p>
              ))}
            </div>
          ) : null}
        </div>
      </section>

      <section className="rounded-lg border border-cyan-100 bg-cyan-50 p-5 shadow-sm">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
          <div>
            <h2 className="text-xl font-semibold text-cyan-950">Maintenance Overview</h2>
            <p className="mt-1 max-w-3xl text-sm leading-6 text-cyan-900">
              Backstage upkeep lives here so Today can stay focused on your actual day.
            </p>
          </div>
          <StatusBadge status={`${systemReviewSummary?.total_open ?? 0} system items`} />
        </div>
        <div className="mt-4 grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          <MaintenanceMetric label="System review items" value={systemReviewSummary?.total_open ?? 0} helper="App maintenance, not personal tasks." />
          <MaintenanceMetric label="Stale reminders" value={reminderHygiene?.stale_generated_count ?? 0} helper={`${reminderHygiene?.technical_suppressed_from_today_count ?? 0} technical hidden from Today.`} />
          <MaintenanceMetric label="Stale private events" value={calendarCleanup?.stale_private_events_count ?? 0} helper={`${calendarCleanup?.ignored_events_count ?? 0} ignored locally.`} />
          <MaintenanceMetric label="Fitness placement" value={fitnessPlacement?.status ?? "not checked"} helper={`${fitnessPlacement?.planned_workouts_count ?? 0} planned / ${fitnessPlacement?.time_blocks_count ?? 0} placed.`} />
        </div>
        <div className="mt-4 flex flex-wrap gap-2">
          <Button onClick={() => void handleRunReminderHygiene()} disabled={activeJob !== null} icon={activeJob === "reminder-hygiene" ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <RotateCw className="h-4 w-4" aria-hidden="true" />}>
            Run Reminder Hygiene
          </Button>
          <Button variant="secondary" onClick={() => void handleArchiveStalePrivateCalendarEvents()} disabled={activeJob !== null} icon={activeJob === "calendar-cleanup" ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <Archive className="h-4 w-4" aria-hidden="true" />}>
            Archive Stale Private Events
          </Button>
          <Button variant="secondary" onClick={() => void handleRunFitnessPlacementCheck()} disabled={activeJob !== null} icon={activeJob === "fitness-placement" ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <CheckCircle2 className="h-4 w-4" aria-hidden="true" />}>
            Run Fitness Placement Check
          </Button>
        </div>
        <p className="mt-3 text-sm text-cyan-900">
          These checks are local and non-destructive. Calendar cleanup only hides stale imported placeholders inside Life Assistant.
        </p>
      </section>

      <section className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
          <div className="mb-5 flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <h2 className="text-xl font-semibold">Smoke Tests</h2>
              <p className="mt-1 text-sm text-stone-500">Fast production-safe checks for deploy verification. No external syncs are run.</p>
            </div>
            <Button
              onClick={() => void handleRunSmokeCheck()}
              disabled={activeJob !== null}
              icon={activeJob === "smoke" ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <CheckCircle2 className="h-4 w-4" aria-hidden="true" />}
            >
              Run Smoke Test
            </Button>
          </div>
          {smokeResult ? (
            <div className="grid gap-3">
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-stone-200 bg-stone-50 p-3">
                <div>
                  <p className="text-sm text-stone-500">Overall status</p>
                  <p className="mt-1 font-semibold">{smokeResult.status}</p>
                </div>
                <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ${badgeClass(smokeResult.status)}`}>
                  {smokeResult.checks.filter((check) => check.status === "ok").length}/{smokeResult.checks.length} ok
                </span>
              </div>
              <div className="grid gap-2">
                {smokeResult.checks.map((check) => (
                  <article key={check.key} className="rounded-lg border border-stone-200 bg-stone-50 p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="font-semibold text-slate-950">{check.label}</p>
                      <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ${badgeClass(check.status)}`}>{check.status}</span>
                    </div>
                    {check.details ? <p className="mt-1 text-sm text-stone-600">{check.details}</p> : null}
                    {check.action_url ? <a className="mt-2 inline-block text-sm font-semibold text-cyan-800 hover:text-cyan-900" href={check.action_url}>Open related page</a> : null}
                  </article>
                ))}
              </div>
            </div>
          ) : (
            <EmptyState title="Smoke tests have not run in this session." description="Run them after deploys to verify the database, storage, auth, dashboard, planner, review queue, and integration configuration." className="py-5" />
          )}
        </div>

        <div className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
          <div className="mb-5 flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <h2 className="text-xl font-semibold">Demo Data</h2>
              <p className="mt-1 text-sm text-stone-500">Optional fake records for testing screens without personal data.</p>
            </div>
            {productionHealth?.app_env === "production" && !showAdvancedDemoTools ? (
              <Button variant="secondary" onClick={() => setShowAdvancedDemoTools(true)}>
                Show Advanced
              </Button>
            ) : null}
          </div>
          {productionHealth?.app_env === "production" && !showAdvancedDemoTools ? (
            <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
              Demo tools are hidden in production by default. They require login, explicit confirmation, and only create fake demo-marked rows.
            </div>
          ) : (
            <div className="grid gap-4">
              <div className="rounded-lg border border-cyan-100 bg-cyan-50 p-4 text-sm text-cyan-950">
                Seeded records use fake names, fake metrics, and demo markers. Clearing demo data deletes only demo-marked rows and creates a database backup first.
              </div>
              <div className="flex flex-wrap gap-2">
                <Button
                  onClick={() => void handleSeedDemoData()}
                  disabled={activeJob !== null}
                  icon={activeJob === "seed-demo" ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <CheckCircle2 className="h-4 w-4" aria-hidden="true" />}
                >
                  Seed Demo Data
                </Button>
                <Button
                  variant="destructive"
                  onClick={() => void handleClearDemoData()}
                  disabled={activeJob !== null}
                  icon={activeJob === "clear-demo" ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <AlertTriangle className="h-4 w-4" aria-hidden="true" />}
                >
                  Clear Demo Data
                </Button>
              </div>
              {demoResult ? (
                <div className="rounded-lg border border-stone-200 bg-stone-50 p-3 text-sm">
                  <p className="font-semibold text-slate-950">{demoResult.message}</p>
                  {Object.keys(demoResult.created).length ? <p className="mt-2 text-stone-600">Created: {Object.entries(demoResult.created).map(([key, value]) => `${key} ${value}`).join(", ")}</p> : null}
                  {Object.keys(demoResult.deleted).length ? <p className="mt-2 text-stone-600">Deleted: {Object.entries(demoResult.deleted).map(([key, value]) => `${key} ${value}`).join(", ")}</p> : null}
                  {demoResult.backup_path ? <p className="mt-2 break-all text-stone-600">Backup: {demoResult.backup_path}</p> : null}
                </div>
              ) : null}
            </div>
          )}
        </div>
      </section>

      <ModuleInsightsPanel sourceModule="system" title="System Insights" />

      <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
        <div className="mb-5 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-xl font-semibold">Assistant</h2>
            <p className="mt-1 text-sm text-stone-500">Guarded console status, proposals, and recent action results.</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ${badgeClass(assistantFlags.console ? "completed" : "disabled")}`}>console {assistantFlags.console ? "on" : "off"}</span>
            <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ${badgeClass(assistantFlags.ai ? "completed" : "disabled")}`}>AI {assistantFlags.ai ? "on" : "off"}</span>
            <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ${badgeClass(assistantFlags.writes ? "warning" : "disabled")}`}>writes {assistantFlags.writes ? "approval-enabled" : "off"}</span>
          </div>
        </div>
        <div className="grid gap-3 md:grid-cols-3">
          <div className="rounded-lg border border-stone-200 bg-stone-50 p-3">
            <p className="text-sm text-stone-500">Open proposals</p>
            <p className="mt-1 text-2xl font-semibold">{assistantProposals.filter((proposal) => proposal.status === "proposed").length}</p>
          </div>
          <div className="rounded-lg border border-stone-200 bg-stone-50 p-3">
            <p className="text-sm text-stone-500">Failed proposals</p>
            <p className="mt-1 text-2xl font-semibold">{assistantProposals.filter((proposal) => proposal.status === "failed").length}</p>
          </div>
          <div className="rounded-lg border border-stone-200 bg-stone-50 p-3">
            <p className="text-sm text-stone-500">Recent action failures</p>
            <p className="mt-1 text-2xl font-semibold">{assistantActionLogs.filter((log) => log.status === "failed").length}</p>
          </div>
        </div>
        {assistantProposals.length ? (
          <div className="mt-4 grid gap-2">
            {assistantProposals.slice(0, 4).map((proposal) => (
              <div key={proposal.id} className="flex flex-col gap-1 rounded-md border border-stone-200 bg-stone-50 px-3 py-2 text-sm sm:flex-row sm:items-center sm:justify-between">
                <span className="font-semibold">{proposal.title}</span>
                <span className={`w-fit rounded-full px-2 py-0.5 text-xs font-semibold ring-1 ${badgeClass(proposal.status)}`}>{proposal.status}</span>
              </div>
            ))}
          </div>
        ) : null}
      </section>

      <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
        <div className="mb-5 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-xl font-semibold">Review Queue</h2>
            <p className="mt-1 text-sm text-stone-500">{reviewItems.length} open items</p>
          </div>
          <Button
            onClick={() => void loadSystem()}
            disabled={isLoading}
            icon={isLoading ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <RotateCw className="h-4 w-4" aria-hidden="true" />}
          >
            Refresh
          </Button>
        </div>

        {reviewItems.length === 0 ? (
          <div className="rounded-lg border border-dashed border-stone-300 bg-stone-50 px-4 py-8 text-center text-stone-600">
            No open review items.
          </div>
        ) : (
          <div className="grid gap-3">
            {reviewItems.map((item) => (
              <article key={item.id} className="rounded-lg border border-stone-200 bg-stone-50 p-4">
                <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-base font-semibold text-slate-950">{item.title}</h3>
                      <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ${badgeClass(item.severity)}`}>
                        {item.severity}
                      </span>
                    </div>
                    {item.description ? <p className="mt-2 text-sm leading-6 text-slate-600">{item.description}</p> : null}
                    <p className="mt-2 text-xs uppercase tracking-wide text-stone-500">{item.source_module}</p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      className="inline-flex min-h-9 items-center gap-2 rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm font-semibold text-emerald-800 hover:bg-emerald-100"
                      onClick={() => void handleResolve(item.id)}
                    >
                      <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                      Resolve
                    </button>
                    <button
                      type="button"
                      className="inline-flex min-h-9 items-center gap-2 rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 hover:border-stone-400"
                      onClick={() => void handleDismiss(item.id)}
                    >
                      <EyeOff className="h-4 w-4" aria-hidden="true" />
                      Dismiss
                    </button>
                  </div>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>

      <section className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <h2 className="text-xl font-semibold">Exports</h2>
              <p className="mt-1 text-sm text-stone-500">User-readable JSON archives without secrets</p>
            </div>
            <button
              type="button"
              className="inline-flex min-h-10 items-center justify-center gap-2 rounded-md bg-cyan-800 px-3 py-2 text-sm font-semibold text-white transition hover:bg-cyan-900 disabled:bg-stone-400"
              onClick={() => void handleCreateExport()}
              disabled={activeJob !== null}
            >
              {activeJob === "export" ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <Archive className="h-4 w-4" aria-hidden="true" />}
              Export JSON
            </button>
          </div>
          <div className="mt-4 grid gap-3">
            {exportRuns.slice(0, 4).map((run) => (
              <article key={run.id} className="rounded-lg border border-stone-200 bg-stone-50 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ${badgeClass(run.status)}`}>{run.status}</span>
                  <span className="text-xs text-stone-500">{formatDateTime(run.finished_at ?? run.started_at)}</span>
                </div>
                <p className="mt-2 text-xs text-stone-500">{formatBytes(run.file_size_bytes)}</p>
                {run.file_path ? <p className="mt-2 break-all text-xs text-stone-600">{run.file_path}</p> : null}
                {run.error_message ? <p className="mt-2 text-sm text-rose-700">{run.error_message}</p> : null}
              </article>
            ))}
            {exportRuns.length === 0 ? <EmptyState title="No exports yet." description="Create a JSON export when you want a user-readable copy of app data." className="py-5" /> : null}
          </div>
        </div>

        <div className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
          <h2 className="text-xl font-semibold">Restore</h2>
          <p className="mt-1 text-sm text-stone-500">Restore creates a full pre-restore backup before changing data.</p>
          <p className="mt-1 text-sm text-amber-800">Restore replaces current local data after creating a safety backup. Validate the archive and confirm the exact restore type before continuing.</p>
          <div className="mt-4 grid gap-3">
            <label className="grid gap-1 text-sm font-semibold text-slate-700">
              Backup file path
              <input
                className="min-h-10 rounded-md border border-stone-300 px-3 py-2 text-sm font-normal text-slate-900 outline-none focus:border-cyan-700"
                value={restorePath}
                onChange={(event) => {
                  setRestorePath(event.target.value);
                  setRestoreValidation(null);
                }}
                placeholder="~/Documents/LifeAssistant/backups/life-assistant-full-..."
              />
              <span className="text-xs font-normal leading-5 text-stone-500">Choose the backup zip you want to validate before restore.</span>
            </label>
            <label className="grid gap-1 text-sm font-semibold text-slate-700">
              Restore type
              <select
                className="min-h-10 rounded-md border border-stone-300 px-3 py-2 text-sm font-normal text-slate-900 outline-none focus:border-cyan-700"
                value={restoreType}
                onChange={(event) => setRestoreType(event.target.value)}
              >
                <option value="full">Full</option>
                <option value="database">Database only</option>
                <option value="files">Files only</option>
              </select>
              <span className="text-xs font-normal leading-5 text-stone-500">Full restores database and files. Database-only and files-only restore one side.</span>
            </label>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                className="inline-flex min-h-10 items-center justify-center gap-2 rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800 disabled:bg-stone-100"
                onClick={() => void handleValidateRestore()}
                disabled={activeJob !== null || !restorePath.trim()}
              >
                {activeJob === "validate-restore" ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <CheckCircle2 className="h-4 w-4" aria-hidden="true" />}
                Validate
              </button>
              <button
                type="button"
                className="inline-flex min-h-10 items-center justify-center gap-2 rounded-md bg-rose-700 px-3 py-2 text-sm font-semibold text-white transition hover:bg-rose-800 disabled:bg-stone-400"
                onClick={() => void handleRestore()}
                disabled={activeJob !== null || !validationSummary?.valid || !restoreConfirmed}
              >
                {activeJob === "restore" ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <AlertTriangle className="h-4 w-4" aria-hidden="true" />}
                Restore
              </button>
            </div>
            <label className="flex items-start gap-2 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
              <input className="mt-1" type="checkbox" checked={restoreConfirmed} onChange={(event) => setRestoreConfirmed(event.target.checked)} />
              <span>I understand this will replace current local data after creating a pre-restore backup, and that an app restart may be required.</span>
            </label>
            {validationSummary ? (
              <div className={`rounded-md border px-3 py-2 text-sm ${validationSummary.valid ? "border-emerald-200 bg-emerald-50 text-emerald-800" : "border-rose-200 bg-rose-50 text-rose-800"}`}>
                <p className="font-semibold">{validationSummary.valid ? "Backup is valid" : "Backup is not valid"}</p>
                <p className="mt-1">Type: {validationSummary.backup_type ?? "unknown"} - files: {validationSummary.included_files.length}</p>
                {validationSummary.errors.map((item) => <p key={item} className="mt-1">{item}</p>)}
                {validationSummary.warnings.map((item) => <p key={item} className="mt-1">{item}</p>)}
              </div>
            ) : null}
            {restoreRuns.slice(0, 2).map((run) => (
              <article key={run.id} className="rounded-lg border border-stone-200 bg-stone-50 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ${badgeClass(run.status)}`}>{run.status}</span>
                  <span className="text-xs text-stone-500">{formatDateTime(run.finished_at ?? run.started_at)}</span>
                </div>
                <p className="mt-2 break-all text-xs text-stone-600">{run.backup_file_path}</p>
                {run.error_message ? <p className="mt-2 text-sm text-rose-700">{run.error_message}</p> : null}
              </article>
            ))}
          </div>
        </div>
      </section>

      <section className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <h2 className="text-xl font-semibold">Migration Safety</h2>
              <p className="mt-1 text-sm text-stone-500">{migrationStatus?.message ?? "Checking migration status"}</p>
            </div>
            <button
              type="button"
              className="inline-flex min-h-10 items-center justify-center gap-2 rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800 disabled:bg-stone-100"
              onClick={() => void handlePreMigrationBackup()}
              disabled={activeJob !== null}
            >
              {activeJob === "migration-backup" ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <Archive className="h-4 w-4" aria-hidden="true" />}
              Pre-Migration Backup
            </button>
          </div>
          <div className="mt-4 grid gap-3">
            <div className="rounded-lg border border-stone-200 bg-stone-50 p-3">
              <p className="text-sm text-stone-500">Alembic configured</p>
              <p className="mt-1 font-semibold">{migrationStatus?.alembic_configured ? "Yes" : "No"}</p>
            </div>
            {migrationRuns.slice(0, 3).map((run) => (
              <article key={run.id} className="rounded-lg border border-stone-200 bg-stone-50 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ${badgeClass(run.status)}`}>{run.status}</span>
                  <span className="text-xs text-stone-500">{formatDateTime(run.finished_at ?? run.started_at)}</span>
                </div>
                {run.pre_migration_backup_path ? <p className="mt-2 break-all text-xs text-stone-600">{run.pre_migration_backup_path}</p> : null}
                {run.error_message ? <p className="mt-2 text-sm text-rose-700">{run.error_message}</p> : null}
              </article>
            ))}
          </div>
        </div>

        <div className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
          <h2 className="text-xl font-semibold">Storage Locations</h2>
          <div className="mt-4 grid gap-3">
            <div className="rounded-lg border border-stone-200 bg-stone-50 p-3">
              <p className="text-sm text-stone-500">Backup settings</p>
              <p className="mt-1 text-sm text-slate-700">
                Retain {backupSettings?.backup_retention_days ?? 90} days, max {backupSettings?.max_backup_count ?? 50} backups.
              </p>
              <p className="mt-1 text-sm text-slate-700">
                Failed imports {backupSettings?.include_failed_import_files ? "included" : "excluded"}; housework photos {backupSettings?.include_housework_photos ? "included" : "excluded"}.
              </p>
            </div>
            {health?.storage_folders.map((folder) => (
              <article key={folder.path} className="rounded-lg border border-stone-200 bg-stone-50 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="break-all text-sm font-semibold text-slate-950">{folder.path}</p>
                  <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ${badgeClass(folder.exists && folder.is_dir ? "completed" : "warning")}`}>
                    {folder.exists && folder.is_dir ? "available" : "missing"}
                  </span>
                </div>
              </article>
            ))}
          </div>
        </div>
      </section>

      <section className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
          <h2 className="text-xl font-semibold">Recent technical hiccups</h2>
          <div className="mt-4 grid gap-3">
            {recentErrors.length === 0 ? (
              <EmptyState title="No recent technical hiccups." description="System logs will show here when backend jobs or integrations need a look." className="py-5" />
            ) : (
              recentErrors.map((log) => (
                <article key={log.id} className="rounded-lg border border-amber-100 bg-amber-50 p-3">
                  <div className="flex items-start gap-2">
                    <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" aria-hidden="true" />
                    <div>
                      <p className="text-sm font-semibold text-amber-950">{log.message}</p>
                      <p className="mt-1 text-xs text-amber-800">{log.module} - {formatDateTime(log.created_at)}</p>
                    </div>
                  </div>
                </article>
              ))
            )}
          </div>
        </div>

        <div className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <h2 className="text-xl font-semibold">Backups</h2>
              <p className="mt-1 text-sm text-stone-500">{backups.length} recorded runs</p>
              <p className="mt-1 break-all text-xs text-stone-500">{backupSettings?.backup_folder ?? health?.backup_folder}</p>
            </div>
            <div className="flex flex-wrap gap-2">
              {(["full", "database", "files"] as const).map((type) => (
                <button
                  key={type}
                  type="button"
                  className="inline-flex min-h-10 items-center justify-center gap-2 rounded-md bg-cyan-800 px-3 py-2 text-sm font-semibold text-white transition hover:bg-cyan-900 disabled:bg-stone-400"
                  onClick={() => void handleRunBackup(type)}
                  disabled={activeJob !== null}
                >
                  {activeJob === `backup-${type}` ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <Archive className="h-4 w-4" aria-hidden="true" />}
                  {type === "database" ? "Run DB" : type === "files" ? "Run Files" : "Run Full"}
                </button>
              ))}
              <button
                type="button"
                className="inline-flex min-h-10 items-center justify-center gap-2 rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800 disabled:bg-stone-100"
                onClick={() => void handleCleanupBackups()}
                disabled={activeJob !== null}
              >
                {activeJob === "cleanup" ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <RotateCw className="h-4 w-4" aria-hidden="true" />}
                Cleanup
              </button>
            </div>
          </div>
          <DataToolbar
            filters={[
              {
                key: "status",
                label: "Status",
                value: backupStatusFilter,
                onChange: (value) => {
                  setBackupStatusFilter(value);
                  setBackupPage(1);
                },
                options: [{ value: "", label: "All statuses" }, ...Array.from(new Set(backups.map((backup) => backup.status))).sort().map((status) => ({ value: status, label: status }))],
              },
              {
                key: "type",
                label: "Type",
                value: backupTypeFilter,
                onChange: (value) => {
                  setBackupTypeFilter(value);
                  setBackupPage(1);
                },
                options: [{ value: "", label: "All types" }, ...Array.from(new Set(backups.map((backup) => backup.backup_type))).sort().map((type) => ({ value: type, label: type }))],
              },
            ]}
            sortValue={backupSort}
            onSortChange={(value) => {
              setBackupSort(value);
              setBackupPage(1);
            }}
            sortOptions={[
              { value: "newest", label: "Newest" },
              { value: "oldest", label: "Oldest" },
              { value: "size-desc", label: "Largest file" },
              { value: "type", label: "Type" },
            ]}
            resultCount={filteredBackups.length}
            totalCount={backups.length}
          />
          <DataTable
            rows={pagedBackups}
            getRowKey={(backup) => backup.id}
            emptyTitle="No backup runs match these filters."
            emptyDescription="Run a backup or clear filters to see the backup history."
            mobileTitle={(backup) => backup.backup_type}
            mobileMeta={(backup) => formatDateTime(backup.finished_at ?? backup.started_at)}
            mobileBadges={(backup) => <StatusBadge status={backup.status} />}
            columns={[
              { key: "type", header: "Type", render: (backup) => <span className="font-semibold capitalize">{backup.backup_type}</span> },
              { key: "status", header: "Status", render: (backup) => <StatusBadge status={backup.status} /> },
              { key: "size", header: "Size", render: (backup) => formatBytes(backup.file_size_bytes) },
              { key: "checksum", header: "Checksum", render: (backup) => backup.checksum_sha256 ? `${backup.checksum_sha256.slice(0, 12)}...` : "Not recorded" },
              { key: "finished", header: "Finished", render: (backup) => formatDateTime(backup.finished_at ?? backup.started_at) },
              { key: "path", header: "Path", render: (backup) => <span className="break-all text-xs text-stone-600">{backup.file_path ?? backup.error_message ?? ""}</span> },
            ]}
          />
          <PaginationControls page={backupSafePage} pageSize={backupPageSize} totalItems={filteredBackups.length} onPageChange={setBackupPage} />
        </div>
      </section>

      <section className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between gap-3">
            <div>
              <h2 className="text-xl font-semibold">Calendar Sync</h2>
              <p className="mt-1 text-sm text-stone-500">{calendarStatus?.integration?.status ?? "disconnected"}</p>
            </div>
            <button
              type="button"
              className="inline-flex min-h-10 items-center justify-center gap-2 rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800 disabled:bg-stone-100"
              onClick={() => void handleCalendarSync()}
              disabled={calendarStatus?.integration?.status !== "connected"}
            >
              <RotateCw className="h-4 w-4" aria-hidden="true" />
              Sync Planner to Google
            </button>
          </div>
          <div className="mt-4 grid gap-3">
            <div className="rounded-lg border border-stone-200 bg-stone-50 px-3 py-2">
              <p className="text-sm text-stone-500">Last sync</p>
              <p className="mt-1 font-semibold">{formatDateTime(calendarStatus?.integration?.last_sync_at ?? null)}</p>
            </div>
            <div className="rounded-lg border border-stone-200 bg-stone-50 px-3 py-2">
              <p className="text-sm text-stone-500">Open calendar review items</p>
              <p className="mt-1 font-semibold">{reviewItems.filter((item) => item.source_module === "calendar").length}</p>
            </div>
            {calendarStatus?.integration?.last_error ? (
              <div className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-950">
                <p>{formatCalendarSystemError(calendarStatus.integration.last_error)}</p>
                <details className="mt-2">
                  <summary className="cursor-pointer font-semibold">Technical details</summary>
                  <pre className="mt-2 max-h-32 overflow-auto whitespace-pre-wrap rounded bg-white/70 p-2 text-xs">{calendarStatus.integration.last_error}</pre>
                </details>
              </div>
            ) : null}
          </div>
        </div>

        <div className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between gap-3">
            <div>
              <h2 className="text-xl font-semibold">Reminder Scheduler</h2>
              <p className="mt-1 text-sm text-stone-500">{overdueReminders.length} waiting from earlier</p>
            </div>
            <button
              type="button"
              className="inline-flex min-h-10 items-center justify-center gap-2 rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 transition hover:border-cyan-700 hover:text-cyan-800"
              onClick={() => void handleTriggerReminders()}
            >
              <RotateCw className="h-4 w-4" aria-hidden="true" />
              Check due reminders
            </button>
          </div>
          <div className="mt-4 grid gap-3">
            <div className="rounded-lg border border-stone-200 bg-stone-50 px-3 py-2">
              <p className="text-sm text-stone-500">Delivery hiccups</p>
              <p className="mt-1 font-semibold">{notificationEvents.filter((event) => event.status === "failed").length}</p>
            </div>
            {overdueReminders.slice(0, 3).map((reminder) => (
              <article key={reminder.id} className="rounded-lg border border-amber-100 bg-amber-50 p-3">
                <p className="text-sm font-semibold text-amber-950">{reminder.title}</p>
                <p className="mt-1 text-xs text-amber-800">{reminder.source_module} - waiting since {formatDateTime(reminder.due_at)}</p>
              </article>
            ))}
          </div>
        </div>

        <div className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
          <h2 className="text-xl font-semibold">Feature Flags</h2>
          <div className="mt-4 grid gap-3">
            {featureFlags.map((flag) => (
              <button
                key={flag.id}
                type="button"
                className="flex min-h-14 items-center justify-between gap-3 rounded-lg border border-stone-200 bg-stone-50 p-3 text-left transition hover:border-cyan-700"
                onClick={() => void handleToggleFlag(flag)}
              >
                <span>
                  <span className="block text-sm font-semibold text-slate-950">{flag.key}</span>
                  {flag.description ? <span className="mt-1 block text-xs text-stone-500">{flag.description}</span> : null}
                </span>
                {flag.enabled ? <ToggleRight className="h-6 w-6 text-cyan-800" aria-hidden="true" /> : <ToggleLeft className="h-6 w-6 text-stone-400" aria-hidden="true" />}
              </button>
            ))}
          </div>
        </div>

        <div className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
          <h2 className="text-xl font-semibold">Recent Audit Log</h2>
          <DataToolbar
            searchValue={auditQuery}
            onSearchChange={setAuditQuery}
            searchLabel="Search audit log"
            searchPlaceholder="Action, actor, module, or object"
            filters={[
              {
                key: "module",
                label: "Module",
                value: auditModuleFilter,
                onChange: setAuditModuleFilter,
                options: [{ value: "", label: "All modules" }, ...auditModules.map((module) => ({ value: module, label: module }))],
              },
            ]}
            resultCount={filteredAuditLogs.length}
            totalCount={auditLogs.length}
          />
          <DataTable
            rows={filteredAuditLogs}
            getRowKey={(log) => log.id}
            emptyTitle="No audit events match these filters."
            emptyDescription="Clear filters or perform an action that writes an audit event."
            mobileTitle={(log) => log.action}
            mobileMeta={(log) => `${log.actor} · ${log.module} · ${formatDateTime(log.created_at)}`}
            columns={[
              { key: "action", header: "Action", render: (log) => <span className="font-semibold text-slate-950">{log.action}</span> },
              { key: "module", header: "Module", render: (log) => log.module },
              { key: "object", header: "Object", render: (log) => `${log.object_type}${log.object_id ? ` #${log.object_id}` : ""}` },
              { key: "actor", header: "Actor", render: (log) => log.actor },
              { key: "created", header: "Created", render: (log) => formatDateTime(log.created_at) },
            ]}
          />
        </div>
      </section>
    </div>
  );
}
