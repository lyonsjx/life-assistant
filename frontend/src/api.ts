import type {
  AccountImportAlias,
  AccountImportAliasUpdate,
  ActionItem,
  ActionItemUpdate,
  AIWeeklyInsightsRunResponse,
  AppSetting,
  AppSettingUpdate,
  AllowedOrigin,
  AssistantActionLog,
  AssistantContextPreview,
  AssistantConversation,
  AssistantConversationDetail,
  AssistantProposal,
  AssistantResponse,
  AuthSession,
  AuthStatus,
  AuthTokenResponse,
  AuthUser,
  AuditLog,
  AIRecipeImportSuggestionResponse,
  BackupCleanupResult,
  BackupRestoreRequest,
  BackupRun,
  BackupRunRequest,
  BackupSettings,
  BackupSettingsUpdate,
  BackupValidationRequest,
  BootstrapAcceptResponse,
  BootstrapSuggestRequest,
  BootstrapSuggestion,
  Bill,
  BillUpdate,
  BulkRecipeImportSummary,
  Budget,
  BudgetUpdate,
  BulkActionSummary,
  DailyCheckIn,
  DailyCheckInUpdate,
  DailyBriefing,
  DailyCloseout,
  DailyCloseoutUpdate,
  DashboardWeeklyReviewSummary,
  DataSummary,
  Debt,
  DebtUpdate,
  DemoDataResult,
  DevHealthSummary,
  EnergyProfile,
  EnergyProfileUpdate,
  ExportRun,
  FinanceCleanupResult,
  FinanceDashboardSummary,
  FinanceImportReviewRows,
  FinanceImportRun,
  FinanceImportRunRows,
  FinanceImportScanResult,
  FinanceImportSettings,
  FinanceImportSettingsUpdate,
  FinanceImportStatus,
  FinanceOpenInboxResult,
  FinanceTransaction,
  FinanceTransactionUpdate,
  FeatureFlag,
  FeatureFlagUpdate,
  FinancialAccount,
  FinancialAccountUpdate,
  FinancialStatement,
  AllTimePR,
  FitnessDashboardSummary,
  FitnessPlacementSmokeResult,
  GarminActivityImport,
  GarminBodyBatteryMetric,
  GarminBodyMetric,
  GarminConnectRequest,
  GarminDailyHealthMetric,
  GarminDailyStepMetric,
  GarminDeviceSummary,
  GarminHRVMetric,
  GarminIntegration,
  GarminRecoveryMetric,
  GarminSleepMetric,
  GarminStatus,
  GarminStressMetric,
  GarminSummary,
  GarminSyncRun,
  GarminVO2MaxMetric,
  GlobalSearchResponse,
  FitnessMetricSnapshot,
  FitnessPlan,
  FitnessPlanUpdate,
  FitnessSettings,
  FitnessSettingsUpdate,
  ExerciseHistoryPoint,
  HeadlineStats,
  CalendarIntegration,
  CalendarSyncMapping,
  CategoryLoadLimit,
  CategoryLoadLimitUpdate,
  CleaningJob,
  CleaningJobChunk,
  CleaningJobChunkUpdate,
  CleaningJobUpdate,
  CleaningTemplate,
  CleaningTemplateUpdate,
  CommandRegistryItem,
  CommandRunRequest,
  CommandRunResult,
  GroceryList,
  GroceryListDetail,
  GroceryListGenerateRequest,
  GroceryListItem,
  GroceryListItemUpdate,
  GroceryListUpdate,
  GroceryStore,
  GoogleCalendarConnectUrl,
  GoogleCalendarStatus,
  GoogleCalendarImportFilter,
  GoogleCalendarImportCleanupResult,
  GoogleCalendarCleanupResult,
  GoogleCalendarCleanupSummary,
  GoogleCalendarImportFilterCreate,
  GoogleCalendarImportFilterUpdate,
  GoogleCalendarSyncResult,
  GoogleBusyEvent,
  GoogleBusyImportResult,
  GooglePlannerImportResult,
  Habit,
  HabitLog,
  HabitStreakState,
  HomePhoto,
  HomePhotoAnalyzeRequest,
  HomePhotoAssessment,
  HomePhotoUpdate,
  HomePhotoUploadResult,
  HomeRoom,
  HomeRoomUpdate,
  HomeZone,
  HomeZoneUpdate,
  Insight,
  InsightRule,
  InsightRuleUpdate,
  InsightRun,
  TrendMetric,
  ImportedTransactionRaw,
  ImportedTransactionRawUpdate,
  InboxItem,
  InboxItemUpdate,
  MealPlan,
  MealPlanDetail,
  MealPlanEntry,
  MealPlanEntrySwapOption,
  MealPlanEntryUpdate,
  MealPlanGenerateRequest,
  MealPlanUpdate,
  MealPrepSession,
  MealPrepSessionUpdate,
  MealsDashboardSummary,
  NewDailyCheckIn,
  NewDailyCloseout,
  NewAccountImportAlias,
  NewActionItem,
  NewAppSetting,
  NewBill,
  NewBudget,
  NewCategoryLoadLimit,
  NewCleaningJob,
  NewCleaningTemplate,
  NewDebt,
  NewEnergyProfile,
  NewFinanceTransaction,
  NewFinancialAccount,
  NewGroceryListItem,
  NewGroceryStore,
  NewTransactionImportRule,
  NewHabit,
  NewHabitLog,
  NewHomeRoom,
  NewHomeZone,
  NewHouseworkSupply,
  NewInboxItem,
  NewMealPlan,
  NewMealPlanEntry,
  NewMealPrepSession,
  NutritionWeeklyAutopilotRequest,
  NutritionWeeklyAutopilotSummary,
  NewPantryItem,
  NewRecipe,
  NewRecipeFeedback,
  NewRecipeIngredient,
  NewRecipeInstruction,
  NewRecipeTag,
  NewReminder,
  NewReminderRule,
  NewRunLog,
  NewRunningWorkout,
  NewShoppingTrip,
  HouseworkDashboardSummary,
  HouseworkScheduleResult,
  HouseworkSettings,
  HouseworkSettingsUpdate,
  HouseworkSupply,
  HouseworkSupplyUpdate,
  LiftingExerciseTemplate,
  LiftingExerciseTemplateUpdate,
  LiftingSetLog,
  LiftingSetLogUpdate,
  LiftingProgressExercise,
  LiftingProgressWeek,
  LiftingWorkout,
  LiftingWorkoutFromTemplateRequest,
  LiftingWorkoutRescheduleRequest,
  LiftingWorkoutSummary,
  LiftingWorkoutTemplate,
  LiftingWorkoutTemplateDetail,
  LiftingWorkoutTemplateUpdate,
  LiftingWorkoutUpdate,
  LocalNetworkSettings,
  LoginAttempt,
  NewFitnessPlan,
  NewLiftingExerciseTemplate,
  NewLiftingSetLog,
  NewLiftingWorkout,
  NewLiftingWorkoutTemplate,
  WorkoutPlanImportSummary,
  NewRoutine,
  NewScheduleRequest,
  NewScheduleAnchor,
  NewScheduleTemplate,
  NewSavingsGoal,
  NewTask,
  NewTransactionCategory,
  NewWeeklyReview,
  PantryItem,
  PantryResetResult,
  PantryItemUpdate,
  PRRecord,
  PlanGroceryList,
  ProductionHealthSummary,
  Recipe,
  RecipeBulkImportItem,
  RecipeDetail,
  RecipeFeedback,
  RecipeFeedbackUpdate,
  RecipeImageBatchResult,
  RecipeImportDetail,
  RecipeImportRun,
  RecipeImportUrlResponse,
  RecipeIngredient,
  RecipeIngredientUpdate,
  RecipeInstruction,
  RecipeInstructionUpdate,
  RecipePossibleDuplicate,
  RecipeRecommendation,
  RecipeRecommendationGenerateRequest,
  RecipeRecommendationRun,
  RecipeSiteCandidateUrl,
  RecipeSiteImportCreateRequest,
  RecipeSiteImportRun,
  RecipeSiteRecommendedSource,
  RecipeTag,
  RecipeUpdate,
  NotificationEvent,
  Reminder,
  ReminderDigest,
  ReminderRule,
  ReminderRuleUpdate,
  ReminderSettings,
  ReminderSettingsUpdate,
  ReminderHygieneResult,
  ReminderHygieneSummary,
  ReminderSnoozeRequest,
  ReminderUpdate,
  RestoreRun,
  ReviewBulkActionSummary,
  ReviewItem,
  ReviewItemUpdate,
  ReviewQueueGrouped,
  ReviewQueueSummary,
  Routine,
  RoutineUpdate,
  RunLog,
  RunLogUpdate,
  RunningWorkout,
  RunningWorkoutUpdate,
  SavingsGoal,
  SavingsGoalUpdate,
  ScheduleDay,
  ScheduleAnchor,
  ScheduleAnchorUpdate,
  ScheduleConflict,
  ScheduleGenerateRequest,
  ScheduleRequest,
  ScheduleSlotPlacementRequest,
  ScheduleSlotProposal,
  ScheduleSlotSearchRequest,
  ScheduleRequestUpdate,
  ScheduleTemplate,
  ScheduleWeek,
  SchedulingProcessResult,
  Task,
  TimeBlock,
  TimeBlockUpdate,
  ShoppingTrip,
  ShoppingTripUpdate,
  TransactionImportRule,
  TransactionImportRuleUpdate,
  TransactionCategory,
  TransactionCategoryUpdate,
  TodayDashboardSummary,
  TodayMealsSummary,
  WeeklyReviewEntry,
  WeeklyReviewSetupSummary,
  WeeklyReviewSummary,
  StatementTransactionRaw,
  StatementTransactionRawUpdate,
  MigrationRun,
  MigrationStatus,
  ModuleSetting,
  ModuleSettingUpdate,
  MobileHealthSummary,
  OnboardingPayload,
  OnboardingState,
  OnboardingStepUpdate,
  SettingsExportResult,
  SetupStatusSummary,
  SecuritySetting,
  SmokeCheckResult,
  SystemHealthDetail,
  SystemLog,
  UserProfile,
  UserProfileUpdate,
} from "./types";

const RAW_API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? import.meta.env.VITE_API_URL ?? "http://localhost:8000";
const API_BASE_URL = normalizeApiBaseUrl(RAW_API_BASE_URL);
const ACCESS_TOKEN_KEY = "lifeAssistant.accessToken";
const REFRESH_TOKEN_KEY = "lifeAssistant.refreshToken";
type ApiRequestInit = RequestInit & { timeoutMs?: number; timeoutMessage?: string };

function normalizeApiBaseUrl(value: string) {
  return value.replace(/\/+$/, "");
}

function isLocalBrowserHost(hostname: string) {
  return hostname === "localhost" || hostname === "127.0.0.1" || hostname === "::1" || hostname.endsWith(".local");
}

export function getApiConfigurationIssue(): string | null {
  if (API_BASE_URL.includes(".railway.internal") && typeof window !== "undefined" && !isLocalBrowserHost(window.location.hostname)) {
    return "Frontend API URL is set to a Railway internal address. Browsers and phones cannot reach .railway.internal hosts. Set frontend VITE_API_BASE_URL to the backend public Railway URL, for example https://life-assistant-production-ef07.up.railway.app, then redeploy the frontend.";
  }
  return null;
}

export function getApiBaseUrl() {
  return API_BASE_URL;
}

export function resolveApiAssetUrl(value: string | null | undefined): string | null {
  if (!value) return null;
  if (value.startsWith("/")) return `${API_BASE_URL}${value}`;
  return value;
}

function likelyCorsOrNetworkMessage() {
  if (typeof window === "undefined") {
    return "The app could not reach its server for this request.";
  }
  return "The app could not reach its server. Your page can stay open; retry once, then open System if it keeps happening.";
}

function safeErrorText(value: unknown): string | null {
  if (typeof value !== "string") return null;
  const trimmed = value.trim();
  if (!trimmed) return null;
  if (trimmed.includes("Traceback") || trimmed.includes("stack trace") || trimmed.length > 900) {
    return null;
  }
  return trimmed;
}

function detailFromPayload(payload: unknown): string | null {
  if (!payload || typeof payload !== "object") return null;
  const record = payload as Record<string, unknown>;
  const detail = safeErrorText(record.detail) ?? safeErrorText(record.message) ?? safeErrorText(record.error);
  if (detail) return detail;
  if (Array.isArray(record.detail)) {
    const messages = record.detail
      .map((item) => {
        if (!item || typeof item !== "object") return null;
        const itemRecord = item as Record<string, unknown>;
        const location = Array.isArray(itemRecord.loc) ? itemRecord.loc.join(".") : null;
        const message = safeErrorText(itemRecord.msg);
        return message ? `${location ? `${location}: ` : ""}${message}` : null;
      })
      .filter(Boolean);
    if (messages.length) return messages.join("; ");
  }
  return null;
}

async function responseErrorMessage(response: Response, path: string) {
  let payloadDetail: string | null = null;
  let textDetail: string | null = null;
  try {
    payloadDetail = detailFromPayload(await response.clone().json());
  } catch {
    textDetail = safeErrorText(await response.text());
  }
  const detail = payloadDetail ?? textDetail;
  if (response.status === 401) {
    if (
      path === "/auth/login" ||
      path === "/auth/setup" ||
      detail?.toLowerCase().includes("invalid username or password") ||
      detail?.toLowerCase().includes("invalid current password")
    ) {
      return detail ?? "Invalid username or password";
    }
    return "Your session needs a quick refresh. Sign in again, then retry.";
  }
  if (response.status === 403) return "This action needs permission or a fresh password check before it can continue.";
  if (response.status >= 500) {
    return detail ? `The server tripped on this: ${detail}` : "The server tripped on this request. Check System if it keeps happening.";
  }
  if (detail) return detail;
  return `That request did not finish cleanly. The server returned status ${response.status}.`;
}

async function probeBackendHealth(): Promise<boolean> {
  if (typeof window === "undefined" || getApiConfigurationIssue()) return false;
  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), 12_000);
  try {
    const response = await fetch(`${API_BASE_URL}/core/health/mobile-summary`, {
      method: "GET",
      cache: "no-store",
      signal: controller.signal,
    });
    return response.ok;
  } catch {
    return false;
  } finally {
    window.clearTimeout(timeoutId);
  }
}

async function publicJsonRequest<T>(path: string): Promise<T> {
  const configurationIssue = getApiConfigurationIssue();
  if (configurationIssue) {
    window.dispatchEvent(new CustomEvent("life-assistant:api-status", { detail: { backendReachable: false, configurationError: configurationIssue } }));
    throw new Error(configurationIssue);
  }
  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), 12_000);
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method: "GET",
      cache: "no-store",
      signal: controller.signal,
    });
  } catch (caught) {
    const timedOut = caught instanceof DOMException && caught.name === "AbortError";
    window.dispatchEvent(new CustomEvent("life-assistant:api-status", { detail: { backendReachable: false } }));
    throw new Error(timedOut ? "Backend health check timed out." : likelyCorsOrNetworkMessage());
  } finally {
    window.clearTimeout(timeoutId);
  }

  window.dispatchEvent(new CustomEvent("life-assistant:api-status", { detail: { backendReachable: true } }));
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, path));
  }
  const text = await response.text();
  return (text ? JSON.parse(text) : undefined) as T;
}

export function getStoredAccessToken() {
  return window.localStorage.getItem(ACCESS_TOKEN_KEY);
}

export function getStoredRefreshToken() {
  return window.localStorage.getItem(REFRESH_TOKEN_KEY);
}

export function storeAuthTokens(payload: Pick<AuthTokenResponse, "access_token" | "refresh_token">) {
  window.localStorage.setItem(ACCESS_TOKEN_KEY, payload.access_token);
  window.localStorage.setItem(REFRESH_TOKEN_KEY, payload.refresh_token);
}

export function clearStoredAuthTokens() {
  window.localStorage.removeItem(ACCESS_TOKEN_KEY);
  window.localStorage.removeItem(REFRESH_TOKEN_KEY);
}

let refreshAccessTokenPromise: Promise<boolean> | null = null;

function authHeaders(contentType = true): HeadersInit {
  const token = getStoredAccessToken();
  return {
    ...(contentType ? { "Content-Type": "application/json" } : {}),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
}

export async function getGoogleCalendarConnectUrl(): Promise<string> {
  const result = await request<GoogleCalendarConnectUrl>("/calendar/google/connect-url");
  return result.authorization_url;
}

async function refreshAccessToken(): Promise<boolean> {
  if (refreshAccessTokenPromise) return refreshAccessTokenPromise;
  refreshAccessTokenPromise = refreshAccessTokenOnce().finally(() => {
    refreshAccessTokenPromise = null;
  });
  return refreshAccessTokenPromise;
}

async function refreshAccessTokenOnce(): Promise<boolean> {
  if (getApiConfigurationIssue()) {
    clearStoredAuthTokens();
    return false;
  }
  const refreshToken = getStoredRefreshToken();
  if (!refreshToken) return false;
  const response = await fetch(`${API_BASE_URL}/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: refreshToken }),
  });
  if (!response.ok) {
    if (getStoredRefreshToken() === refreshToken) clearStoredAuthTokens();
    return false;
  }
  const payload = (await response.json()) as AuthTokenResponse;
  storeAuthTokens(payload);
  return true;
}

async function request<T>(path: string, options?: ApiRequestInit, retry = true): Promise<T> {
  let response: Response;
  const configurationIssue = getApiConfigurationIssue();
  if (configurationIssue) {
    window.dispatchEvent(new CustomEvent("life-assistant:api-status", { detail: { backendReachable: false, configurationError: configurationIssue } }));
    throw new Error(configurationIssue);
  }
  const { timeoutMs, timeoutMessage, ...fetchOptions } = options ?? {};
  const timeoutController = timeoutMs && !fetchOptions.signal ? new AbortController() : null;
  const timeoutId = timeoutController ? window.setTimeout(() => timeoutController.abort(), timeoutMs) : undefined;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...fetchOptions,
      signal: fetchOptions.signal ?? timeoutController?.signal,
      headers: {
        ...authHeaders(!(fetchOptions.body instanceof FormData)),
        ...fetchOptions.headers,
      },
    });
    window.dispatchEvent(new CustomEvent("life-assistant:api-status", { detail: { backendReachable: true } }));
  } catch (caught) {
    const timedOut = caught instanceof DOMException && caught.name === "AbortError";
    const backendHealthy = timedOut ? true : await probeBackendHealth();
    window.dispatchEvent(new CustomEvent("life-assistant:api-status", { detail: { backendReachable: backendHealthy } }));
    throw new Error(
      timedOut
          ? timeoutMessage || "This took longer than expected, so the screen stopped waiting instead of spinning forever. Refresh before trying again."
        : backendHealthy
          ? "The server is online, but this action did not finish cleanly. Refresh the data, sign in again if prompted, and retry."
          : likelyCorsOrNetworkMessage(),
    );
  } finally {
    if (timeoutId) window.clearTimeout(timeoutId);
  }

  if (!response.ok) {
    if (response.status === 401 && retry && path !== "/auth/login" && path !== "/auth/setup" && path !== "/auth/refresh") {
      const refreshed = await refreshAccessToken();
      if (refreshed) return request<T>(path, options, false);
      window.dispatchEvent(new CustomEvent("life-assistant:auth-required"));
    }
    if (response.status === 403) {
      try {
        const payload = await response.clone().json();
        if (payload?.reauth_required) {
          window.dispatchEvent(new CustomEvent("life-assistant:reauth-required"));
        }
      } catch {
        // Leave the original error handling below in charge.
      }
    }
    throw new Error(await responseErrorMessage(response, path));
  }

  if (response.status === 204) {
    return undefined as T;
  }

  const text = await response.text();
  return (text ? JSON.parse(text) : undefined) as T;
}

export function getAuthStatus(): Promise<AuthStatus> {
  return request<AuthStatus>("/auth/status");
}

export async function setupAuth(payload: { username: string; password: string; display_name?: string | null; device_name?: string | null }): Promise<AuthTokenResponse> {
  const response = await request<AuthTokenResponse>("/auth/setup", { method: "POST", body: JSON.stringify(payload) });
  storeAuthTokens(response);
  return response;
}

export async function login(payload: { username: string; password: string; device_name?: string | null; trusted_device?: boolean }): Promise<AuthTokenResponse> {
  const response = await request<AuthTokenResponse>("/auth/login", { method: "POST", body: JSON.stringify(payload) });
  storeAuthTokens(response);
  return response;
}

export async function resetLoginPassword(payload: {
  username?: string | null;
  reset_code?: string | null;
  new_password: string;
  device_name?: string | null;
  trusted_device?: boolean;
}): Promise<AuthTokenResponse> {
  const response = await request<AuthTokenResponse>("/auth/reset-password", { method: "POST", body: JSON.stringify(payload) });
  storeAuthTokens(response);
  return response;
}

export async function logout(): Promise<void> {
  try {
    await request<{ status: string }>("/auth/logout", { method: "POST" });
  } finally {
    clearStoredAuthTokens();
  }
}

export function getMe(): Promise<AuthUser | null> {
  return request<AuthUser | null>("/auth/me");
}

export function reauth(password: string): Promise<AuthSession> {
  return request<AuthSession>("/auth/reauth", { method: "POST", body: JSON.stringify({ password }) });
}

export function changePassword(payload: { current_password: string; new_password: string }): Promise<AuthUser> {
  return request<AuthUser>("/auth/change-password", { method: "POST", body: JSON.stringify(payload) });
}

export async function lockApp(): Promise<void> {
  try {
    await request<{ status: string }>("/auth/lock", { method: "POST" });
  } finally {
    clearStoredAuthTokens();
  }
}

export function getAuthSessions(): Promise<AuthSession[]> {
  return request<AuthSession[]>("/auth/sessions");
}

export function revokeAuthSession(sessionId: number): Promise<AuthSession> {
  return request<AuthSession>(`/auth/sessions/${sessionId}/revoke`, { method: "POST" });
}

export function revokeOtherAuthSessions(): Promise<{ revoked: number }> {
  return request<{ revoked: number }>("/auth/sessions/revoke-all-others", { method: "POST" });
}

export function setAuthSessionTrusted(sessionId: number, trustedDevice: boolean): Promise<AuthSession> {
  return request<AuthSession>(`/auth/sessions/${sessionId}/trusted?trusted_device=${trustedDevice}`, { method: "PATCH" });
}

export function getLoginAttempts(): Promise<LoginAttempt[]> {
  return request<LoginAttempt[]>("/auth/login-attempts");
}

export function getSecuritySettings(): Promise<SecuritySetting[]> {
  return request<SecuritySetting[]>("/security/settings");
}

export function updateSecuritySettings(payload: Record<string, { value_json?: string; description?: string | null }>): Promise<SecuritySetting[]> {
  return request<SecuritySetting[]>("/security/settings", { method: "PATCH", body: JSON.stringify(payload) });
}

export function getLocalNetworkSettings(): Promise<LocalNetworkSettings> {
  return request<LocalNetworkSettings>("/security/local-network");
}

export function updateLocalNetworkSettings(payload: Partial<Pick<LocalNetworkSettings, "local_network_access_enabled" | "bind_host" | "bind_port" | "require_auth_for_local_network">>): Promise<LocalNetworkSettings> {
  return request<LocalNetworkSettings>("/security/local-network", { method: "PATCH", body: JSON.stringify(payload) });
}

export function getAllowedOrigins(): Promise<AllowedOrigin[]> {
  return request<AllowedOrigin[]>("/security/allowed-origins");
}

export function addAllowedOrigin(payload: { origin: string; description?: string | null; enabled?: boolean }): Promise<AllowedOrigin> {
  return request<AllowedOrigin>("/security/allowed-origins", { method: "POST", body: JSON.stringify(payload) });
}

export function deleteAllowedOrigin(originId: number): Promise<void> {
  return request<void>(`/security/allowed-origins/${originId}`, { method: "DELETE" });
}

export function getTasks(): Promise<Task[]> {
  return request<Task[]>("/tasks");
}

export function createTask(task: NewTask): Promise<Task> {
  return request<Task>("/tasks", {
    method: "POST",
    body: JSON.stringify(task),
  });
}

export function getInboxItems(): Promise<InboxItem[]> {
  return request<InboxItem[]>("/inbox");
}

export function createInboxItem(item: NewInboxItem): Promise<InboxItem> {
  return request<InboxItem>("/inbox", {
    method: "POST",
    body: JSON.stringify(item),
  });
}

export function updateInboxItem(itemId: number, item: InboxItemUpdate): Promise<InboxItem> {
  return request<InboxItem>(`/inbox/${itemId}`, {
    method: "PATCH",
    body: JSON.stringify(item),
  });
}

export function getHabits(): Promise<Habit[]> {
  return request<Habit[]>("/habits");
}

export function createHabit(habit: NewHabit): Promise<Habit> {
  return request<Habit>("/habits", {
    method: "POST",
    body: JSON.stringify(habit),
  });
}

export function logHabitCompletion(habitId: number, log: NewHabitLog): Promise<HabitLog> {
  return request<HabitLog>(`/habits/${habitId}/logs`, {
    method: "POST",
    body: JSON.stringify(log),
  });
}

export function getHabitStreak(habitId: number): Promise<HabitStreakState> {
  return request<HabitStreakState>(`/habits/${habitId}/streak`);
}

export function getHabitStreakSummary(): Promise<HabitStreakState[]> {
  return request<HabitStreakState[]>("/habits/streak-summary");
}

export function getCurrentWeekHabitLogs(): Promise<HabitLog[]> {
  return request<HabitLog[]>("/habit-logs/week");
}

export function getWeeklyReview(): Promise<WeeklyReviewSummary> {
  return request<WeeklyReviewSummary>("/weekly-review");
}

export function createWeeklyReview(review: NewWeeklyReview): Promise<WeeklyReviewEntry> {
  return request<WeeklyReviewEntry>("/weekly-reviews", {
    method: "POST",
    body: JSON.stringify(review),
  });
}

export function getTodayDashboard(date?: string): Promise<TodayDashboardSummary> {
  const query = date ? `?date=${encodeURIComponent(date)}` : "";
  return request<TodayDashboardSummary>(`/dashboard/today${query}`);
}

export function getDailyBriefing(date?: string, refresh = false): Promise<DailyBriefing> {
  const search = new URLSearchParams();
  if (date) search.set("date", date);
  if (refresh) search.set("refresh", "true");
  const query = search.toString();
  return request<DailyBriefing>(`/dashboard/daily-briefing${query ? `?${query}` : ""}`);
}

export function createDailyCheckIn(checkIn: NewDailyCheckIn): Promise<DailyCheckIn> {
  return request<DailyCheckIn>("/dashboard/daily-check-in", {
    method: "POST",
    body: JSON.stringify(checkIn),
  });
}

export function updateDailyCheckIn(checkInId: number, checkIn: DailyCheckInUpdate): Promise<DailyCheckIn> {
  return request<DailyCheckIn>(`/dashboard/daily-check-in/${checkInId}`, {
    method: "PATCH",
    body: JSON.stringify(checkIn),
  });
}

export function createDailyCloseout(closeout: NewDailyCloseout): Promise<DailyCloseout> {
  return request<DailyCloseout>("/dashboard/daily-closeout", {
    method: "POST",
    body: JSON.stringify(closeout),
  });
}

export function updateDailyCloseout(closeoutId: number, closeout: DailyCloseoutUpdate): Promise<DailyCloseout> {
  return request<DailyCloseout>(`/dashboard/daily-closeout/${closeoutId}`, {
    method: "PATCH",
    body: JSON.stringify(closeout),
  });
}

export function getDashboardWeeklyReview(weekStart?: string): Promise<DashboardWeeklyReviewSummary> {
  const query = weekStart ? `?week_start=${encodeURIComponent(weekStart)}` : "";
  return request<DashboardWeeklyReviewSummary>(`/dashboard/weekly-review${query}`);
}

export function createDashboardWeeklyReview(review: NewWeeklyReview): Promise<WeeklyReviewEntry> {
  return request<WeeklyReviewEntry>("/dashboard/weekly-review", {
    method: "POST",
    body: JSON.stringify(review),
  });
}

export function updateDashboardWeeklyReview(reviewId: number, review: Partial<NewWeeklyReview>): Promise<WeeklyReviewEntry> {
  return request<WeeklyReviewEntry>(`/dashboard/weekly-review/${reviewId}`, {
    method: "PATCH",
    body: JSON.stringify(review),
  });
}

export function completeDashboardWeeklyReview(reviewId: number): Promise<WeeklyReviewEntry> {
  return request<WeeklyReviewEntry>(`/dashboard/weekly-review/${reviewId}/complete`, { method: "POST" });
}

export function generateDashboardWeeklyReviewSummary(weekStart?: string): Promise<WeeklyReviewEntry> {
  return request<WeeklyReviewEntry>("/dashboard/weekly-review/generate-summary", {
    method: "POST",
    body: JSON.stringify({ week_start: weekStart }),
  });
}

export function setupNextWeek(weekStart?: string): Promise<WeeklyReviewSetupSummary> {
  return request<WeeklyReviewSetupSummary>("/dashboard/weekly-review/setup-next-week", {
    method: "POST",
    body: JSON.stringify({ week_start: weekStart }),
  });
}

export function getInsights(params?: { status_filter?: string; source_module?: string; limit?: number }): Promise<Insight[]> {
  const query = new URLSearchParams();
  if (params?.status_filter) query.set("status_filter", params.status_filter);
  if (params?.source_module) query.set("source_module", params.source_module);
  if (params?.limit) query.set("limit", String(params.limit));
  return request<Insight[]>(`/insights${query.size ? `?${query}` : ""}`);
}

export function getActiveInsights(params?: { source_module?: string; limit?: number }): Promise<Insight[]> {
  const query = new URLSearchParams();
  if (params?.source_module) query.set("source_module", params.source_module);
  if (params?.limit) query.set("limit", String(params.limit));
  return request<Insight[]>(`/insights/active${query.size ? `?${query}` : ""}`);
}

export function runInsights(): Promise<InsightRun> {
  return request<InsightRun>("/insights/run", { method: "POST" });
}

export function runTodayInsights(date?: string): Promise<InsightRun> {
  const query = date ? `?date=${encodeURIComponent(date)}` : "";
  return request<InsightRun>(`/insights/run-today${query}`, { method: "POST" });
}

export function runWeeklyInsights(weekStart?: string): Promise<InsightRun> {
  const query = weekStart ? `?week_start=${encodeURIComponent(weekStart)}` : "";
  return request<InsightRun>(`/insights/run-weekly${query}`, { method: "POST" });
}

export function runAIWeeklyInsights(weekStart?: string): Promise<AIWeeklyInsightsRunResponse> {
  const query = weekStart ? `?week_start=${encodeURIComponent(weekStart)}` : "";
  return request<AIWeeklyInsightsRunResponse>(`/insights/run-ai-weekly${query}`, { method: "POST" });
}

export function dismissInsight(insightId: number): Promise<Insight> {
  return request<Insight>(`/insights/${insightId}/dismiss`, { method: "POST" });
}

export function resolveInsight(insightId: number): Promise<Insight> {
  return request<Insight>(`/insights/${insightId}/resolve`, { method: "POST" });
}

export function createActionFromInsight(insightId: number): Promise<ActionItem> {
  return request<ActionItem>(`/insights/${insightId}/create-action`, { method: "POST" });
}

export function createReviewFromInsight(insightId: number): Promise<ReviewItem> {
  return request<ReviewItem>(`/insights/${insightId}/create-review-item`, { method: "POST" });
}

export function getInsightRules(): Promise<InsightRule[]> {
  return request<InsightRule[]>("/insights/rules");
}

export function updateInsightRule(ruleId: number, update: InsightRuleUpdate): Promise<InsightRule> {
  return request<InsightRule>(`/insights/rules/${ruleId}`, {
    method: "PATCH",
    body: JSON.stringify(update),
  });
}

export function seedInsightRules(): Promise<InsightRule[]> {
  return request<InsightRule[]>("/insights/rules/seed-defaults", { method: "POST" });
}

export function getTrendMetrics(params?: { metric_key?: string; source_module?: string; window?: string; limit?: number }): Promise<TrendMetric[]> {
  const query = new URLSearchParams();
  if (params?.metric_key) query.set("metric_key", params.metric_key);
  if (params?.source_module) query.set("source_module", params.source_module);
  if (params?.window) query.set("window", params.window);
  if (params?.limit) query.set("limit", String(params.limit));
  return request<TrendMetric[]>(`/insights/trends${query.size ? `?${query}` : ""}`);
}

export function recalculateInsightTrends(): Promise<TrendMetric[]> {
  return request<TrendMetric[]>("/insights/trends/recalculate", { method: "POST" });
}

export function getInsightRuns(): Promise<InsightRun[]> {
  return request<InsightRun[]>("/insights/runs");
}

export function getScheduleWeek(weekStart?: string): Promise<ScheduleWeek> {
  const query = weekStart ? `?week_start=${encodeURIComponent(weekStart)}` : "";
  return request<ScheduleWeek>(`/schedule/week${query}`, {
    timeoutMs: 15_000,
    timeoutMessage: "The Planner took too long to respond. Please refresh the calendar and try again.",
  });
}

export function generateScheduleWeek(payload: ScheduleGenerateRequest): Promise<ScheduleWeek> {
  return request<ScheduleWeek>("/schedule/generate-week", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function generateScheduleDay(payload: ScheduleGenerateRequest): Promise<ScheduleDay> {
  return request<ScheduleDay>("/schedule/generate-day", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getScheduleRequests(params?: { status_filter?: string; source_module?: string }): Promise<ScheduleRequest[]> {
  const query = new URLSearchParams();
  if (params?.status_filter) query.set("status_filter", params.status_filter);
  if (params?.source_module) query.set("source_module", params.source_module);
  return request<ScheduleRequest[]>(`/scheduling/requests${query.size ? `?${query}` : ""}`);
}

export function createScheduleRequest(requestPayload: NewScheduleRequest): Promise<ScheduleRequest> {
  return request<ScheduleRequest>("/scheduling/requests", {
    method: "POST",
    body: JSON.stringify(requestPayload),
  });
}

export function updateScheduleRequest(requestId: number, requestPayload: ScheduleRequestUpdate): Promise<ScheduleRequest> {
  return request<ScheduleRequest>(`/scheduling/requests/${requestId}`, {
    method: "PATCH",
    body: JSON.stringify(requestPayload),
  });
}

export function scheduleSchedulingRequest(requestId: number): Promise<SchedulingProcessResult> {
  return request<SchedulingProcessResult>(`/scheduling/requests/${requestId}/schedule`, { method: "POST" });
}

export function rejectSchedulingRequest(requestId: number): Promise<ScheduleRequest> {
  return request<ScheduleRequest>(`/scheduling/requests/${requestId}/reject`, { method: "POST" });
}

export function cancelSchedulingRequest(requestId: number): Promise<ScheduleRequest> {
  return request<ScheduleRequest>(`/scheduling/requests/${requestId}/cancel`, { method: "POST" });
}

export function processPendingScheduleRequests(params?: { start_date?: string; end_date?: string }): Promise<SchedulingProcessResult> {
  const query = new URLSearchParams();
  if (params?.start_date) query.set("start_date", params.start_date);
  if (params?.end_date) query.set("end_date", params.end_date);
  return request<SchedulingProcessResult>(`/scheduling/requests/process-pending${query.size ? `?${query}` : ""}`, { method: "POST" });
}

export function findScheduleSlot(payload: ScheduleSlotSearchRequest): Promise<ScheduleSlotProposal> {
  return request<ScheduleSlotProposal>("/scheduling/find-slot", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function placeScheduleSlot(payload: ScheduleSlotPlacementRequest): Promise<TimeBlock> {
  return request<TimeBlock>("/scheduling/place-at-slot", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function generateSchedulingWeek(payload: ScheduleGenerateRequest): Promise<SchedulingProcessResult> {
  return request<SchedulingProcessResult>("/scheduling/generate-week", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function generateSchedulingDay(payload: ScheduleGenerateRequest): Promise<SchedulingProcessResult> {
  return request<SchedulingProcessResult>("/scheduling/generate-day", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getScheduleConflicts(params?: { status_filter?: string }): Promise<ScheduleConflict[]> {
  const query = new URLSearchParams();
  if (params?.status_filter) query.set("status_filter", params.status_filter);
  return request<ScheduleConflict[]>(`/scheduling/conflicts${query.size ? `?${query}` : ""}`);
}

export function getOpenScheduleConflicts(): Promise<ScheduleConflict[]> {
  return request<ScheduleConflict[]>("/scheduling/conflicts/open");
}

export function detectScheduleConflicts(params?: { start_date?: string; end_date?: string }): Promise<ScheduleConflict[]> {
  const query = new URLSearchParams();
  if (params?.start_date) query.set("start_date", params.start_date);
  if (params?.end_date) query.set("end_date", params.end_date);
  return request<ScheduleConflict[]>(`/scheduling/conflicts/detect${query.size ? `?${query}` : ""}`, { method: "POST" });
}

export function resolveScheduleConflict(conflictId: number): Promise<ScheduleConflict> {
  return request<ScheduleConflict>(`/scheduling/conflicts/${conflictId}/resolve`, { method: "POST" });
}

export function dismissScheduleConflict(conflictId: number): Promise<ScheduleConflict> {
  return request<ScheduleConflict>(`/scheduling/conflicts/${conflictId}/dismiss`, { method: "POST" });
}

export function getEnergyProfiles(): Promise<EnergyProfile[]> {
  return request<EnergyProfile[]>("/scheduling/energy-profiles");
}

export function createEnergyProfile(profile: NewEnergyProfile): Promise<EnergyProfile> {
  return request<EnergyProfile>("/scheduling/energy-profiles", {
    method: "POST",
    body: JSON.stringify(profile),
  });
}

export function updateEnergyProfile(profileId: number, profile: EnergyProfileUpdate): Promise<EnergyProfile> {
  return request<EnergyProfile>(`/scheduling/energy-profiles/${profileId}`, {
    method: "PATCH",
    body: JSON.stringify(profile),
  });
}

export function deleteEnergyProfile(profileId: number): Promise<void> {
  return request<void>(`/scheduling/energy-profiles/${profileId}`, { method: "DELETE" });
}

export function getCategoryLoadLimits(): Promise<CategoryLoadLimit[]> {
  return request<CategoryLoadLimit[]>("/scheduling/load-limits");
}

export function createCategoryLoadLimit(limit: NewCategoryLoadLimit): Promise<CategoryLoadLimit> {
  return request<CategoryLoadLimit>("/scheduling/load-limits", {
    method: "POST",
    body: JSON.stringify(limit),
  });
}

export function updateCategoryLoadLimit(limitId: number, limit: CategoryLoadLimitUpdate): Promise<CategoryLoadLimit> {
  return request<CategoryLoadLimit>(`/scheduling/load-limits/${limitId}`, {
    method: "PATCH",
    body: JSON.stringify(limit),
  });
}

export function deleteCategoryLoadLimit(limitId: number): Promise<void> {
  return request<void>(`/scheduling/load-limits/${limitId}`, { method: "DELETE" });
}

export function getRoutines(): Promise<Routine[]> {
  return request<Routine[]>("/routines");
}

export function createRoutine(routine: NewRoutine): Promise<Routine> {
  return request<Routine>("/routines", {
    method: "POST",
    body: JSON.stringify(routine),
  });
}

export function updateRoutine(routineId: number, routine: RoutineUpdate): Promise<Routine> {
  return request<Routine>(`/routines/${routineId}`, {
    method: "PATCH",
    body: JSON.stringify(routine),
  });
}

export function deleteRoutine(routineId: number): Promise<void> {
  return request<void>(`/routines/${routineId}`, {
    method: "DELETE",
  });
}

export function getScheduleTemplates(): Promise<ScheduleTemplate[]> {
  return request<ScheduleTemplate[]>("/schedule-templates");
}

export function createScheduleTemplate(template: NewScheduleTemplate): Promise<ScheduleTemplate> {
  return request<ScheduleTemplate>("/schedule-templates", {
    method: "POST",
    body: JSON.stringify(template),
  });
}

export function updateTimeBlock(blockId: number, block: TimeBlockUpdate): Promise<TimeBlock> {
  return request<TimeBlock>(`/time-blocks/${blockId}`, {
    method: "PATCH",
    body: JSON.stringify(block),
  });
}

export function getGoogleCalendarStatus(): Promise<GoogleCalendarStatus> {
  return request<GoogleCalendarStatus>("/calendar/google/status");
}

export function disconnectGoogleCalendar(): Promise<CalendarIntegration> {
  return request<CalendarIntegration>("/calendar/google/disconnect", {
    method: "POST",
  });
}

export function syncGoogleCalendar(): Promise<GoogleCalendarSyncResult> {
  return request<GoogleCalendarSyncResult>("/calendar/google/sync", {
    method: "POST",
  });
}

export function importGoogleBusyEvents(): Promise<GoogleBusyImportResult> {
  return request<GoogleBusyImportResult>("/calendar/google/import-busy", {
    method: "POST",
  });
}

export function importGoogleExternalEventsToPlanner(): Promise<GooglePlannerImportResult> {
  return request<GooglePlannerImportResult>("/calendar/google/import-external-events", {
    method: "POST",
  });
}

export function getGoogleBusyEvents(): Promise<GoogleBusyEvent[]> {
  return request<GoogleBusyEvent[]>("/calendar/google/busy-events");
}

export function importGoogleBusyEventAsTimeBlock(busyEventId: number): Promise<TimeBlock> {
  return request<TimeBlock>(`/calendar/google/busy-events/${busyEventId}/import-time-block`, {
    method: "POST",
  });
}

export function getGoogleCalendarImportFilters(): Promise<GoogleCalendarImportFilter[]> {
  return request<GoogleCalendarImportFilter[]>("/calendar/google/import-filters");
}

export function createGoogleCalendarImportFilter(payload: GoogleCalendarImportFilterCreate): Promise<GoogleCalendarImportFilter> {
  return request<GoogleCalendarImportFilter>("/calendar/google/import-filters", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateGoogleCalendarImportFilter(filterId: number, payload: GoogleCalendarImportFilterUpdate): Promise<GoogleCalendarImportFilter> {
  return request<GoogleCalendarImportFilter>(`/calendar/google/import-filters/${filterId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function deleteGoogleCalendarImportFilter(filterId: number): Promise<void> {
  return request<void>(`/calendar/google/import-filters/${filterId}`, {
    method: "DELETE",
  });
}

export function cleanupGoogleCalendarImportedBlocks(): Promise<GoogleCalendarImportCleanupResult> {
  return request<GoogleCalendarImportCleanupResult>("/calendar/google/cleanup-imported-blocks", {
    method: "POST",
  });
}

export function getGoogleCalendarCleanupSummary(): Promise<GoogleCalendarCleanupSummary> {
  return request<GoogleCalendarCleanupSummary>("/calendar/google/cleanup/summary");
}

export function archiveStalePrivateGoogleEvents(): Promise<GoogleCalendarCleanupResult> {
  return request<GoogleCalendarCleanupResult>("/calendar/google/cleanup/archive-stale-private", {
    method: "POST",
  });
}

export function runGoogleCalendarCleanup(): Promise<GoogleCalendarCleanupResult> {
  return request<GoogleCalendarCleanupResult>("/calendar/google/cleanup/run", {
    method: "POST",
  });
}

export function fixGoogleLifeAssistantCalendar(): Promise<CalendarIntegration> {
  return request<CalendarIntegration>("/calendar/google/fix-calendar", {
    method: "POST",
  });
}

export function syncGoogleTimeBlock(blockId: number): Promise<CalendarSyncMapping> {
  return request<CalendarSyncMapping>(`/calendar/google/sync/time-block/${blockId}`, {
    method: "POST",
  });
}

export function deleteGoogleCalendarEvent(blockId: number): Promise<TimeBlock> {
  return request<TimeBlock>(`/calendar/google/event/${blockId}`, {
    method: "DELETE",
  });
}

export function getGoogleCalendarSyncLog(): Promise<CalendarSyncMapping[]> {
  return request<CalendarSyncMapping[]>("/calendar/google/sync-log");
}

export function getHouseworkDashboard(): Promise<HouseworkDashboardSummary> {
  return request<HouseworkDashboardSummary>("/housework/dashboard");
}

export function getHomeRooms(): Promise<HomeRoom[]> {
  return request<HomeRoom[]>("/housework/rooms");
}

export function createHomeRoom(room: NewHomeRoom): Promise<HomeRoom> {
  return request<HomeRoom>("/housework/rooms", {
    method: "POST",
    body: JSON.stringify(room),
  });
}

export function updateHomeRoom(roomId: number, room: HomeRoomUpdate): Promise<HomeRoom> {
  return request<HomeRoom>(`/housework/rooms/${roomId}`, {
    method: "PATCH",
    body: JSON.stringify(room),
  });
}

export function deleteHomeRoom(roomId: number): Promise<void> {
  return request<void>(`/housework/rooms/${roomId}`, { method: "DELETE" });
}

export function getHomeZones(roomId?: number): Promise<HomeZone[]> {
  const query = roomId ? `?room_id=${roomId}` : "";
  return request<HomeZone[]>(`/housework/zones${query}`);
}

export function createHomeZone(roomId: number, zone: NewHomeZone): Promise<HomeZone> {
  return request<HomeZone>(`/housework/rooms/${roomId}/zones`, {
    method: "POST",
    body: JSON.stringify(zone),
  });
}

export function updateHomeZone(zoneId: number, zone: HomeZoneUpdate): Promise<HomeZone> {
  return request<HomeZone>(`/housework/zones/${zoneId}`, {
    method: "PATCH",
    body: JSON.stringify(zone),
  });
}

export function deleteHomeZone(zoneId: number): Promise<void> {
  return request<void>(`/housework/zones/${zoneId}`, { method: "DELETE" });
}

export function getHomePhotos(): Promise<HomePhoto[]> {
  return request<HomePhoto[]>("/housework/photos");
}

export async function uploadHomePhoto(payload: {
  file: File;
  room_id?: number | null;
  zone_id?: number | null;
  notes?: string | null;
  privacy_flag?: string;
}): Promise<HomePhotoUploadResult> {
  const body = new FormData();
  body.append("file", payload.file);
  if (payload.room_id) body.append("room_id", String(payload.room_id));
  if (payload.zone_id) body.append("zone_id", String(payload.zone_id));
  if (payload.notes) body.append("notes", payload.notes);
  if (payload.privacy_flag) body.append("privacy_flag", payload.privacy_flag);
  const response = await fetch(`${API_BASE_URL}/housework/photos/upload`, {
    method: "POST",
    headers: authHeaders(false),
    body,
  });
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response, "/housework/photos/upload"));
  }
  return (await response.json()) as HomePhotoUploadResult;
}

export function updateHomePhoto(photoId: number, photo: HomePhotoUpdate): Promise<HomePhoto> {
  return request<HomePhoto>(`/housework/photos/${photoId}`, {
    method: "PATCH",
    body: JSON.stringify(photo),
  });
}

export function deleteHomePhoto(photoId: number): Promise<void> {
  return request<void>(`/housework/photos/${photoId}`, { method: "DELETE" });
}

export function archiveHomePhoto(photoId: number): Promise<HomePhoto> {
  return request<HomePhoto>(`/housework/photos/${photoId}/archive`, { method: "POST" });
}

export function analyzeHomePhoto(photoId: number, payload: HomePhotoAnalyzeRequest): Promise<HomePhotoAssessment> {
  return request<HomePhotoAssessment>(`/housework/photos/${photoId}/analyze`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getHomePhotoAssessments(): Promise<HomePhotoAssessment[]> {
  return request<HomePhotoAssessment[]>("/housework/assessments");
}

export function generateAssessmentJobs(assessmentId: number): Promise<CleaningJob[]> {
  return request<CleaningJob[]>(`/housework/assessments/${assessmentId}/generate-jobs`, { method: "POST" });
}

export function approveAssessmentJobs(assessmentId: number): Promise<CleaningJob[]> {
  return request<CleaningJob[]>(`/housework/assessments/${assessmentId}/approve-jobs`, { method: "POST" });
}

export function rejectAssessment(assessmentId: number): Promise<HomePhotoAssessment> {
  return request<HomePhotoAssessment>(`/housework/assessments/${assessmentId}/reject`, { method: "POST" });
}

export function generateRoomCleaningJobInventory(roomId: number, photoIds?: number[] | null): Promise<CleaningJob[]> {
  return request<CleaningJob[]>(`/housework/rooms/${roomId}/generate-job-inventory`, {
    method: "POST",
    body: JSON.stringify({ photo_ids: photoIds ?? null }),
  });
}

export function getCleaningJobs(params?: { status_filter?: string; room_id?: number; max_minutes?: number }): Promise<CleaningJob[]> {
  const search = new URLSearchParams();
  if (params?.status_filter) search.set("status_filter", params.status_filter);
  if (params?.room_id) search.set("room_id", String(params.room_id));
  if (params?.max_minutes) search.set("max_minutes", String(params.max_minutes));
  const query = search.toString();
  return request<CleaningJob[]>(`/housework/jobs${query ? `?${query}` : ""}`);
}

export function createCleaningJob(job: NewCleaningJob): Promise<CleaningJob> {
  return request<CleaningJob>("/housework/jobs", {
    method: "POST",
    body: JSON.stringify(job),
  });
}

export function updateCleaningJob(jobId: number, job: CleaningJobUpdate): Promise<CleaningJob> {
  return request<CleaningJob>(`/housework/jobs/${jobId}`, {
    method: "PATCH",
    body: JSON.stringify(job),
  });
}

export function approveCleaningJob(jobId: number): Promise<CleaningJob> {
  return request<CleaningJob>(`/housework/jobs/${jobId}/approve`, { method: "POST" });
}

export function completeCleaningJob(jobId: number): Promise<CleaningJob> {
  return request<CleaningJob>(`/housework/jobs/${jobId}/complete`, { method: "POST" });
}

export function skipCleaningJob(jobId: number): Promise<CleaningJob> {
  return request<CleaningJob>(`/housework/jobs/${jobId}/skip`, { method: "POST" });
}

export function splitCleaningJob(jobId: number, chunkMinutes?: number): Promise<CleaningJobChunk[]> {
  return request<CleaningJobChunk[]>(`/housework/jobs/${jobId}/split`, {
    method: "POST",
    body: JSON.stringify({ chunk_minutes: chunkMinutes ?? null }),
  });
}

export function scheduleCleaningJob(jobId: number, date?: string): Promise<HouseworkScheduleResult> {
  return request<HouseworkScheduleResult>(`/housework/jobs/${jobId}/request-schedule`, {
    method: "POST",
    body: JSON.stringify({ date: date ?? null }),
  });
}

export function getCleaningChunks(statusFilter?: string): Promise<CleaningJobChunk[]> {
  const query = statusFilter ? `?status_filter=${encodeURIComponent(statusFilter)}` : "";
  return request<CleaningJobChunk[]>(`/housework/chunks${query}`);
}

export function updateCleaningChunk(chunkId: number, chunk: CleaningJobChunkUpdate): Promise<CleaningJobChunk> {
  return request<CleaningJobChunk>(`/housework/chunks/${chunkId}`, {
    method: "PATCH",
    body: JSON.stringify(chunk),
  });
}

export function completeCleaningChunk(chunkId: number): Promise<CleaningJobChunk> {
  return request<CleaningJobChunk>(`/housework/chunks/${chunkId}/complete`, { method: "POST" });
}

export function skipCleaningChunk(chunkId: number): Promise<CleaningJobChunk> {
  return request<CleaningJobChunk>(`/housework/chunks/${chunkId}/skip`, { method: "POST" });
}

export function scheduleCleaningChunk(chunkId: number, date?: string): Promise<ScheduleRequest> {
  return request<ScheduleRequest>(`/housework/chunks/${chunkId}/request-schedule`, {
    method: "POST",
    body: JSON.stringify({ date: date ?? null }),
  });
}

export function getCleaningTemplates(): Promise<CleaningTemplate[]> {
  return request<CleaningTemplate[]>("/housework/templates");
}

export function createCleaningTemplate(template: NewCleaningTemplate): Promise<CleaningTemplate> {
  return request<CleaningTemplate>("/housework/templates", {
    method: "POST",
    body: JSON.stringify(template),
  });
}

export function updateCleaningTemplate(templateId: number, template: CleaningTemplateUpdate): Promise<CleaningTemplate> {
  return request<CleaningTemplate>(`/housework/templates/${templateId}`, {
    method: "PATCH",
    body: JSON.stringify(template),
  });
}

export function seedCleaningTemplates(): Promise<CleaningTemplate[]> {
  return request<CleaningTemplate[]>("/housework/templates/seed-defaults", { method: "POST" });
}

export function getHouseworkSupplies(): Promise<HouseworkSupply[]> {
  return request<HouseworkSupply[]>("/housework/supplies");
}

export function createHouseworkSupply(supply: NewHouseworkSupply): Promise<HouseworkSupply> {
  return request<HouseworkSupply>("/housework/supplies", {
    method: "POST",
    body: JSON.stringify(supply),
  });
}

export function updateHouseworkSupply(supplyId: number, supply: HouseworkSupplyUpdate): Promise<HouseworkSupply> {
  return request<HouseworkSupply>(`/housework/supplies/${supplyId}`, {
    method: "PATCH",
    body: JSON.stringify(supply),
  });
}

export function deleteHouseworkSupply(supplyId: number): Promise<void> {
  return request<void>(`/housework/supplies/${supplyId}`, { method: "DELETE" });
}

export function getLowStockHouseworkSupplies(): Promise<HouseworkSupply[]> {
  return request<HouseworkSupply[]>("/housework/supplies/low-stock");
}

export function generateHouseworkWeek(weekStart?: string): Promise<HouseworkScheduleResult> {
  return request<HouseworkScheduleResult>("/housework/schedule/generate-week", {
    method: "POST",
    body: JSON.stringify({ week_start: weekStart ?? null }),
  });
}

export function generateHouseworkDay(date?: string): Promise<HouseworkScheduleResult> {
  return request<HouseworkScheduleResult>("/housework/schedule/generate-day", {
    method: "POST",
    body: JSON.stringify({ date: date ?? null }),
  });
}

export function getHouseworkWeek(weekStart?: string): Promise<HouseworkScheduleResult> {
  const query = weekStart ? `?week_start=${encodeURIComponent(weekStart)}` : "";
  return request<HouseworkScheduleResult>(`/housework/schedule/week${query}`);
}

export function getHouseworkToday(): Promise<HouseworkScheduleResult> {
  return request<HouseworkScheduleResult>("/housework/schedule/today");
}

export function rescheduleSkippedHousework(): Promise<HouseworkScheduleResult> {
  return request<HouseworkScheduleResult>("/housework/schedule/reschedule-skipped", { method: "POST" });
}

export function getHouseworkSettings(): Promise<HouseworkSettings> {
  return request<HouseworkSettings>("/housework/settings");
}

export function updateHouseworkSettings(settings: HouseworkSettingsUpdate): Promise<HouseworkSettings> {
  return request<HouseworkSettings>("/housework/settings", {
    method: "PATCH",
    body: JSON.stringify(settings),
  });
}

export function getFinanceDashboard(month?: string): Promise<FinanceDashboardSummary> {
  const query = month ? `?month=${encodeURIComponent(month)}` : "";
  return request<FinanceDashboardSummary>(`/finance/dashboard${query}`);
}

export function getFinancialAccounts(): Promise<FinancialAccount[]> {
  return request<FinancialAccount[]>("/finance/accounts");
}

export function createFinancialAccount(account: NewFinancialAccount): Promise<FinancialAccount> {
  return request<FinancialAccount>("/finance/accounts", {
    method: "POST",
    body: JSON.stringify(account),
  });
}

export function updateFinancialAccount(accountId: number, account: FinancialAccountUpdate): Promise<FinancialAccount> {
  return request<FinancialAccount>(`/finance/accounts/${accountId}`, {
    method: "PATCH",
    body: JSON.stringify(account),
  });
}

export function getTransactionCategories(): Promise<TransactionCategory[]> {
  return request<TransactionCategory[]>("/finance/categories");
}

export function createTransactionCategory(category: NewTransactionCategory): Promise<TransactionCategory> {
  return request<TransactionCategory>("/finance/categories", {
    method: "POST",
    body: JSON.stringify(category),
  });
}

export function updateTransactionCategory(categoryId: number, category: TransactionCategoryUpdate): Promise<TransactionCategory> {
  return request<TransactionCategory>(`/finance/categories/${categoryId}`, {
    method: "PATCH",
    body: JSON.stringify(category),
  });
}

export function getFinanceTransactions(): Promise<FinanceTransaction[]> {
  return request<FinanceTransaction[]>("/finance/transactions");
}

export function createFinanceTransaction(transaction: NewFinanceTransaction): Promise<FinanceTransaction> {
  return request<FinanceTransaction>("/finance/transactions", {
    method: "POST",
    body: JSON.stringify(transaction),
  });
}

export function updateFinanceTransaction(transactionId: number, transaction: FinanceTransactionUpdate): Promise<FinanceTransaction> {
  return request<FinanceTransaction>(`/finance/transactions/${transactionId}`, {
    method: "PATCH",
    body: JSON.stringify(transaction),
  });
}

export function getBudgets(): Promise<Budget[]> {
  return request<Budget[]>("/finance/budgets");
}

export function createBudget(budget: NewBudget): Promise<Budget> {
  return request<Budget>("/finance/budgets", {
    method: "POST",
    body: JSON.stringify(budget),
  });
}

export function updateBudget(budgetId: number, budget: BudgetUpdate): Promise<Budget> {
  return request<Budget>(`/finance/budgets/${budgetId}`, {
    method: "PATCH",
    body: JSON.stringify(budget),
  });
}

export function getBills(): Promise<Bill[]> {
  return request<Bill[]>("/finance/bills");
}

export function createBill(bill: NewBill): Promise<Bill> {
  return request<Bill>("/finance/bills", {
    method: "POST",
    body: JSON.stringify(bill),
  });
}

export function updateBill(billId: number, bill: BillUpdate): Promise<Bill> {
  return request<Bill>(`/finance/bills/${billId}`, {
    method: "PATCH",
    body: JSON.stringify(bill),
  });
}

export function getDebts(): Promise<Debt[]> {
  return request<Debt[]>("/finance/debts");
}

export function createDebt(debt: NewDebt): Promise<Debt> {
  return request<Debt>("/finance/debts", {
    method: "POST",
    body: JSON.stringify(debt),
  });
}

export function updateDebt(debtId: number, debt: DebtUpdate): Promise<Debt> {
  return request<Debt>(`/finance/debts/${debtId}`, {
    method: "PATCH",
    body: JSON.stringify(debt),
  });
}

export function getSavingsGoals(): Promise<SavingsGoal[]> {
  return request<SavingsGoal[]>("/finance/goals");
}

export function createSavingsGoal(goal: NewSavingsGoal): Promise<SavingsGoal> {
  return request<SavingsGoal>("/finance/goals", {
    method: "POST",
    body: JSON.stringify(goal),
  });
}

export function updateSavingsGoal(goalId: number, goal: SavingsGoalUpdate): Promise<SavingsGoal> {
  return request<SavingsGoal>(`/finance/goals/${goalId}`, {
    method: "PATCH",
    body: JSON.stringify(goal),
  });
}

export function getFinanceImportSettings(): Promise<FinanceImportSettings> {
  return request<FinanceImportSettings>("/finance/import-settings");
}

export function updateFinanceImportSettings(settings: FinanceImportSettingsUpdate): Promise<FinanceImportSettings> {
  return request<FinanceImportSettings>("/finance/import-settings", {
    method: "PATCH",
    body: JSON.stringify(settings),
  });
}

export function getFinanceImportStatus(): Promise<FinanceImportStatus> {
  return request<FinanceImportStatus>("/finance/imports/status");
}

export function scanFinanceImports(): Promise<FinanceImportScanResult> {
  return request<FinanceImportScanResult>("/finance/imports/scan-now", {
    method: "POST",
  });
}

export async function uploadFinanceImportFile(file: File, accountId?: number | null, accountMode: "auto" | "selected" = "auto"): Promise<FinanceImportRun> {
  const body = new FormData();
  body.append("file", file);
  body.append("account_mode", accountId ? "selected" : accountMode);
  if (accountId) body.append("account_id", String(accountId));
  return request<FinanceImportRun>("/finance/imports/upload", {
    method: "POST",
    body,
    timeoutMs: 90_000,
    timeoutMessage: "The finance upload is still taking too long. The file may be large or the parser may be stuck; refresh Finance before trying again.",
  });
}

export function cleanupFinanceImports(): Promise<FinanceCleanupResult> {
  return request<FinanceCleanupResult>("/finance/imports/cleanup", {
    method: "POST",
  });
}

export function openFinanceInbox(): Promise<FinanceOpenInboxResult> {
  return request<FinanceOpenInboxResult>("/finance/imports/open-inbox", {
    method: "POST",
  });
}

export function getFinanceImportRuns(): Promise<FinanceImportRun[]> {
  return request<FinanceImportRun[]>("/finance/import-runs");
}

export function getFinanceImportRun(runId: number): Promise<FinanceImportRun> {
  return request<FinanceImportRun>(`/finance/import-runs/${runId}`);
}

export function getFinanceImportRunRows(runId: number): Promise<FinanceImportRunRows> {
  return request<FinanceImportRunRows>(`/finance/import-runs/${runId}/raw-transactions`);
}

export function mapFinanceImportRunAccount(runId: number, accountId: number): Promise<FinanceImportRun> {
  return request<FinanceImportRun>(`/finance/import-runs/${runId}/account`, {
    method: "PATCH",
    body: JSON.stringify({ final_account_id: accountId, confirm_mismatch: true }),
  });
}

export function getFinanceImportReviewRows(): Promise<FinanceImportReviewRows> {
  return request<FinanceImportReviewRows>("/finance/imports/review");
}

export function updateImportedTransactionRaw(rawId: number, row: ImportedTransactionRawUpdate): Promise<ImportedTransactionRaw> {
  return request<ImportedTransactionRaw>(`/finance/imports/raw/${rawId}`, {
    method: "PATCH",
    body: JSON.stringify(row),
  });
}

export function approveImportedTransactionRaw(rawId: number): Promise<FinanceTransaction> {
  return request<FinanceTransaction>(`/finance/imports/raw/${rawId}/approve`, {
    method: "POST",
  });
}

export function excludeImportedTransactionRaw(rawId: number): Promise<ImportedTransactionRaw> {
  return request<ImportedTransactionRaw>(`/finance/imports/raw/${rawId}/exclude`, {
    method: "POST",
  });
}

export function bulkApproveImportedTransactionRows(rawIds: number[], categoryId?: number | null, transactionType?: string | null): Promise<BulkActionSummary> {
  return request<BulkActionSummary>("/finance/imports/raw/bulk/approve", {
    method: "POST",
    body: JSON.stringify({ item_ids: rawIds, category_id: categoryId ?? null, transaction_type: transactionType ?? null }),
  });
}

export function bulkExcludeImportedTransactionRows(rawIds: number[]): Promise<BulkActionSummary> {
  return request<BulkActionSummary>("/finance/imports/raw/bulk/exclude", {
    method: "POST",
    body: JSON.stringify({ item_ids: rawIds }),
  });
}

export function getFinancialStatements(): Promise<FinancialStatement[]> {
  return request<FinancialStatement[]>("/finance/statements");
}

export function getStatementTransactions(statementId: number): Promise<StatementTransactionRaw[]> {
  return request<StatementTransactionRaw[]>(`/finance/statements/${statementId}/transactions`);
}

export function updateStatementTransactionRaw(rawId: number, row: StatementTransactionRawUpdate): Promise<StatementTransactionRaw> {
  return request<StatementTransactionRaw>(`/finance/statements/raw-transactions/${rawId}`, {
    method: "PATCH",
    body: JSON.stringify(row),
  });
}

export function approveStatementTransactionRaw(rawId: number): Promise<FinanceTransaction> {
  return request<FinanceTransaction>(`/finance/statements/raw-transactions/${rawId}/approve`, {
    method: "POST",
  });
}

export function excludeStatementTransactionRaw(rawId: number): Promise<StatementTransactionRaw> {
  return request<StatementTransactionRaw>(`/finance/statements/raw-transactions/${rawId}/exclude`, {
    method: "POST",
  });
}

export function bulkApproveStatementTransactionRows(rawIds: number[]): Promise<BulkActionSummary> {
  return request<BulkActionSummary>("/finance/statements/raw-transactions/bulk/approve", {
    method: "POST",
    body: JSON.stringify({ item_ids: rawIds }),
  });
}

export function bulkExcludeStatementTransactionRows(rawIds: number[]): Promise<BulkActionSummary> {
  return request<BulkActionSummary>("/finance/statements/raw-transactions/bulk/exclude", {
    method: "POST",
    body: JSON.stringify({ item_ids: rawIds }),
  });
}

export function approveFinancialStatement(statementId: number): Promise<FinanceTransaction[]> {
  return request<FinanceTransaction[]>(`/finance/statements/${statementId}/approve`, {
    method: "POST",
  });
}

export function rejectFinancialStatement(statementId: number): Promise<FinancialStatement> {
  return request<FinancialStatement>(`/finance/statements/${statementId}/reject`, {
    method: "POST",
  });
}

export function getTransactionImportRules(): Promise<TransactionImportRule[]> {
  return request<TransactionImportRule[]>("/finance/import-rules");
}

export function createTransactionImportRule(rule: NewTransactionImportRule): Promise<TransactionImportRule> {
  return request<TransactionImportRule>("/finance/import-rules", {
    method: "POST",
    body: JSON.stringify(rule),
  });
}

export function updateTransactionImportRule(ruleId: number, rule: TransactionImportRuleUpdate): Promise<TransactionImportRule> {
  return request<TransactionImportRule>(`/finance/import-rules/${ruleId}`, {
    method: "PATCH",
    body: JSON.stringify(rule),
  });
}

export function applyTransactionImportRule(ruleId: number): Promise<{ updated_transactions: number; updated_raw_rows: number }> {
  return request<{ updated_transactions: number; updated_raw_rows: number }>(`/finance/import-rules/${ruleId}/apply-retroactively`, {
    method: "POST",
  });
}

export function getAccountImportAliases(): Promise<AccountImportAlias[]> {
  return request<AccountImportAlias[]>("/finance/account-aliases");
}

export function createAccountImportAlias(alias: NewAccountImportAlias): Promise<AccountImportAlias> {
  return request<AccountImportAlias>("/finance/account-aliases", {
    method: "POST",
    body: JSON.stringify(alias),
  });
}

export function updateAccountImportAlias(aliasId: number, alias: AccountImportAliasUpdate): Promise<AccountImportAlias> {
  return request<AccountImportAlias>(`/finance/account-aliases/${aliasId}`, {
    method: "PATCH",
    body: JSON.stringify(alias),
  });
}

export function getMealsDashboard(weekStart?: string): Promise<MealsDashboardSummary> {
  const query = weekStart ? `?week_start=${encodeURIComponent(weekStart)}` : "";
  return request<MealsDashboardSummary>(`/meals/dashboard${query}`);
}

export function getTodaysMeals(): Promise<TodayMealsSummary> {
  return request<TodayMealsSummary>("/meals/today");
}

export function getMealGroceryCategories(): Promise<string[]> {
  return request<string[]>("/meals/grocery-categories");
}

export function getRecipeTags(): Promise<RecipeTag[]> {
  return request<RecipeTag[]>("/meals/tags");
}

export function createRecipeTag(tag: NewRecipeTag): Promise<RecipeTag> {
  return request<RecipeTag>("/meals/tags", {
    method: "POST",
    body: JSON.stringify(tag),
  });
}

export function getRecipes(params?: {
  search?: string;
  meal_type?: string;
  favorite?: boolean;
  high_protein?: boolean;
  high_fiber?: boolean;
  quick?: boolean;
  max_time?: number | null;
}): Promise<Recipe[]> {
  const search = new URLSearchParams();
  if (params?.search) search.set("search", params.search);
  if (params?.meal_type) search.set("meal_type", params.meal_type);
  if (params?.favorite !== undefined) search.set("favorite", String(params.favorite));
  if (params?.high_protein) search.set("high_protein", "true");
  if (params?.high_fiber) search.set("high_fiber", "true");
  if (params?.quick) search.set("quick", "true");
  if (params?.max_time) search.set("max_time", String(params.max_time));
  const query = search.toString();
  return request<Recipe[]>(`/meals/recipes${query ? `?${query}` : ""}`);
}

export function getRecipePossibleDuplicates(): Promise<RecipePossibleDuplicate[]> {
  return request<RecipePossibleDuplicate[]>("/meals/possible-duplicates");
}

export function confirmRecipeDuplicate(duplicateId: number): Promise<RecipePossibleDuplicate> {
  return request<RecipePossibleDuplicate>(`/meals/possible-duplicates/${duplicateId}/confirm-duplicate`, {
    method: "POST",
  });
}

export function confirmRecipeDistinct(duplicateId: number): Promise<RecipePossibleDuplicate> {
  return request<RecipePossibleDuplicate>(`/meals/possible-duplicates/${duplicateId}/confirm-distinct`, {
    method: "POST",
  });
}

export function createRecipe(recipe: NewRecipe): Promise<Recipe> {
  return request<Recipe>("/meals/recipes", {
    method: "POST",
    body: JSON.stringify(recipe),
  });
}

export function getRecipe(recipeId: number): Promise<RecipeDetail> {
  return request<RecipeDetail>(`/meals/recipes/${recipeId}`);
}

export function generateRecipeImage(recipeId: number): Promise<Recipe> {
  return request<Recipe>(`/meals/recipes/${recipeId}/generate_image`, {
    method: "POST",
    timeoutMs: 120_000,
    timeoutMessage: "Recipe image generation timed out. Refresh Meals before trying again.",
  });
}

export function generateMissingRecipeImages(): Promise<RecipeImageBatchResult> {
  return request<RecipeImageBatchResult>("/meals/recipes/generate_missing_images", {
    method: "POST",
    timeoutMs: 300_000,
    timeoutMessage: "Recipe image batch generation timed out. Refresh Meals before trying again; some images may have saved.",
  });
}

export function updateRecipe(recipeId: number, recipe: RecipeUpdate): Promise<Recipe> {
  return request<Recipe>(`/meals/recipes/${recipeId}`, {
    method: "PATCH",
    body: JSON.stringify(recipe),
  });
}

export function deleteRecipe(recipeId: number): Promise<void> {
  return request<void>(`/meals/recipes/${recipeId}`, {
    method: "DELETE",
  });
}

export function createRecipeIngredient(recipeId: number, ingredient: NewRecipeIngredient): Promise<RecipeIngredient> {
  return request<RecipeIngredient>(`/meals/recipes/${recipeId}/ingredients`, {
    method: "POST",
    body: JSON.stringify(ingredient),
  });
}

export function updateRecipeIngredient(ingredientId: number, ingredient: RecipeIngredientUpdate): Promise<RecipeIngredient> {
  return request<RecipeIngredient>(`/meals/recipes/ingredients/${ingredientId}`, {
    method: "PATCH",
    body: JSON.stringify(ingredient),
  });
}

export function deleteRecipeIngredient(ingredientId: number): Promise<void> {
  return request<void>(`/meals/recipes/ingredients/${ingredientId}`, {
    method: "DELETE",
  });
}

export function createRecipeInstruction(recipeId: number, instruction: NewRecipeInstruction): Promise<RecipeInstruction> {
  return request<RecipeInstruction>(`/meals/recipes/${recipeId}/instructions`, {
    method: "POST",
    body: JSON.stringify(instruction),
  });
}

export function updateRecipeInstruction(instructionId: number, instruction: RecipeInstructionUpdate): Promise<RecipeInstruction> {
  return request<RecipeInstruction>(`/meals/recipes/instructions/${instructionId}`, {
    method: "PATCH",
    body: JSON.stringify(instruction),
  });
}

export function deleteRecipeInstruction(instructionId: number): Promise<void> {
  return request<void>(`/meals/recipes/instructions/${instructionId}`, {
    method: "DELETE",
  });
}

export function toggleRecipeFavorite(recipeId: number): Promise<Recipe> {
  return request<Recipe>(`/meals/recipes/${recipeId}/favorite`, {
    method: "POST",
  });
}

export function addRecipeTag(recipeId: number, tagId: number): Promise<RecipeDetail> {
  return request<RecipeDetail>(`/meals/recipes/${recipeId}/tags/${tagId}`, {
    method: "POST",
  });
}

export function removeRecipeTag(recipeId: number, tagId: number): Promise<void> {
  return request<void>(`/meals/recipes/${recipeId}/tags/${tagId}`, {
    method: "DELETE",
  });
}

export function importRecipeUrl(sourceUrl: string): Promise<RecipeImportUrlResponse> {
  return request<RecipeImportUrlResponse>("/meals/imports/url", {
    method: "POST",
    body: JSON.stringify({ source_url: sourceUrl }),
    timeoutMs: 25_000,
    timeoutMessage: "Recipe URL import timed out after 25 seconds. The source site may be slow or blocking the backend fetch. Try opening the import list in a moment to see whether a run was saved.",
  });
}

export function importRecipeUrls(urls: string[]): Promise<BulkRecipeImportSummary> {
  return request<BulkRecipeImportSummary>("/meals/imports/bulk-urls", {
    method: "POST",
    body: JSON.stringify({ urls }),
    timeoutMs: 60_000,
    timeoutMessage: "Bulk recipe import timed out after 60 seconds. Some URLs may still have saved import runs; refresh the import list before retrying.",
  });
}

export function suggestRecipeImportUrls(): Promise<AIRecipeImportSuggestionResponse> {
  return request<AIRecipeImportSuggestionResponse>("/meals/recipes/suggest-imports", {
    method: "POST",
    timeoutMs: 45_000,
    timeoutMessage: "Recipe import suggestions timed out. Try again in a minute, or paste known recipe URLs directly.",
  });
}

export function getRecipeImports(): Promise<RecipeImportRun[]> {
  return request<RecipeImportRun[]>("/meals/imports");
}

export function getRecipeImport(importRunId: number): Promise<RecipeImportDetail> {
  return request<RecipeImportDetail>(`/meals/imports/${importRunId}`);
}

export function approveRecipeImport(importRunId: number): Promise<Recipe> {
  return request<Recipe>(`/meals/imports/${importRunId}/approve`, {
    method: "POST",
  });
}

export function rejectRecipeImport(importRunId: number): Promise<RecipeImportRun> {
  return request<RecipeImportRun>(`/meals/imports/${importRunId}/reject`, {
    method: "POST",
  });
}

export function createRecipeSiteImport(payload: RecipeSiteImportCreateRequest): Promise<RecipeSiteImportRun> {
  return request<RecipeSiteImportRun>("/meals/site-imports", {
    method: "POST",
    body: JSON.stringify(payload),
    timeoutMs: 60_000,
    timeoutMessage: "Creating the recipe site import run timed out. Refresh the import list once before retrying; the backend may have saved the run after the screen stopped waiting.",
  });
}

export function getRecipeSiteImports(): Promise<RecipeSiteImportRun[]> {
  return request<RecipeSiteImportRun[]>("/meals/site-imports");
}

export function getRecipeSiteRecommendedSources(): Promise<RecipeSiteRecommendedSource[]> {
  return request<RecipeSiteRecommendedSource[]>("/meals/site-imports/recommended-sources");
}

export function getRecipeSiteImport(runId: number): Promise<RecipeSiteImportRun> {
  return request<RecipeSiteImportRun>(`/meals/site-imports/${runId}`);
}

export function discoverRecipeSiteImport(runId: number, sitemapOnly = false): Promise<RecipeSiteImportRun> {
  return request<RecipeSiteImportRun>(`/meals/site-imports/${runId}/discover?sitemap_only=${String(sitemapOnly)}`, {
    method: "POST",
    timeoutMs: 60_000,
    timeoutMessage: "Recipe site discovery timed out after 60 seconds. The backend may still be checking sitemaps; open the import run in a moment to see whether candidates were saved.",
  });
}

export function parseRecipeSiteImportPreviews(runId: number, limit?: number | null): Promise<RecipeSiteImportRun> {
  const query = limit ? `?limit=${encodeURIComponent(String(limit))}` : "";
  return request<RecipeSiteImportRun>(`/meals/site-imports/${runId}/parse-previews${query}`, {
    method: "POST",
    timeoutMs: 35_000,
    timeoutMessage: "Recipe preview parsing timed out for this batch. Some pages may still have been checked; refresh the import run before retrying.",
  });
}

export function getRecipeSiteImportCandidates(runId: number): Promise<RecipeSiteCandidateUrl[]> {
  return request<RecipeSiteCandidateUrl[]>(`/meals/site-imports/${runId}/candidates`);
}

export function getRecipeSiteImportItems(runId: number): Promise<RecipeBulkImportItem[]> {
  return request<RecipeBulkImportItem[]>(`/meals/site-imports/${runId}/items`);
}

export function importSelectedSiteRecipes(runId: number, payload: { candidate_ids?: number[]; item_ids?: number[] }): Promise<RecipeBulkImportItem[]> {
  return request<RecipeBulkImportItem[]>(`/meals/site-imports/${runId}/import-selected`, {
    method: "POST",
    body: JSON.stringify({ candidate_ids: payload.candidate_ids ?? [], item_ids: payload.item_ids ?? [] }),
  });
}

export function createRecipeFeedback(recipeId: number, payload: NewRecipeFeedback): Promise<RecipeFeedback> {
  return request<RecipeFeedback>(`/meals/recipes/${recipeId}/feedback`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getRecipeFeedback(recipeId: number): Promise<RecipeFeedback[]> {
  return request<RecipeFeedback[]>(`/meals/recipes/${recipeId}/feedback`);
}

export function updateRecipeFeedback(feedbackId: number, payload: RecipeFeedbackUpdate): Promise<RecipeFeedback> {
  return request<RecipeFeedback>(`/meals/recipes/feedback/${feedbackId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function markRecipeFavorite(recipeId: number): Promise<Recipe> {
  return request<Recipe>(`/meals/recipes/${recipeId}/mark-favorite`, {
    method: "POST",
  });
}

export function markRecipeDoNotSuggest(recipeId: number): Promise<Recipe> {
  return request<Recipe>(`/meals/recipes/${recipeId}/do-not-suggest`, {
    method: "POST",
  });
}

export function markRecipeNeedsModification(recipeId: number): Promise<Recipe> {
  return request<Recipe>(`/meals/recipes/${recipeId}/needs-modification`, {
    method: "POST",
  });
}

export function markMealPlanEntryMade(entryId: number, payload?: { feedback?: NewRecipeFeedback | null }): Promise<MealPlanEntry> {
  return request<MealPlanEntry>(`/meals/plans/entries/${entryId}/mark-made`, {
    method: "POST",
    body: JSON.stringify(payload ?? {}),
  });
}

export function markMealPlanEntrySkipped(entryId: number): Promise<MealPlanEntry> {
  return request<MealPlanEntry>(`/meals/plans/entries/${entryId}/mark-skipped`, {
    method: "POST",
  });
}

export function generateRecipeRecommendations(payload: RecipeRecommendationGenerateRequest): Promise<RecipeRecommendationRun> {
  return request<RecipeRecommendationRun>("/meals/recommendations/generate", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getRecipeRecommendations(): Promise<RecipeRecommendation[]> {
  return request<RecipeRecommendation[]>("/meals/recommendations");
}

export function planRecipeRecommendation(recommendationId: number): Promise<RecipeRecommendation> {
  return request<RecipeRecommendation>(`/meals/recommendations/${recommendationId}/plan`, {
    method: "POST",
  });
}

export function dismissRecipeRecommendation(recommendationId: number): Promise<RecipeRecommendation> {
  return request<RecipeRecommendation>(`/meals/recommendations/${recommendationId}/dismiss`, {
    method: "POST",
  });
}

export function getMealPlans(): Promise<MealPlan[]> {
  return request<MealPlan[]>("/meals/plans");
}

export function createMealPlan(plan: NewMealPlan): Promise<MealPlan> {
  return request<MealPlan>("/meals/plans", {
    method: "POST",
    body: JSON.stringify(plan),
  });
}

export function getMealPlan(planId: number): Promise<MealPlanDetail> {
  return request<MealPlanDetail>(`/meals/plans/${planId}`);
}

export function updateMealPlan(planId: number, plan: MealPlanUpdate): Promise<MealPlan> {
  return request<MealPlan>(`/meals/plans/${planId}`, {
    method: "PATCH",
    body: JSON.stringify(plan),
  });
}

export function deleteMealPlan(planId: number): Promise<void> {
  return request<void>(`/meals/plans/${planId}`, {
    method: "DELETE",
  });
}

export function createMealPlanEntry(planId: number, entry: NewMealPlanEntry): Promise<MealPlanEntry> {
  return request<MealPlanEntry>(`/meals/plans/${planId}/entries`, {
    method: "POST",
    body: JSON.stringify(entry),
  });
}

export function updateMealPlanEntry(entryId: number, entry: MealPlanEntryUpdate): Promise<MealPlanEntry> {
  return request<MealPlanEntry>(`/meals/plans/entries/${entryId}`, {
    method: "PATCH",
    body: JSON.stringify(entry),
  });
}

export function getMealPlanEntrySwapOptions(planId: number, entryId: number): Promise<MealPlanEntrySwapOption[]> {
  return request<MealPlanEntrySwapOption[]>(`/meals/plans/${planId}/entries/${entryId}/swap-options`);
}

export function rateMealPlanEntry(planId: number, entryId: number, rating: -1 | 0 | 1): Promise<MealPlanEntry> {
  return request<MealPlanEntry>(`/meals/plans/${planId}/entries/${entryId}/rating`, {
    method: "PATCH",
    body: JSON.stringify({ rating }),
  });
}

export function deleteMealPlanEntry(entryId: number): Promise<void> {
  return request<void>(`/meals/plans/entries/${entryId}`, {
    method: "DELETE",
  });
}

export function generateMealPlan(payload: MealPlanGenerateRequest): Promise<MealPlan> {
  return request<MealPlan>("/meals/plans/generate", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function setupWeeklyNutritionAutopilot(payload: NutritionWeeklyAutopilotRequest): Promise<NutritionWeeklyAutopilotSummary> {
  return request<NutritionWeeklyAutopilotSummary>("/meals/autopilot/setup-week", {
    method: "POST",
    body: JSON.stringify(payload),
    timeoutMs: 45_000,
    timeoutMessage: "Weekly nutrition autopilot timed out. Refresh Meals once before trying again; some pieces may have been created.",
  });
}

export function suggestRecipeLibraryBootstrap(payload: BootstrapSuggestRequest): Promise<BootstrapSuggestion[]> {
  return request<BootstrapSuggestion[]>("/meals/library/bootstrap-suggest", {
    method: "POST",
    body: JSON.stringify(payload),
    timeoutMs: 90_000,
    timeoutMessage: "Recipe suggestions timed out. Try again in a minute.",
  });
}

export function acceptRecipeLibraryBootstrap(suggestions: BootstrapSuggestion[]): Promise<BootstrapAcceptResponse> {
  return request<BootstrapAcceptResponse>("/meals/library/bootstrap-accept", {
    method: "POST",
    body: JSON.stringify({ suggestions }),
    timeoutMs: 45_000,
    timeoutMessage: "Recipe import timed out. Refresh Meals before trying again; some recipes may have saved.",
  });
}

export function duplicateMealPlan(planId: number): Promise<MealPlan> {
  return request<MealPlan>(`/meals/plans/${planId}/duplicate`, {
    method: "POST",
  });
}

export function getGroceryLists(): Promise<GroceryList[]> {
  return request<GroceryList[]>("/meals/grocery-lists");
}

export function generateGroceryList(payload: GroceryListGenerateRequest): Promise<GroceryList> {
  return request<GroceryList>("/meals/grocery-lists/generate", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getGroceryList(listId: number): Promise<GroceryListDetail> {
  return request<GroceryListDetail>(`/meals/grocery-lists/${listId}`);
}

export function getPlanGroceryList(planId: number): Promise<PlanGroceryList> {
  return request<PlanGroceryList>(`/meals/plans/${planId}/grocery_list`);
}

export function exportPlanGroceryList(planId: number): Promise<{ text: string }> {
  return request<{ text: string }>(`/meals/plans/${planId}/grocery_list/export`, {
    method: "POST",
  });
}

export function updateGroceryList(listId: number, list: GroceryListUpdate): Promise<GroceryList> {
  return request<GroceryList>(`/meals/grocery-lists/${listId}`, {
    method: "PATCH",
    body: JSON.stringify(list),
  });
}

export function createGroceryListItem(listId: number, item: NewGroceryListItem): Promise<GroceryListItem> {
  return request<GroceryListItem>(`/meals/grocery-lists/${listId}/items`, {
    method: "POST",
    body: JSON.stringify(item),
  });
}

export function updateGroceryListItem(itemId: number, item: GroceryListItemUpdate): Promise<GroceryListItem> {
  return request<GroceryListItem>(`/meals/grocery-lists/items/${itemId}`, {
    method: "PATCH",
    body: JSON.stringify(item),
  });
}

export function deleteGroceryListItem(itemId: number): Promise<void> {
  return request<void>(`/meals/grocery-lists/items/${itemId}`, {
    method: "DELETE",
  });
}

export function copyGroceryListText(listId: number): Promise<{ text: string }> {
  return request<{ text: string }>(`/meals/grocery-lists/${listId}/copy-text`, {
    method: "POST",
  });
}

export function markGroceryListCompleted(listId: number): Promise<GroceryList> {
  return request<GroceryList>(`/meals/grocery-lists/${listId}/mark-completed`, {
    method: "POST",
  });
}

export function getPantryItems(): Promise<PantryItem[]> {
  return request<PantryItem[]>("/meals/pantry");
}

export function createPantryItem(item: NewPantryItem): Promise<PantryItem> {
  return request<PantryItem>("/meals/pantry", {
    method: "POST",
    body: JSON.stringify(item),
  });
}

export function updatePantryItem(itemId: number, item: PantryItemUpdate): Promise<PantryItem> {
  return request<PantryItem>(`/meals/pantry/${itemId}`, {
    method: "PATCH",
    body: JSON.stringify(item),
  });
}

export function deletePantryItem(itemId: number): Promise<void> {
  return request<void>(`/meals/pantry/${itemId}`, {
    method: "DELETE",
  });
}

export function getLowStockPantryItems(): Promise<PantryItem[]> {
  return request<PantryItem[]>("/meals/pantry/low-stock");
}

export function addPantryStaplesToGroceryList(listId: number): Promise<GroceryListItem[]> {
  return request<GroceryListItem[]>("/meals/pantry/add-staples-to-grocery-list", {
    method: "POST",
    body: JSON.stringify({ grocery_list_id: listId }),
  });
}

export function addLowStockPantryToNextGroceryList(): Promise<GroceryListItem[]> {
  return request<GroceryListItem[]>("/meals/pantry/low-stock/add-to-grocery-list", {
    method: "POST",
  });
}

export function resetPantry(): Promise<PantryResetResult> {
  return request<PantryResetResult>("/meals/pantry/reset", {
    method: "POST",
  });
}

export function getGroceryStores(): Promise<GroceryStore[]> {
  return request<GroceryStore[]>("/meals/stores");
}

export function createGroceryStore(store: NewGroceryStore): Promise<GroceryStore> {
  return request<GroceryStore>("/meals/stores", {
    method: "POST",
    body: JSON.stringify(store),
  });
}

export function getShoppingTrips(): Promise<ShoppingTrip[]> {
  return request<ShoppingTrip[]>("/meals/shopping-trips");
}

export function createShoppingTrip(trip: NewShoppingTrip): Promise<ShoppingTrip> {
  return request<ShoppingTrip>("/meals/shopping-trips", {
    method: "POST",
    body: JSON.stringify(trip),
  });
}

export function updateShoppingTrip(tripId: number, trip: ShoppingTripUpdate): Promise<ShoppingTrip> {
  return request<ShoppingTrip>(`/meals/shopping-trips/${tripId}`, {
    method: "PATCH",
    body: JSON.stringify(trip),
  });
}

export function deleteShoppingTrip(tripId: number): Promise<void> {
  return request<void>(`/meals/shopping-trips/${tripId}`, {
    method: "DELETE",
  });
}

export function requestShoppingTripSchedule(tripId: number): Promise<ScheduleRequest> {
  return request<ScheduleRequest>(`/meals/shopping-trips/${tripId}/request-schedule`, {
    method: "POST",
  });
}

export function createShoppingTripPlannerBlock(tripId: number): Promise<TimeBlock> {
  return request<TimeBlock>(`/meals/shopping-trips/${tripId}/create-planner-block`, {
    method: "POST",
  });
}

export function completeShoppingTrip(tripId: number): Promise<ShoppingTrip> {
  return request<ShoppingTrip>(`/meals/shopping-trips/${tripId}/complete`, {
    method: "POST",
  });
}

export function getMealPrepSessions(): Promise<MealPrepSession[]> {
  return request<MealPrepSession[]>("/meals/meal-prep");
}

export function createMealPrepSession(session: NewMealPrepSession): Promise<MealPrepSession> {
  return request<MealPrepSession>("/meals/meal-prep", {
    method: "POST",
    body: JSON.stringify(session),
  });
}

export function updateMealPrepSession(sessionId: number, session: MealPrepSessionUpdate): Promise<MealPrepSession> {
  return request<MealPrepSession>(`/meals/meal-prep/${sessionId}`, {
    method: "PATCH",
    body: JSON.stringify(session),
  });
}

export function deleteMealPrepSession(sessionId: number): Promise<void> {
  return request<void>(`/meals/meal-prep/${sessionId}`, {
    method: "DELETE",
  });
}

export function requestMealPrepSchedule(sessionId: number): Promise<ScheduleRequest> {
  return request<ScheduleRequest>(`/meals/meal-prep/${sessionId}/request-schedule`, {
    method: "POST",
  });
}

export function createMealPrepPlannerBlock(sessionId: number): Promise<TimeBlock> {
  return request<TimeBlock>(`/meals/meal-prep/${sessionId}/create-planner-block`, {
    method: "POST",
  });
}

export function completeMealPrepSession(sessionId: number): Promise<MealPrepSession> {
  return request<MealPrepSession>(`/meals/meal-prep/${sessionId}/complete`, {
    method: "POST",
  });
}

export function getCoreActions(params?: { status_filter?: string; source_module?: string }): Promise<ActionItem[]> {
  const query = new URLSearchParams();
  if (params?.status_filter) query.set("status_filter", params.status_filter);
  if (params?.source_module) query.set("source_module", params.source_module);
  return request<ActionItem[]>(`/core/actions${query.size ? `?${query}` : ""}`);
}

export function createCoreAction(action: NewActionItem): Promise<ActionItem> {
  return request<ActionItem>("/core/actions", {
    method: "POST",
    body: JSON.stringify(action),
  });
}

export function updateCoreAction(actionId: number, action: ActionItemUpdate): Promise<ActionItem> {
  return request<ActionItem>(`/core/actions/${actionId}`, {
    method: "PATCH",
    body: JSON.stringify(action),
  });
}

export function completeCoreAction(actionId: number): Promise<ActionItem> {
  return request<ActionItem>(`/core/actions/${actionId}/complete`, { method: "POST" });
}

export function skipCoreAction(actionId: number): Promise<ActionItem> {
  return request<ActionItem>(`/core/actions/${actionId}/skip`, { method: "POST" });
}

export function getCoreReviewItems(params?: { status_filter?: string; source_module?: string }): Promise<ReviewItem[]> {
  const query = new URLSearchParams();
  if (params?.status_filter !== undefined) query.set("status_filter", params.status_filter);
  if (params?.source_module) query.set("source_module", params.source_module);
  return request<ReviewItem[]>(`/core/review${query.size ? `?${query}` : ""}`);
}

export function getReviewQueueSummary(preset?: string): Promise<ReviewQueueSummary> {
  const query = preset ? `?preset=${encodeURIComponent(preset)}` : "";
  return request<ReviewQueueSummary>(`/core/review/summary${query}`);
}

export function getGroupedReviewItems(params?: {
  group_by?: string;
  status_filter?: string;
  source_module?: string;
  severity?: string;
  pinned?: boolean;
  snoozed?: boolean;
  has_action_url?: boolean;
  q?: string;
  sort_by?: string;
  preset?: string;
}): Promise<ReviewQueueGrouped> {
  const query = new URLSearchParams();
  if (params?.group_by) query.set("group_by", params.group_by);
  if (params?.status_filter !== undefined) query.set("status_filter", params.status_filter);
  if (params?.source_module) query.set("source_module", params.source_module);
  if (params?.severity) query.set("severity", params.severity);
  if (params?.pinned !== undefined) query.set("pinned", String(params.pinned));
  if (params?.snoozed !== undefined) query.set("snoozed", String(params.snoozed));
  if (params?.has_action_url !== undefined) query.set("has_action_url", String(params.has_action_url));
  if (params?.q) query.set("q", params.q);
  if (params?.sort_by) query.set("sort_by", params.sort_by);
  if (params?.preset) query.set("preset", params.preset);
  return request<ReviewQueueGrouped>(`/core/review/grouped?${query}`);
}

export function updateCoreReviewItem(reviewId: number, review: ReviewItemUpdate): Promise<ReviewItem> {
  return request<ReviewItem>(`/core/review/${reviewId}`, {
    method: "PATCH",
    body: JSON.stringify(review),
  });
}

export function resolveCoreReviewItem(reviewId: number, reason?: string): Promise<ReviewItem> {
  return request<ReviewItem>(`/core/review/${reviewId}/resolve`, {
    method: "POST",
    body: JSON.stringify({ reason: reason || null }),
  });
}

export function dismissCoreReviewItem(reviewId: number, reason?: string): Promise<ReviewItem> {
  return request<ReviewItem>(`/core/review/${reviewId}/dismiss`, {
    method: "POST",
    body: JSON.stringify({ reason: reason || null }),
  });
}

export function snoozeCoreReviewItem(reviewId: number, snoozedUntil: string, reason?: string): Promise<ReviewItem> {
  return request<ReviewItem>(`/core/review/${reviewId}/snooze`, {
    method: "POST",
    body: JSON.stringify({ snoozed_until: snoozedUntil, reason: reason || null }),
  });
}

export function pinCoreReviewItem(reviewId: number): Promise<ReviewItem> {
  return request<ReviewItem>(`/core/review/${reviewId}/pin`, { method: "POST" });
}

export function unpinCoreReviewItem(reviewId: number): Promise<ReviewItem> {
  return request<ReviewItem>(`/core/review/${reviewId}/unpin`, { method: "POST" });
}

export function bulkResolveReviewItems(reviewItemIds: number[], reason?: string): Promise<ReviewBulkActionSummary> {
  return request<ReviewBulkActionSummary>("/core/review/bulk/resolve", {
    method: "POST",
    body: JSON.stringify({ item_ids: reviewItemIds, reason: reason || null }),
  });
}

export function bulkDismissReviewItems(reviewItemIds: number[], reason?: string): Promise<ReviewBulkActionSummary> {
  return request<ReviewBulkActionSummary>("/core/review/bulk/dismiss", {
    method: "POST",
    body: JSON.stringify({ item_ids: reviewItemIds, reason: reason || null }),
  });
}

export function bulkSnoozeReviewItems(reviewItemIds: number[], snoozedUntil: string, reason?: string): Promise<ReviewBulkActionSummary> {
  return request<ReviewBulkActionSummary>("/core/review/bulk/snooze", {
    method: "POST",
    body: JSON.stringify({ item_ids: reviewItemIds, snooze_until: snoozedUntil, reason: reason || null }),
  });
}

export function createActionFromReviewItem(reviewId: number): Promise<ActionItem> {
  return request<ActionItem>(`/core/review/${reviewId}/create-action-item`, { method: "POST" });
}

export function createScheduleRequestFromReviewItem(reviewId: number): Promise<ScheduleRequest> {
  return request<ScheduleRequest>(`/core/review/${reviewId}/create-schedule-request`, { method: "POST" });
}

export function getAuditLog(limit = 100): Promise<AuditLog[]> {
  return request<AuditLog[]>(`/core/audit-log?limit=${limit}`);
}

export function getSystemLog(params?: { level?: string; limit?: number }): Promise<SystemLog[]> {
  const query = new URLSearchParams();
  if (params?.level) query.set("level", params.level);
  query.set("limit", String(params?.limit ?? 100));
  return request<SystemLog[]>(`/core/system-log?${query}`);
}

export function getFeatureFlags(): Promise<FeatureFlag[]> {
  return request<FeatureFlag[]>("/core/feature-flags");
}

export function updateFeatureFlag(flagId: number, flag: FeatureFlagUpdate): Promise<FeatureFlag> {
  return request<FeatureFlag>(`/core/feature-flags/${flagId}`, {
    method: "PATCH",
    body: JSON.stringify(flag),
  });
}

export function runBackup(payload: BackupRunRequest = { backup_type: "database" }): Promise<BackupRun> {
  return request<BackupRun>("/core/backups/run", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function runDatabaseBackup(payload: BackupRunRequest = { backup_type: "database" }): Promise<BackupRun> {
  return request<BackupRun>("/core/backups/run-database", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function runFilesBackup(payload: BackupRunRequest = { backup_type: "files" }): Promise<BackupRun> {
  return request<BackupRun>("/core/backups/run-files", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function runFullBackup(payload: BackupRunRequest = { backup_type: "full" }): Promise<BackupRun> {
  return request<BackupRun>("/core/backups/run-full", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getBackups(): Promise<BackupRun[]> {
  return request<BackupRun[]>("/core/backups");
}

export function getBackupSettings(): Promise<BackupSettings> {
  return request<BackupSettings>("/core/backups/settings");
}

export function updateBackupSettings(payload: BackupSettingsUpdate): Promise<BackupSettings> {
  return request<BackupSettings>("/core/backups/settings", {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function cleanupBackups(payload: { retention_days?: number; max_backup_count?: number } = {}): Promise<BackupCleanupResult> {
  return request<BackupCleanupResult>("/core/backups/cleanup", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function createJsonExport(): Promise<ExportRun> {
  return request<ExportRun>("/core/exports/json", { method: "POST" });
}

export function getExports(): Promise<ExportRun[]> {
  return request<ExportRun[]>("/core/exports");
}

export function validateRestore(payload: BackupValidationRequest): Promise<RestoreRun> {
  return request<RestoreRun>("/core/restores/validate", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function restoreBackup(payload: BackupRestoreRequest): Promise<RestoreRun> {
  return request<RestoreRun>("/core/restores/restore", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getRestores(): Promise<RestoreRun[]> {
  return request<RestoreRun[]>("/core/restores");
}

export function getMigrationStatus(): Promise<MigrationStatus> {
  return request<MigrationStatus>("/core/migrations/status");
}

export function createPreMigrationBackup(): Promise<MigrationRun> {
  return request<MigrationRun>("/core/migrations/pre-migration-backup", { method: "POST" });
}

export function getMigrationRuns(): Promise<MigrationRun[]> {
  return request<MigrationRun[]>("/core/migrations/runs");
}

export function getCoreHealth(): Promise<SystemHealthDetail> {
  return request<SystemHealthDetail>("/core/health");
}

export function getCoreDevHealth(): Promise<DevHealthSummary> {
  return request<DevHealthSummary>("/core/health/dev");
}

export function getProductionHealth(): Promise<ProductionHealthSummary> {
  return request<ProductionHealthSummary>("/core/health/production");
}

export function getSmokeCheck(): Promise<SmokeCheckResult> {
  return request<SmokeCheckResult>("/core/smoke");
}

export function runSmokeCheck(): Promise<SmokeCheckResult> {
  return request<SmokeCheckResult>("/core/smoke/run", { method: "POST" });
}

export function seedDemoData(confirm = false): Promise<DemoDataResult> {
  return request<DemoDataResult>("/core/demo-data/seed", {
    method: "POST",
    headers: confirm ? { "X-Demo-Confirm": "yes" } : undefined,
    body: JSON.stringify({ confirm }),
  });
}

export function clearDemoData(confirm = false): Promise<DemoDataResult> {
  return request<DemoDataResult>("/core/demo-data/clear", {
    method: "POST",
    headers: confirm ? { "X-Demo-Confirm": "yes" } : undefined,
    body: JSON.stringify({ confirm }),
  });
}

export function getMobileHealthSummary(): Promise<MobileHealthSummary> {
  return publicJsonRequest<MobileHealthSummary>("/core/health/mobile-summary");
}

export function getSettings(category?: string): Promise<AppSetting[]> {
  const query = new URLSearchParams();
  if (category) query.set("category", category);
  const suffix = query.toString();
  return request<AppSetting[]>(`/settings${suffix ? `?${suffix}` : ""}`);
}

export function createSetting(payload: NewAppSetting): Promise<AppSetting> {
  return request<AppSetting>("/settings", { method: "POST", body: JSON.stringify(payload) });
}

export function updateSetting(key: string, payload: AppSettingUpdate): Promise<AppSetting> {
  return request<AppSetting>(`/settings/${key}`, { method: "PATCH", body: JSON.stringify(payload) });
}

export function bulkSettings(payload: NewAppSetting[]): Promise<AppSetting[]> {
  return request<AppSetting[]>("/settings/bulk", { method: "POST", body: JSON.stringify(payload) });
}

export function getUserProfile(): Promise<UserProfile> {
  return request<UserProfile>("/settings/profile");
}

export function updateUserProfile(payload: UserProfileUpdate): Promise<UserProfile> {
  return request<UserProfile>("/settings/profile", { method: "PATCH", body: JSON.stringify(payload) });
}

export function getModuleSettings(): Promise<ModuleSetting[]> {
  return request<ModuleSetting[]>("/settings/modules");
}

export function seedModuleSettings(): Promise<ModuleSetting[]> {
  return request<ModuleSetting[]>("/settings/modules/seed-defaults", { method: "POST" });
}

export function updateModuleSetting(moduleKey: string, payload: ModuleSettingUpdate): Promise<ModuleSetting> {
  return request<ModuleSetting>(`/settings/modules/${moduleKey}`, { method: "PATCH", body: JSON.stringify(payload) });
}

export function getOnboarding(): Promise<OnboardingPayload> {
  return request<OnboardingPayload>("/settings/onboarding");
}

export function startOnboarding(): Promise<OnboardingState> {
  return request<OnboardingState>("/settings/onboarding/start", { method: "POST" });
}

export function completeOnboardingStep(payload: OnboardingStepUpdate): Promise<OnboardingState> {
  return request<OnboardingState>("/settings/onboarding/complete-step", { method: "POST", body: JSON.stringify(payload) });
}

export function skipOnboardingStep(payload: OnboardingStepUpdate): Promise<OnboardingState> {
  return request<OnboardingState>("/settings/onboarding/skip-step", { method: "POST", body: JSON.stringify(payload) });
}

export function completeOnboarding(): Promise<OnboardingState> {
  return request<OnboardingState>("/settings/onboarding/complete", { method: "POST" });
}

export function resetOnboarding(): Promise<OnboardingState> {
  return request<OnboardingState>("/settings/onboarding/reset", { method: "POST" });
}

export function getOnboardingStatus(): Promise<SetupStatusSummary> {
  return request<SetupStatusSummary>("/settings/onboarding/status");
}

export function getScheduleAnchors(): Promise<ScheduleAnchor[]> {
  return request<ScheduleAnchor[]>("/settings/schedule-anchors");
}

export function createScheduleAnchor(payload: NewScheduleAnchor): Promise<ScheduleAnchor> {
  return request<ScheduleAnchor>("/settings/schedule-anchors", { method: "POST", body: JSON.stringify(payload) });
}

export function updateScheduleAnchor(anchorId: number, payload: ScheduleAnchorUpdate): Promise<ScheduleAnchor> {
  return request<ScheduleAnchor>(`/settings/schedule-anchors/${anchorId}`, { method: "PATCH", body: JSON.stringify(payload) });
}

export function deleteScheduleAnchor(anchorId: number): Promise<void> {
  return request<void>(`/settings/schedule-anchors/${anchorId}`, { method: "DELETE" });
}

export function seedScheduleAnchors(): Promise<ScheduleAnchor[]> {
  return request<ScheduleAnchor[]>("/settings/schedule-anchors/seed-defaults", { method: "POST" });
}

export function generateScheduleAnchorTemplates(): Promise<Record<string, unknown>[]> {
  return request<Record<string, unknown>[]>("/settings/schedule-anchors/generate-time-blocks", { method: "POST" });
}

export function runSetupChecks(): Promise<SetupStatusSummary> {
  return request<SetupStatusSummary>("/settings/setup-checks/run", { method: "POST" });
}

export function getSetupChecks(): Promise<SetupStatusSummary> {
  return request<SetupStatusSummary>("/settings/setup-checks");
}

export function getDataSummary(): Promise<DataSummary> {
  return request<DataSummary>("/settings/data-summary");
}

export function exportSettings(): Promise<SettingsExportResult> {
  return request<SettingsExportResult>("/settings/export-settings", { method: "POST" });
}

export function resetModule(payload: { module_key: string; confirm: boolean }): Promise<Record<string, unknown>> {
  return request<Record<string, unknown>>("/settings/reset-module", { method: "POST", body: JSON.stringify(payload) });
}

export function seedAllSettingsDefaults(): Promise<Record<string, unknown>> {
  return request<Record<string, unknown>>("/settings/seed-defaults", { method: "POST" });
}

export function getReminderSettings(): Promise<ReminderSettings> {
  return request<ReminderSettings>("/reminders/settings");
}

export function updateReminderSettings(settings: ReminderSettingsUpdate): Promise<ReminderSettings> {
  return request<ReminderSettings>("/reminders/settings", { method: "PATCH", body: JSON.stringify(settings) });
}

export function getReminders(params?: { status_filter?: string; source_module?: string }): Promise<Reminder[]> {
  const query = new URLSearchParams();
  if (params?.status_filter) query.set("status_filter", params.status_filter);
  if (params?.source_module) query.set("source_module", params.source_module);
  return request<Reminder[]>(`/reminders${query.size ? `?${query}` : ""}`);
}

export function createReminder(reminder: NewReminder): Promise<Reminder> {
  return request<Reminder>("/reminders", { method: "POST", body: JSON.stringify(reminder) });
}

export function updateReminder(reminderId: number, reminder: ReminderUpdate): Promise<Reminder> {
  return request<Reminder>(`/reminders/${reminderId}`, { method: "PATCH", body: JSON.stringify(reminder) });
}

export function getTodayReminders(date?: string): Promise<Reminder[]> {
  return request<Reminder[]>(`/reminders/today${date ? `?date=${date}` : ""}`);
}

export function getUpcomingReminders(): Promise<Reminder[]> {
  return request<Reminder[]>("/reminders/upcoming");
}

export function getOverdueReminders(): Promise<Reminder[]> {
  return request<Reminder[]>("/reminders/overdue");
}

export function snoozeReminder(reminderId: number, payload: ReminderSnoozeRequest = {}): Promise<Reminder> {
  return request<Reminder>(`/reminders/${reminderId}/snooze`, { method: "POST", body: JSON.stringify(payload) });
}

export function dismissReminder(reminderId: number): Promise<Reminder> {
  return request<Reminder>(`/reminders/${reminderId}/dismiss`, { method: "POST" });
}

export function completeReminder(reminderId: number): Promise<Reminder> {
  return request<Reminder>(`/reminders/${reminderId}/complete`, { method: "POST" });
}

export function bulkSnoozeReminders(reminderIds: number[], snoozeUntil: string): Promise<BulkActionSummary> {
  return request<BulkActionSummary>("/reminders/bulk/snooze", {
    method: "POST",
    body: JSON.stringify({ item_ids: reminderIds, snooze_until: snoozeUntil }),
  });
}

export function bulkCompleteReminders(reminderIds: number[]): Promise<BulkActionSummary> {
  return request<BulkActionSummary>("/reminders/bulk/complete", {
    method: "POST",
    body: JSON.stringify({ item_ids: reminderIds }),
  });
}

export function bulkArchiveReminders(reminderIds: number[]): Promise<BulkActionSummary> {
  return request<BulkActionSummary>("/reminders/bulk/archive", {
    method: "POST",
    body: JSON.stringify({ item_ids: reminderIds }),
  });
}

export function getReminderRules(): Promise<ReminderRule[]> {
  return request<ReminderRule[]>("/reminders/rules");
}

export function createReminderRule(rule: NewReminderRule): Promise<ReminderRule> {
  return request<ReminderRule>("/reminders/rules", { method: "POST", body: JSON.stringify(rule) });
}

export function updateReminderRule(ruleId: number, rule: ReminderRuleUpdate): Promise<ReminderRule> {
  return request<ReminderRule>(`/reminders/rules/${ruleId}`, { method: "PATCH", body: JSON.stringify(rule) });
}

export function seedReminderRules(): Promise<ReminderRule[]> {
  return request<ReminderRule[]>("/reminders/rules/seed-defaults", { method: "POST" });
}

export function getNotificationEvents(): Promise<NotificationEvent[]> {
  return request<NotificationEvent[]>("/reminders/events");
}

export function triggerDueReminders(): Promise<Reminder[]> {
  return request<Reminder[]>("/reminders/trigger-due", { method: "POST" });
}

export function getReminderHygieneSummary(): Promise<ReminderHygieneSummary> {
  return request<ReminderHygieneSummary>("/reminders/hygiene/summary");
}

export function runReminderHygiene(): Promise<ReminderHygieneResult> {
  return request<ReminderHygieneResult>("/reminders/hygiene/run", { method: "POST" });
}

export function archiveStaleGeneratedReminders(): Promise<ReminderHygieneResult> {
  return request<ReminderHygieneResult>("/reminders/hygiene/archive-stale-generated", { method: "POST" });
}

export function snoozeOldReminders(): Promise<ReminderHygieneResult> {
  return request<ReminderHygieneResult>("/reminders/hygiene/snooze-old", { method: "POST" });
}

export function completeResolvedSourceReminders(): Promise<ReminderHygieneResult> {
  return request<ReminderHygieneResult>("/reminders/hygiene/complete-resolved-source", { method: "POST" });
}

export function dedupeReminders(): Promise<ReminderHygieneResult> {
  return request<ReminderHygieneResult>("/reminders/hygiene/dedupe", { method: "POST" });
}

export function getDailyReminderDigest(date?: string): Promise<ReminderDigest> {
  return request<ReminderDigest>(`/reminders/daily-digest${date ? `?date=${date}` : ""}`);
}

export function getWeeklyReminderDigest(weekStart?: string): Promise<ReminderDigest> {
  return request<ReminderDigest>(`/reminders/weekly-digest${weekStart ? `?week_start=${weekStart}` : ""}`);
}

export function getFitnessDashboard(weekStart?: string): Promise<FitnessDashboardSummary> {
  return request<FitnessDashboardSummary>(`/fitness/dashboard${weekStart ? `?week_start=${weekStart}` : ""}`);
}

export function getFitnessPlacementSmoke(): Promise<FitnessPlacementSmokeResult> {
  return request<FitnessPlacementSmokeResult>("/fitness/smoke/placement");
}

export function runFitnessPlacementSmoke(): Promise<FitnessPlacementSmokeResult> {
  return request<FitnessPlacementSmokeResult>("/fitness/smoke/placement/run", { method: "POST" });
}

export function getFitnessPlans(): Promise<FitnessPlan[]> {
  return request<FitnessPlan[]>("/fitness/plans");
}

export function createFitnessPlan(plan: NewFitnessPlan): Promise<FitnessPlan> {
  return request<FitnessPlan>("/fitness/plans", { method: "POST", body: JSON.stringify(plan) });
}

export function updateFitnessPlan(planId: number, plan: FitnessPlanUpdate): Promise<FitnessPlan> {
  return request<FitnessPlan>(`/fitness/plans/${planId}`, { method: "PATCH", body: JSON.stringify(plan) });
}

export function activateFitnessPlan(planId: number): Promise<FitnessPlan> {
  return request<FitnessPlan>(`/fitness/plans/${planId}/activate`, { method: "POST" });
}

export function archiveFitnessPlan(planId: number): Promise<FitnessPlan> {
  return request<FitnessPlan>(`/fitness/plans/${planId}/archive`, { method: "POST" });
}

export function generateDefaultHybridFitnessPlan(weekStartDate?: string): Promise<FitnessPlan> {
  return request<FitnessPlan>("/fitness/plans/generate-default-hybrid", {
    method: "POST",
    body: JSON.stringify({ week_start_date: weekStartDate ?? null }),
  });
}

export function getRunningWorkouts(): Promise<RunningWorkout[]> {
  return request<RunningWorkout[]>("/fitness/running/workouts");
}

export function createRunningWorkout(workout: NewRunningWorkout): Promise<RunningWorkout> {
  return request<RunningWorkout>("/fitness/running/workouts", { method: "POST", body: JSON.stringify(workout) });
}

export function updateRunningWorkout(workoutId: number, workout: RunningWorkoutUpdate): Promise<RunningWorkout> {
  return request<RunningWorkout>(`/fitness/running/workouts/${workoutId}`, { method: "PATCH", body: JSON.stringify(workout) });
}

export function requestRunningWorkoutSchedule(workoutId: number): Promise<ScheduleRequest> {
  return request<ScheduleRequest>(`/fitness/running/workouts/${workoutId}/request-schedule`, { method: "POST" });
}

export function completeRunningWorkout(workoutId: number): Promise<RunningWorkout> {
  return request<RunningWorkout>(`/fitness/running/workouts/${workoutId}/complete`, { method: "POST" });
}

export function skipRunningWorkout(workoutId: number): Promise<RunningWorkout> {
  return request<RunningWorkout>(`/fitness/running/workouts/${workoutId}/skip`, { method: "POST" });
}

export function getRunLogs(): Promise<RunLog[]> {
  return request<RunLog[]>("/fitness/running/logs");
}

export function createRunLog(log: NewRunLog): Promise<RunLog> {
  return request<RunLog>("/fitness/running/logs", { method: "POST", body: JSON.stringify(log) });
}

export function updateRunLog(logId: number, log: RunLogUpdate): Promise<RunLog> {
  return request<RunLog>(`/fitness/running/logs/${logId}`, { method: "PATCH", body: JSON.stringify(log) });
}

export function getLiftingTemplates(): Promise<LiftingWorkoutTemplate[]> {
  return request<LiftingWorkoutTemplate[]>("/fitness/lifting/templates");
}

export function createLiftingTemplate(template: NewLiftingWorkoutTemplate): Promise<LiftingWorkoutTemplate> {
  return request<LiftingWorkoutTemplate>("/fitness/lifting/templates", { method: "POST", body: JSON.stringify(template) });
}

export function getLiftingTemplate(templateId: number): Promise<LiftingWorkoutTemplateDetail> {
  return request<LiftingWorkoutTemplateDetail>(`/fitness/lifting/templates/${templateId}`);
}

export function updateLiftingTemplate(templateId: number, template: LiftingWorkoutTemplateUpdate): Promise<LiftingWorkoutTemplate> {
  return request<LiftingWorkoutTemplate>(`/fitness/lifting/templates/${templateId}`, { method: "PATCH", body: JSON.stringify(template) });
}

export function seedLiftingTemplates(): Promise<LiftingWorkoutTemplate[]> {
  return request<LiftingWorkoutTemplate[]>("/fitness/lifting/templates/seed-defaults", { method: "POST" });
}

export function uploadWorkoutPlanImport(file: File, mode: "merge" | "replace" = "merge"): Promise<WorkoutPlanImportSummary> {
  const body = new FormData();
  body.append("file", file);
  return request<WorkoutPlanImportSummary>(`/fitness/lifting/plan-imports/upload?mode=${encodeURIComponent(mode)}`, {
    method: "POST",
    body,
    timeoutMs: 120_000,
    timeoutMessage: "The workout plan import is taking longer than expected. Refresh Fitness before trying again.",
  });
}

export function createLiftingExerciseTemplate(templateId: number, exercise: NewLiftingExerciseTemplate): Promise<LiftingExerciseTemplate> {
  return request<LiftingExerciseTemplate>(`/fitness/lifting/templates/${templateId}/exercises`, { method: "POST", body: JSON.stringify(exercise) });
}

export function updateLiftingExerciseTemplate(exerciseId: number, exercise: LiftingExerciseTemplateUpdate): Promise<LiftingExerciseTemplate> {
  return request<LiftingExerciseTemplate>(`/fitness/lifting/templates/exercises/${exerciseId}`, { method: "PATCH", body: JSON.stringify(exercise) });
}

export function getLiftingWorkouts(): Promise<LiftingWorkout[]> {
  return request<LiftingWorkout[]>("/fitness/lifting/workouts");
}

export function getLiftingWorkout(workoutId: number): Promise<LiftingWorkout> {
  return request<LiftingWorkout>(`/fitness/lifting/workouts/${workoutId}`);
}

export function getLiftingWorkoutSummary(workoutId: number): Promise<LiftingWorkoutSummary> {
  return request<LiftingWorkoutSummary>(`/fitness/lifting/workouts/${workoutId}/summary`);
}

export function getLiftingProgress(weeks = 4, exercises = ["Back Squat", "Deadlift", "Bench Press"]): Promise<LiftingProgressExercise[]> {
  const params = new URLSearchParams({ weeks: String(weeks), exercises: exercises.join(",") });
  return request<LiftingProgressExercise[]>(`/fitness/lifting/progress?${params.toString()}`);
}

export function getLiftingExercises(): Promise<string[]> {
  return request<string[]>("/fitness/lifting/exercises");
}

export function getLiftingExerciseHistory(exerciseName: string, weeks = 12): Promise<ExerciseHistoryPoint[]> {
  const params = new URLSearchParams({ weeks: String(weeks) });
  return request<ExerciseHistoryPoint[]>(`/fitness/lifting/exercises/${encodeURIComponent(exerciseName)}/history?${params.toString()}`);
}

export function getLiftingExerciseWeekly(exerciseName: string, weeks = 12): Promise<LiftingProgressWeek[]> {
  const params = new URLSearchParams({ weeks: String(weeks) });
  return request<LiftingProgressWeek[]>(`/fitness/lifting/exercises/${encodeURIComponent(exerciseName)}/weekly?${params.toString()}`);
}

export function getLiftingWeeklyTonnage(weeks = 12): Promise<LiftingProgressWeek[]> {
  const params = new URLSearchParams({ weeks: String(weeks) });
  return request<LiftingProgressWeek[]>(`/fitness/lifting/weekly-tonnage?${params.toString()}`);
}

export function getLiftingHeadlineStats(weeks = 4): Promise<HeadlineStats> {
  const params = new URLSearchParams({ weeks: String(weeks) });
  return request<HeadlineStats>(`/fitness/lifting/progress/headline?${params.toString()}`);
}

export function getLiftingAllTimePrs(limit = 10): Promise<AllTimePR[]> {
  const params = new URLSearchParams({ limit: String(limit) });
  return request<AllTimePR[]>(`/fitness/lifting/progress/all-time-prs?${params.toString()}`);
}

export function getRecentLiftingPrs(since?: string): Promise<PRRecord[]> {
  const params = since ? `?${new URLSearchParams({ since }).toString()}` : "";
  return request<PRRecord[]>(`/fitness/lifting/prs${params}`);
}

export function createLiftingWorkout(workout: NewLiftingWorkout): Promise<LiftingWorkout> {
  return request<LiftingWorkout>("/fitness/lifting/workouts", { method: "POST", body: JSON.stringify(workout) });
}

export function createLiftingWorkoutFromTemplate(workout: LiftingWorkoutFromTemplateRequest): Promise<LiftingWorkout> {
  return request<LiftingWorkout>("/fitness/lifting/workouts/from-template", { method: "POST", body: JSON.stringify(workout) });
}

export function updateLiftingWorkout(workoutId: number, workout: LiftingWorkoutUpdate): Promise<LiftingWorkout> {
  return request<LiftingWorkout>(`/fitness/lifting/workouts/${workoutId}`, { method: "PATCH", body: JSON.stringify(workout) });
}

export function rescheduleLiftingWorkout(workoutId: number, workout: LiftingWorkoutRescheduleRequest): Promise<LiftingWorkout> {
  return request<LiftingWorkout>(`/fitness/lifting/workouts/${workoutId}/reschedule`, { method: "POST", body: JSON.stringify(workout) });
}

export function requestLiftingWorkoutSchedule(workoutId: number): Promise<ScheduleRequest> {
  return request<ScheduleRequest>(`/fitness/lifting/workouts/${workoutId}/request-schedule`, { method: "POST" });
}

export function completeLiftingWorkout(workoutId: number): Promise<LiftingWorkout> {
  return request<LiftingWorkout>(`/fitness/lifting/workouts/${workoutId}/complete`, { method: "POST" });
}

export function skipLiftingWorkout(workoutId: number): Promise<LiftingWorkout> {
  return request<LiftingWorkout>(`/fitness/lifting/workouts/${workoutId}/skip`, { method: "POST" });
}

export function getLiftingLogs(options?: { liftingWorkoutId?: number; timeoutMs?: number; timeoutMessage?: string }): Promise<LiftingSetLog[]> {
  const params = new URLSearchParams();
  if (options?.liftingWorkoutId !== undefined) params.set("lifting_workout_id", String(options.liftingWorkoutId));
  const query = params.toString();
  return request<LiftingSetLog[]>(`/fitness/lifting/logs${query ? `?${query}` : ""}`, {
    timeoutMs: options?.timeoutMs,
    timeoutMessage: options?.timeoutMessage,
  });
}

export function createLiftingLog(log: NewLiftingSetLog): Promise<LiftingSetLog> {
  return request<LiftingSetLog>("/fitness/lifting/logs", { method: "POST", body: JSON.stringify(log) });
}

export function updateLiftingLog(logId: number, log: LiftingSetLogUpdate): Promise<LiftingSetLog> {
  return request<LiftingSetLog>(`/fitness/lifting/logs/${logId}`, { method: "PATCH", body: JSON.stringify(log) });
}

export function deleteLiftingLog(logId: number): Promise<void> {
  return request<void>(`/fitness/lifting/logs/${logId}`, { method: "DELETE" });
}

export function getFitnessWeekMetrics(weekStart?: string): Promise<FitnessMetricSnapshot> {
  return request<FitnessMetricSnapshot>(`/fitness/metrics/week${weekStart ? `?week_start=${weekStart}` : ""}`);
}

export function recalculateFitnessMetrics(weekStart?: string): Promise<FitnessMetricSnapshot> {
  return request<FitnessMetricSnapshot>(`/fitness/metrics/recalculate${weekStart ? `?week_start=${weekStart}` : ""}`, { method: "POST" });
}

export function getFitnessSettings(): Promise<FitnessSettings> {
  return request<FitnessSettings>("/fitness/settings");
}

export function updateFitnessSettings(settings: FitnessSettingsUpdate): Promise<FitnessSettings> {
  return request<FitnessSettings>("/fitness/settings", { method: "PATCH", body: JSON.stringify(settings) });
}

export function getGarminStatus(): Promise<GarminStatus> {
  return request<GarminStatus>("/fitness/garmin/status");
}

export function connectGarmin(payload: GarminConnectRequest): Promise<GarminIntegration> {
  return request<GarminIntegration>("/fitness/garmin/connect", { method: "POST", body: JSON.stringify(payload) });
}

export function disconnectGarmin(): Promise<GarminIntegration> {
  return request<GarminIntegration>("/fitness/garmin/disconnect", { method: "POST" });
}

export function clearGarminSession(): Promise<GarminIntegration> {
  return request<GarminIntegration>("/fitness/garmin/clear-session", { method: "POST" });
}

export function syncGarminAll(payload: GarminConnectRequest = {}): Promise<GarminSyncRun> {
  return request<GarminSyncRun>("/fitness/garmin/sync", { method: "POST", body: JSON.stringify(payload) });
}

export function syncGarminCategory(category: string, payload: GarminConnectRequest = {}): Promise<GarminSyncRun> {
  return request<GarminSyncRun>(`/fitness/garmin/sync/${category}`, { method: "POST", body: JSON.stringify(payload) });
}

export function getGarminSummary(startDate?: string, endDate?: string): Promise<GarminSummary> {
  const params = new URLSearchParams();
  if (startDate) params.set("start_date", startDate);
  if (endDate) params.set("end_date", endDate);
  const query = params.toString();
  return request<GarminSummary>(`/fitness/garmin/summary${query ? `?${query}` : ""}`);
}

export function getGarminSyncRuns(): Promise<GarminSyncRun[]> {
  return request<GarminSyncRun[]>("/fitness/garmin/sync-runs");
}

export function getGarminActivities(): Promise<GarminActivityImport[]> {
  return request<GarminActivityImport[]>("/fitness/garmin/activities");
}

export function getGarminDailySteps(): Promise<GarminDailyStepMetric[]> {
  return request<GarminDailyStepMetric[]>("/fitness/garmin/daily-steps");
}

export function getGarminDailyHealth(): Promise<GarminDailyHealthMetric[]> {
  return request<GarminDailyHealthMetric[]>("/fitness/garmin/daily-health");
}

export function getGarminSleep(): Promise<GarminSleepMetric[]> {
  return request<GarminSleepMetric[]>("/fitness/garmin/sleep");
}

export function getGarminRecovery(): Promise<GarminRecoveryMetric[]> {
  return request<GarminRecoveryMetric[]>("/fitness/garmin/recovery");
}

export function getGarminHrv(): Promise<GarminHRVMetric[]> {
  return request<GarminHRVMetric[]>("/fitness/garmin/hrv");
}

export function getGarminBodyBattery(): Promise<GarminBodyBatteryMetric[]> {
  return request<GarminBodyBatteryMetric[]>("/fitness/garmin/body-battery");
}

export function getGarminStress(): Promise<GarminStressMetric[]> {
  return request<GarminStressMetric[]>("/fitness/garmin/stress");
}

export function getGarminBody(): Promise<GarminBodyMetric[]> {
  return request<GarminBodyMetric[]>("/fitness/garmin/body");
}

export function getGarminDevices(): Promise<GarminDeviceSummary[]> {
  return request<GarminDeviceSummary[]>("/fitness/garmin/devices");
}

export function getGarminVo2Max(): Promise<GarminVO2MaxMetric[]> {
  return request<GarminVO2MaxMetric[]>("/fitness/garmin/vo2max");
}

export function getAssistantCommands(): Promise<CommandRegistryItem[]> {
  return request<CommandRegistryItem[]>("/assistant/commands");
}

export function searchAssistantCommands(query: string): Promise<CommandRegistryItem[]> {
  return request<CommandRegistryItem[]>(`/assistant/commands/search?q=${encodeURIComponent(query)}`);
}

export function runAssistantCommand(commandKey: string, payload: CommandRunRequest = {}): Promise<CommandRunResult> {
  return request<CommandRunResult>(`/assistant/commands/${commandKey}/run`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function searchGlobal(query: string): Promise<GlobalSearchResponse> {
  return request<GlobalSearchResponse>(`/search?q=${encodeURIComponent(query)}`);
}

export function getSearchSuggestions(query: string): Promise<GlobalSearchResponse> {
  return request<GlobalSearchResponse>(`/search/suggestions?q=${encodeURIComponent(query)}`);
}

export function getAssistantConversations(): Promise<AssistantConversation[]> {
  return request<AssistantConversation[]>("/assistant/conversations");
}

export function createAssistantConversation(title?: string): Promise<AssistantConversation> {
  return request<AssistantConversation>("/assistant/conversations", {
    method: "POST",
    body: JSON.stringify(title ? { title } : {}),
  });
}

export function getAssistantConversation(conversationId: number): Promise<AssistantConversationDetail> {
  return request<AssistantConversationDetail>(`/assistant/conversations/${conversationId}`);
}

export function sendAssistantMessage(conversationId: number, content: string, mode?: string): Promise<AssistantResponse> {
  return request<AssistantResponse>(`/assistant/conversations/${conversationId}/messages`, {
    method: "POST",
    body: JSON.stringify({ content, mode }),
  });
}

export function deleteAssistantConversation(conversationId: number): Promise<void> {
  return request<void>(`/assistant/conversations/${conversationId}`, { method: "DELETE" });
}

export function archiveAssistantConversation(conversationId: number): Promise<AssistantConversation> {
  return request<AssistantConversation>(`/assistant/conversations/${conversationId}/archive`, { method: "POST" });
}

export function clearAssistantHistory(): Promise<{ deleted_conversations: number }> {
  return request<{ deleted_conversations: number }>("/assistant/history/clear", { method: "POST" });
}

export function getAssistantProposals(status?: string): Promise<AssistantProposal[]> {
  return request<AssistantProposal[]>(`/assistant/proposals${status ? `?status=${encodeURIComponent(status)}` : ""}`);
}

export function approveAssistantProposal(proposalId: number): Promise<AssistantProposal> {
  return request<AssistantProposal>(`/assistant/proposals/${proposalId}/approve`, { method: "POST" });
}

export function rejectAssistantProposal(proposalId: number): Promise<AssistantProposal> {
  return request<AssistantProposal>(`/assistant/proposals/${proposalId}/reject`, { method: "POST" });
}

export function cancelAssistantProposal(proposalId: number): Promise<AssistantProposal> {
  return request<AssistantProposal>(`/assistant/proposals/${proposalId}/cancel`, { method: "POST" });
}

export function validateAssistantProposal(proposalId: number): Promise<AssistantProposal> {
  return request<AssistantProposal>(`/assistant/proposals/${proposalId}/validate`, { method: "POST" });
}

export function patchAssistantProposalParameters(proposalId: number, parameters: Record<string, unknown>): Promise<AssistantProposal> {
  return request<AssistantProposal>(`/assistant/proposals/${proposalId}/parameters`, {
    method: "PATCH",
    body: JSON.stringify({ parameters }),
  });
}

export function getAssistantActionLogs(): Promise<AssistantActionLog[]> {
  return request<AssistantActionLog[]>("/assistant/action-logs");
}

export function previewAssistantContext(mode = "standard"): Promise<AssistantContextPreview> {
  return request<AssistantContextPreview>(`/assistant/context/preview?mode=${encodeURIComponent(mode)}`, { method: "POST" });
}
