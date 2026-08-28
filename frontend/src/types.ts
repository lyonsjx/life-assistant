export type Task = {
  id: number;
  title: string;
  description: string | null;
  status: string;
  priority: string;
  area: string | null;
  due_date: string | null;
  created_at: string;
  completed_at: string | null;
};

export type NewTask = {
  title: string;
  description?: string | null;
  status: string;
  priority: string;
  area?: string | null;
  due_date?: string | null;
};

export type InboxItem = {
  id: number;
  content: string;
  item_type: string;
  status: string;
  created_at: string;
  processed_at: string | null;
};

export type NewInboxItem = {
  content: string;
  item_type: string;
  status?: string;
};

export type InboxItemUpdate = {
  content?: string;
  item_type?: string;
  status?: string;
  processed_at?: string | null;
};

export type Habit = {
  id: number;
  name: string;
  description: string | null;
  frequency: string;
  area: string | null;
  is_active: boolean;
  unlocks_habit_id: number | null;
  created_at: string;
};

export type NewHabit = {
  name: string;
  description?: string | null;
  frequency?: string;
  area?: string | null;
  is_active?: boolean;
  unlocks_habit_id?: number | null;
};

export type HabitStreakState = {
  habit_id: number;
  habit_name: string;
  current_streak: number;
  longest_streak: number;
  last_completed_on: string | null;
  at_risk: boolean;
  recent_completion_rate: number;
};

export type SmokeStatus = "ok" | "warning" | "error";

export type SmokeCheck = {
  key: string;
  label: string;
  status: SmokeStatus;
  details: string | null;
  action_url: string | null;
};

export type SmokeCheckResult = {
  status: SmokeStatus;
  checks: SmokeCheck[];
  created_at: string;
};

export type DemoDataResult = {
  status: string;
  created: Record<string, number>;
  deleted: Record<string, number>;
  backup_path: string | null;
  message: string;
};

export type HabitLog = {
  id: number;
  habit_id: number;
  log_date: string;
  completed: boolean;
  created_at: string;
};

export type NewHabitLog = {
  log_date?: string;
  completed?: boolean;
};

export type HabitCompletionSummary = {
  habit_id: number;
  habit_name: string;
  completed_count: number;
};

export type WeeklyReviewEntry = {
  id: number;
  week_start: string;
  reflection: string;
  priorities_next_week: string;
  week_start_date?: string | null;
  week_end_date?: string | null;
  status?: string;
  summary?: string | null;
  wins?: string | null;
  blockers?: string | null;
  too_heavy_categories?: string | null;
  needs_more_structure?: string | null;
  needs_less_structure?: string | null;
  next_week_focus?: string | null;
  created_at: string;
  completed_at?: string | null;
  updated_at?: string | null;
};

export type WeeklyReviewSummary = {
  week_start: string;
  week_end: string;
  tasks_completed: Task[];
  tasks_overdue: Task[];
  inbox_items_captured: InboxItem[];
  habit_completion_counts: HabitCompletionSummary[];
  latest_review: WeeklyReviewEntry | null;
  next_week_has_meal_plan: boolean;
  next_week_has_grocery_list: boolean;
  grocery_shopping_scheduled: boolean;
  meal_prep_scheduled: boolean;
  pantry_low_stock_count: number;
  recipes_worked_well: string[];
  meals_skipped: string[];
  housework_rooms_cleaned: string[];
  housework_jobs_skipped: string[];
  housework_rooms_building_up: string[];
  housework_overdue_recurring_jobs: string[];
  housework_suggested_next_week_minutes: number;
  fitness_planned_runs: number;
  fitness_completed_runs: number;
  fitness_total_mileage: number;
  fitness_mileage_target: number | null;
  fitness_planned_lifts: number;
  fitness_completed_lifts: number;
  fitness_skipped_workouts: number;
};

export type NewWeeklyReview = {
  week_start?: string;
  reflection: string;
  priorities_next_week: string;
};

export type Routine = {
  id: number;
  title: string;
  category: string;
  day_of_week: number | null;
  start_time: string | null;
  end_time: string | null;
  estimated_minutes: number;
  priority: string;
  rigidity: string;
  recurrence: string;
  status: string;
  created_at: string;
  updated_at: string | null;
};

export type NewRoutine = Omit<Routine, "id" | "created_at" | "updated_at">;
export type RoutineUpdate = Partial<NewRoutine>;

export type CommandRegistryItem = {
  id: number;
  command_key: string;
  title: string;
  description: string | null;
  category: string;
  enabled: boolean;
  requires_confirmation: boolean;
  required_feature_flag: string | null;
  available: boolean;
  disabled_reason: string | null;
  created_at: string;
  updated_at: string | null;
};

export type CommandRunRequest = {
  parameters?: Record<string, unknown>;
  confirmed?: boolean;
};

export type CommandRunResult = {
  command_key: string;
  status: string;
  message: string;
  result_json: Record<string, unknown>;
};

export type GlobalSearchResult = {
  source_module: string;
  source_object_type: string;
  source_object_id: number | null;
  title: string;
  subtitle: string | null;
  status: string | null;
  date_value: string | null;
  route: string;
  matched_fields: string[];
};

export type GlobalSearchResponse = {
  query: string;
  results: GlobalSearchResult[];
  grouped_counts: Record<string, number>;
};

export type AuthUser = {
  id: number;
  username: string;
  display_name: string | null;
  auth_enabled: boolean;
  password_set_at: string;
  created_at: string;
  updated_at: string | null;
};

export type AuthSession = {
  id: number;
  user_id: number;
  device_name: string | null;
  ip_address: string | null;
  user_agent: string | null;
  trusted_device: boolean;
  created_at: string;
  expires_at: string;
  last_seen_at: string | null;
  reauthenticated_at: string | null;
  revoked_at: string | null;
  current: boolean;
};

export type AuthStatus = {
  auth_configured: boolean;
  auth_enabled: boolean;
  username: string | null;
  display_name: string | null;
  local_network_access_enabled: boolean;
  requires_setup: boolean;
  password_reset_available: boolean;
};

export type AuthTokenResponse = {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_at: string;
  refresh_expires_at: string;
  user: AuthUser;
  session: AuthSession;
};

export type LoginAttempt = {
  id: number;
  username: string;
  ip_address: string | null;
  user_agent: string | null;
  success: boolean;
  failure_reason: string | null;
  created_at: string;
};

export type SecuritySetting = {
  id: number;
  key: string;
  value_json: string;
  description: string | null;
  created_at: string;
  updated_at: string | null;
};

export type AllowedOrigin = {
  id: number;
  origin: string;
  description: string | null;
  enabled: boolean;
  created_at: string;
  updated_at: string | null;
};

export type TrustedNetwork = {
  id: number;
  name: string;
  cidr_range: string;
  enabled: boolean;
  notes: string | null;
  created_at: string;
  updated_at: string | null;
};

export type LocalNetworkSettings = {
  local_network_access_enabled: boolean;
  bind_host: string;
  bind_port: number;
  allowed_origins: string[];
  trusted_networks: TrustedNetwork[];
  require_auth_for_local_network: boolean;
  detected_local_url: string | null;
  warning: string;
};

export type AssistantConversation = {
  id: number;
  title: string;
  status: string;
  created_at: string;
  updated_at: string | null;
};

export type AssistantMessage = {
  id: number;
  conversation_id: number;
  role: string;
  content: string;
  structured_json: string | null;
  created_at: string;
};

export type AssistantProposal = {
  id: number;
  conversation_id: number | null;
  user_message_id: number | null;
  assistant_message_id: number | null;
  title: string;
  description: string | null;
  human_preview: string | null;
  proposal_type: string;
  status: string;
  proposed_actions_json: string;
  validation_errors_json: string | null;
  risk_level: string;
  requires_approval: boolean;
  created_at: string;
  updated_at: string | null;
  approved_at: string | null;
  applied_at: string | null;
};

export type AssistantActionLog = {
  id: number;
  proposal_id: number;
  action_type: string;
  target_module: string | null;
  target_object_type: string | null;
  target_object_id: number | null;
  status: string;
  input_json: string | null;
  result_json: string | null;
  error_message: string | null;
  created_at: string;
  updated_at: string | null;
};

export type AssistantConversationDetail = AssistantConversation & {
  messages: AssistantMessage[];
  proposals: AssistantProposal[];
};

export type AssistantResponse = {
  conversation: AssistantConversation;
  user_message: AssistantMessage;
  assistant_message: AssistantMessage;
  proposals: AssistantProposal[];
};

export type AssistantContextPreview = {
  summary: string;
  context_json: Record<string, unknown>;
};

export type ScheduleTemplate = {
  id: number;
  title: string;
  category: string;
  day_of_week: number | null;
  start_time: string | null;
  end_time: string | null;
  estimated_minutes: number;
  priority: string;
  rigidity: string;
  recurrence: string;
  status: string;
  created_at: string;
  updated_at: string | null;
};

export type NewScheduleTemplate = Omit<ScheduleTemplate, "id" | "created_at" | "updated_at">;

export type TimeBlock = {
  id: number;
  weekly_plan_id: number | null;
  daily_plan_id: number | null;
  source_schedule_request_id: number | null;
  source_type: string | null;
  source_id: number | null;
  title: string;
  category: string;
  day_of_week: number | null;
  date: string;
  start_time: string;
  end_time: string;
  estimated_minutes: number;
  priority: string;
  rigidity: string;
  recurrence: string;
  status: string;
  sync_to_google_calendar: boolean;
  google_sync_status: string;
  google_calendar_event_id: string | null;
  last_google_sync_at: string | null;
  google_sync_error: string | null;
  created_at: string;
  updated_at: string | null;
};

export type TimeBlockUpdate = Partial<
  Pick<
    TimeBlock,
    | "title"
    | "category"
    | "day_of_week"
    | "date"
    | "start_time"
    | "end_time"
    | "estimated_minutes"
    | "priority"
    | "rigidity"
    | "recurrence"
    | "status"
    | "source_schedule_request_id"
    | "sync_to_google_calendar"
    | "google_sync_status"
    | "google_calendar_event_id"
    | "last_google_sync_at"
    | "google_sync_error"
  >
>;

export type CalendarIntegration = {
  id: number;
  provider: string;
  status: string;
  google_account_email: string | null;
  token_expiry: string | null;
  default_calendar_id: string | null;
  life_assistant_calendar_id: string | null;
  life_assistant_calendar_name: string | null;
  last_sync_at: string | null;
  last_sync_status: string | null;
  last_error: string | null;
  last_busy_import_at: string | null;
  created_at: string;
  updated_at: string | null;
};

export type GoogleCalendarStatus = {
  configured: boolean;
  scopes: string[];
  redirect_uri: string | null;
  integration: CalendarIntegration | null;
};

export type GoogleCalendarConnectUrl = {
  authorization_url: string;
};

export type CalendarSyncMapping = {
  id: number;
  provider: string;
  local_object_type: string;
  local_object_id: number;
  google_calendar_id: string;
  google_event_id: string;
  sync_direction: string;
  last_synced_at: string | null;
  last_local_hash: string | null;
  last_remote_hash: string | null;
  status: string;
  error_message: string | null;
  created_at: string;
  updated_at: string | null;
};

export type GoogleCalendarSyncResult = {
  synced: number;
  skipped: number;
  deleted: number;
  errors: string[];
  mappings: CalendarSyncMapping[];
};

export type GoogleBusyEvent = {
  id: number;
  google_calendar_id: string;
  google_event_id: string;
  calendar_name: string | null;
  summary: string | null;
  start_time: string;
  end_time: string;
  all_day: boolean;
  transparency: string;
  status: string;
  source: string;
  raw_json: string | null;
  last_seen_at: string;
  created_at: string;
  updated_at: string | null;
};

export type GoogleBusyImportResult = {
  imported: number;
  updated: number;
  cancelled: number;
  skipped: number;
  full_sync: boolean;
  errors: string[];
  busy_events: GoogleBusyEvent[];
  calendars: {
    calendar_id: string;
    calendar_name: string;
    access_role?: string | null;
    hidden?: boolean;
    selected?: boolean | null;
    imported: number;
    updated: number;
    cancelled: number;
    skipped: number;
    filtered?: number;
    errors: string[];
  }[];
};

export type GoogleCalendarImportSummary = GoogleBusyImportResult["calendars"][number];

export type GoogleCalendarImportFilter = {
  id: number;
  calendar_id: string | null;
  calendar_name: string | null;
  title_contains: string;
  enabled: boolean;
  created_at: string;
  updated_at: string | null;
};

export type GoogleCalendarImportFilterCreate = {
  calendar_id?: string | null;
  calendar_name?: string | null;
  title_contains: string;
  enabled?: boolean;
};

export type GoogleCalendarImportFilterUpdate = {
  calendar_id?: string | null;
  calendar_name?: string | null;
  title_contains?: string | null;
  enabled?: boolean | null;
};

export type GoogleCalendarImportCleanupResult = {
  events_filtered: number;
  blocks_cancelled: number;
  events_restored: number;
};

export type GoogleCalendarCleanupSummary = {
  stale_private_events_count: number;
  ignored_events_count: number;
  old_busy_events_count: number;
  visible_busy_events_count: number;
  last_checked_at: string;
};

export type GoogleCalendarCleanupResult = {
  status: string;
  archived_private_events: number;
  ignored_events: number;
  unignored_events: number;
  summary: GoogleCalendarCleanupSummary;
};

export type GooglePlannerImportResult = {
  imported: number;
  updated: number;
  skipped: number;
  errors: string[];
  time_blocks: TimeBlock[];
  calendars: GoogleCalendarImportSummary[];
};

export type DailyPlan = {
  id: number;
  weekly_plan_id: number | null;
  date: string;
  day_of_week: number;
  status: string;
  conflicts: string;
  created_at: string;
  updated_at: string | null;
};

export type WeeklyPlan = {
  id: number;
  week_start: string;
  status: string;
  conflicts: string;
  created_at: string;
  updated_at: string | null;
};

export type ScheduleDay = {
  date: string;
  day_of_week: number;
  daily_plan: DailyPlan | null;
  time_blocks: TimeBlock[];
};

export type ScheduleWeek = {
  week_start: string;
  week_end: string;
  weekly_plan: WeeklyPlan | null;
  days: ScheduleDay[];
  conflicts: string[];
};

export type ScheduleGenerateRequest = {
  week_start?: string;
  date?: string;
};

export type ScheduleRequest = {
  id: number;
  title: string;
  description: string | null;
  source_module: string;
  source_object_type: string | null;
  source_object_id: number | null;
  requested_category: string;
  estimated_minutes: number;
  priority: string;
  rigidity: string;
  earliest_date: string | null;
  latest_date: string | null;
  preferred_days: string | null;
  preferred_time_of_day: string | null;
  avoid_before_time: string | null;
  avoid_after_time: string | null;
  recurrence_rule: string | null;
  status: string;
  generated_time_block_id: number | null;
  notes: string | null;
  created_at: string;
  updated_at: string | null;
};

export type NewScheduleRequest = Omit<ScheduleRequest, "id" | "created_at" | "updated_at" | "generated_time_block_id"> & {
  generated_time_block_id?: number | null;
};

export type ScheduleRequestUpdate = Partial<NewScheduleRequest>;

export type ScheduleSlotSearchRequest = {
  title: string;
  estimated_minutes: number;
  requested_category?: string;
  rigidity?: string;
  earliest_date?: string | null;
  latest_date?: string | null;
  preferred_window?: "morning" | "afternoon" | "evening" | "night" | "any" | string | null;
  source_module?: string;
  source_object_type?: string | null;
  source_object_id?: number | null;
  priority?: string;
};

export type ScheduleSlotPlacementRequest = ScheduleSlotSearchRequest & {
  target_date: string;
  start_time: string;
  end_time: string;
};

export type ScheduleSlotProposal = {
  found: boolean;
  target_date?: string | null;
  start_time?: string | null;
  end_time?: string | null;
  label?: string | null;
  reason?: string | null;
};

export type ScheduleConflict = {
  id: number;
  date: string | null;
  conflict_type: string;
  severity: string;
  title: string;
  description: string | null;
  source_module: string;
  source_object_type: string | null;
  source_object_id: number | null;
  related_time_block_id: number | null;
  related_schedule_request_id: number | null;
  status: string;
  created_at: string;
  resolved_at: string | null;
};

export type EnergyProfile = {
  id: number;
  day_of_week: number;
  start_time: string;
  end_time: string;
  energy_level: string;
  notes: string | null;
  active: boolean;
  created_at: string;
  updated_at: string | null;
};

export type NewEnergyProfile = Omit<EnergyProfile, "id" | "created_at" | "updated_at">;
export type EnergyProfileUpdate = Partial<NewEnergyProfile>;

export type CategoryLoadLimit = {
  id: number;
  category: string;
  max_minutes_per_day: number | null;
  max_minutes_per_week: number | null;
  max_blocks_per_day: number | null;
  active: boolean;
  created_at: string;
  updated_at: string | null;
};

export type NewCategoryLoadLimit = Omit<CategoryLoadLimit, "id" | "created_at" | "updated_at">;
export type CategoryLoadLimitUpdate = Partial<NewCategoryLoadLimit>;

export type SchedulingProcessResult = {
  scheduled_requests: ScheduleRequest[];
  pending_requests: ScheduleRequest[];
  conflicts: ScheduleConflict[];
};

export type DailyCheckIn = {
  id: number;
  date: string;
  mood_score: number | null;
  energy_score: number | null;
  sleep_quality_score: number | null;
  focus_text: string | null;
  notes: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string | null;
};

export type NewDailyCheckIn = Omit<DailyCheckIn, "id" | "created_at" | "updated_at">;
export type DailyCheckInUpdate = Partial<NewDailyCheckIn>;

export type DailyCloseout = {
  id: number;
  date: string;
  went_well: string | null;
  blockers: string | null;
  carried_forward_notes: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string | null;
};

export type NewDailyCloseout = Omit<DailyCloseout, "id" | "created_at" | "updated_at">;
export type DailyCloseoutUpdate = Partial<NewDailyCloseout>;

export type SystemHealthSummary = {
  failed_imports_count: number;
  open_critical_review_items: number;
  calendar_sync_errors: number;
  backup_status: string | null;
  stale_pending_schedule_requests: number;
  open_critical_schedule_conflicts: number;
};

export type MobileHealthSummary = {
  backend_status: string;
  open_review_count: number;
  critical_review_count: number;
  today_reminder_count: number;
  today_conflict_count: number;
  last_backup_status: string | null;
  google_calendar_status: string;
  garmin_status: string;
  finance_import_status: string;
};

export type Insight = {
  id: number;
  title: string;
  description: string | null;
  insight_type: "trend" | "warning" | "suggestion" | "reminder" | "pattern" | "missing_data" | "conflict" | "achievement" | "hypothesis";
  source_module: string;
  severity: "info" | "low" | "medium" | "high" | "critical";
  status: "active" | "dismissed" | "resolved" | "archived";
  related_object_type: string | null;
  related_object_id: number | null;
  action_label: string | null;
  action_url: string | null;
  created_review_item_id: number | null;
  created_action_item_id: number | null;
  created_schedule_conflict_id: number | null;
  confidence_score: number | null;
  data_start_date: string | null;
  data_end_date: string | null;
  raw_context_json: string | null;
  evidence_json: Array<{ source?: string; key?: string; value?: unknown }> | null;
  created_at: string;
  updated_at: string | null;
  resolved_at: string | null;
  dismissed_at: string | null;
};

export type InsightUpdate = Partial<Pick<Insight, "status" | "action_label" | "action_url">>;

export type InsightRule = {
  id: number;
  key: string;
  name: string;
  description: string | null;
  source_module: string;
  enabled: boolean;
  severity: "info" | "low" | "medium" | "high" | "critical";
  cooldown_days: number;
  created_at: string;
  updated_at: string | null;
};

export type InsightRuleUpdate = Partial<Pick<InsightRule, "name" | "description" | "source_module" | "enabled" | "severity" | "cooldown_days">>;

export type InsightRun = {
  id: number;
  run_type: "today" | "weekly" | "module" | "full" | "ai_weekly";
  status: "pending" | "running" | "completed" | "failed";
  started_at: string | null;
  finished_at: string | null;
  insights_created: number;
  insights_updated: number;
  insights_resolved: number;
  error_message: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string | null;
};

export type AIWeeklyInsightsRunResponse =
  | (InsightRun & { skipped: false })
  | {
      skipped: true;
      next_available_at: string;
      last_run_id: number;
    };

export type TrendMetric = {
  id: number;
  metric_key: string;
  source_module: string;
  date: string;
  value: number;
  unit: string | null;
  window: "daily" | "weekly" | "monthly";
  raw_context_json: string | null;
  created_at: string;
  updated_at: string | null;
};

export type DailyAutopilotSummary = {
  handled_today: string[];
  queued_or_pending: string[];
  needs_user_action: string[];
  quiet_system_items: string[];
  last_updated_at: string;
};

export type DailyBriefing = {
  target_date: string;
  weather_sentence: string | null;
  schedule_sentence: string | null;
  habit_sentence: string | null;
  meals_sentence: string | null;
  finance_sentence: string | null;
  closing_sentence: string | null;
  generated_at: string;
};

export type TodayDashboardSummary = {
  date: string;
  daily_autopilot: DailyAutopilotSummary | null;
  daily_briefing: DailyBriefing | null;
  today_time_blocks: TimeBlock[];
  top_priority_action_items: ActionItem[];
  open_review_items: ReviewItem[];
  review_queue_summary: ReviewQueueSummary | null;
  conflicts_for_today: ScheduleConflict[];
  pending_schedule_requests_due_soon: ScheduleRequest[];
  overdue_action_items: ActionItem[];
  meals_today: Record<string, unknown>[];
  grocery_status: Record<string, unknown> | null;
  shopping_trip_today: Record<string, unknown> | null;
  meal_prep_today: Record<string, unknown> | null;
  meal_review_items: ReviewItem[];
  meal_schedule_requests: ScheduleRequest[];
  housework_today: Record<string, unknown>[];
  quick_housework_jobs: Record<string, unknown>[];
  housework_review_items: ReviewItem[];
  housework_schedule_requests: ScheduleRequest[];
  housework_conflicts: ScheduleConflict[];
  skipped_housework_to_reschedule: Record<string, unknown>[];
  finance_reminders: Record<string, unknown>[];
  finance_review_items: ReviewItem[];
  finance_schedule_requests: ScheduleRequest[];
  fitness_today: Record<string, unknown>[];
  garmin_summary: Record<string, unknown> | null;
  fitness_review_items: ReviewItem[];
  fitness_schedule_requests: ScheduleRequest[];
  fitness_conflicts: ScheduleConflict[];
  next_fitness_block: TimeBlock | null;
  reminders_today: Reminder[];
  overdue_reminders: Reminder[];
  snoozed_reminders: Reminder[];
  top_insights: Insight[];
  calendar_sync_status: Record<string, unknown> | null;
  system_health_summary: SystemHealthSummary;
  setup_status: Record<string, unknown> | null;
  setup_warnings: Record<string, unknown>[];
  habit_streaks: HabitStreakState[];
  daily_check_in: DailyCheckIn | null;
  daily_closeout: DailyCloseout | null;
};

export type ScheduledBlocksSummary = {
  category: string;
  planned_minutes: number;
  completed_minutes: number;
  skipped_minutes: number;
  completed_count: number;
  skipped_count: number;
};

export type WeeklyReviewMetric = {
  id: number;
  weekly_review_id: number;
  category: string;
  planned_minutes: number;
  completed_minutes: number;
  skipped_minutes: number;
  completed_count: number;
  skipped_count: number;
  review_notes: string | null;
};

export type DashboardWeeklyReviewSummary = {
  week_start_date: string;
  week_end_date: string;
  scheduled_blocks_summary: ScheduledBlocksSummary[];
  completed_blocks: TimeBlock[];
  skipped_blocks: TimeBlock[];
  open_review_items: ReviewItem[];
  review_queue_summary: ReviewQueueSummary | null;
  schedule_conflicts: ScheduleConflict[];
  stale_schedule_requests: ScheduleRequest[];
  action_items_completed: ActionItem[];
  action_items_skipped: ActionItem[];
  finance_summary: Record<string, unknown> | null;
  meals_summary: Record<string, unknown> | null;
  housework_summary: Record<string, unknown> | null;
  fitness_summary: Record<string, unknown> | null;
  reminders_summary: Record<string, unknown> | null;
  calendar_sync_summary: Record<string, unknown> | null;
  system_health_summary: SystemHealthSummary;
  suggested_next_week_actions: ActionItem[];
  weekly_insights: Insight[];
  existing_weekly_review: WeeklyReviewEntry | null;
  metrics: WeeklyReviewMetric[];
};

export type WeeklyReviewSetupSummary = {
  next_week_start: string;
  next_week_end: string;
  scheduled_requests: number;
  pending_requests: number;
  conflicts_found: number;
  critical_conflicts: number;
  routines_verified: string[];
  message: string;
};

export type FinancialAccount = {
  id: number;
  name: string;
  account_type: string;
  institution: string | null;
  balance: number;
  currency: string;
  include_in_net_worth: boolean;
  active: boolean;
  source: string;
  created_at: string;
  updated_at: string | null;
};

export type NewFinancialAccount = Omit<FinancialAccount, "id" | "created_at" | "updated_at">;
export type FinancialAccountUpdate = Partial<NewFinancialAccount>;

export type TransactionCategory = {
  id: number;
  name: string;
  parent_category: string | null;
  category_type: string;
  monthly_budget_default: number;
  active: boolean;
  created_at: string;
  updated_at: string | null;
};

export type NewTransactionCategory = Omit<TransactionCategory, "id" | "created_at" | "updated_at">;
export type TransactionCategoryUpdate = Partial<NewTransactionCategory>;

export type FinanceTransaction = {
  id: number;
  account_id: number | null;
  date: string;
  posted_date: string | null;
  description: string;
  merchant: string | null;
  amount: number;
  transaction_type: string;
  category_id: number | null;
  currency: string;
  source: string;
  import_run_id: number | null;
  source_file_hash: string | null;
  source_row_hash: string | null;
  external_transaction_key: string | null;
  pending: boolean;
  reviewed: boolean;
  is_recurring: boolean;
  notes: string | null;
  created_at: string;
  updated_at: string | null;
};

export type NewFinanceTransaction = Omit<
  FinanceTransaction,
  | "id"
  | "created_at"
  | "updated_at"
  | "import_run_id"
  | "source_file_hash"
  | "source_row_hash"
  | "external_transaction_key"
> & {
  import_run_id?: number | null;
  source_file_hash?: string | null;
  source_row_hash?: string | null;
  external_transaction_key?: string | null;
};
export type FinanceTransactionUpdate = Partial<NewFinanceTransaction>;

export type Budget = {
  id: number;
  month: number;
  year: number;
  category_id: number | null;
  budgeted_amount: number;
  actual_amount: number;
  notes: string | null;
};

export type NewBudget = Omit<Budget, "id">;
export type BudgetUpdate = Partial<NewBudget>;

export type Bill = {
  id: number;
  name: string;
  amount: number;
  due_day: number;
  due_date: string | null;
  frequency: string;
  account_id: number | null;
  category_id: number | null;
  autopay: boolean;
  reminder_days_before: number;
  active: boolean;
};

export type NewBill = Omit<Bill, "id">;
export type BillUpdate = Partial<NewBill>;

export type Debt = {
  id: number;
  name: string;
  debt_type: string;
  original_balance: number;
  current_balance: number;
  interest_rate: number;
  minimum_payment: number;
  due_day: number | null;
  priority: string;
  active: boolean;
};

export type NewDebt = Omit<Debt, "id">;
export type DebtUpdate = Partial<NewDebt>;

export type SavingsGoal = {
  id: number;
  name: string;
  target_amount: number;
  current_amount: number;
  target_date: string | null;
  monthly_contribution: number;
  priority: string;
  active: boolean;
};

export type NewSavingsGoal = Omit<SavingsGoal, "id">;
export type SavingsGoalUpdate = Partial<NewSavingsGoal>;

export type BudgetActualSummary = {
  category_id: number | null;
  category_name: string;
  budgeted_amount: number;
  actual_amount: number;
  remaining_amount: number;
};

export type UpcomingBillSummary = {
  id: number;
  name: string;
  amount: number;
  due_date: string;
  autopay: boolean;
};

export type SavingsGoalProgress = {
  id: number;
  name: string;
  target_amount: number;
  current_amount: number;
  progress_percent: number;
};

export type FinanceDashboardSummary = {
  month: string;
  total_cash_balance: number;
  total_debt_balance: number;
  net_worth: number;
  monthly_income: number;
  monthly_expenses: number;
  monthly_surplus: number;
  budget_vs_actual: BudgetActualSummary[];
  upcoming_bills: UpcomingBillSummary[];
  savings_goal_progress: SavingsGoalProgress[];
  latest_successful_import_date: string | null;
  latest_td_chequing_import_date: string | null;
  latest_td_infinite_import_date: string | null;
  latest_td_usd_visa_import_date: string | null;
  latest_amex_import_date: string | null;
  uncategorized_imported_transactions: number;
  raw_rows_needing_review: number;
  failed_imports: number;
  last_amex_statement_balance: number | null;
  last_amex_payment_due_date: string | null;
  spending_by_account: SpendingSummary[];
  spending_by_category: SpendingSummary[];
  totals_by_currency: SpendingSummary[];
};

export type ActionItem = {
  id: number;
  title: string;
  description: string | null;
  source_module: string;
  source_object_type: string | null;
  source_object_id: number | null;
  status: string;
  priority: string;
  estimated_minutes: number | null;
  due_date: string | null;
  preferred_time_of_day: string | null;
  recurrence_rule: string | null;
  created_at: string;
  updated_at: string | null;
};

export type NewActionItem = Omit<ActionItem, "id" | "created_at" | "updated_at">;
export type ActionItemUpdate = Partial<NewActionItem>;

export type ReviewItem = {
  id: number;
  source_module: string;
  source_object_type: string | null;
  source_object_id: number | null;
  title: string;
  description: string | null;
  severity: string;
  status: string;
  action_url: string | null;
  snoozed_until: string | null;
  dismissed_reason: string | null;
  resolved_reason: string | null;
  last_seen_at: string | null;
  pinned: boolean;
  priority_score: number;
  action_taken_at: string | null;
  created_at: string;
  resolved_at: string | null;
};

export type NewReviewItem = Omit<ReviewItem, "id" | "created_at" | "resolved_at">;
export type ReviewItemUpdate = Partial<Omit<NewReviewItem, "priority_score">> & { priority_score?: number };

export type ReviewQueueSummary = {
  total_open: number;
  critical_open: number;
  important_open: number;
  personal_open: number;
  system_open: number;
  admin_open: number;
  technical_open: number;
  snoozed_count: number;
  pinned_count: number;
  by_source_module: Record<string, number>;
  by_severity: Record<string, number>;
  by_review_domain: Record<string, number>;
  oldest_open_item: ReviewItem | null;
  suggested_next_item: ReviewItem | null;
  resolved_this_week: number;
  dismissed_this_week: number;
  stale_open_count: number;
  preset: string | null;
};

export type ReviewQueueGrouped = {
  group_by: string;
  groups: Record<string, ReviewItem[]>;
  total: number;
};

export type ReviewBulkActionSummary = {
  resolved: number;
  dismissed: number;
  snoozed: number;
  affected_ids: number[];
  failed: { item_id: number; reason: string }[];
};

export type BulkActionSummary = {
  resolved: number;
  affected_ids: number[];
  failed: { item_id: number; reason: string }[];
};

export type AuditLog = {
  id: number;
  actor: string;
  module: string;
  action: string;
  object_type: string;
  object_id: number | null;
  before_json: string | null;
  after_json: string | null;
  created_at: string;
};

export type SystemLog = {
  id: number;
  level: string;
  module: string;
  message: string;
  details_json: string | null;
  created_at: string;
};

export type FeatureFlag = {
  id: number;
  key: string;
  enabled: boolean;
  description: string | null;
  created_at: string;
  updated_at: string | null;
};

export type FeatureFlagUpdate = Partial<Pick<FeatureFlag, "key" | "enabled" | "description">>;

export type BackupRun = {
  id: number;
  status: string;
  backup_type: string;
  file_path: string | null;
  file_size_bytes: number | null;
  checksum_sha256: string | null;
  included_database: boolean;
  included_files: boolean;
  included_settings: boolean;
  error_message: string | null;
  started_at: string;
  finished_at: string | null;
  created_at: string;
  updated_at: string | null;
};

export type BackupRunRequest = {
  backup_type?: string;
  backup_folder?: string | null;
  include_logs?: boolean | null;
  include_failed_import_files?: boolean | null;
  include_housework_photos?: boolean | null;
};

export type BackupRestoreRequest = {
  file_path: string;
  dry_run?: boolean;
  restore_type?: string;
  confirm?: boolean;
};

export type BackupValidationRequest = {
  file_path: string;
};

export type BackupValidationSummary = {
  valid: boolean;
  file_path: string;
  backup_type: string | null;
  manifest: Record<string, unknown>;
  errors: string[];
  warnings: string[];
  included_files: string[];
};

export type BackupCleanupResult = {
  deleted_count: number;
  deleted_files: string[];
  skipped_files: string[];
};

export type BackupSettings = {
  id: number;
  backup_folder: string;
  automatic_daily_database_backup_enabled: boolean;
  automatic_weekly_full_backup_enabled: boolean;
  backup_retention_days: number;
  max_backup_count: number;
  include_logs_in_full_backup: boolean;
  include_failed_import_files: boolean;
  include_housework_photos: boolean;
  created_at: string;
  updated_at: string | null;
};

export type BackupSettingsUpdate = Partial<
  Pick<
    BackupSettings,
    | "backup_folder"
    | "automatic_daily_database_backup_enabled"
    | "automatic_weekly_full_backup_enabled"
    | "backup_retention_days"
    | "max_backup_count"
    | "include_logs_in_full_backup"
    | "include_failed_import_files"
    | "include_housework_photos"
  >
>;

export type RestoreRun = {
  id: number;
  backup_run_id: number | null;
  backup_file_path: string;
  status: string;
  restore_type: string;
  pre_restore_backup_path: string | null;
  validation_summary_json: string | null;
  error_message: string | null;
  started_at: string;
  finished_at: string | null;
  created_at: string;
  updated_at: string | null;
};

export type ExportRun = {
  id: number;
  status: string;
  export_type: string;
  file_path: string | null;
  file_size_bytes: number | null;
  checksum_sha256: string | null;
  included_modules_json: string | null;
  error_message: string | null;
  started_at: string;
  finished_at: string | null;
  created_at: string;
  updated_at: string | null;
};

export type MigrationRun = {
  id: number;
  revision_from: string | null;
  revision_to: string | null;
  status: string;
  pre_migration_backup_path: string | null;
  error_message: string | null;
  started_at: string;
  finished_at: string | null;
  created_at: string;
  updated_at: string | null;
};

export type MigrationStatus = {
  alembic_configured: boolean;
  current_revision: string | null;
  message: string;
};

export type SystemHealthDetail = {
  database_reachable: boolean;
  backup_folder_exists: boolean;
  backup_folder: string;
  last_successful_backup: BackupRun | null;
  failed_backup_count: number;
  restore_status: string | null;
  migration_status: string | null;
  finance_watcher_status: Record<string, unknown> | null;
  reminder_scheduler_status: Record<string, unknown> | null;
  google_calendar_status: Record<string, unknown> | null;
  open_critical_review_items: number;
  failed_imports: number;
  storage_folders: Array<{ path: string; exists: boolean; is_dir: boolean }>;
  disk_free_bytes: number | null;
  warnings: string[];
};

export type DevHealthSummary = {
  app_status: string;
  database_status: string;
  auth_enabled: boolean;
  local_network_access_enabled: boolean;
  backup_folder_status: string;
  reminders_scheduler_status: Record<string, unknown> | null;
  finance_watcher_status: Record<string, unknown> | null;
  garmin_integration_status: string;
  google_calendar_status: string;
  warnings: string[];
};

export type ProductionHealthSummary = {
  app_status: string;
  app_env: string;
  production_mode: boolean;
  database_status: string;
  database_type: string;
  storage_base_path: string;
  storage_writable: boolean;
  auth_enabled: boolean;
  auth_required: boolean;
  cors_configured: boolean;
  scheduler_enabled: boolean;
  finance_watcher_enabled: boolean;
  google_calendar_configured: boolean;
  google_redirect_uri: string | null;
  google_redirect_matches_backend: boolean | null;
  garmin_configured: boolean;
  backup_dir_writable: boolean;
  backup_folder_writable: boolean;
  frontend_public_url: string | null;
  backend_public_url: string | null;
  data_dir: string;
  warnings: string[];
};

export type AppSetting = {
  id: number;
  key: string;
  value_json: string;
  value_type: string;
  category: string;
  description: string | null;
  created_at: string;
  updated_at: string | null;
};

export type NewAppSetting = Omit<AppSetting, "id" | "created_at" | "updated_at">;
export type AppSettingUpdate = Partial<Pick<AppSetting, "value_json" | "value_type" | "category" | "description">>;

export type UserProfile = {
  id: number;
  display_name: string | null;
  timezone: string;
  default_week_start_day: number;
  preferred_units_distance: string;
  preferred_units_weight: string;
  preferred_currency: string;
  calories_target: number | null;
  protein_target_g: number | null;
  carbs_target_g: number | null;
  fat_target_g: number | null;
  created_at: string;
  updated_at: string | null;
};

export type UserProfileUpdate = Partial<Pick<UserProfile, "display_name" | "timezone" | "default_week_start_day" | "preferred_units_distance" | "preferred_units_weight" | "preferred_currency" | "calories_target" | "protein_target_g" | "carbs_target_g" | "fat_target_g">>;

export type OnboardingState = {
  id: number;
  started_at: string | null;
  completed_at: string | null;
  current_step: string;
  status: string;
  completed_steps_json: string;
  skipped_steps_json: string;
  created_at: string;
  updated_at: string | null;
};

export type OnboardingStepStatus = {
  id: number;
  step_key: string;
  title: string;
  status: string;
  required: boolean;
  completed_at: string | null;
  skipped_at: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string | null;
};

export type OnboardingPayload = {
  state: OnboardingState;
  steps: OnboardingStepStatus[];
};

export type OnboardingStepUpdate = {
  step_key: string;
  notes?: string | null;
};

export type ModuleSetting = {
  id: number;
  module_key: string;
  enabled: boolean;
  setup_status: string;
  setup_notes: string | null;
  created_at: string;
  updated_at: string | null;
};

export type ModuleSettingUpdate = Partial<Pick<ModuleSetting, "enabled" | "setup_status" | "setup_notes">>;

export type ScheduleAnchor = {
  id: number;
  title: string;
  anchor_type: string;
  day_of_week: number | null;
  start_time: string;
  end_time: string;
  recurrence_rule: string | null;
  rigidity: string;
  active: boolean;
  notes: string | null;
  created_at: string;
  updated_at: string | null;
};

export type NewScheduleAnchor = Omit<ScheduleAnchor, "id" | "created_at" | "updated_at">;
export type ScheduleAnchorUpdate = Partial<NewScheduleAnchor>;

export type SetupCheckItem = {
  key: string;
  title: string;
  status: string;
  severity: string;
  module_key: string | null;
  required: boolean;
  action_url: string | null;
  details: string | null;
};

export type SetupStatusSummary = {
  onboarding: OnboardingState;
  profile: UserProfile | null;
  modules: ModuleSetting[];
  completion_percentage: number;
  required_steps_completed: boolean;
  missing_items: SetupCheckItem[];
  recommended_actions: SetupCheckItem[];
};

export type DataSummary = {
  database_path: string | null;
  backup_folder: string;
  finance_import_folder: string | null;
  housework_photo_folder: string | null;
  local_storage_folders: Array<{ path: string; exists: boolean }>;
  external_integrations: Record<string, unknown>;
  module_counts: Record<string, unknown>;
};

export type SettingsExportResult = {
  file_path: string;
  checksum_sha256: string;
  exported_keys: string[];
};

export type Reminder = {
  id: number;
  title: string;
  description: string | null;
  source_module: string;
  source_object_type: string | null;
  source_object_id: number | null;
  reminder_type: string;
  trigger_at: string | null;
  due_at: string | null;
  recurrence_rule: string | null;
  priority: string;
  status: string;
  snoozed_until: string | null;
  action_url: string | null;
  category: string | null;
  created_at: string;
  updated_at: string | null;
  triggered_at: string | null;
  completed_at: string | null;
};

export type NewReminder = Omit<Reminder, "id" | "created_at" | "updated_at" | "triggered_at" | "completed_at">;
export type ReminderUpdate = Partial<NewReminder>;

export type ReminderSnoozeRequest = {
  minutes?: number | null;
  snoozed_until?: string | null;
};

export type ReminderRule = {
  id: number;
  name: string;
  source_module: string | null;
  source_object_type: string | null;
  category: string | null;
  offset_minutes: number;
  offset_direction: string;
  default_priority: string;
  enabled: boolean;
  created_at: string;
  updated_at: string | null;
};

export type NewReminderRule = Omit<ReminderRule, "id" | "created_at" | "updated_at">;
export type ReminderRuleUpdate = Partial<NewReminderRule>;

export type NotificationEvent = {
  id: number;
  reminder_id: number | null;
  event_type: string;
  channel: string;
  status: string;
  message: string | null;
  error_message: string | null;
  created_at: string;
  delivered_at: string | null;
};

export type ReminderSettings = {
  id: number;
  in_app_enabled: boolean;
  default_snooze_minutes: number;
  overdue_grace_minutes: number;
  daily_digest_enabled: boolean;
  daily_digest_time: string;
  weekly_digest_enabled: boolean;
  weekly_digest_day: number;
  weekly_digest_time: string;
  created_at: string;
  updated_at: string | null;
};

export type ReminderSettingsUpdate = Partial<
  Pick<
    ReminderSettings,
    | "in_app_enabled"
    | "default_snooze_minutes"
    | "overdue_grace_minutes"
    | "daily_digest_enabled"
    | "daily_digest_time"
    | "weekly_digest_enabled"
    | "weekly_digest_day"
    | "weekly_digest_time"
  >
>;

export type ReminderHygieneSummary = {
  stale_generated_count: number;
  duplicate_count: number;
  resolved_source_count: number;
  technical_suppressed_from_today_count: number;
  parked_count: number;
  active_personal_today_count: number;
  last_checked_at: string;
};

export type ReminderHygieneResult = {
  status: string;
  archived: number;
  snoozed: number;
  completed: number;
  deduped: number;
  summary: ReminderHygieneSummary;
};

export type ReminderDigest = {
  date: string | null;
  week_start: string | null;
  schedule: TimeBlock[];
  top_reminders: Reminder[];
  overdue_reminders: Reminder[];
  review_items: ReviewItem[];
  conflicts: ScheduleConflict[];
  module_counts: Record<string, number>;
};

export type SpendingSummary = {
  name: string;
  amount: number;
  currency: string;
};

export type FinanceImportSettings = {
  id: number;
  default_watch_folder: string;
  watcher_enabled: boolean;
  auto_import_csv: boolean;
  auto_import_ofx_qfx: boolean;
  auto_import_pdf: boolean;
  require_review_for_pdf: boolean;
  archive_retention_days: number;
  pdf_retention_days: number;
  failed_file_retention_days: number;
  duplicate_file_retention_days: number;
  created_at: string;
  updated_at: string | null;
};

export type FinanceImportSettingsUpdate = Partial<
  Omit<FinanceImportSettings, "id" | "created_at" | "updated_at">
>;

export type FinanceImportStatus = {
  default_watch_folder: string;
  inbox_folder: string;
  processing_folder: string;
  archive_folder: string;
  duplicates_folder: string;
  failed_folder: string;
  watcher_enabled: boolean;
  watcher_running: boolean;
  processing_count: number;
  pending_inbox_files: number;
};

export type FinanceImportRun = {
  id: number;
  source_id: number | null;
  original_filename: string;
  stored_filename: string | null;
  original_file_path: string | null;
  processing_file_path: string | null;
  archived_file_path: string | null;
  file_hash: string | null;
  file_extension: string;
  status: string;
  detected_institution: string | null;
  selected_account_id: number | null;
  selected_account_name: string | null;
  detected_account_id: number | null;
  detected_account_name: string | null;
  final_account_id: number | null;
  account_resolution_status: string;
  detected_format: string | null;
  parser_name: string | null;
  rows_found: number;
  rows_imported: number;
  rows_needing_review: number;
  rows_skipped_duplicate: number;
  rows_failed: number;
  error_message: string | null;
  review_item_id: number | null;
  started_at: string;
  finished_at: string | null;
  requires_review: boolean;
  statement_id: number | null;
};

export type ImportedTransactionRaw = {
  id: number;
  import_run_id: number;
  account_id: number | null;
  selected_account_id: number | null;
  final_account_id: number | null;
  raw_row_json: string;
  raw_text: string | null;
  parsed_date: string | null;
  parsed_posted_date: string | null;
  parsed_description: string | null;
  parsed_merchant: string | null;
  parsed_amount: number | null;
  parsed_currency: string | null;
  parsed_balance: number | null;
  parsed_transaction_type: string | null;
  suggested_category_id: number | null;
  confidence_score: number;
  source_row_hash: string | null;
  transaction_id: number | null;
  status: string;
  error_message: string | null;
  created_at: string;
  updated_at: string | null;
};

export type ImportedTransactionRawUpdate = Partial<
  Pick<
    ImportedTransactionRaw,
    | "account_id"
    | "parsed_date"
    | "parsed_posted_date"
    | "parsed_description"
    | "parsed_merchant"
    | "parsed_amount"
    | "parsed_currency"
    | "parsed_balance"
    | "parsed_transaction_type"
    | "suggested_category_id"
    | "status"
    | "error_message"
  >
>;

export type FinancialStatement = {
  id: number;
  account_id: number | null;
  import_run_id: number | null;
  institution: string | null;
  statement_type: string;
  statement_period_start: string | null;
  statement_period_end: string | null;
  statement_date: string | null;
  payment_due_date: string | null;
  new_balance: number | null;
  minimum_payment_due: number | null;
  account_last4: string | null;
  currency: string | null;
  source_file_hash: string | null;
  archived_file_path: string | null;
  created_at: string;
  updated_at: string | null;
};

export type StatementTransactionRaw = {
  id: number;
  statement_id: number | null;
  import_run_id: number;
  raw_text: string;
  parsed_date: string | null;
  parsed_posted_date: string | null;
  parsed_description: string | null;
  parsed_amount: number | null;
  parsed_currency: string | null;
  parsed_type: string | null;
  confidence_score: number;
  source_row_hash: string | null;
  transaction_id: number | null;
  status: string;
  error_message: string | null;
  created_at: string;
  updated_at: string | null;
};

export type StatementTransactionRawUpdate = Partial<
  Pick<
    StatementTransactionRaw,
    | "parsed_date"
    | "parsed_posted_date"
    | "parsed_description"
    | "parsed_amount"
    | "parsed_currency"
    | "parsed_type"
    | "status"
    | "error_message"
  >
>;

export type TransactionImportRule = {
  id: number;
  name: string;
  merchant_contains: string | null;
  description_contains: string | null;
  amount_min: number | null;
  amount_max: number | null;
  account_id: number | null;
  category_id: number | null;
  transaction_type: string | null;
  notes: string | null;
  active: boolean;
  created_at: string;
  updated_at: string | null;
};

export type NewTransactionImportRule = Omit<TransactionImportRule, "id" | "created_at" | "updated_at">;
export type TransactionImportRuleUpdate = Partial<NewTransactionImportRule>;

export type AccountImportAlias = {
  id: number;
  account_id: number;
  institution: string | null;
  alias_type: string;
  alias_value: string;
  priority: number;
  active: boolean;
  created_at: string;
  updated_at: string | null;
};

export type NewAccountImportAlias = Omit<AccountImportAlias, "id" | "created_at" | "updated_at">;
export type AccountImportAliasUpdate = Partial<NewAccountImportAlias>;

export type FinanceImportReviewRows = {
  raw_transactions: ImportedTransactionRaw[];
  statement_transactions: StatementTransactionRaw[];
};

export type FinanceImportRunRows = FinanceImportReviewRows;

export type FinanceImportScanResult = {
  processed: FinanceImportRun[];
  ignored: string[];
};

export type FinanceCleanupResult = {
  deleted_files: number;
  message: string;
};

export type FinanceOpenInboxResult = {
  path: string;
  opened: boolean;
  error: string | null;
};

export type Recipe = {
  id: number;
  title: string;
  description: string | null;
  source_type: string;
  source_url: string | null;
  canonical_url: string | null;
  source_domain: string | null;
  source_site_name: string | null;
  source_import_run_id: number | null;
  image_url: string | null;
  image_generated_at: string | null;
  servings: number;
  prep_minutes: number | null;
  cook_minutes: number | null;
  total_minutes: number | null;
  difficulty: string;
  cuisine: string | null;
  meal_type: string;
  health_score: number | null;
  calories_per_serving: number | null;
  protein_grams: number | null;
  carbs_grams: number | null;
  fat_grams: number | null;
  fiber_grams: number | null;
  sugar_grams: number | null;
  sodium_mg: number | null;
  notes: string | null;
  favorite: boolean;
  active: boolean;
  user_status: string;
  times_planned: number;
  times_made: number;
  times_skipped: number;
  last_planned_at: string | null;
  last_made_at: string | null;
  last_skipped_at: string | null;
  average_overall_rating: number | null;
  average_taste_rating: number | null;
  average_ease_rating: number | null;
  average_satiety_rating: number | null;
  average_meal_prep_rating: number | null;
  average_cost_rating: number | null;
  would_make_again_score: number | null;
  thumbs_up_count: number;
  thumbs_down_count: number;
  last_rated_at: string | null;
  recommendation_score: number;
  do_not_suggest: boolean;
  needs_modification: boolean;
  user_notes: string | null;
  imported_at: string | null;
  created_at: string;
  updated_at: string | null;
};

export type NewRecipe = Omit<Recipe, "id" | "created_at" | "updated_at">;
export type RecipeUpdate = Partial<NewRecipe>;

export type RecipeImageBatchResult = {
  generated: number;
  failed: number;
  skipped_existing: number;
  capped_at: number;
  recipe_ids: number[];
  errors: string[];
};

export type RecipeIngredient = {
  id: number;
  recipe_id: number;
  ingredient_name: string;
  normalized_ingredient_name: string;
  quantity: number | null;
  unit: string | null;
  preparation_note: string | null;
  optional: boolean;
  grocery_category: string;
  pantry_match_id: number | null;
  created_at: string;
  updated_at: string | null;
};

export type NewRecipeIngredient = Omit<RecipeIngredient, "id" | "created_at" | "updated_at">;
export type RecipeIngredientUpdate = Partial<Omit<NewRecipeIngredient, "recipe_id">>;

export type RecipeInstruction = {
  id: number;
  recipe_id: number;
  step_number: number;
  instruction_text: string;
  created_at: string;
  updated_at: string | null;
};

export type NewRecipeInstruction = Omit<RecipeInstruction, "id" | "created_at" | "updated_at">;
export type RecipeInstructionUpdate = Partial<Omit<NewRecipeInstruction, "recipe_id">>;

export type RecipeTag = {
  id: number;
  name: string;
  tag_type: string;
  created_at: string;
  updated_at: string | null;
};

export type NewRecipeTag = Omit<RecipeTag, "id" | "created_at" | "updated_at">;

export type RecipeDetail = {
  recipe: Recipe;
  ingredients: RecipeIngredient[];
  instructions: RecipeInstruction[];
  tags: RecipeTag[];
};

export type RecipePossibleDuplicate = {
  id: number;
  recipe: Recipe;
  candidate_recipe: Recipe;
  similarity_score: number;
  status: string;
  created_at: string;
};

export type MealPlan = {
  id: number;
  week_start_date: string;
  name: string;
  status: string;
  notes: string | null;
  created_at: string;
  updated_at: string | null;
};

export type NewMealPlan = Omit<MealPlan, "id" | "created_at" | "updated_at">;
export type MealPlanUpdate = Partial<NewMealPlan>;

export type MealPlanEntry = {
  id: number;
  meal_plan_id: number;
  recipe_id: number | null;
  date: string;
  meal_slot: string;
  servings_planned: number;
  leftovers_expected: boolean;
  status: string;
  notes: string | null;
  feedback_id: number | null;
  was_made: boolean;
  was_skipped: boolean;
  made_at: string | null;
  skipped_at: string | null;
  pantry_synced: boolean;
  rating: -1 | 0 | 1 | null;
  created_at: string;
  updated_at: string | null;
};

export type NewMealPlanEntry = Omit<MealPlanEntry, "id" | "created_at" | "updated_at">;
export type MealPlanEntryUpdate = Partial<Omit<NewMealPlanEntry, "meal_plan_id">>;

export type MealPlanEntrySwapOption = {
  recipe: Recipe;
  score: number;
};

export type MealMacroTotals = {
  calories: number;
  protein_g: number;
  carbs_g: number;
  fat_g: number;
};

export type MealMacroTargetComparison = {
  actual: number;
  target: number;
  percent_of_target: number;
  deficit_or_surplus: number;
};

export type WeeklyMealMacroTotals = MealMacroTotals & {
  targets_configured: boolean;
  vs_target: Record<string, MealMacroTargetComparison>;
};

export type MealPlanDetail = {
  meal_plan: MealPlan;
  entries: MealPlanEntry[];
  daily_macros: Record<string, MealMacroTotals>;
  weekly_macro_totals: WeeklyMealMacroTotals;
};

export type PantryItem = {
  id: number;
  name: string;
  normalized_name: string;
  quantity: number | null;
  unit: string | null;
  grocery_category: string;
  expiration_date: string | null;
  expires_on: string | null;
  added_on: string;
  staple: boolean;
  low_stock_threshold: number | null;
  active: boolean;
  created_at: string;
  updated_at: string | null;
};

export type NewPantryItem = Omit<PantryItem, "id" | "created_at" | "updated_at">;
export type PantryItemUpdate = Partial<NewPantryItem>;

export type PantryResetResult = {
  cleared: number;
};

export type GroceryList = {
  id: number;
  meal_plan_id: number | null;
  name: string;
  week_start_date: string;
  status: string;
  created_at: string;
  updated_at: string | null;
};

export type NewGroceryList = Omit<GroceryList, "id" | "created_at" | "updated_at">;
export type GroceryListUpdate = Partial<NewGroceryList>;

export type GroceryListItem = {
  id: number;
  grocery_list_id: number;
  ingredient_name: string;
  normalized_ingredient_name: string;
  quantity: number | null;
  unit: string | null;
  grocery_category: string;
  source_recipe_ids: string;
  already_in_pantry: boolean;
  checked: boolean;
  pantry_synced: boolean;
  estimated_price: number | null;
  store: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string | null;
};

export type NewGroceryListItem = Omit<GroceryListItem, "id" | "created_at" | "updated_at">;
export type GroceryListItemUpdate = Partial<Omit<NewGroceryListItem, "grocery_list_id">>;

export type GroceryListDetail = {
  grocery_list: GroceryList;
  items: GroceryListItem[];
};

export type PlanGroceryListItem = {
  ingredient_name: string;
  normalized_ingredient_name: string;
  quantity: number | null;
  unit: string | null;
  grocery_category: string | null;
  source_recipe_ids: number[];
  source_recipe_titles: string[];
  in_pantry: boolean;
  pantry_quantity: number | null;
  pantry_unit: string | null;
  pantry_item_id: number | null;
};

export type PlanGroceryList = {
  meal_plan_id: number;
  meal_plan_name: string;
  items: PlanGroceryListItem[];
};

export type GroceryStore = {
  id: number;
  name: string;
  address: string | null;
  preferred: boolean;
  notes: string | null;
  created_at: string;
  updated_at: string | null;
};

export type NewGroceryStore = Omit<GroceryStore, "id" | "created_at" | "updated_at">;

export type ShoppingTrip = {
  id: number;
  grocery_list_id: number | null;
  store_id: number | null;
  planned_date: string;
  planned_start_time: string | null;
  planned_end_time: string | null;
  status: string;
  completed_at: string | null;
  schedule_request_id: number | null;
  planner_time_block_id: number | null;
  notes: string | null;
  created_at: string;
  updated_at: string | null;
};

export type NewShoppingTrip = Omit<ShoppingTrip, "id" | "created_at" | "updated_at" | "completed_at">;
export type ShoppingTripUpdate = Partial<NewShoppingTrip>;

export type MealPrepSession = {
  id: number;
  meal_plan_id: number | null;
  planned_date: string;
  planned_start_time: string | null;
  planned_end_time: string | null;
  recipes_to_prep: string;
  schedule_request_id: number | null;
  planner_time_block_id: number | null;
  status: string;
  notes: string | null;
  created_at: string;
  updated_at: string | null;
};

export type NewMealPrepSession = Omit<MealPrepSession, "id" | "created_at" | "updated_at">;
export type MealPrepSessionUpdate = Partial<NewMealPrepSession>;

export type NutritionWeeklyAutopilotRequest = {
  week_start_date: string;
  dinners_only?: boolean;
  include_breakfasts?: boolean;
  include_lunches?: boolean;
  breakfasts_count?: number;
  lunches_count?: number;
  dietary_focus?: "high_protein" | "balanced" | "low_carb" | "general";
  shopping_day_of_week?: number;
  prep_day_of_week?: number;
  mode?: "append" | "overwrite" | "cancel";
};

export type NutritionWeeklyAutopilotSummary = {
  meal_plan: MealPlan;
  grocery_list: GroceryList;
  shopping_trip: ShoppingTrip;
  meal_prep_session: MealPrepSession;
  scheduled_blocks: TimeBlock[];
  warnings: string[];
  setup_status: string;
};

export type BootstrapRecipeCounts = {
  breakfast: number;
  lunch: number;
  dinner: number;
  snack: number;
};

export type BootstrapSuggestRequest = {
  high_protein: boolean;
  dietary_restrictions: string[];
  cooking_time_max_minutes: number;
  preferred_cuisines: string[];
  counts: BootstrapRecipeCounts;
};

export type BootstrapIngredient = {
  name: string;
  quantity: number | null;
  unit: string | null;
};

export type BootstrapSuggestion = {
  title: string;
  meal_type: "breakfast" | "lunch" | "dinner" | "snack";
  cuisine: string | null;
  servings: number;
  prep_minutes: number | null;
  cook_minutes: number | null;
  ingredients: BootstrapIngredient[];
  instructions: string[];
  calories_per_serving: number | null;
  protein_grams: number | null;
  carbs_grams: number | null;
  fat_grams: number | null;
  fiber_grams: number | null;
};

export type BootstrapAcceptResponse = {
  recipe_ids: number[];
  imported_count: number;
};

export type RecipeImportRun = {
  id: number;
  source_url: string;
  status: string;
  detected_site_name: string | null;
  parser_name: string | null;
  extracted_title: string | null;
  recipe_id: number | null;
  review_item_id: number | null;
  error_message: string | null;
  raw_metadata_json: string | null;
  created_at: string;
  updated_at: string | null;
};

export type RecipeListicleImportOption = {
  title: string;
  url: string;
  image: string | null;
};

export type RecipeListicleImportResponse = {
  listicle: true;
  options: RecipeListicleImportOption[];
};

export type RecipeImportUrlResponse = RecipeImportRun | RecipeListicleImportResponse;

export type RecipeImportRaw = {
  id: number;
  import_run_id: number;
  raw_json: string | null;
  raw_text: string | null;
  parsed_title: string | null;
  parsed_servings: number | null;
  parsed_ingredients_json: string | null;
  parsed_instructions_json: string | null;
  parsed_nutrition_json: string | null;
  status: string;
  error_message: string | null;
  created_at: string;
  updated_at: string | null;
};

export type RecipeImportDetail = {
  run: RecipeImportRun;
  raw: RecipeImportRaw | null;
};

export type BulkRecipeImportSummary = {
  imported: { url: string; recipe_id: number; title: string }[];
  needs_review: { url: string; run_id: number; reason: string }[];
  failed: { url: string; error: string }[];
};

export type AIRecipeImportSuggestion = {
  title: string;
  source_url: string;
  rationale: string;
  tags: string[];
};

export type AIRecipeImportSuggestionResponse = {
  suggestions: AIRecipeImportSuggestion[];
  filtered_count: number;
  generated_at: string;
};

export type RecipeSiteImportRun = {
  id: number;
  source_url: string;
  normalized_domain: string;
  status: string;
  discovery_method: string;
  robots_checked: boolean;
  robots_allowed: boolean;
  sitemap_urls_found: number;
  sitemap_total_urls_found: number;
  sitemap_urls_skipped: number;
  candidate_urls_found: number;
  recipe_urls_found: number;
  non_recipe_urls_found: number;
  recipes_imported: number;
  recipes_skipped_duplicate: number;
  recipes_failed: number;
  max_pages: number;
  auto_max_pages: boolean;
  crawl_delay_seconds: number;
  error_message: string | null;
  review_item_id: number | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
  updated_at: string | null;
};

export type RecipeSiteImportCreateRequest = {
  source_url: string;
  max_pages?: number | null;
  auto_max_pages?: boolean;
  crawl_delay_seconds?: number | null;
  discovery_method?: string | null;
  sitemap_only?: boolean;
};

export type RecipeSiteRecommendedSource = {
  name: string;
  url: string;
};

export type RecipeSiteCandidateUrl = {
  id: number;
  import_run_id: number;
  url: string;
  normalized_url: string;
  status: string;
  discovery_source: string;
  title: string | null;
  canonical_url: string | null;
  recipe_title: string | null;
  confidence_score: number | null;
  parser_name: string | null;
  error_message: string | null;
  created_at: string;
  updated_at: string | null;
};

export type RecipeBulkImportItem = {
  id: number;
  import_run_id: number;
  candidate_url_id: number | null;
  recipe_id: number | null;
  status: string;
  parsed_title: string | null;
  parsed_servings: number | null;
  parsed_time_minutes: number | null;
  parsed_image_url: string | null;
  parsed_ingredients_json: string | null;
  parsed_instructions_json: string | null;
  parsed_nutrition_json: string | null;
  raw_metadata_json: string | null;
  error_message: string | null;
  created_at: string;
  updated_at: string | null;
};

export type RecipeFeedback = {
  id: number;
  recipe_id: number;
  meal_plan_entry_id: number | null;
  date_made: string | null;
  overall_rating: number | null;
  taste_rating: number | null;
  ease_rating: number | null;
  satiety_rating: number | null;
  meal_prep_rating: number | null;
  cost_rating: number | null;
  would_make_again: string | null;
  good_leftovers: boolean | null;
  too_much_effort: boolean | null;
  would_modify: boolean | null;
  modification_notes: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string | null;
};

export type NewRecipeFeedback = Omit<RecipeFeedback, "id" | "created_at" | "updated_at">;
export type RecipeFeedbackUpdate = Partial<Omit<NewRecipeFeedback, "recipe_id" | "meal_plan_entry_id">>;

export type RecipeRecommendationRun = {
  id: number;
  week_start_date: string | null;
  status: string;
  candidate_count: number;
  recommended_count: number;
  filters_json: string | null;
  created_at: string;
  updated_at: string | null;
};

export type RecipeRecommendation = {
  id: number;
  recommendation_run_id: number;
  recipe_id: number;
  meal_type: string | null;
  recommendation_score: number;
  reason_json: string | null;
  status: string;
  created_at: string;
  updated_at: string | null;
};

export type RecipeRecommendationGenerateRequest = {
  week_start_date?: string | null;
  meal_type?: string | null;
  max_cooking_time?: number | null;
  include_untried_recipes?: boolean;
  exploration_ratio?: number;
  limit?: number;
};

export type MealPlanGenerateRequest = {
  week_start_date: string;
  breakfasts?: number;
  lunches?: number;
  dinners?: number;
  snacks?: number;
  high_protein?: boolean;
  quick_meals?: boolean;
  meal_prep_friendly?: boolean;
  vegetarian?: boolean;
  max_cooking_time?: number | null;
  avoid_repeated_recipes?: boolean;
  exploration_ratio?: number;
};

export type GroceryListGenerateRequest = {
  meal_plan_id: number;
  remove_pantry_items?: boolean;
};

export type TodayMealSlotSummary = {
  recipe_id: number;
  recipe_title: string;
  total_minutes: number | null;
  image_url: string | null;
};

export type TodayMealsDaySummary = {
  breakfast: TodayMealSlotSummary | null;
  lunch: TodayMealSlotSummary | null;
  dinner: TodayMealSlotSummary | null;
  snack: TodayMealSlotSummary | null;
};

export type TodayMealsSummary = {
  today: TodayMealsDaySummary;
  tomorrow: TodayMealsDaySummary;
};

export type MealsDashboardSummary = {
  week_start: string;
  active_meal_plan: MealPlan | null;
  upcoming_planned_meals: MealPlanEntry[];
  todays_meals: MealPlanEntry[];
  grocery_list_status: string | null;
  grocery_list_id: number | null;
  pantry_low_stock_count: number;
  shopping_trip_status: string | null;
  meal_prep_status: string | null;
  favorite_recipes: Recipe[];
  recent_recipe_imports: RecipeImportRun[];
  recipes_needing_review: RecipeImportRun[];
  review_items: ReviewItem[];
  schedule_requests: ScheduleRequest[];
  shopping_trip_today: ShoppingTrip | null;
  meal_prep_today: MealPrepSession | null;
};

export type CopyTextResult = {
  text: string;
};

export type HomeRoom = {
  id: number;
  name: string;
  description: string | null;
  room_type: string;
  priority: string;
  active: boolean;
  created_at: string;
  updated_at: string | null;
};

export type NewHomeRoom = Omit<HomeRoom, "id" | "created_at" | "updated_at">;
export type HomeRoomUpdate = Partial<NewHomeRoom>;

export type HomeZone = {
  id: number;
  room_id: number;
  name: string;
  description: string | null;
  priority: string;
  active: boolean;
  created_at: string;
  updated_at: string | null;
};

export type NewHomeZone = Omit<HomeZone, "id" | "created_at" | "updated_at">;
export type HomeZoneUpdate = Partial<NewHomeZone>;

export type HomePhoto = {
  id: number;
  room_id: number | null;
  zone_id: number | null;
  filename: string;
  original_file_path: string | null;
  stored_file_path: string;
  thumbnail_path: string | null;
  file_hash: string;
  captured_at: string | null;
  uploaded_at: string;
  status: string;
  privacy_flag: string;
  notes: string | null;
  created_at: string;
  updated_at: string | null;
};

export type HomePhotoUpdate = Partial<
  Pick<HomePhoto, "room_id" | "zone_id" | "captured_at" | "status" | "privacy_flag" | "notes">
>;

export type HomePhotoUploadResult = {
  photo: HomePhoto;
  duplicate: boolean;
  warning: string | null;
};

export type HomePhotoAssessment = {
  id: number;
  photo_id: number;
  room_id: number | null;
  zone_id: number | null;
  assessment_source: string;
  status: string;
  summary: string | null;
  clutter_score: number | null;
  cleanliness_score: number | null;
  confidence_score: number;
  raw_model_json: string | null;
  error_message: string | null;
  review_item_id: number | null;
  created_at: string;
  updated_at: string | null;
};

export type HomePhotoAnalyzeRequest = {
  summary?: string | null;
  clutter_score?: number | null;
  cleanliness_score?: number | null;
};

export type CleaningJob = {
  id: number;
  room_id: number | null;
  zone_id: number | null;
  title: string;
  description: string | null;
  job_type: string;
  source: string;
  source_photo_id: number | null;
  source_assessment_id: number | null;
  priority: string;
  effort_level: string;
  estimated_minutes: number;
  minimum_chunk_minutes: number;
  maximum_chunk_minutes: number;
  recurrence_rule: string | null;
  status: string;
  due_date: string | null;
  last_completed_at: string | null;
  schedule_request_id: number | null;
  planner_time_block_id: number | null;
  notes: string | null;
  created_at: string;
  updated_at: string | null;
};

export type NewCleaningJob = Omit<CleaningJob, "id" | "created_at" | "updated_at" | "last_completed_at" | "schedule_request_id" | "planner_time_block_id"> & {
  last_completed_at?: string | null;
};
export type CleaningJobUpdate = Partial<NewCleaningJob>;

export type CleaningJobChunk = {
  id: number;
  cleaning_job_id: number;
  title: string;
  description: string | null;
  estimated_minutes: number;
  sequence_order: number;
  status: string;
  schedule_request_id: number | null;
  planner_time_block_id: number | null;
  scheduled_date: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string | null;
};

export type CleaningJobChunkUpdate = Partial<
  Pick<
    CleaningJobChunk,
    | "title"
    | "description"
    | "estimated_minutes"
    | "sequence_order"
    | "status"
    | "planner_time_block_id"
    | "scheduled_date"
    | "completed_at"
  >
>;

export type CleaningTemplate = {
  id: number;
  title: string;
  room_type: string;
  job_type: string;
  description: string | null;
  default_estimated_minutes: number;
  default_recurrence_rule: string | null;
  default_priority: string;
  active: boolean;
  created_at: string;
  updated_at: string | null;
};

export type NewCleaningTemplate = Omit<CleaningTemplate, "id" | "created_at" | "updated_at">;
export type CleaningTemplateUpdate = Partial<NewCleaningTemplate>;

export type HouseworkSupply = {
  id: number;
  name: string;
  category: string;
  room_id: number | null;
  quantity: number | null;
  unit: string | null;
  low_stock_threshold: number | null;
  staple: boolean;
  active: boolean;
  created_at: string;
  updated_at: string | null;
};

export type NewHouseworkSupply = Omit<HouseworkSupply, "id" | "created_at" | "updated_at">;
export type HouseworkSupplyUpdate = Partial<NewHouseworkSupply>;

export type HouseworkSettings = {
  id: number;
  photo_storage_folder: string;
  analysis_enabled: boolean;
  analysis_provider: string;
  max_housework_minutes_per_day: number;
  max_housework_days_per_week: number;
  preferred_housework_days: string;
  preferred_housework_time_of_day: string;
  default_chunk_minutes: number;
  require_review_for_photo_jobs: boolean;
  archive_old_photos_days: number;
  keep_only_thumbnails_after_assessment: boolean;
  created_at: string;
  updated_at: string | null;
};

export type HouseworkSettingsUpdate = Partial<Omit<HouseworkSettings, "id" | "created_at" | "updated_at">>;

export type HouseworkScheduleResult = {
  week_start: string | null;
  date: string | null;
  scheduled_chunks: CleaningJobChunk[];
  unscheduled_jobs: CleaningJob[];
  schedule_requests: ScheduleRequest[];
  time_blocks: TimeBlock[];
  minutes_by_date: Record<string, number>;
  warnings: string[];
};

export type HouseworkDashboardSummary = {
  today: string;
  todays_jobs: CleaningJobChunk[];
  quick_jobs: CleaningJobChunk[];
  weekly_scheduled_minutes: number;
  rooms_needing_attention: HomeRoom[];
  suggested_jobs_needing_review: CleaningJob[];
  skipped_jobs: CleaningJob[];
  recurring_jobs_due: CleaningJob[];
  low_stock_supplies: HouseworkSupply[];
  recent_photos: HomePhoto[];
  recent_completed_jobs: CleaningJob[];
  review_items: ReviewItem[];
  schedule_requests: ScheduleRequest[];
  schedule_conflicts: ScheduleConflict[];
};

export type FitnessPlan = {
  id: number;
  name: string;
  plan_type: string;
  start_date: string;
  end_date: string | null;
  status: string;
  weekly_mileage_target: number | null;
  lifting_days_per_week: number | null;
  running_days_per_week: number | null;
  notes: string | null;
  created_at: string;
  updated_at: string | null;
};

export type NewFitnessPlan = Omit<FitnessPlan, "id" | "created_at" | "updated_at">;
export type FitnessPlanUpdate = Partial<NewFitnessPlan>;

export type RunningWorkout = {
  id: number;
  fitness_plan_id: number | null;
  title: string;
  workout_type: string;
  planned_date: string;
  planned_distance: number | null;
  planned_distance_unit: string;
  planned_duration_minutes: number | null;
  planned_intensity: string;
  target_pace: string | null;
  status: string;
  schedule_request_id: number | null;
  planner_time_block_id: number | null;
  notes: string | null;
  created_at: string;
  updated_at: string | null;
};

export type NewRunningWorkout = Omit<RunningWorkout, "id" | "created_at" | "updated_at">;
export type RunningWorkoutUpdate = Partial<NewRunningWorkout>;

export type RunLog = {
  id: number;
  running_workout_id: number | null;
  date: string;
  distance: number;
  distance_unit: string;
  duration_minutes: number | null;
  average_pace: string | null;
  average_heart_rate: number | null;
  max_heart_rate: number | null;
  perceived_effort: number | null;
  route_name: string | null;
  weather: string | null;
  notes: string | null;
  source: string;
  garmin_activity_id: string | null;
  calories: number | null;
  cadence: number | null;
  elevation_gain: number | null;
  training_effect: number | null;
  vo2_max: number | null;
  created_at: string;
  updated_at: string | null;
};

export type NewRunLog = Omit<RunLog, "id" | "created_at" | "updated_at">;
export type RunLogUpdate = Partial<NewRunLog>;

export type LiftingWorkoutTemplate = {
  id: number;
  name: string;
  focus: string;
  description: string | null;
  active: boolean;
  created_at: string;
  updated_at: string | null;
};

export type NewLiftingWorkoutTemplate = Omit<LiftingWorkoutTemplate, "id" | "created_at" | "updated_at">;
export type LiftingWorkoutTemplateUpdate = Partial<NewLiftingWorkoutTemplate>;

export type LiftingExerciseTemplate = {
  id: number;
  workout_template_id: number;
  exercise_name: string;
  category: string;
  default_sets: number | null;
  default_reps: number | null;
  default_weight: number | null;
  default_weight_unit: string;
  default_rest_seconds: number | null;
  notes: string | null;
  sequence_order: number;
  created_at: string;
  updated_at: string | null;
};

export type NewLiftingExerciseTemplate = Omit<LiftingExerciseTemplate, "id" | "created_at" | "updated_at">;
export type LiftingExerciseTemplateUpdate = Partial<Omit<NewLiftingExerciseTemplate, "workout_template_id">>;

export type LiftingWorkoutTemplateDetail = {
  template: LiftingWorkoutTemplate;
  exercises: LiftingExerciseTemplate[];
};

export type WorkoutPlanImportSummary = {
  templates_created: number;
  templates_updated: number;
  exercises_created: number;
  exercises_updated: number;
  workouts_imported: number;
  sets_imported: number;
  sets_skipped_duplicate: number;
  upcoming_workouts_scheduled: number;
  prescriptions_created: number;
  prescriptions_updated: number;
  prescriptions_resolved: number;
  prescriptions_unresolved: number;
  warnings: string[];
};

export type LiftingWorkout = {
  id: number;
  fitness_plan_id: number | null;
  workout_template_id: number | null;
  title: string;
  planned_date: string;
  planned_duration_minutes: number;
  focus: string;
  status: string;
  schedule_request_id: number | null;
  planner_time_block_id: number | null;
  notes: string | null;
  prescribed_weights: Record<number, number>;
  prescription_week: number | null;
  prescription_warnings: string[];
  progression_suggestions?: Record<number, LiftingProgressionSuggestion>;
  created_at: string;
  updated_at: string | null;
};

export type LiftingProgressionSuggestion = {
  exercise_template_id: number;
  exercise_name: string;
  suggested_weight: number | null;
  baseline_weight: number | null;
  previous_weight: number | null;
  increment_lbs: number | null;
  source: string;
  decision: string;
  reason: string;
};

export type NewLiftingWorkout = Omit<LiftingWorkout, "id" | "created_at" | "updated_at" | "prescribed_weights" | "prescription_week" | "prescription_warnings" | "progression_suggestions">;
export type LiftingWorkoutUpdate = Partial<NewLiftingWorkout>;
export type LiftingWorkoutRescheduleRequest = {
  planned_date: string;
  start_time?: string | null;
  end_time?: string | null;
  notes_for_change?: string | null;
  target_date_conflict_strategy?: "keep" | "swap" | "replace";
  swap_with_lifting_workout_id?: number | null;
};
export type LiftingWorkoutFromTemplateRequest = {
  workout_template_id: number;
  planned_date: string;
  start_time?: string | null;
  end_time?: string | null;
};

export type LiftingSetLog = {
  id: number;
  lifting_workout_id: number | null;
  exercise_name: string;
  set_number: number;
  reps: number | null;
  weight: number | null;
  weight_unit: string;
  duration_seconds: number | null;
  distance: number | null;
  distance_unit: string | null;
  perceived_effort: number | null;
  completed: boolean;
  notes: string | null;
  created_at: string;
  updated_at: string | null;
};

export type NewLiftingSetLog = Omit<LiftingSetLog, "id" | "created_at" | "updated_at">;
export type LiftingSetLogUpdate = Partial<NewLiftingSetLog>;

export type LiftingTopSet = {
  exercise_name: string;
  reps: number | null;
  weight: number | null;
  weight_unit: string;
};

export type WorkoutExerciseRollup = {
  exercise_name: string;
  top_weight: number | null;
  top_reps: number | null;
  weight_unit: string;
  e1rm: number | null;
  rpe: number | null;
  pr_flags: string[];
};

export type PrescriptionDelta = {
  exercise_name: string;
  set_number: number;
  actual_weight: number | null;
  prescribed_weight: number | null;
  delta_lbs: number | null;
  delta_pct: number | null;
};

export type LiftingWorkoutSummary = {
  workout_id: number;
  title: string;
  planned_date: string;
  completed_at: string | null;
  total_tonnage: number;
  total_volume: number;
  elapsed_seconds: number;
  set_count: number;
  exercise_count: number;
  top_sets: LiftingTopSet[];
  pr_hits: string[];
  per_exercise: WorkoutExerciseRollup[];
  prescription_deltas: PrescriptionDelta[];
  tonnage_vs_last_week: number | null;
  top_e1rm_vs_last_week: Record<string, number | null>;
};

export type LiftingProgressWeek = {
  week_start: string;
  top_weight: number | null;
  top_reps: number | null;
  top_e1rm: number | null;
  tonnage: number;
  session_count: number;
  pr_count: number;
};

export type LiftingProgressExercise = {
  exercise_name: string;
  weekly: LiftingProgressWeek[];
};

export type ExerciseHistoryPoint = {
  log_id: number;
  workout_id: number | null;
  date: string;
  exercise_name: string;
  set_number: number;
  weight: number | null;
  reps: number | null;
  e1rm: number | null;
  rpe: number | null;
  is_pr: boolean;
};

export type PRRecord = {
  log_id: number;
  workout_id: number | null;
  date: string;
  exercise_name: string;
  set_number: number;
  weight: number | null;
  reps: number | null;
  weight_unit: string;
  e1rm: number | null;
};

export type ExerciseMomentum = {
  exercise_name: string;
  e1rm_delta_lbs: number;
  e1rm_delta_pct: number;
  current_e1rm: number;
};

export type NextWorkoutPreview = {
  title: string;
  planned_date: string;
  focus: string;
};

export type HeadlineStats = {
  tonnage_this_week: number;
  tonnage_last_week: number;
  tonnage_delta_pct: number | null;
  pr_count_this_window: number;
  pr_count_prior_window: number;
  training_streak_weeks: number;
  longest_streak_weeks: number;
  most_improved_exercise: ExerciseMomentum | null;
  sessions_this_window: number;
  total_tonnage_this_window: number;
  days_since_last_workout: number;
  next_planned_workout: NextWorkoutPreview | null;
};

export type AllTimePR = {
  exercise_name: string;
  weight: number;
  reps: number;
  e1rm: number;
  achieved_on: string;
  weeks_since: number;
};

export type FitnessMetricSnapshot = {
  id: number;
  week_start_date: string;
  total_running_distance: number;
  total_running_distance_unit: string;
  total_running_duration_minutes: number;
  total_lifting_sessions: number;
  total_lifting_volume: number;
  planned_workouts: number;
  completed_workouts: number;
  skipped_workouts: number;
  vo2_max_latest: number | null;
  vo2_max_previous: number | null;
  vo2_max_change: number | null;
  daily_steps_latest: number | null;
  weekly_steps_total: number;
  weekly_steps_average: number | null;
  step_goal_days_hit: number;
  average_sleep_seconds: number | null;
  average_resting_heart_rate: number | null;
  average_stress: number | null;
  average_body_battery_low: number | null;
  average_training_readiness: number | null;
  activities_imported_count: number;
  notes: string | null;
  created_at: string;
  updated_at: string | null;
};

export type FitnessSettings = {
  id: number;
  default_distance_unit: string;
  default_weight_unit: string;
  weekly_running_target: number;
  weekly_lifting_days: number;
  max_hard_workouts_per_week: number;
  avoid_hard_workouts_after_night_work: boolean;
  google_calendar_sync_workouts: boolean;
  garmin_sync_window_activities_days: number;
  garmin_sync_window_health_days: number;
  garmin_sync_window_body_days: number;
  garmin_sync_window_vo2max_days: number;
  garmin_create_review_item_for_unmatched_activities: boolean;
  garmin_use_recovery_metrics_in_scheduling_conflicts: boolean;
  garmin_low_sleep_threshold_hours: number;
  garmin_low_readiness_threshold: number;
  garmin_low_body_battery_threshold: number;
  garmin_low_steps_warning_threshold: number;
  garmin_high_steps_hard_workout_warning_threshold: number;
  garmin_vo2max_review_enabled: boolean;
  garmin_daily_steps_review_enabled: boolean;
  garmin_show_raw_json: boolean;
  rest_timer_enabled: boolean;
  rest_timer_audio_enabled: boolean;
  program_anchor_date: string | null;
  created_at: string;
  updated_at: string | null;
};

export type FitnessSettingsUpdate = Partial<Omit<FitnessSettings, "id" | "created_at" | "updated_at">>;

export type GarminIntegration = {
  id: number;
  status: string;
  garmin_account_email: string | null;
  auth_storage_mode: string;
  last_sync_at: string | null;
  last_successful_sync_at: string | null;
  last_error: string | null;
  created_at: string;
  updated_at: string | null;
};

export type GarminConnectRequest = {
  email?: string | null;
  password?: string | null;
  store_session?: boolean;
};

export type GarminSyncRun = {
  id: number;
  sync_type: string;
  status: string;
  started_at: string | null;
  finished_at: string | null;
  records_found: number;
  records_imported: number;
  activities_found: number;
  activities_imported: number;
  health_days_imported: number;
  step_days_imported: number;
  sleep_days_imported: number;
  recovery_days_imported: number;
  vo2max_records_imported: number;
  hrv_records_imported: number;
  body_battery_records_imported: number;
  body_records_imported: number;
  error_message: string | null;
  created_at: string;
  updated_at: string | null;
};

export type GarminActivityImport = {
  id: number;
  garmin_activity_id: string;
  activity_type: string | null;
  activity_name: string | null;
  start_time: string | null;
  duration_seconds: number | null;
  distance: number | null;
  distance_unit: string;
  average_pace: string | null;
  average_speed: number | null;
  average_heart_rate: number | null;
  max_heart_rate: number | null;
  calories: number | null;
  elevation_gain: number | null;
  cadence: number | null;
  training_effect: number | null;
  aerobic_training_effect: number | null;
  anaerobic_training_effect: number | null;
  vo2_max: number | null;
  recovery_time_hours: number | null;
  source_json: string | null;
  run_log_id: number | null;
  lifting_workout_id: number | null;
  created_at: string;
  updated_at: string | null;
};

export type GarminVO2MaxMetric = {
  id: number;
  date: string;
  vo2_max: number;
  sport: string | null;
  source: string;
  garmin_activity_id: string | null;
  confidence_score: number;
  raw_json: string | null;
  created_at: string;
  updated_at: string | null;
};

export type GarminDailyStepMetric = {
  id: number;
  date: string;
  steps: number;
  step_goal: number | null;
  step_goal_percent: number | null;
  distance_walked: number | null;
  distance_unit: string;
  calories: number | null;
  active_calories: number | null;
  raw_json: string | null;
  created_at: string;
  updated_at: string | null;
};

export type GarminDailyHealthMetric = {
  id: number;
  date: string;
  steps: number | null;
  step_goal: number | null;
  step_goal_percent: number | null;
  calories: number | null;
  active_calories: number | null;
  resting_heart_rate: number | null;
  average_stress: number | null;
  max_stress: number | null;
  body_battery_high: number | null;
  body_battery_low: number | null;
  intensity_minutes: number | null;
  floors_climbed: number | null;
  respiration_avg: number | null;
  spo2_avg: number | null;
  raw_json: string | null;
  created_at: string;
  updated_at: string | null;
};

export type GarminSleepMetric = {
  id: number;
  sleep_date: string;
  start_time: string | null;
  end_time: string | null;
  duration_seconds: number | null;
  sleep_score: number | null;
  deep_sleep_seconds: number | null;
  light_sleep_seconds: number | null;
  rem_sleep_seconds: number | null;
  awake_seconds: number | null;
  restlessness: number | null;
  overnight_hrv: number | null;
  resting_heart_rate: number | null;
  raw_json: string | null;
  created_at: string;
  updated_at: string | null;
};

export type GarminRecoveryMetric = {
  id: number;
  date: string;
  training_readiness: number | null;
  hrv_status: string | null;
  hrv_average: number | null;
  hrv_baseline_low: number | null;
  hrv_baseline_high: number | null;
  recovery_time_hours: number | null;
  training_status: string | null;
  acute_training_load: number | null;
  body_battery_morning: number | null;
  stress_avg: number | null;
  raw_json: string | null;
  created_at: string;
  updated_at: string | null;
};

export type GarminHRVMetric = { id: number; date: string; hrv_average: number | null; hrv_7_day_average: number | null; hrv_status: string | null; baseline_low: number | null; baseline_high: number | null; raw_json: string | null; created_at: string; updated_at: string | null };
export type GarminBodyBatteryMetric = { id: number; date: string; body_battery_high: number | null; body_battery_low: number | null; body_battery_morning: number | null; body_battery_evening: number | null; raw_json: string | null; created_at: string; updated_at: string | null };
export type GarminStressMetric = { id: number; date: string; average_stress: number | null; max_stress: number | null; rest_stress_duration_seconds: number | null; low_stress_duration_seconds: number | null; medium_stress_duration_seconds: number | null; high_stress_duration_seconds: number | null; raw_json: string | null; created_at: string; updated_at: string | null };
export type GarminBodyMetric = { id: number; date: string; weight: number | null; weight_unit: string; body_fat: number | null; bmi: number | null; hydration: number | null; raw_json: string | null; created_at: string; updated_at: string | null };
export type GarminDeviceSummary = { id: number; device_name: string | null; device_type: string | null; device_id: string | null; last_sync_time: string | null; raw_json: string | null; created_at: string; updated_at: string | null };

export type GarminStatus = {
  integration: GarminIntegration | null;
  feature_enabled: boolean;
  package_available: boolean;
  last_sync_run: GarminSyncRun | null;
};

export type GarminSummary = {
  start_date: string;
  end_date: string;
  latest_vo2_max: GarminVO2MaxMetric | null;
  previous_vo2_max: GarminVO2MaxMetric | null;
  vo2_max_change: number | null;
  latest_steps: GarminDailyStepMetric | null;
  weekly_steps_total: number;
  weekly_steps_average: number | null;
  seven_day_average_steps: number | null;
  highest_step_day: GarminDailyStepMetric | null;
  lowest_step_day: GarminDailyStepMetric | null;
  step_goal_days_hit: number;
  latest_sleep: GarminSleepMetric | null;
  latest_recovery: GarminRecoveryMetric | null;
  latest_daily_health: GarminDailyHealthMetric | null;
  latest_hrv: GarminHRVMetric | null;
  latest_body_battery: GarminBodyBatteryMetric | null;
  latest_stress: GarminStressMetric | null;
  latest_body: GarminBodyMetric | null;
  latest_activity: GarminActivityImport | null;
  activities_imported_count: number;
  daily_steps: GarminDailyStepMetric[];
  vo2_max_history: GarminVO2MaxMetric[];
};

export type FitnessDashboardSummary = {
  week_start: string;
  active_plan: FitnessPlan | null;
  weekly_mileage_target: number | null;
  weekly_mileage_completed: number;
  planned_workouts_this_week: number;
  completed_workouts_this_week: number;
  skipped_workouts_this_week: number;
  next_running_workout: RunningWorkout | null;
  next_lifting_workout: LiftingWorkout | null;
  running_workouts: RunningWorkout[];
  lifting_workouts: LiftingWorkout[];
  recent_run_logs: RunLog[];
  recent_lifting_logs: LiftingSetLog[];
  metric_snapshot: FitnessMetricSnapshot | null;
  garmin_summary: GarminSummary | null;
  review_items: ReviewItem[];
  schedule_requests: ScheduleRequest[];
  schedule_conflicts: ScheduleConflict[];
};

export type FitnessPlacementSmokeResult = {
  status: string;
  active_plan_exists: boolean;
  planned_workouts_count: number;
  schedule_requests_count: number;
  time_blocks_count: number;
  failures: string[];
  warnings: string[];
  checked_at: string;
};
