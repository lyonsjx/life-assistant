import { useEffect, useMemo, useState } from "react";
import { friendlyErrorMessage } from "./errorHandling";
import type { FormEvent, ReactNode } from "react";
import { Archive, CheckCircle2, Loader2, RotateCw, ShieldCheck, ToggleLeft, ToggleRight } from "lucide-react";

import {
  addAllowedOrigin,
  changePassword,
  clearDemoData,
  completeOnboarding,
  completeOnboardingStep,
  createScheduleAnchor,
  deleteAllowedOrigin,
  exportSettings,
  generateScheduleAnchorTemplates,
  getAllowedOrigins,
  getAuthSessions,
  getAuthStatus,
  getBackupSettings,
  getCategoryLoadLimits,
  getCoreHealth,
  getDataSummary,
  getEnergyProfiles,
  getFeatureFlags,
  getFitnessSettings,
  getLocalNetworkSettings,
  getLoginAttempts,
  getModuleSettings,
  getOnboarding,
  getSetupChecks,
  getScheduleAnchors,
  getUserProfile,
  resetOnboarding,
  reauth,
  revokeAuthSession,
  revokeOtherAuthSessions,
  runDatabaseBackup,
  runFullBackup,
  runSetupChecks,
  seedDemoData,
  seedAllSettingsDefaults,
  seedScheduleAnchors,
  skipOnboardingStep,
  startOnboarding,
  updateFeatureFlag,
  updateFitnessSettings,
  updateLocalNetworkSettings,
  updateModuleSetting,
  updateUserProfile,
} from "./api";
import { FormField, fieldDescribedBy } from "./components/forms";
import { Button, ErrorState, LoadingState, PageHeader, RetryButton, useConfirmDialog } from "./components/ui";
import type {
  BackupSettings,
  AllowedOrigin,
  AuthSession,
  AuthStatus,
  DataSummary,
  DemoDataResult,
  EnergyProfile,
  FeatureFlag,
  FitnessSettings,
  ModuleSetting,
  OnboardingPayload,
  ScheduleAnchor,
  SetupStatusSummary,
  CategoryLoadLimit,
  SystemHealthDetail,
  LocalNetworkSettings,
  LoginAttempt,
  UserProfile,
} from "./types";

export type SettingsView =
  | "dashboard"
  | "onboarding"
  | "profile"
  | "modules"
  | "planner"
  | "anchors"
  | "energy"
  | "load"
  | "calendar"
  | "finance"
  | "meals"
  | "housework"
  | "fitness"
  | "reminders"
  | "assistant"
  | "security"
  | "backups"
  | "privacy"
  | "system"
  | "flags";

type Props = {
  onModulesChange?: (modules: ModuleSetting[]) => void;
  openSystem?: () => void;
  openCalendar?: () => void;
  onDemoDataChange?: () => void | Promise<void>;
  initialTab?: SettingsView;
};

const tabs: { key: SettingsView; label: string }[] = [
  { key: "dashboard", label: "Dashboard" },
  { key: "onboarding", label: "First-Run Setup" },
  { key: "profile", label: "Profile" },
  { key: "modules", label: "Modules" },
  { key: "planner", label: "Planner" },
  { key: "anchors", label: "Schedule Anchors" },
  { key: "energy", label: "Energy Profile" },
  { key: "load", label: "Load Limits" },
  { key: "calendar", label: "Google Calendar" },
  { key: "finance", label: "Finance" },
  { key: "meals", label: "Meals" },
  { key: "housework", label: "Housework" },
  { key: "fitness", label: "Fitness" },
  { key: "reminders", label: "Reminders" },
  { key: "assistant", label: "Assistant" },
  { key: "security", label: "Security" },
  { key: "backups", label: "Backups" },
  { key: "privacy", label: "Data & Privacy" },
  { key: "system", label: "System" },
  { key: "flags", label: "Feature Flags" },
];

type SettingsCategoryKey = "profile_preferences" | "modules" | "integrations" | "notifications" | "advanced";

const settingsCategoryStorageKey = "lifeAssistant.settings.selectedCategory";

const settingsCategories: { key: SettingsCategoryKey; label: string; description: string; keys: SettingsView[] }[] = [
  {
    key: "profile_preferences",
    label: "Profile & preferences",
    description: "Profile, first-run setup, planner defaults, schedule anchors, energy, and load preferences.",
    keys: ["dashboard", "onboarding", "profile", "planner", "anchors", "energy", "load"],
  },
  {
    key: "modules",
    label: "Modules",
    description: "Enable modules and tune module-level settings for meals, housework, fitness, and assistant.",
    keys: ["modules", "meals", "housework", "fitness", "assistant"],
  },
  {
    key: "integrations",
    label: "Integrations",
    description: "External connections and import sources.",
    keys: ["calendar", "finance"],
  },
  {
    key: "notifications",
    label: "Notifications",
    description: "Reminder timing, hygiene, and notification rules.",
    keys: ["reminders"],
  },
  {
    key: "advanced",
    label: "Advanced",
    description: "Security, backups, privacy export, system diagnostics, feature flags, and demo data.",
    keys: ["security", "backups", "privacy", "system", "flags"],
  },
];

const tabLabelByKey = new Map(tabs.map((tab) => [tab.key, tab.label]));
const categoryByKey = new Map(settingsCategories.map((category) => [category.key, category]));
const categoryByTab = new Map(settingsCategories.flatMap((category) => category.keys.map((key) => [key, category] as const)));

const moduleDescriptions: Record<string, string> = {
  planner: "Automatic schedule placement, time blocks, schedule notes, and requests.",
  tasks: "Tasks, inbox, habits, actions, and review queue basics.",
  reminders: "Local in-app reminders, snooze, digests, and reminder rules.",
  calendar: "Google Calendar display sync plus optional import of external events into Planner.",
  meals: "Recipes, meal plans, grocery lists, pantry, shopping, and meal prep.",
  housework: "Rooms, cleaning jobs, supplies, and local photo storage.",
  finance: "Manual finance tracking, bills, budgets, and local file imports.",
  fitness: "Running, lifting, activity logs, plans, and progress.",
  backups: "Local backups, exports, restore safety, and migration backups.",
};

function badgeClass(value: string) {
  if (["complete", "completed", "connected", "ok"].includes(value)) return "bg-emerald-50 text-emerald-700 ring-emerald-200";
  if (["missing", "failed", "important", "disabled"].includes(value)) return "bg-rose-50 text-rose-700 ring-rose-200";
  if (["partial", "warning", "in_progress", "recommended", "pending"].includes(value)) return "bg-amber-50 text-amber-700 ring-amber-200";
  return "bg-stone-50 text-stone-700 ring-stone-200";
}

function formatDateTime(value: string | null | undefined) {
  if (!value) return "Not yet";
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }).format(new Date(value));
}

function timeValue(value: string) {
  return value.length >= 5 ? value.slice(0, 5) : value;
}

function isSettingsCategoryKey(value: string | null): value is SettingsCategoryKey {
  return Boolean(value && categoryByKey.has(value as SettingsCategoryKey));
}

function categoryForTab(tab: SettingsView): SettingsCategoryKey {
  return categoryByTab.get(tab)?.key ?? "profile_preferences";
}

function firstTabForCategory(categoryKey: SettingsCategoryKey): SettingsView {
  return categoryByKey.get(categoryKey)?.keys[0] ?? "dashboard";
}

function optionalNumber(value: string) {
  return value.trim() === "" ? null : Number(value);
}

function initialCategoryForTab(initialTab: SettingsView): SettingsCategoryKey {
  if (initialTab !== "dashboard") return categoryForTab(initialTab);
  const stored = window.localStorage.getItem(settingsCategoryStorageKey);
  return isSettingsCategoryKey(stored) ? stored : "profile_preferences";
}

function initialActiveTabForCategory(initialTab: SettingsView, categoryKey: SettingsCategoryKey): SettingsView {
  if (initialTab !== "dashboard") return initialTab;
  return categoryKey === "profile_preferences" ? "dashboard" : firstTabForCategory(categoryKey);
}

export default function SettingsSection({ onModulesChange, openSystem, openCalendar, onDemoDataChange, initialTab = "dashboard" }: Props) {
  const { confirm, confirmationDialog } = useConfirmDialog();
  const [activeCategory, setActiveCategory] = useState<SettingsCategoryKey>(() => initialCategoryForTab(initialTab));
  const [activeTab, setActiveTab] = useState<SettingsView>(() => initialActiveTabForCategory(initialTab, initialCategoryForTab(initialTab)));
  const [settingsSearch, setSettingsSearch] = useState("");
  const [setup, setSetup] = useState<SetupStatusSummary | null>(null);
  const [onboarding, setOnboarding] = useState<OnboardingPayload | null>(null);
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [modules, setModules] = useState<ModuleSetting[]>([]);
  const [anchors, setAnchors] = useState<ScheduleAnchor[]>([]);
  const [energy, setEnergy] = useState<EnergyProfile[]>([]);
  const [loadLimits, setLoadLimits] = useState<CategoryLoadLimit[]>([]);
  const [backupSettings, setBackupSettings] = useState<BackupSettings | null>(null);
  const [dataSummary, setDataSummary] = useState<DataSummary | null>(null);
  const [health, setHealth] = useState<SystemHealthDetail | null>(null);
  const [flags, setFlags] = useState<FeatureFlag[]>([]);
  const [fitnessSettings, setFitnessSettings] = useState<FitnessSettings | null>(null);
  const [authStatus, setAuthStatus] = useState<AuthStatus | null>(null);
  const [authSessions, setAuthSessions] = useState<AuthSession[]>([]);
  const [loginAttempts, setLoginAttempts] = useState<LoginAttempt[]>([]);
  const [localNetwork, setLocalNetwork] = useState<LocalNetworkSettings | null>(null);
  const [allowedOrigins, setAllowedOrigins] = useState<AllowedOrigin[]>([]);
  const [profileForm, setProfileForm] = useState({
    display_name: "",
    timezone: "America/Toronto",
    default_week_start_day: "0",
    preferred_units_distance: "mi",
    preferred_units_weight: "lb",
    preferred_currency: "CAD",
    calories_target: "",
    protein_target_g: "",
    carbs_target_g: "",
    fat_target_g: "",
  });
  const [anchorForm, setAnchorForm] = useState({ title: "", anchor_type: "work", day_of_week: "0", start_time: "09:00", end_time: "17:00", recurrence_rule: "weekly", rigidity: "fixed", notes: "" });
  const [passwordForm, setPasswordForm] = useState({ current_password: "", new_password: "", reauth_password: "" });
  const [originForm, setOriginForm] = useState({ origin: "", description: "" });
  const [isLoading, setIsLoading] = useState(true);
  const [activeJob, setActiveJob] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [demoResult, setDemoResult] = useState<DemoDataResult | null>(null);

  useEffect(() => {
    const nextCategory = initialCategoryForTab(initialTab);
    setActiveCategory(nextCategory);
    setActiveTab(initialActiveTabForCategory(initialTab, nextCategory));
  }, [initialTab]);
  const [error, setError] = useState<string | null>(null);

  const currentStep = useMemo(() => onboarding?.steps.find((step) => step.step_key === onboarding.state.current_step) ?? onboarding?.steps.find((step) => step.status === "pending") ?? null, [onboarding]);
  const activeCategoryConfig = categoryByKey.get(activeCategory) ?? settingsCategories[0];
  const normalizedSettingsSearch = settingsSearch.trim().toLowerCase();
  const filteredSettingsTabs = useMemo(
    () =>
      normalizedSettingsSearch
        ? tabs.filter((tab) => {
            const category = categoryByTab.get(tab.key);
            return `${tab.label} ${tab.key} ${category?.label ?? ""} ${category?.description ?? ""}`.toLowerCase().includes(normalizedSettingsSearch);
          })
        : [],
    [normalizedSettingsSearch],
  );

  function handleSelectCategory(categoryKey: SettingsCategoryKey) {
    setActiveCategory(categoryKey);
    window.localStorage.setItem(settingsCategoryStorageKey, categoryKey);
    const category = categoryByKey.get(categoryKey);
    if (category && !category.keys.includes(activeTab)) {
      setActiveTab(category.keys[0]);
    }
  }

  function handleSelectTab(tab: SettingsView) {
    const categoryKey = categoryForTab(tab);
    setActiveCategory(categoryKey);
    window.localStorage.setItem(settingsCategoryStorageKey, categoryKey);
    setActiveTab(tab);
  }

  async function loadSettings() {
    setIsLoading(true);
    setError(null);
    try {
      const [setupSummary, onboardingPayload, userProfile, moduleRows, anchorRows, energyRows, loadRows, backupConfig, data, healthSummary, featureFlags, fitnessConfig, authInfo, sessions, attempts, networkSettings, origins] = await Promise.all([
        getSetupChecks(),
        getOnboarding(),
        getUserProfile(),
        getModuleSettings(),
        getScheduleAnchors(),
        getEnergyProfiles(),
        getCategoryLoadLimits(),
        getBackupSettings(),
        getDataSummary(),
        getCoreHealth(),
        getFeatureFlags(),
        getFitnessSettings().catch(() => null),
        getAuthStatus(),
        getAuthSessions().catch(() => []),
        getLoginAttempts().catch(() => []),
        getLocalNetworkSettings().catch(() => null),
        getAllowedOrigins().catch(() => []),
      ]);
      setSetup(setupSummary);
      setOnboarding(onboardingPayload);
      setProfile(userProfile);
      setModules(moduleRows);
      setAnchors(anchorRows);
      setEnergy(energyRows);
      setLoadLimits(loadRows);
      setBackupSettings(backupConfig);
      setDataSummary(data);
      setHealth(healthSummary);
      setFlags(featureFlags);
      setFitnessSettings(fitnessConfig);
      setAuthStatus(authInfo);
      setAuthSessions(sessions);
      setLoginAttempts(attempts);
      setLocalNetwork(networkSettings);
      setAllowedOrigins(origins);
      setProfileForm({
        display_name: userProfile.display_name ?? "",
        timezone: userProfile.timezone,
        default_week_start_day: String(userProfile.default_week_start_day),
        preferred_units_distance: userProfile.preferred_units_distance,
        preferred_units_weight: userProfile.preferred_units_weight,
        preferred_currency: userProfile.preferred_currency,
        calories_target: userProfile.calories_target == null ? "" : String(userProfile.calories_target),
        protein_target_g: userProfile.protein_target_g == null ? "" : String(userProfile.protein_target_g),
        carbs_target_g: userProfile.carbs_target_g == null ? "" : String(userProfile.carbs_target_g),
        fat_target_g: userProfile.fat_target_g == null ? "" : String(userProfile.fat_target_g),
      });
      onModulesChange?.(moduleRows);
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to load settings"));
    } finally {
      setIsLoading(false);
    }
  }

  useEffect(() => {
    void loadSettings();
  }, []);

  async function withJob(job: string, action: () => Promise<void>) {
    setActiveJob(job);
    setError(null);
    setMessage(null);
    try {
      await action();
    } catch (caught) {
      setError(friendlyErrorMessage(caught, "Unable to save settings"));
    } finally {
      setActiveJob(null);
    }
  }

  async function handleRunChecks() {
    await withJob("checks", async () => {
      const result = await runSetupChecks();
      setSetup(result);
      setMessage("Setup checks completed.");
    });
  }

  async function handleSeedDefaults() {
    await withJob("seed", async () => {
      await seedAllSettingsDefaults();
      setMessage("Default settings and module seed data verified.");
      await loadSettings();
    });
  }

  async function handleLoadDemoDayOfLife() {
    const confirmed = await confirm({
      title: "Load demo day-of-life?",
      description: "This adds fake demo-marked records across Today, Planner, habits, reminders, meals, finance, fitness, insights, and housework. It is local-only and will not overwrite personal records.",
      confirmLabel: "Load demo data",
    });
    if (!confirmed) return;
    await withJob("demo-seed", async () => {
      const result = await seedDemoData(true);
      setDemoResult(result);
      setMessage(result.message || "Demo day-of-life loaded.");
      await loadSettings();
      await onDemoDataChange?.();
    });
  }

  async function handleClearDemoDayOfLife() {
    const confirmed = await confirm({
      title: "Clear demo day-of-life?",
      description: "Only records marked with [Demo] or demo-mode metadata will be removed. Real personal records are left alone.",
      confirmLabel: "Clear demo data",
      destructive: true,
    });
    if (!confirmed) return;
    await withJob("demo-clear", async () => {
      const result = await clearDemoData(true);
      setDemoResult(result);
      setMessage(result.message || "Demo data cleared.");
      await loadSettings();
      await onDemoDataChange?.();
    });
  }

  async function handleProfileSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await withJob("profile", async () => {
      const updated = await updateUserProfile({
        display_name: profileForm.display_name || null,
        timezone: profileForm.timezone,
        default_week_start_day: Number(profileForm.default_week_start_day),
        preferred_units_distance: profileForm.preferred_units_distance,
        preferred_units_weight: profileForm.preferred_units_weight,
        preferred_currency: profileForm.preferred_currency,
        calories_target: optionalNumber(profileForm.calories_target),
        protein_target_g: optionalNumber(profileForm.protein_target_g),
        carbs_target_g: optionalNumber(profileForm.carbs_target_g),
        fat_target_g: optionalNumber(profileForm.fat_target_g),
      });
      setProfile(updated);
      setMessage("Profile saved.");
      await loadSettings();
    });
  }

  async function handleToggleModule(module: ModuleSetting) {
    await withJob(`module-${module.module_key}`, async () => {
      const updated = await updateModuleSetting(module.module_key, { enabled: !module.enabled });
      const next = modules.map((item) => (item.id === updated.id ? updated : item));
      setModules(next);
      onModulesChange?.(next);
      setMessage(`${updated.module_key.replace("_", " ")} is now ${updated.enabled ? "enabled" : "hidden from navigation"}. Existing data was not deleted.`);
      await loadSettings();
    });
  }

  async function handleToggleFlag(flag: FeatureFlag) {
    await withJob(`flag-${flag.id}`, async () => {
      const updated = await updateFeatureFlag(flag.id, { enabled: !flag.enabled });
      setFlags((current) => current.map((item) => (item.id === updated.id ? updated : item)));
      setMessage(`${updated.key} is now ${updated.enabled ? "enabled" : "disabled"}.`);
    });
  }

  async function handleFitnessTimerSetting(key: "rest_timer_enabled" | "rest_timer_audio_enabled", enabled: boolean) {
    await withJob(`fitness-${key}`, async () => {
      const updated = await updateFitnessSettings({ [key]: enabled });
      setFitnessSettings(updated);
      setMessage("Fitness timer settings saved.");
    });
  }

  async function handleFitnessProgramAnchorDate(value: string) {
    await withJob("fitness-program-anchor-date", async () => {
      const updated = await updateFitnessSettings({ program_anchor_date: value || null });
      setFitnessSettings(updated);
      setMessage(value ? "Program start date saved." : "Program start date cleared.");
    });
  }

  async function handleReauth(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await withJob("reauth", async () => {
      await reauth(passwordForm.reauth_password);
      setPasswordForm((current) => ({ ...current, reauth_password: "" }));
      setMessage("Recent authentication refreshed for sensitive settings.");
      await loadSettings();
    });
  }

  async function handlePasswordChange(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await withJob("password", async () => {
      await changePassword({ current_password: passwordForm.current_password, new_password: passwordForm.new_password });
      setPasswordForm({ current_password: "", new_password: "", reauth_password: "" });
      setMessage("Password changed. Other sessions were revoked.");
      await loadSettings();
    });
  }

  async function handleToggleLocalNetwork(enabled: boolean) {
    if (enabled) {
      const confirmed = await confirm({
        title: "Enable local network access?",
        description: "Only enable this on a trusted network. This does not open firewall ports or make the app public, but it does allow other devices on the network to reach the backend when it is bound to the LAN.",
        confirmLabel: "Enable LAN access",
      });
      if (!confirmed) return;
    }
    await withJob("local-network", async () => {
      const updated = await updateLocalNetworkSettings({ local_network_access_enabled: enabled });
      setLocalNetwork(updated);
      setMessage(enabled ? "Local network access setting enabled. Start uvicorn with --host 0.0.0.0 only on a trusted network." : "Local network access disabled.");
    });
  }

  async function handleAddOrigin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await withJob("origin", async () => {
      await addAllowedOrigin({ origin: originForm.origin, description: originForm.description || null, enabled: true });
      setOriginForm({ origin: "", description: "" });
      setAllowedOrigins(await getAllowedOrigins());
      setMessage("Allowed origin saved.");
    });
  }

  async function handleAnchorSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await withJob("anchor", async () => {
      await createScheduleAnchor({
        title: anchorForm.title,
        anchor_type: anchorForm.anchor_type,
        day_of_week: anchorForm.day_of_week === "" ? null : Number(anchorForm.day_of_week),
        start_time: `${anchorForm.start_time}:00`,
        end_time: `${anchorForm.end_time}:00`,
        recurrence_rule: anchorForm.recurrence_rule,
        rigidity: anchorForm.rigidity,
        active: true,
        notes: anchorForm.notes || null,
      });
      setAnchorForm((current) => ({ ...current, title: "", notes: "" }));
      setAnchors(await getScheduleAnchors());
      setMessage("Schedule anchor added.");
    });
  }

  async function handleOnboardingAction(action: "start" | "complete-step" | "skip-step" | "complete" | "reset") {
    if (action === "reset") {
      const confirmed = await confirm({
        title: "Reset onboarding progress?",
        description: "This resets setup progress and step statuses only. It does not delete module data, settings, recipes, finance data, calendar data, or backups.",
        confirmLabel: "Reset progress",
        destructive: true,
      });
      if (!confirmed) return;
    }
    await withJob(`onboarding-${action}`, async () => {
      if (action === "start") await startOnboarding();
      if (action === "complete-step" && currentStep) await completeOnboardingStep({ step_key: currentStep.step_key });
      if (action === "skip-step" && currentStep) await skipOnboardingStep({ step_key: currentStep.step_key });
      if (action === "complete") await completeOnboarding();
      if (action === "reset") await resetOnboarding();
      setOnboarding(await getOnboarding());
      setSetup(await getSetupChecks());
      setMessage(
        action === "reset"
          ? "Onboarding progress reset. Your app data was not deleted."
          : action === "complete"
            ? "Onboarding marked complete."
            : action === "skip-step"
              ? "Optional setup step skipped."
              : action === "complete-step"
                ? "Setup step marked complete."
                : "Onboarding started.",
      );
    });
  }

  return (
    <div className="grid gap-6">
      {confirmationDialog}
      {error ? <ErrorState title="Settings could not refresh" message={error} actions={<RetryButton onRetry={() => void loadSettings()} isLoading={isLoading} />} /> : null}
      {message ? <div className="rounded-md border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{message}</div> : null}
      {isLoading ? <LoadingState label="Loading settings and setup status" /> : null}

      <PageHeader
        eyebrow="Configuration"
        title="Settings"
        description={`${setup?.completion_percentage ?? 0}% setup complete`}
        primaryActions={
          <>
            <Button onClick={() => void loadSettings()} icon={isLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : <RotateCw className="h-4 w-4" />}>
              Refresh
            </Button>
            <Button variant="primary" onClick={() => void handleRunChecks()} disabled={activeJob !== null} icon={activeJob === "checks" ? <Loader2 className="h-4 w-4 animate-spin" /> : <ShieldCheck className="h-4 w-4" />}>
              Run Setup Checks
            </Button>
          </>
        }
      >
        <nav aria-label="Settings sections" className="mt-4 grid gap-3 rounded-lg border border-stone-200 bg-white p-3">
          <FormField id="settings-search" label="Search settings" helperText="Find a settings page by name. Results show the category where each page lives.">
            <input
              id="settings-search"
              type="search"
              value={settingsSearch}
              onChange={(event) => setSettingsSearch(event.target.value)}
              placeholder="Search settings, e.g. Calendar"
              aria-describedby={fieldDescribedBy("settings-search", "Find a settings page by name. Results show the category where each page lives.")}
              className="min-h-11 w-full rounded-md border border-stone-300 px-3 py-2 text-sm focus:border-cyan-700 focus:outline-none focus:ring-2 focus:ring-cyan-700"
            />
          </FormField>

          {normalizedSettingsSearch ? (
            <div className="grid gap-2" aria-label="Settings search results">
              {filteredSettingsTabs.length ? (
                filteredSettingsTabs.map((tab) => {
                  const category = categoryByTab.get(tab.key);
                  return (
                    <button
                      key={tab.key}
                      type="button"
                      className={`flex min-h-11 items-center justify-between gap-3 rounded-md px-3 py-2 text-left text-sm font-semibold ring-1 transition ${activeTab === tab.key ? "bg-cyan-800 text-white ring-cyan-800" : "bg-stone-50 text-slate-700 ring-stone-200 hover:ring-cyan-700"}`}
                      onClick={() => handleSelectTab(tab.key)}
                    >
                      <span>{tab.label}</span>
                      <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${activeTab === tab.key ? "bg-white/20 text-white" : "bg-white text-stone-500 ring-1 ring-stone-200"}`}>
                        {category?.label ?? "Settings"}
                      </span>
                    </button>
                  );
                })
              ) : (
                <p className="rounded-md bg-stone-50 px-3 py-3 text-sm text-stone-600">No settings pages match “{settingsSearch}”.</p>
              )}
            </div>
          ) : (
            <>
              <div className="hidden flex-wrap gap-2 md:flex" aria-label="Settings categories">
                {settingsCategories.map((category) => (
                  <button
                    key={category.key}
                    type="button"
                    className={`min-h-11 rounded-md px-3 py-2 text-sm font-semibold transition ${activeCategory === category.key ? "bg-cyan-800 text-white" : "bg-stone-50 text-slate-700 ring-1 ring-stone-200 hover:ring-cyan-700"}`}
                    onClick={() => handleSelectCategory(category.key)}
                  >
                    {category.label}
                  </button>
                ))}
              </div>

              <div className="md:hidden">
                <label htmlFor="settings-category-select" className="text-sm font-semibold text-slate-800">
                  Settings category
                </label>
                <select
                  id="settings-category-select"
                  value={activeCategory}
                  onChange={(event) => handleSelectCategory(event.target.value as SettingsCategoryKey)}
                  className="mt-2 min-h-11 w-full rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-800 focus:border-cyan-700 focus:outline-none focus:ring-2 focus:ring-cyan-700"
                >
                  {settingsCategories.map((category) => (
                    <option key={category.key} value={category.key}>
                      {category.label}
                    </option>
                  ))}
                </select>
              </div>

              <div className="rounded-md bg-stone-50 p-3">
                <div className="flex flex-col gap-1">
                  <p className="text-xs font-semibold uppercase tracking-wide text-stone-500">{activeCategoryConfig.label}</p>
                  <p className="text-sm text-stone-600">{activeCategoryConfig.description}</p>
                </div>
                <div className="mt-3 grid gap-2 sm:flex sm:flex-wrap">
                  {activeCategoryConfig.keys.map((key) => (
                    <button
                      key={key}
                      type="button"
                      className={`min-h-11 rounded-md px-3 py-2 text-left text-sm font-semibold transition ${activeTab === key ? "bg-cyan-800 text-white" : "bg-white text-slate-700 ring-1 ring-stone-200 hover:ring-cyan-700"}`}
                      onClick={() => handleSelectTab(key)}
                    >
                      {tabLabelByKey.get(key) ?? key}
                    </button>
                  ))}
                </div>

                {activeCategory === "advanced" ? (
                  <div className="mt-4 rounded-lg border border-cyan-100 bg-white p-4">
                    <div className="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
                      <div>
                        <h3 className="font-semibold text-slate-950">Demo data</h3>
                        <p className="mt-1 text-sm text-stone-600">
                          Load one coherent fake day so a fresh local app feels alive across Today, Planner, meals, finance, fitness, habits, and reminders.
                        </p>
                      </div>
                      <div className="flex shrink-0 flex-wrap gap-2">
                        <Button
                          onClick={() => void handleLoadDemoDayOfLife()}
                          disabled={activeJob !== null}
                          icon={activeJob === "demo-seed" ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <CheckCircle2 className="h-4 w-4" aria-hidden="true" />}
                        >
                          Load demo day-of-life
                        </Button>
                        <Button
                          variant="destructive"
                          onClick={() => void handleClearDemoDayOfLife()}
                          disabled={activeJob !== null}
                          icon={activeJob === "demo-clear" ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : <Archive className="h-4 w-4" aria-hidden="true" />}
                        >
                          Clear demo data
                        </Button>
                      </div>
                    </div>
                    {demoResult ? (
                      <div className="mt-3 rounded-md border border-stone-200 bg-stone-50 p-3 text-sm">
                        <p className="font-semibold text-slate-900">{demoResult.message}</p>
                        {Object.keys(demoResult.created).length ? (
                          <p className="mt-2 text-stone-600">Loaded: {Object.entries(demoResult.created).map(([key, value]) => `${key.replace(/_/g, " ")} ${value}`).join(", ")}</p>
                        ) : null}
                        {Object.keys(demoResult.deleted).length ? (
                          <p className="mt-2 text-stone-600">Cleared: {Object.entries(demoResult.deleted).map(([key, value]) => `${key.replace(/_/g, " ")} ${value}`).join(", ")}</p>
                        ) : null}
                      </div>
                    ) : null}
                  </div>
                ) : null}
              </div>
            </>
          )}
        </nav>
      </PageHeader>

      {activeTab === "dashboard" ? (
        <section className="grid gap-6 lg:grid-cols-[1fr_360px]">
          <div className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
            <h2 className="text-xl font-semibold">Setup Status</h2>
            <div className="mt-4 grid gap-3 md:grid-cols-3">
              <div className="rounded-lg border border-stone-200 bg-stone-50 p-3">
                <p className="text-sm text-stone-500">Onboarding</p>
                <p className="mt-1 font-semibold">{setup?.onboarding.status ?? "not started"}</p>
              </div>
              <div className="rounded-lg border border-stone-200 bg-stone-50 p-3">
                <p className="text-sm text-stone-500">Required steps</p>
                <p className="mt-1 font-semibold">{setup?.required_steps_completed ? "Complete" : "Needs attention"}</p>
              </div>
              <div className="rounded-lg border border-stone-200 bg-stone-50 p-3">
                <p className="text-sm text-stone-500">Last backup</p>
                <p className="mt-1 font-semibold">{formatDateTime(health?.last_successful_backup?.finished_at)}</p>
              </div>
            </div>
            <div className="mt-4 grid gap-3">
              {[...(setup?.missing_items ?? []), ...(setup?.recommended_actions ?? [])].slice(0, 8).map((item) => (
                <article key={item.key} className="rounded-lg border border-stone-200 bg-stone-50 p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="font-semibold text-slate-950">{item.title}</p>
                    <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ${badgeClass(item.severity)}`}>{item.severity}</span>
                  </div>
                  {item.details ? <p className="mt-1 text-sm text-stone-600">{item.details}</p> : null}
                </article>
              ))}
            </div>
          </div>
          <div className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
            <h2 className="text-xl font-semibold">Quick Setup</h2>
            <div className="mt-4 grid gap-2">
              <button type="button" className="rounded-md bg-cyan-800 px-3 py-2 text-sm font-semibold text-white hover:bg-cyan-900" onClick={() => setActiveTab("onboarding")}>Continue Setup</button>
              <button type="button" className="rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 hover:border-cyan-700" onClick={() => void handleSeedDefaults()} disabled={activeJob !== null}>Seed Defaults</button>
              <button type="button" className="rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 hover:border-cyan-700" onClick={() => void withJob("backup", async () => { await runFullBackup({ backup_type: "full" }); setMessage("Full backup complete."); await loadSettings(); })}>Run Full Backup</button>
              <button type="button" className="rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700 hover:border-cyan-700" onClick={openSystem}>Open System Page</button>
            </div>
          </div>
        </section>
      ) : null}

      {activeTab === "onboarding" ? (
        <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <h2 className="text-xl font-semibold">First-Run Setup</h2>
              <p className="mt-1 text-sm text-stone-500">Current step: {currentStep?.title ?? "Finish"}</p>
            </div>
            <div className="flex flex-wrap gap-2">
              <button type="button" className="rounded-md bg-cyan-800 px-3 py-2 text-sm font-semibold text-white" onClick={() => void handleOnboardingAction("start")}>Start</button>
              <button type="button" className="rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm font-semibold text-emerald-800" onClick={() => void handleOnboardingAction("complete-step")} disabled={!currentStep}>Complete Step</button>
              <button type="button" className="rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700" onClick={() => void handleOnboardingAction("skip-step")} disabled={!currentStep || currentStep.required}>Skip</button>
              <button type="button" className="rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700" onClick={() => void handleOnboardingAction("complete")}>Finish</button>
              <button type="button" className="rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-sm font-semibold text-rose-800" onClick={() => void handleOnboardingAction("reset")}>Reset Progress</button>
            </div>
          </div>
          <div className="mt-5 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            {onboarding?.steps.map((step) => (
              <article key={step.step_key} className="rounded-lg border border-stone-200 bg-stone-50 p-3">
                <div className="flex items-center justify-between gap-2">
                  <p className="font-semibold text-slate-950">{step.title}</p>
                  <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ${badgeClass(step.status)}`}>{step.status}</span>
                </div>
                <p className="mt-1 text-xs text-stone-500">{step.required ? "Required" : "Optional"}</p>
              </article>
            ))}
          </div>
        </section>
      ) : null}

      {activeTab === "profile" ? (
        <form onSubmit={handleProfileSubmit} className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
          <h2 className="text-xl font-semibold">Profile</h2>
          <div className="mt-4 grid gap-3 md:grid-cols-2">
            <label className="grid gap-1 text-sm font-semibold text-slate-700">Display name<input className="rounded-md border border-stone-300 px-3 py-2 font-normal" value={profileForm.display_name} onChange={(event) => setProfileForm((current) => ({ ...current, display_name: event.target.value }))} /></label>
            <label className="grid gap-1 text-sm font-semibold text-slate-700">Timezone<input className="rounded-md border border-stone-300 px-3 py-2 font-normal" value={profileForm.timezone} onChange={(event) => setProfileForm((current) => ({ ...current, timezone: event.target.value }))} /></label>
            <label className="grid gap-1 text-sm font-semibold text-slate-700">Week starts<select className="rounded-md border border-stone-300 px-3 py-2 font-normal" value={profileForm.default_week_start_day} onChange={(event) => setProfileForm((current) => ({ ...current, default_week_start_day: event.target.value }))}><option value="0">Monday</option><option value="6">Sunday</option></select></label>
            <label className="grid gap-1 text-sm font-semibold text-slate-700">Distance unit<select className="rounded-md border border-stone-300 px-3 py-2 font-normal" value={profileForm.preferred_units_distance} onChange={(event) => setProfileForm((current) => ({ ...current, preferred_units_distance: event.target.value }))}><option value="mi">Miles</option><option value="km">Kilometers</option></select></label>
            <label className="grid gap-1 text-sm font-semibold text-slate-700">Weight unit<select className="rounded-md border border-stone-300 px-3 py-2 font-normal" value={profileForm.preferred_units_weight} onChange={(event) => setProfileForm((current) => ({ ...current, preferred_units_weight: event.target.value }))}><option value="lb">Pounds</option><option value="kg">Kilograms</option></select></label>
            <label className="grid gap-1 text-sm font-semibold text-slate-700">Currency<input className="rounded-md border border-stone-300 px-3 py-2 font-normal" value={profileForm.preferred_currency} onChange={(event) => setProfileForm((current) => ({ ...current, preferred_currency: event.target.value.toUpperCase() }))} /></label>
          </div>
          <div className="mt-5 rounded-lg border border-stone-200 bg-stone-50 p-4">
            <h3 className="text-sm font-semibold text-slate-900">Nutrition targets</h3>
            <p className="mt-1 text-sm text-stone-600">Meals uses these daily targets to show whether a weekly plan is on track.</p>
            <div className="mt-3 grid gap-3 md:grid-cols-4">
              <label className="grid gap-1 text-sm font-semibold text-slate-700">Calories<input className="rounded-md border border-stone-300 px-3 py-2 font-normal" type="number" min="0" step="1" value={profileForm.calories_target} onChange={(event) => setProfileForm((current) => ({ ...current, calories_target: event.target.value }))} /></label>
              <label className="grid gap-1 text-sm font-semibold text-slate-700">Protein grams<input className="rounded-md border border-stone-300 px-3 py-2 font-normal" type="number" min="0" step="1" value={profileForm.protein_target_g} onChange={(event) => setProfileForm((current) => ({ ...current, protein_target_g: event.target.value }))} /></label>
              <label className="grid gap-1 text-sm font-semibold text-slate-700">Carbs grams<input className="rounded-md border border-stone-300 px-3 py-2 font-normal" type="number" min="0" step="1" value={profileForm.carbs_target_g} onChange={(event) => setProfileForm((current) => ({ ...current, carbs_target_g: event.target.value }))} /></label>
              <label className="grid gap-1 text-sm font-semibold text-slate-700">Fat grams<input className="rounded-md border border-stone-300 px-3 py-2 font-normal" type="number" min="0" step="1" value={profileForm.fat_target_g} onChange={(event) => setProfileForm((current) => ({ ...current, fat_target_g: event.target.value }))} /></label>
            </div>
          </div>
          <button type="submit" className="mt-4 inline-flex min-h-10 items-center gap-2 rounded-md bg-cyan-800 px-3 py-2 text-sm font-semibold text-white" disabled={activeJob === "profile"}>{activeJob === "profile" ? <Loader2 className="h-4 w-4 animate-spin" /> : <CheckCircle2 className="h-4 w-4" />} Save Profile</button>
        </form>
      ) : null}

      {activeTab === "modules" ? (
        <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
          <h2 className="text-xl font-semibold">Modules</h2>
          <div className="mt-4 grid gap-3 md:grid-cols-2">
            {modules.map((module) => (
              <button key={module.id} type="button" className="flex min-h-24 items-center justify-between gap-3 rounded-lg border border-stone-200 bg-stone-50 p-4 text-left hover:border-cyan-700" onClick={() => void handleToggleModule(module)}>
                <span>
                  <span className="block font-semibold capitalize text-slate-950">{module.module_key.replace("_", " ")}</span>
                  <span className="mt-1 block text-sm text-stone-600">{moduleDescriptions[module.module_key] ?? module.setup_notes}</span>
                  <span className={`mt-2 inline-flex rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ${badgeClass(module.setup_status)}`}>{module.setup_status}</span>
                </span>
                {module.enabled ? <ToggleRight className="h-7 w-7 text-cyan-800" /> : <ToggleLeft className="h-7 w-7 text-stone-400" />}
              </button>
            ))}
          </div>
        </section>
      ) : null}

      {activeTab === "anchors" ? (
        <section className="grid gap-6 lg:grid-cols-[340px_1fr]">
          <form onSubmit={handleAnchorSubmit} className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
            <h2 className="text-xl font-semibold">Add Anchor</h2>
            <div className="mt-4 grid gap-3">
              <FormField id="settings-anchor-title" label="Anchor title" required helperText="Examples: Sleep, Work shift, Commute, Class.">
                <input id="settings-anchor-title" className="rounded-md border border-stone-300 px-3 py-2" placeholder="Example: Work shift" value={anchorForm.title} onChange={(event) => setAnchorForm((current) => ({ ...current, title: event.target.value }))} required />
              </FormField>
              <FormField id="settings-anchor-type" label="Anchor type" helperText="The Planner treats fixed anchors as harder constraints than flexible requests.">
                <select id="settings-anchor-type" className="rounded-md border border-stone-300 px-3 py-2" value={anchorForm.anchor_type} onChange={(event) => setAnchorForm((current) => ({ ...current, anchor_type: event.target.value }))}><option value="sleep">Sleep</option><option value="work">Work</option><option value="class">Class</option><option value="commute">Commute</option><option value="other">Other</option></select>
              </FormField>
              <FormField id="settings-anchor-day" label="Day of week" helperText="Choose every day for daily anchors, or a specific day for recurring commitments.">
                <select id="settings-anchor-day" className="rounded-md border border-stone-300 px-3 py-2" value={anchorForm.day_of_week} onChange={(event) => setAnchorForm((current) => ({ ...current, day_of_week: event.target.value }))}><option value="">Every day</option><option value="0">Monday</option><option value="1">Tuesday</option><option value="2">Wednesday</option><option value="3">Thursday</option><option value="4">Friday</option><option value="5">Saturday</option><option value="6">Sunday</option></select>
              </FormField>
              <div className="grid grid-cols-2 gap-2">
                <FormField id="settings-anchor-start" label="Start time">
                  <input id="settings-anchor-start" type="time" className="rounded-md border border-stone-300 px-3 py-2" value={anchorForm.start_time} onChange={(event) => setAnchorForm((current) => ({ ...current, start_time: event.target.value }))} />
                </FormField>
                <FormField id="settings-anchor-end" label="End time">
                  <input id="settings-anchor-end" type="time" className="rounded-md border border-stone-300 px-3 py-2" value={anchorForm.end_time} onChange={(event) => setAnchorForm((current) => ({ ...current, end_time: event.target.value }))} />
                </FormField>
              </div>
              <button type="submit" className="rounded-md bg-cyan-800 px-3 py-2 text-sm font-semibold text-white">Add Anchor</button>
              <button type="button" className="rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700" onClick={() => void withJob("seed-anchors", async () => { setAnchors(await seedScheduleAnchors()); setMessage("Default sleep anchors seeded."); })}>Seed Defaults</button>
              <button type="button" className="rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700" onClick={() => void withJob("anchor-templates", async () => { await generateScheduleAnchorTemplates(); setMessage("Schedule templates generated from anchors."); })}>Generate Blocks</button>
            </div>
          </form>
          <div className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
            <h2 className="text-xl font-semibold">Schedule Anchors</h2>
            <div className="mt-4 grid gap-3">
              {anchors.map((anchor) => (
                <article key={anchor.id} className="rounded-lg border border-stone-200 bg-stone-50 p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2"><p className="font-semibold text-slate-950">{anchor.title}</p><span className={`rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ${badgeClass(anchor.active ? "ok" : "disabled")}`}>{anchor.active ? "active" : "inactive"}</span></div>
                  <p className="mt-1 text-sm text-stone-600">Day {anchor.day_of_week ?? "daily"} - {timeValue(anchor.start_time)} to {timeValue(anchor.end_time)} - {anchor.anchor_type}</p>
                </article>
              ))}
            </div>
          </div>
        </section>
      ) : null}

      {["planner", "energy", "load", "calendar", "finance", "meals", "housework", "fitness", "reminders", "assistant", "security", "backups", "privacy", "system", "flags"].includes(activeTab) ? (
        <section className="rounded-lg border border-stone-200 bg-white p-5 shadow-sm">
          {activeTab === "planner" ? (
            <>
              <h2 className="text-xl font-semibold">Planner Settings</h2>
              <p className="mt-1 text-sm text-stone-500">Planner uses schedule anchors, energy profiles, category load limits, and ScheduleRequests.</p>
              <div className="mt-4 grid gap-3 md:grid-cols-3"><Metric label="Anchors" value={anchors.length} /><Metric label="Energy windows" value={energy.length} /><Metric label="Load limits" value={loadLimits.length} /></div>
            </>
          ) : activeTab === "energy" ? (
            <SimpleList title="Energy Profile" rows={energy.map((item) => ({ title: `${item.day_of_week}: ${timeValue(item.start_time)}-${timeValue(item.end_time)}`, meta: item.energy_level }))} />
          ) : activeTab === "load" ? (
            <SimpleList title="Category Load Limits" rows={loadLimits.map((item) => ({ title: item.category, meta: `${item.max_minutes_per_day ?? "-"} min/day, ${item.max_minutes_per_week ?? "-"} min/week` }))} />
          ) : activeTab === "calendar" ? (
            <SettingsLanding title="Calendar Settings" copy="Google Calendar remains optional. Life Assistant stays the source of truth, syncs selected Planner TimeBlocks to a dedicated calendar, and can import selected external events into Planner." action="Open Calendar Settings" onAction={openCalendar} />
          ) : activeTab === "finance" ? (
            <SettingsLanding title="Finance Settings" copy={`Finance inbox: ${dataSummary?.finance_import_folder ?? "not configured"}. Imports stay local and only process files you manually download.`} />
          ) : activeTab === "meals" ? (
            <SettingsLanding title="Meals Settings" copy="Meals defaults include sample recipes, tags, grocery planning, shopping, and meal prep routines. AI recipe generation is not enabled." />
          ) : activeTab === "housework" ? (
            <SettingsLanding title="Housework Settings" copy={`Photo storage: ${dataSummary?.housework_photo_folder ?? "not configured"}. Photo analysis is disabled by default and photos stay local.`} />
          ) : activeTab === "fitness" ? (
            <>
              <h2 className="text-xl font-semibold">Fitness Settings</h2>
              <p className="mt-1 text-sm leading-6 text-stone-600">
                Profile units: {profile?.preferred_units_distance ?? "mi"} and {profile?.preferred_units_weight ?? "lb"}. Rest timers run inside the workout logger so you do not need a separate stopwatch at the gym.
              </p>
              <div className="mt-4 grid gap-3 md:grid-cols-2">
                <button
                  type="button"
                  className="flex min-h-20 items-center justify-between gap-3 rounded-lg border border-stone-200 bg-stone-50 p-4 text-left hover:border-cyan-700"
                  onClick={() => void handleFitnessTimerSetting("rest_timer_enabled", !(fitnessSettings?.rest_timer_enabled ?? true))}
                >
                  <span>
                    <span className="block font-semibold text-slate-950">Workout rest timer</span>
                    <span className="mt-1 block text-sm text-stone-600">Start a countdown after each logged set.</span>
                  </span>
                  {fitnessSettings?.rest_timer_enabled ?? true ? <ToggleRight className="h-7 w-7 text-cyan-800" /> : <ToggleLeft className="h-7 w-7 text-stone-400" />}
                </button>
                <button
                  type="button"
                  className="flex min-h-20 items-center justify-between gap-3 rounded-lg border border-stone-200 bg-stone-50 p-4 text-left hover:border-cyan-700"
                  onClick={() => void handleFitnessTimerSetting("rest_timer_audio_enabled", !(fitnessSettings?.rest_timer_audio_enabled ?? true))}
                >
                  <span>
                    <span className="block font-semibold text-slate-950">Rest timer sound</span>
                    <span className="mt-1 block text-sm text-stone-600">Play a short beep when the timer finishes. Vibration still runs when the phone allows it.</span>
                  </span>
                  {fitnessSettings?.rest_timer_audio_enabled ?? true ? <ToggleRight className="h-7 w-7 text-cyan-800" /> : <ToggleLeft className="h-7 w-7 text-stone-400" />}
                </button>
              </div>
              <div className="mt-4 rounded-lg border border-stone-200 bg-stone-50 p-4">
                <FormField id="fitness-program-anchor-date" label="My program started on" optional helperText="Used to pick the right week from an imported lifting plan's Plan tab. Leave blank to infer from your first completed workout.">
                  <input
                    id="fitness-program-anchor-date"
                    className="min-h-11 rounded-md border border-stone-300 bg-white px-3 py-2 text-sm outline-none transition focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100"
                    type="date"
                    value={fitnessSettings?.program_anchor_date ?? ""}
                    disabled={activeJob === "fitness-program-anchor-date"}
                    onChange={(event) => void handleFitnessProgramAnchorDate(event.target.value)}
                  />
                </FormField>
              </div>
            </>
          ) : activeTab === "reminders" ? (
            <SettingsLanding title="Reminder Settings" copy="Reminders are gentle in-app nudges. Push, email, and SMS are not enabled." />
          ) : activeTab === "assistant" ? (
            <>
              <h2 className="text-xl font-semibold">Assistant Settings</h2>
              <p className="mt-1 text-sm leading-6 text-stone-600">The Command Palette and deterministic Assistant Console work locally. AI mode and write approvals stay off unless you explicitly enable them.</p>
              <div className="mt-4 grid gap-3 md:grid-cols-2">
                {flags
                  .filter((flag) => ["command_palette_enabled", "assistant_console_enabled", "ai_assistant_enabled", "assistant_write_actions_enabled", "assistant_debug_mode_enabled"].includes(flag.key))
                  .map((flag) => (
                    <button key={flag.id} type="button" className="flex min-h-20 items-center justify-between gap-3 rounded-lg border border-stone-200 bg-stone-50 p-4 text-left hover:border-cyan-700" onClick={() => void handleToggleFlag(flag)}>
                      <span>
                        <span className="block font-semibold text-slate-950">{flag.key}</span>
                        <span className="mt-1 block text-sm text-stone-600">{flag.description}</span>
                      </span>
                      {flag.enabled ? <ToggleRight className="h-7 w-7 text-cyan-800" /> : <ToggleLeft className="h-7 w-7 text-stone-400" />}
                    </button>
                  ))}
              </div>
            </>
          ) : activeTab === "security" ? (
            <>
              <h2 className="text-xl font-semibold">Security</h2>
              <p className="mt-1 text-sm leading-6 text-stone-600">
                Single-user auth protects the backend when you access the app from a phone or another device on your trusted local network.
              </p>
              <div className="mt-4 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
                Only enable local network access on trusted networks. Do not expose this backend to the public internet.
              </div>
              <div className="mt-5 grid gap-5 lg:grid-cols-2">
                <section className="rounded-lg border border-stone-200 bg-stone-50 p-4">
                  <h3 className="font-semibold text-slate-950">Authentication</h3>
                  <p className="mt-1 text-sm text-stone-600">User: {authStatus?.username ?? "not set"} - {authStatus?.auth_enabled ? "enabled" : "not enabled"}</p>
                  <form onSubmit={handleReauth} className="mt-3 grid gap-2 sm:grid-cols-[1fr_auto] sm:items-end">
                    <FormField id="security-reauth-password" label="Password for sensitive changes" helperText="Confirms it is you before changing security-sensitive settings.">
                      <input id="security-reauth-password" aria-describedby={fieldDescribedBy("security-reauth-password", "Confirms it is you before changing security-sensitive settings.")} className="min-w-0 rounded-md border border-stone-300 px-3 py-2 text-sm" type="password" value={passwordForm.reauth_password} onChange={(event) => setPasswordForm((current) => ({ ...current, reauth_password: event.target.value }))} />
                    </FormField>
                    <button className="rounded-md bg-cyan-800 px-3 py-2 text-sm font-semibold text-white" disabled={activeJob === "reauth"}>Reauth</button>
                  </form>
                  <form onSubmit={handlePasswordChange} className="mt-4 grid gap-2">
                    <FormField id="security-current-password" label="Current password" required>
                      <input id="security-current-password" className="rounded-md border border-stone-300 px-3 py-2 text-sm" type="password" value={passwordForm.current_password} onChange={(event) => setPasswordForm((current) => ({ ...current, current_password: event.target.value }))} />
                    </FormField>
                    <FormField id="security-new-password" label="New password" required helperText="Use a password you do not reuse elsewhere.">
                      <input id="security-new-password" aria-describedby={fieldDescribedBy("security-new-password", "Use a password you do not reuse elsewhere.")} className="rounded-md border border-stone-300 px-3 py-2 text-sm" type="password" value={passwordForm.new_password} onChange={(event) => setPasswordForm((current) => ({ ...current, new_password: event.target.value }))} />
                    </FormField>
                    <button className="rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700" disabled={activeJob === "password"}>Change Password</button>
                  </form>
                </section>
                <section className="rounded-lg border border-stone-200 bg-stone-50 p-4">
                  <h3 className="font-semibold text-slate-950">Local Network Access</h3>
                  <p className="mt-1 text-sm text-stone-600">Detected LAN URL: {localNetwork?.detected_local_url ?? "not detected"}</p>
                  <p className="mt-1 text-sm text-stone-600">Backend host setting: {localNetwork?.bind_host}:{localNetwork?.bind_port}</p>
                  <div className="mt-3 flex flex-wrap gap-2">
                    <button type="button" className="rounded-md bg-cyan-800 px-3 py-2 text-sm font-semibold text-white disabled:bg-stone-400" onClick={() => void handleToggleLocalNetwork(!localNetwork?.local_network_access_enabled)} disabled={activeJob === "local-network"}>
                      {localNetwork?.local_network_access_enabled ? "Disable LAN Access" : "Enable LAN Access"}
                    </button>
                  </div>
                  <p className="mt-3 text-xs leading-5 text-stone-500">The app does not open firewall ports or configure router forwarding. If enabled, run the backend with a LAN bind host only while on a trusted network.</p>
                </section>
              </div>
              <div className="mt-5 grid gap-5 lg:grid-cols-2">
                <section className="rounded-lg border border-stone-200 bg-stone-50 p-4">
                  <h3 className="font-semibold text-slate-950">Allowed Frontend Origins</h3>
                  <form onSubmit={handleAddOrigin} className="mt-3 grid gap-2">
                    <FormField id="security-allowed-origin" label="Allowed frontend origin" required helperText="Only these frontend URLs can call the backend in production. Do not use wildcards.">
                      <input id="security-allowed-origin" aria-describedby={fieldDescribedBy("security-allowed-origin", "Only these frontend URLs can call the backend in production. Do not use wildcards.")} className="rounded-md border border-stone-300 px-3 py-2 text-sm" placeholder="http://192.168.1.25:5173" value={originForm.origin} onChange={(event) => setOriginForm((current) => ({ ...current, origin: event.target.value }))} />
                    </FormField>
                    <FormField id="security-origin-description" label="Description" optional>
                      <input id="security-origin-description" className="rounded-md border border-stone-300 px-3 py-2 text-sm" placeholder="Example: iPhone on home Wi-Fi" value={originForm.description} onChange={(event) => setOriginForm((current) => ({ ...current, description: event.target.value }))} />
                    </FormField>
                    <button className="rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700">Add Origin</button>
                  </form>
                  <div className="mt-3 grid gap-2">
                    {allowedOrigins.map((origin) => (
                      <div key={origin.id} className="flex items-center justify-between gap-2 rounded-md border border-stone-200 bg-white px-3 py-2 text-sm">
                        <span className="break-all">{origin.origin}</span>
                        <button
                          type="button"
                          className="font-semibold text-rose-700"
                          onClick={() => void (async () => {
                            const confirmed = await confirm({
                              title: "Remove allowed origin?",
                              description: `${origin.origin} will no longer be allowed to call the backend. This can sign out or break access for that frontend URL.`,
                              confirmLabel: "Remove origin",
                              destructive: true,
                            });
                            if (!confirmed) return;
                            await withJob(`origin-${origin.id}`, async () => {
                              await deleteAllowedOrigin(origin.id);
                              setAllowedOrigins(await getAllowedOrigins());
                              setMessage("Allowed origin removed.");
                            });
                          })()}
                        >
                          Remove
                        </button>
                      </div>
                    ))}
                  </div>
                </section>
                <section className="rounded-lg border border-stone-200 bg-stone-50 p-4">
                  <h3 className="font-semibold text-slate-950">Sessions and Login Attempts</h3>
                  <div className="mt-3 grid gap-2">
                    {authSessions.slice(0, 5).map((session) => (
                      <div key={session.id} className="rounded-md border border-stone-200 bg-white px-3 py-2 text-sm">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold">{session.device_name ?? "Unknown device"}{session.current ? " (current)" : ""}</span>
                          {!session.revoked_at ? (
                            <button
                              type="button"
                              className="text-rose-700"
                              onClick={() => void (async () => {
                                const confirmed = await confirm({
                                  title: "Revoke this session?",
                                  description: `${session.device_name ?? "This device"} will need to log in again. Current app data is not deleted.`,
                                  confirmLabel: "Revoke session",
                                  destructive: true,
                                });
                                if (!confirmed) return;
                                await withJob(`session-${session.id}`, async () => {
                                  await revokeAuthSession(session.id);
                                  setAuthSessions(await getAuthSessions());
                                  setMessage("Session revoked.");
                                });
                              })()}
                            >
                              Revoke
                            </button>
                          ) : <span className="text-stone-400">revoked</span>}
                        </div>
                        <p className="mt-1 text-xs text-stone-500">{session.ip_address ?? "unknown IP"} - expires {formatDateTime(session.expires_at)}</p>
                      </div>
                    ))}
                  </div>
                  <button
                    type="button"
                    className="mt-3 rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700"
                    onClick={() => void (async () => {
                      const confirmed = await confirm({
                        title: "Revoke other sessions?",
                        description: "Every other logged-in device will need to log in again. Your current session stays active.",
                        confirmLabel: "Revoke other sessions",
                        destructive: true,
                      });
                      if (!confirmed) return;
                      await withJob("revoke-others", async () => {
                        await revokeOtherAuthSessions();
                        setAuthSessions(await getAuthSessions());
                        setMessage("Other sessions revoked.");
                      });
                    })()}
                  >
                    Revoke Other Sessions
                  </button>
                  <div className="mt-4 grid gap-2">
                    {loginAttempts.filter((attempt) => !attempt.success).slice(0, 3).map((attempt) => (
                      <p key={attempt.id} className="rounded-md border border-rose-100 bg-rose-50 px-3 py-2 text-xs text-rose-800">{attempt.username} failed from {attempt.ip_address ?? "unknown IP"} at {formatDateTime(attempt.created_at)}</p>
                    ))}
                  </div>
                </section>
              </div>
            </>
          ) : activeTab === "backups" ? (
            <>
              <h2 className="text-xl font-semibold">Backup Settings</h2>
              <p className="mt-1 break-all text-sm text-stone-500">{backupSettings?.backup_folder}</p>
              <div className="mt-4 flex flex-wrap gap-2"><button type="button" className="inline-flex min-h-10 items-center gap-2 rounded-md bg-cyan-800 px-3 py-2 text-sm font-semibold text-white" onClick={() => void withJob("db-backup", async () => { await runDatabaseBackup({ backup_type: "database" }); setMessage("Database backup complete."); await loadSettings(); })}><Archive className="h-4 w-4" /> Run Database Backup</button><button type="button" className="inline-flex min-h-10 items-center gap-2 rounded-md border border-stone-300 bg-white px-3 py-2 text-sm font-semibold text-slate-700" onClick={openSystem}>Backup/Restore Page</button></div>
            </>
          ) : activeTab === "privacy" ? (
            <>
              <h2 className="text-xl font-semibold">Data & Privacy</h2>
              <p className="mt-1 text-sm text-stone-500">Data is stored locally. Disabling a module hides it from navigation but does not delete its data.</p>
              <div className="mt-4 grid gap-3">
                <PathLine label="Database" value={dataSummary?.database_path} />
                <PathLine label="Backups" value={dataSummary?.backup_folder} />
                <PathLine label="Finance imports" value={dataSummary?.finance_import_folder} />
                <PathLine label="Housework photos" value={dataSummary?.housework_photo_folder} />
              </div>
              <button type="button" className="mt-4 rounded-md bg-cyan-800 px-3 py-2 text-sm font-semibold text-white" onClick={() => void withJob("settings-export", async () => { const result = await exportSettings(); setMessage(`Settings exported to ${result.file_path}`); })}>Export Settings</button>
            </>
          ) : activeTab === "system" ? (
            <SettingsLanding title="System" copy={`Database ${health?.database_reachable ? "reachable" : "could use a look"}. ${health?.warnings.length ?? 0} quiet technical note${(health?.warnings.length ?? 0) === 1 ? "" : "s"}.`} action="Open System Page" onAction={openSystem} />
          ) : (
            <SimpleList title="Feature Flags" rows={flags.map((flag) => ({ title: flag.key, meta: flag.enabled ? "enabled" : "disabled", id: flag.id }))} renderAction={(id) => {
              const flag = flags.find((item) => item.id === id);
              return flag ? <button type="button" className="text-cyan-800" onClick={() => void handleToggleFlag(flag)}>{flag.enabled ? <ToggleRight className="h-6 w-6" /> : <ToggleLeft className="h-6 w-6 text-stone-400" />}</button> : null;
            }} />
          )}
        </section>
      ) : null}
    </div>
  );
}

function Metric({ label, value }: { label: string; value: number }) {
  return <div className="rounded-lg border border-stone-200 bg-stone-50 p-3"><p className="text-sm text-stone-500">{label}</p><p className="mt-1 text-2xl font-semibold">{value}</p></div>;
}

function PathLine({ label, value }: { label: string; value: string | null | undefined }) {
  return <div className="rounded-lg border border-stone-200 bg-stone-50 p-3"><p className="text-sm font-semibold text-slate-700">{label}</p><p className="mt-1 break-all text-sm text-stone-600">{value ?? "Not configured"}</p></div>;
}

function SettingsLanding({ title, copy, action, onAction }: { title: string; copy: string; action?: string; onAction?: () => void }) {
  return <div><h2 className="text-xl font-semibold">{title}</h2><p className="mt-1 text-sm leading-6 text-stone-600">{copy}</p>{action ? <button type="button" className="mt-4 rounded-md bg-cyan-800 px-3 py-2 text-sm font-semibold text-white" onClick={onAction}>{action}</button> : null}</div>;
}

function SimpleList({ title, rows, renderAction }: { title: string; rows: { title: string; meta: string; id?: number }[]; renderAction?: (id: number | undefined) => ReactNode }) {
  return <div><h2 className="text-xl font-semibold">{title}</h2><div className="mt-4 grid gap-3">{rows.map((row, index) => <article key={`${row.title}-${index}`} className="flex items-center justify-between gap-3 rounded-lg border border-stone-200 bg-stone-50 p-3"><span><span className="block font-semibold text-slate-950">{row.title}</span><span className="mt-1 block text-sm text-stone-600">{row.meta}</span></span>{renderAction?.(row.id)}</article>)}</div></div>;
}
