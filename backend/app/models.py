from __future__ import annotations

from datetime import date as Date, datetime, time, timezone
from typing import Any

from sqlalchemy import Column, JSON
from sqlmodel import Field, SQLModel

from .config import backup_dir, finance_import_dir, housework_photo_dir


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class TaskBase(SQLModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    status: str = Field(default="todo", max_length=40)
    priority: str = Field(default="medium", max_length=40)
    area: str | None = Field(default=None, max_length=120)
    due_date: Date | None = None


class Task(TaskBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    completed_at: datetime | None = None


class TaskCreate(TaskBase):
    pass


class TaskRead(TaskBase):
    id: int
    created_at: datetime
    completed_at: datetime | None


class TaskUpdate(SQLModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    status: str | None = Field(default=None, max_length=40)
    priority: str | None = Field(default=None, max_length=40)
    area: str | None = Field(default=None, max_length=120)
    due_date: Date | None = None
    completed_at: datetime | None = None


class InboxItemBase(SQLModel):
    content: str = Field(min_length=1, max_length=2000)
    item_type: str = Field(default="note", max_length=40)
    status: str = Field(default="unprocessed", max_length=40)


class InboxItem(InboxItemBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    processed_at: datetime | None = None


class InboxItemCreate(InboxItemBase):
    pass


class InboxItemRead(InboxItemBase):
    id: int
    created_at: datetime
    processed_at: datetime | None


class InboxItemUpdate(SQLModel):
    content: str | None = Field(default=None, min_length=1, max_length=2000)
    item_type: str | None = Field(default=None, max_length=40)
    status: str | None = Field(default=None, max_length=40)
    processed_at: datetime | None = None


class HabitBase(SQLModel):
    name: str = Field(min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=1000)
    frequency: str = Field(default="daily", max_length=40)
    area: str | None = Field(default=None, max_length=120)
    is_active: bool = True
    unlocks_habit_id: int | None = Field(default=None, foreign_key="habit.id")


class Habit(HabitBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)


class HabitCreate(HabitBase):
    pass


class HabitRead(HabitBase):
    id: int
    created_at: datetime


class HabitUpdate(SQLModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=1000)
    frequency: str | None = Field(default=None, max_length=40)
    area: str | None = Field(default=None, max_length=120)
    is_active: bool | None = None
    unlocks_habit_id: int | None = None


class HabitStreakState(SQLModel):
    habit_id: int
    habit_name: str
    current_streak: int
    longest_streak: int
    last_completed_on: Date | None = None
    at_risk: bool = False
    recent_completion_rate: float = 0


class HabitLog(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    habit_id: int = Field(foreign_key="habit.id")
    log_date: Date
    completed: bool = True
    created_at: datetime = Field(default_factory=utc_now, nullable=False)


class HabitLogCreate(SQLModel):
    log_date: Date | None = None
    completed: bool = True


class HabitLogRead(SQLModel):
    id: int
    habit_id: int
    log_date: Date
    completed: bool
    created_at: datetime


class WeeklyReviewBase(SQLModel):
    reflection: str = Field(default="", max_length=4000)
    priorities_next_week: str = Field(default="", max_length=4000)
    week_start_date: Date | None = Field(default=None, index=True)
    week_end_date: Date | None = None
    status: str = Field(default="draft", max_length=40)
    summary: str | None = Field(default=None, max_length=4000)
    wins: str | None = Field(default=None, max_length=4000)
    blockers: str | None = Field(default=None, max_length=4000)
    too_heavy_categories: str | None = Field(default=None, max_length=1000)
    needs_more_structure: str | None = Field(default=None, max_length=1000)
    needs_less_structure: str | None = Field(default=None, max_length=1000)
    next_week_focus: str | None = Field(default=None, max_length=2000)


class WeeklyReview(WeeklyReviewBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    week_start: Date = Field(index=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    completed_at: datetime | None = None
    updated_at: datetime | None = None


class WeeklyReviewCreate(WeeklyReviewBase):
    week_start: Date | None = None


class WeeklyReviewRead(WeeklyReviewBase):
    id: int
    week_start: Date
    created_at: datetime
    completed_at: datetime | None = None
    updated_at: datetime | None = None


class WeeklyReviewUpdate(SQLModel):
    reflection: str | None = Field(default=None, max_length=4000)
    priorities_next_week: str | None = Field(default=None, max_length=4000)
    week_start: Date | None = None
    week_start_date: Date | None = None
    week_end_date: Date | None = None
    status: str | None = Field(default=None, max_length=40)
    summary: str | None = Field(default=None, max_length=4000)
    wins: str | None = Field(default=None, max_length=4000)
    blockers: str | None = Field(default=None, max_length=4000)
    too_heavy_categories: str | None = Field(default=None, max_length=1000)
    needs_more_structure: str | None = Field(default=None, max_length=1000)
    needs_less_structure: str | None = Field(default=None, max_length=1000)
    next_week_focus: str | None = Field(default=None, max_length=2000)


class WeeklyReviewMetricBase(SQLModel):
    weekly_review_id: int = Field(foreign_key="weeklyreview.id", index=True)
    category: str = Field(max_length=80, index=True)
    planned_minutes: int = 0
    completed_minutes: int = 0
    skipped_minutes: int = 0
    completed_count: int = 0
    skipped_count: int = 0
    review_notes: str | None = Field(default=None, max_length=2000)


class WeeklyReviewMetric(WeeklyReviewMetricBase, table=True):
    id: int | None = Field(default=None, primary_key=True)


class WeeklyReviewMetricRead(WeeklyReviewMetricBase):
    id: int


class DailyCheckInBase(SQLModel):
    date: Date = Field(index=True)
    mood_score: int | None = Field(default=None, ge=1, le=10)
    energy_score: int | None = Field(default=None, ge=1, le=10)
    sleep_quality_score: int | None = Field(default=None, ge=1, le=10)
    focus_text: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=4000)
    completed_at: datetime | None = None


class DailyCheckIn(DailyCheckInBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class DailyCheckInCreate(DailyCheckInBase):
    pass


class DailyCheckInRead(DailyCheckInBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class DailyCheckInUpdate(SQLModel):
    date: Date | None = None
    mood_score: int | None = Field(default=None, ge=1, le=10)
    energy_score: int | None = Field(default=None, ge=1, le=10)
    sleep_quality_score: int | None = Field(default=None, ge=1, le=10)
    focus_text: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=4000)
    completed_at: datetime | None = None


class DailyCloseoutBase(SQLModel):
    date: Date = Field(index=True)
    went_well: str | None = Field(default=None, max_length=4000)
    blockers: str | None = Field(default=None, max_length=4000)
    carried_forward_notes: str | None = Field(default=None, max_length=4000)
    completed_at: datetime | None = None


class DailyCloseout(DailyCloseoutBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class DailyCloseoutCreate(DailyCloseoutBase):
    pass


class DailyCloseoutRead(DailyCloseoutBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class DailyCloseoutUpdate(SQLModel):
    date: Date | None = None
    went_well: str | None = Field(default=None, max_length=4000)
    blockers: str | None = Field(default=None, max_length=4000)
    carried_forward_notes: str | None = Field(default=None, max_length=4000)
    completed_at: datetime | None = None


class DailyBriefing(SQLModel):
    target_date: Date
    weather_sentence: str | None = None
    schedule_sentence: str | None = None
    habit_sentence: str | None = None
    meals_sentence: str | None = None
    finance_sentence: str | None = None
    closing_sentence: str | None = None
    generated_at: datetime


class DailyBriefingCache(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    target_date: Date = Field(index=True)
    weather_sentence: str | None = Field(default=None, max_length=1000)
    schedule_sentence: str | None = Field(default=None, max_length=1000)
    habit_sentence: str | None = Field(default=None, max_length=1000)
    meals_sentence: str | None = Field(default=None, max_length=1000)
    finance_sentence: str | None = Field(default=None, max_length=1000)
    closing_sentence: str | None = Field(default=None, max_length=1000)
    generated_at: datetime = Field(default_factory=utc_now, nullable=False, index=True)


class DailyBriefingRead(DailyBriefing):
    pass


class HabitCompletionSummary(SQLModel):
    habit_id: int
    habit_name: str
    completed_count: int


class WeeklyReviewSummary(SQLModel):
    week_start: Date
    week_end: Date
    tasks_completed: list[TaskRead]
    tasks_overdue: list[TaskRead]
    inbox_items_captured: list[InboxItemRead]
    habit_completion_counts: list[HabitCompletionSummary]
    latest_review: WeeklyReviewRead | None = None
    next_week_has_meal_plan: bool = False
    next_week_has_grocery_list: bool = False
    grocery_shopping_scheduled: bool = False
    meal_prep_scheduled: bool = False
    pantry_low_stock_count: int = 0
    recipes_worked_well: list[str] = Field(default_factory=list)
    meals_skipped: list[str] = Field(default_factory=list)
    housework_rooms_cleaned: list[str] = Field(default_factory=list)
    housework_jobs_skipped: list[str] = Field(default_factory=list)
    housework_rooms_building_up: list[str] = Field(default_factory=list)
    housework_overdue_recurring_jobs: list[str] = Field(default_factory=list)
    housework_suggested_next_week_minutes: int = 0
    fitness_planned_runs: int = 0
    fitness_completed_runs: int = 0
    fitness_total_mileage: float = 0
    fitness_mileage_target: float | None = None
    fitness_planned_lifts: int = 0
    fitness_completed_lifts: int = 0
    fitness_skipped_workouts: int = 0


class ScheduleItemBase(SQLModel):
    title: str = Field(min_length=1, max_length=200)
    category: str = Field(default="general", max_length=80)
    day_of_week: int | None = Field(default=None, ge=0, le=6)
    start_time: time | None = None
    end_time: time | None = None
    estimated_minutes: int = Field(default=60, ge=1, le=1440)
    priority: str = Field(default="medium", max_length=40)
    rigidity: str = Field(default="flexible", max_length=40)
    recurrence: str = Field(default="weekly", max_length=80)
    status: str = Field(default="active", max_length=40)


class Routine(ScheduleItemBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class RoutineCreate(ScheduleItemBase):
    pass


class RoutineRead(ScheduleItemBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class RoutineUpdate(SQLModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    category: str | None = Field(default=None, max_length=80)
    day_of_week: int | None = Field(default=None, ge=0, le=6)
    start_time: time | None = None
    end_time: time | None = None
    estimated_minutes: int | None = Field(default=None, ge=1, le=1440)
    priority: str | None = Field(default=None, max_length=40)
    rigidity: str | None = Field(default=None, max_length=40)
    recurrence: str | None = Field(default=None, max_length=80)
    status: str | None = Field(default=None, max_length=40)


class ScheduleTemplate(ScheduleItemBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class ScheduleTemplateCreate(ScheduleItemBase):
    pass


class ScheduleTemplateRead(ScheduleItemBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class WeeklyPlan(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    week_start: Date = Field(index=True)
    status: str = Field(default="draft", max_length=40)
    conflicts: str = ""
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class WeeklyPlanRead(SQLModel):
    id: int
    week_start: Date
    status: str
    conflicts: str
    created_at: datetime
    updated_at: datetime | None


class DailyPlan(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    weekly_plan_id: int | None = Field(default=None, foreign_key="weeklyplan.id")
    date: Date = Field(index=True)
    day_of_week: int = Field(ge=0, le=6)
    status: str = Field(default="draft", max_length=40)
    conflicts: str = ""
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class DailyPlanRead(SQLModel):
    id: int
    weekly_plan_id: int | None
    date: Date
    day_of_week: int
    status: str
    conflicts: str
    created_at: datetime
    updated_at: datetime | None


class TimeBlockBase(SQLModel):
    title: str = Field(min_length=1, max_length=200)
    category: str = Field(default="general", max_length=80)
    day_of_week: int | None = Field(default=None, ge=0, le=6)
    date: Date
    start_time: time
    end_time: time
    estimated_minutes: int = Field(default=60, ge=1, le=1440)
    priority: str = Field(default="medium", max_length=40)
    rigidity: str = Field(default="flexible", max_length=40)
    recurrence: str = Field(default="none", max_length=80)
    status: str = Field(default="scheduled", max_length=40)


class TimeBlock(TimeBlockBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    weekly_plan_id: int | None = Field(default=None, foreign_key="weeklyplan.id")
    daily_plan_id: int | None = Field(default=None, foreign_key="dailyplan.id")
    source_schedule_request_id: int | None = Field(default=None, foreign_key="schedulerequest.id", index=True)
    source_type: str | None = Field(default=None, max_length=40)
    source_id: int | None = None
    sync_to_google_calendar: bool = False
    google_sync_status: str = Field(default="not_synced", max_length=40)
    google_calendar_event_id: str | None = Field(default=None, max_length=240)
    last_google_sync_at: datetime | None = None
    google_sync_error: str | None = Field(default=None, max_length=4000)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class TimeBlockRead(TimeBlockBase):
    id: int
    weekly_plan_id: int | None
    daily_plan_id: int | None
    source_schedule_request_id: int | None
    source_type: str | None
    source_id: int | None
    sync_to_google_calendar: bool
    google_sync_status: str
    google_calendar_event_id: str | None
    last_google_sync_at: datetime | None
    google_sync_error: str | None
    created_at: datetime
    updated_at: datetime | None


class TimeBlockUpdate(SQLModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    category: str | None = Field(default=None, max_length=80)
    day_of_week: int | None = Field(default=None, ge=0, le=6)
    date: Date | None = None
    start_time: time | None = None
    end_time: time | None = None
    estimated_minutes: int | None = Field(default=None, ge=1, le=1440)
    priority: str | None = Field(default=None, max_length=40)
    rigidity: str | None = Field(default=None, max_length=40)
    recurrence: str | None = Field(default=None, max_length=80)
    status: str | None = Field(default=None, max_length=40)
    source_schedule_request_id: int | None = None
    sync_to_google_calendar: bool | None = None
    google_sync_status: str | None = Field(default=None, max_length=40)
    google_calendar_event_id: str | None = Field(default=None, max_length=240)
    last_google_sync_at: datetime | None = None
    google_sync_error: str | None = Field(default=None, max_length=4000)


class CalendarIntegration(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    provider: str = Field(default="google", max_length=40, index=True)
    status: str = Field(default="disconnected", max_length=40)
    google_account_email: str | None = Field(default=None, max_length=320)
    access_token_encrypted: str | None = None
    refresh_token_encrypted: str | None = None
    token_expiry: datetime | None = None
    default_calendar_id: str | None = Field(default=None, max_length=240)
    life_assistant_calendar_id: str | None = Field(default=None, max_length=240)
    life_assistant_calendar_name: str | None = Field(default="Life Assistant", max_length=240)
    last_sync_at: datetime | None = None
    last_sync_status: str | None = Field(default=None, max_length=40)
    last_error: str | None = Field(default=None, max_length=4000)
    busy_sync_token: str | None = Field(default=None, max_length=2000)
    app_calendar_sync_token: str | None = Field(default=None, max_length=2000)
    last_busy_import_at: datetime | None = None
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class CalendarIntegrationRead(SQLModel):
    id: int
    provider: str
    status: str
    google_account_email: str | None
    token_expiry: datetime | None
    default_calendar_id: str | None
    life_assistant_calendar_id: str | None
    life_assistant_calendar_name: str | None
    last_sync_at: datetime | None
    last_sync_status: str | None
    last_error: str | None
    last_busy_import_at: datetime | None
    created_at: datetime
    updated_at: datetime | None


class CalendarSyncMapping(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    provider: str = Field(default="google", max_length=40, index=True)
    local_object_type: str = Field(max_length=80, index=True)
    local_object_id: int = Field(index=True)
    google_calendar_id: str = Field(max_length=240)
    google_event_id: str = Field(max_length=240)
    sync_direction: str = Field(default="app_to_google", max_length=40)
    last_synced_at: datetime | None = None
    last_local_hash: str | None = Field(default=None, max_length=128)
    last_remote_hash: str | None = Field(default=None, max_length=128)
    status: str = Field(default="active", max_length=40)
    error_message: str | None = Field(default=None, max_length=4000)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class CalendarSyncMappingRead(SQLModel):
    id: int
    provider: str
    local_object_type: str
    local_object_id: int
    google_calendar_id: str
    google_event_id: str
    sync_direction: str
    last_synced_at: datetime | None
    last_local_hash: str | None
    last_remote_hash: str | None
    status: str
    error_message: str | None
    created_at: datetime
    updated_at: datetime | None


class GoogleBusyEvent(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    google_calendar_id: str = Field(max_length=240, index=True)
    google_event_id: str = Field(max_length=240, index=True)
    calendar_name: str | None = Field(default=None, max_length=240)
    summary: str | None = Field(default=None, max_length=500)
    start_time: datetime
    end_time: datetime
    all_day: bool = False
    transparency: str = Field(default="opaque", max_length=40)
    status: str = Field(default="confirmed", max_length=40, index=True)
    source: str = Field(default="google", max_length=40)
    raw_json: str | None = None
    last_seen_at: datetime = Field(default_factory=utc_now, nullable=False)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class GoogleBusyEventRead(SQLModel):
    id: int
    google_calendar_id: str
    google_event_id: str
    calendar_name: str | None
    summary: str | None
    start_time: datetime
    end_time: datetime
    all_day: bool
    transparency: str
    status: str
    source: str
    raw_json: str | None
    last_seen_at: datetime
    created_at: datetime
    updated_at: datetime | None


class GoogleCalendarImportFilter(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    calendar_id: str | None = Field(default=None, max_length=240, index=True)
    calendar_name: str | None = Field(default=None, max_length=240, index=True)
    title_contains: str = Field(max_length=240)
    enabled: bool = Field(default=True, index=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class GoogleCalendarImportFilterCreate(SQLModel):
    calendar_id: str | None = Field(default=None, max_length=240)
    calendar_name: str | None = Field(default=None, max_length=240)
    title_contains: str = Field(max_length=240)
    enabled: bool = True


class GoogleCalendarImportFilterRead(SQLModel):
    id: int
    calendar_id: str | None
    calendar_name: str | None
    title_contains: str
    enabled: bool
    created_at: datetime
    updated_at: datetime | None


class GoogleCalendarImportFilterUpdate(SQLModel):
    calendar_id: str | None = Field(default=None, max_length=240)
    calendar_name: str | None = Field(default=None, max_length=240)
    title_contains: str | None = Field(default=None, max_length=240)
    enabled: bool | None = None


class GoogleCalendarStatus(SQLModel):
    configured: bool
    scopes: list[str]
    redirect_uri: str | None = None
    integration: CalendarIntegrationRead | None = None


class GoogleCalendarSyncResult(SQLModel):
    synced: int = 0
    skipped: int = 0
    deleted: int = 0
    errors: list[str] = Field(default_factory=list)
    mappings: list[CalendarSyncMappingRead] = Field(default_factory=list)


class GoogleBusyImportResult(SQLModel):
    imported: int = 0
    updated: int = 0
    cancelled: int = 0
    skipped: int = 0
    full_sync: bool = False
    errors: list[str] = Field(default_factory=list)
    busy_events: list[GoogleBusyEventRead] = Field(default_factory=list)
    calendars: list[dict] = Field(default_factory=list)


class GooglePlannerImportResult(SQLModel):
    imported: int = 0
    updated: int = 0
    skipped: int = 0
    errors: list[str] = Field(default_factory=list)
    time_blocks: list[TimeBlockRead] = Field(default_factory=list)
    calendars: list[dict] = Field(default_factory=list)


class AvailabilityRule(ScheduleItemBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class AvailabilityRuleRead(ScheduleItemBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class ScheduleDay(SQLModel):
    date: Date
    day_of_week: int
    daily_plan: DailyPlanRead | None
    time_blocks: list[TimeBlockRead]


class ScheduleWeek(SQLModel):
    week_start: Date
    week_end: Date
    weekly_plan: WeeklyPlanRead | None
    days: list[ScheduleDay]
    conflicts: list[str]


class ScheduleGenerateRequest(SQLModel):
    week_start: Date | None = None
    date: Date | None = None


class ScheduleRequestBase(SQLModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    source_module: str = Field(default="planner", max_length=80, index=True)
    source_object_type: str | None = Field(default=None, max_length=120)
    source_object_id: int | None = Field(default=None, index=True)
    requested_category: str = Field(default="general", max_length=80, index=True)
    estimated_minutes: int = Field(default=30, ge=1, le=1440)
    priority: str = Field(default="medium", max_length=40)
    rigidity: str = Field(default="flexible", max_length=40)
    earliest_date: Date | None = None
    latest_date: Date | None = None
    preferred_days: str | None = Field(default=None, max_length=120)
    preferred_time_of_day: str | None = Field(default=None, max_length=80)
    avoid_before_time: time | None = None
    avoid_after_time: time | None = None
    recurrence_rule: str | None = Field(default=None, max_length=240)
    status: str = Field(default="pending", max_length=40, index=True)
    generated_time_block_id: int | None = Field(default=None, foreign_key="timeblock.id")
    notes: str | None = Field(default=None, max_length=2000)


class ScheduleRequest(ScheduleRequestBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False, index=True)
    updated_at: datetime | None = None


class ScheduleRequestCreate(ScheduleRequestBase):
    pass


class ScheduleRequestRead(ScheduleRequestBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class ScheduleRequestUpdate(SQLModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    source_module: str | None = Field(default=None, max_length=80)
    source_object_type: str | None = Field(default=None, max_length=120)
    source_object_id: int | None = None
    requested_category: str | None = Field(default=None, max_length=80)
    estimated_minutes: int | None = Field(default=None, ge=1, le=1440)
    priority: str | None = Field(default=None, max_length=40)
    rigidity: str | None = Field(default=None, max_length=40)
    earliest_date: Date | None = None
    latest_date: Date | None = None
    preferred_days: str | None = Field(default=None, max_length=120)
    preferred_time_of_day: str | None = Field(default=None, max_length=80)
    avoid_before_time: time | None = None
    avoid_after_time: time | None = None
    recurrence_rule: str | None = Field(default=None, max_length=240)
    status: str | None = Field(default=None, max_length=40)
    generated_time_block_id: int | None = None
    notes: str | None = Field(default=None, max_length=2000)


class ScheduleConflictBase(SQLModel):
    date: Date | None = Field(default=None, index=True)
    conflict_type: str = Field(max_length=80, index=True)
    severity: str = Field(default="warning", max_length=40, index=True)
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    source_module: str = Field(default="scheduling", max_length=80, index=True)
    source_object_type: str | None = Field(default=None, max_length=120)
    source_object_id: int | None = Field(default=None, index=True)
    related_time_block_id: int | None = Field(default=None, foreign_key="timeblock.id")
    related_schedule_request_id: int | None = Field(default=None, foreign_key="schedulerequest.id")
    status: str = Field(default="open", max_length=40, index=True)


class ScheduleConflict(ScheduleConflictBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False, index=True)
    resolved_at: datetime | None = None


class ScheduleConflictCreate(ScheduleConflictBase):
    pass


class ScheduleConflictRead(ScheduleConflictBase):
    id: int
    created_at: datetime
    resolved_at: datetime | None


class InsightBase(SQLModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=3000)
    insight_type: str = Field(default="suggestion", max_length=40, index=True)
    source_module: str = Field(default="cross_module", max_length=80, index=True)
    severity: str = Field(default="info", max_length=40, index=True)
    status: str = Field(default="active", max_length=40, index=True)
    related_object_type: str | None = Field(default=None, max_length=120, index=True)
    related_object_id: int | None = Field(default=None, index=True)
    action_label: str | None = Field(default=None, max_length=120)
    action_url: str | None = Field(default=None, max_length=500)
    created_review_item_id: int | None = Field(default=None, foreign_key="reviewitem.id")
    created_action_item_id: int | None = Field(default=None, foreign_key="actionitem.id")
    created_schedule_conflict_id: int | None = Field(default=None, foreign_key="scheduleconflict.id")
    confidence_score: float | None = Field(default=None, ge=0, le=1)
    data_start_date: Date | None = Field(default=None, index=True)
    data_end_date: Date | None = Field(default=None, index=True)
    raw_context_json: str | None = None
    evidence_json: list[dict[str, Any]] | None = Field(default=None, sa_column=Column(JSON, nullable=True))


class Insight(InsightBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False, index=True)
    updated_at: datetime | None = None
    resolved_at: datetime | None = None
    dismissed_at: datetime | None = None


class InsightCreate(InsightBase):
    pass


class InsightRead(InsightBase):
    id: int
    created_at: datetime
    updated_at: datetime | None
    resolved_at: datetime | None
    dismissed_at: datetime | None


class InsightUpdate(SQLModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=3000)
    insight_type: str | None = Field(default=None, max_length=40)
    source_module: str | None = Field(default=None, max_length=80)
    severity: str | None = Field(default=None, max_length=40)
    status: str | None = Field(default=None, max_length=40)
    related_object_type: str | None = Field(default=None, max_length=120)
    related_object_id: int | None = None
    action_label: str | None = Field(default=None, max_length=120)
    action_url: str | None = Field(default=None, max_length=500)
    confidence_score: float | None = Field(default=None, ge=0, le=1)
    data_start_date: Date | None = None
    data_end_date: Date | None = None
    raw_context_json: str | None = None
    evidence_json: list[dict[str, Any]] | None = None


class InsightRuleBase(SQLModel):
    key: str = Field(min_length=1, max_length=120, index=True)
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    source_module: str = Field(default="cross_module", max_length=80, index=True)
    enabled: bool = True
    severity: str = Field(default="info", max_length=40)
    cooldown_days: int = Field(default=1, ge=0, le=365)


class InsightRule(InsightRuleBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class InsightRuleCreate(InsightRuleBase):
    pass


class InsightRuleRead(InsightRuleBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class InsightRuleUpdate(SQLModel):
    key: str | None = Field(default=None, min_length=1, max_length=120)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    source_module: str | None = Field(default=None, max_length=80)
    enabled: bool | None = None
    severity: str | None = Field(default=None, max_length=40)
    cooldown_days: int | None = Field(default=None, ge=0, le=365)


class InsightRunBase(SQLModel):
    run_type: str = Field(default="full", max_length=40, index=True)
    status: str = Field(default="pending", max_length=40, index=True)
    started_at: datetime | None = None
    finished_at: datetime | None = None
    insights_created: int = 0
    insights_updated: int = 0
    insights_resolved: int = 0
    error_message: str | None = Field(default=None, max_length=4000)
    notes: str | None = Field(default=None, max_length=4000)


class InsightRun(InsightRunBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False, index=True)
    updated_at: datetime | None = None


class InsightRunRead(InsightRunBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class TrendMetricBase(SQLModel):
    metric_key: str = Field(min_length=1, max_length=120, index=True)
    source_module: str = Field(default="system", max_length=80, index=True)
    date: Date = Field(index=True)
    value: float
    unit: str | None = Field(default=None, max_length=40)
    window: str = Field(default="daily", max_length=40, index=True)
    raw_context_json: str | None = None


class TrendMetric(TrendMetricBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class TrendMetricCreate(TrendMetricBase):
    pass


class TrendMetricRead(TrendMetricBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class CommandRegistryItemBase(SQLModel):
    command_key: str = Field(min_length=1, max_length=160, index=True, unique=True)
    title: str = Field(min_length=1, max_length=220)
    description: str | None = Field(default=None, max_length=1000)
    category: str = Field(default="General", max_length=80, index=True)
    enabled: bool = True
    requires_confirmation: bool = False
    required_feature_flag: str | None = Field(default=None, max_length=160)


class CommandRegistryItem(CommandRegistryItemBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class CommandRegistryItemCreate(CommandRegistryItemBase):
    pass


class CommandRegistryItemRead(CommandRegistryItemBase):
    id: int
    created_at: datetime
    updated_at: datetime | None
    available: bool = True
    disabled_reason: str | None = None


class CommandRunRequest(SQLModel):
    parameters: dict = Field(default_factory=dict)
    confirmed: bool = False


class CommandRunResult(SQLModel):
    command_key: str
    status: str
    message: str
    result_json: dict = Field(default_factory=dict)


class AssistantConversationBase(SQLModel):
    title: str = Field(default="New conversation", max_length=220)
    status: str = Field(default="active", max_length=40, index=True)


class AssistantConversation(AssistantConversationBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class AssistantConversationCreate(SQLModel):
    title: str | None = Field(default=None, max_length=220)


class AssistantConversationRead(AssistantConversationBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class AssistantMessageBase(SQLModel):
    conversation_id: int = Field(foreign_key="assistantconversation.id", index=True)
    role: str = Field(max_length=40, index=True)
    content: str = Field(default="", max_length=12000)
    structured_json: str | None = None


class AssistantMessage(AssistantMessageBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)


class AssistantMessageCreate(SQLModel):
    content: str = Field(min_length=1, max_length=12000)
    mode: str | None = Field(default=None, max_length=40)


class AssistantMessageRead(AssistantMessageBase):
    id: int
    created_at: datetime


class AssistantProposalBase(SQLModel):
    conversation_id: int | None = Field(default=None, foreign_key="assistantconversation.id", index=True)
    user_message_id: int | None = Field(default=None, foreign_key="assistantmessage.id", index=True)
    assistant_message_id: int | None = Field(default=None, foreign_key="assistantmessage.id", index=True)
    title: str = Field(min_length=1, max_length=220)
    description: str | None = Field(default=None, max_length=4000)
    human_preview: str | None = Field(default=None, max_length=400)
    proposal_type: str = Field(default="other", max_length=80, index=True)
    status: str = Field(default="proposed", max_length=40, index=True)
    proposed_actions_json: str = Field(default="[]")
    validation_errors_json: str | None = None
    risk_level: str = Field(default="low", max_length=40)
    requires_approval: bool = True


class AssistantProposal(AssistantProposalBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None
    approved_at: datetime | None = None
    applied_at: datetime | None = None


class AssistantProposalCreate(AssistantProposalBase):
    pass


class AssistantProposalRead(AssistantProposalBase):
    id: int
    created_at: datetime
    updated_at: datetime | None
    approved_at: datetime | None
    applied_at: datetime | None


class AssistantProposalParameterPatch(SQLModel):
    parameters: dict = Field(default_factory=dict)


class AssistantActionLogBase(SQLModel):
    proposal_id: int = Field(foreign_key="assistantproposal.id", index=True)
    action_type: str = Field(max_length=120, index=True)
    target_module: str | None = Field(default=None, max_length=80)
    target_object_type: str | None = Field(default=None, max_length=120)
    target_object_id: int | None = Field(default=None, index=True)
    status: str = Field(default="pending", max_length=40, index=True)
    input_json: str | None = None
    result_json: str | None = None
    error_message: str | None = Field(default=None, max_length=4000)


class AssistantActionLog(AssistantActionLogBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class AssistantActionLogRead(AssistantActionLogBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class AssistantConversationDetail(AssistantConversationRead):
    messages: list[AssistantMessageRead] = Field(default_factory=list)
    proposals: list[AssistantProposalRead] = Field(default_factory=list)


class AssistantResponse(SQLModel):
    conversation: AssistantConversationRead
    user_message: AssistantMessageRead
    assistant_message: AssistantMessageRead
    proposals: list[AssistantProposalRead] = Field(default_factory=list)


class AssistantContextPreview(SQLModel):
    summary: str
    context_json: dict


class EnergyProfileBase(SQLModel):
    day_of_week: int = Field(ge=0, le=6, index=True)
    start_time: time
    end_time: time
    energy_level: str = Field(default="medium", max_length=40)
    notes: str | None = Field(default=None, max_length=1000)
    active: bool = True


class EnergyProfile(EnergyProfileBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class EnergyProfileCreate(EnergyProfileBase):
    pass


class EnergyProfileRead(EnergyProfileBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class EnergyProfileUpdate(SQLModel):
    day_of_week: int | None = Field(default=None, ge=0, le=6)
    start_time: time | None = None
    end_time: time | None = None
    energy_level: str | None = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=1000)
    active: bool | None = None


class CategoryLoadLimitBase(SQLModel):
    category: str = Field(min_length=1, max_length=80, index=True)
    max_minutes_per_day: int | None = Field(default=None, ge=1)
    max_minutes_per_week: int | None = Field(default=None, ge=1)
    max_blocks_per_day: int | None = Field(default=None, ge=1)
    active: bool = True


class CategoryLoadLimit(CategoryLoadLimitBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class CategoryLoadLimitCreate(CategoryLoadLimitBase):
    pass


class CategoryLoadLimitRead(CategoryLoadLimitBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class CategoryLoadLimitUpdate(SQLModel):
    category: str | None = Field(default=None, min_length=1, max_length=80)
    max_minutes_per_day: int | None = Field(default=None, ge=1)
    max_minutes_per_week: int | None = Field(default=None, ge=1)
    max_blocks_per_day: int | None = Field(default=None, ge=1)
    active: bool | None = None


class SchedulingProcessResult(SQLModel):
    scheduled_requests: list[ScheduleRequestRead] = Field(default_factory=list)
    pending_requests: list[ScheduleRequestRead] = Field(default_factory=list)
    conflicts: list[ScheduleConflictRead] = Field(default_factory=list)


class SystemHealthSummary(SQLModel):
    failed_imports_count: int = 0
    open_critical_review_items: int = 0
    calendar_sync_errors: int = 0
    backup_status: str | None = None
    stale_pending_schedule_requests: int = 0
    open_critical_schedule_conflicts: int = 0


class MobileHealthSummary(SQLModel):
    backend_status: str = "ok"
    open_review_count: int = 0
    critical_review_count: int = 0
    today_reminder_count: int = 0
    today_conflict_count: int = 0
    last_backup_status: str | None = None
    google_calendar_status: str = "disconnected"
    garmin_status: str = "disconnected"
    finance_import_status: str = "unknown"


class UserAuthBase(SQLModel):
    username: str = Field(min_length=1, max_length=120)
    display_name: str | None = Field(default=None, max_length=160)
    auth_enabled: bool = True


class UserAuth(UserAuthBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    password_hash: str = Field(max_length=500)
    password_set_at: datetime = Field(default_factory=utc_now, nullable=False)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class UserAuthRead(UserAuthBase):
    id: int
    password_set_at: datetime
    created_at: datetime
    updated_at: datetime | None


class AuthSession(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="userauth.id", index=True)
    session_token_hash: str = Field(max_length=128, index=True)
    refresh_token_hash: str = Field(max_length=128, index=True)
    device_name: str | None = Field(default=None, max_length=200)
    ip_address: str | None = Field(default=None, max_length=80)
    user_agent: str | None = Field(default=None, max_length=1000)
    trusted_device: bool = False
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    expires_at: datetime = Field(nullable=False, index=True)
    last_seen_at: datetime | None = None
    reauthenticated_at: datetime | None = None
    revoked_at: datetime | None = None


class AuthSessionRead(SQLModel):
    id: int
    user_id: int
    device_name: str | None
    ip_address: str | None
    user_agent: str | None
    trusted_device: bool
    created_at: datetime
    expires_at: datetime
    last_seen_at: datetime | None
    reauthenticated_at: datetime | None
    revoked_at: datetime | None
    current: bool = False


class LoginAttempt(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    username: str = Field(max_length=120, index=True)
    ip_address: str | None = Field(default=None, max_length=80, index=True)
    user_agent: str | None = Field(default=None, max_length=1000)
    success: bool = Field(default=False, index=True)
    failure_reason: str | None = Field(default=None, max_length=300)
    created_at: datetime = Field(default_factory=utc_now, nullable=False, index=True)


class LoginAttemptRead(SQLModel):
    id: int
    username: str
    ip_address: str | None
    user_agent: str | None
    success: bool
    failure_reason: str | None
    created_at: datetime


class SecuritySetting(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    key: str = Field(min_length=1, max_length=160, index=True, unique=True)
    value_json: str = Field(default="null", max_length=8000)
    description: str | None = Field(default=None, max_length=1000)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class SecuritySettingRead(SQLModel):
    id: int
    key: str
    value_json: str
    description: str | None
    created_at: datetime
    updated_at: datetime | None


class SecuritySettingUpdate(SQLModel):
    value_json: str | None = Field(default=None, max_length=8000)
    description: str | None = Field(default=None, max_length=1000)


class TrustedNetworkBase(SQLModel):
    name: str = Field(min_length=1, max_length=160)
    cidr_range: str = Field(min_length=1, max_length=80)
    enabled: bool = True
    notes: str | None = Field(default=None, max_length=1000)


class TrustedNetwork(TrustedNetworkBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class TrustedNetworkRead(TrustedNetworkBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class AllowedOrigin(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    origin: str = Field(min_length=1, max_length=300, index=True, unique=True)
    description: str | None = Field(default=None, max_length=500)
    enabled: bool = True
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class AllowedOriginCreate(SQLModel):
    origin: str = Field(min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=500)
    enabled: bool = True


class AllowedOriginRead(SQLModel):
    id: int
    origin: str
    description: str | None
    enabled: bool
    created_at: datetime
    updated_at: datetime | None


class AuthStatus(SQLModel):
    auth_configured: bool
    auth_enabled: bool
    username: str | None = None
    display_name: str | None = None
    local_network_access_enabled: bool = False
    requires_setup: bool = False
    password_reset_available: bool = False


class AuthSetupRequest(SQLModel):
    username: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=8, max_length=300)
    display_name: str | None = Field(default=None, max_length=160)
    device_name: str | None = Field(default=None, max_length=200)


class AuthLoginRequest(SQLModel):
    username: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=300)
    device_name: str | None = Field(default=None, max_length=200)
    trusted_device: bool = False


class AuthPasswordResetRequest(SQLModel):
    username: str | None = Field(default=None, max_length=120)
    reset_code: str | None = Field(default=None, max_length=300)
    new_password: str = Field(min_length=8, max_length=300)
    device_name: str | None = Field(default=None, max_length=200)
    trusted_device: bool = False


class AuthTokenResponse(SQLModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_at: datetime
    refresh_expires_at: datetime
    user: UserAuthRead
    session: AuthSessionRead


class AuthRefreshRequest(SQLModel):
    refresh_token: str = Field(min_length=1, max_length=1000)


class ReauthRequest(SQLModel):
    password: str = Field(min_length=1, max_length=300)


class ChangePasswordRequest(SQLModel):
    current_password: str = Field(min_length=1, max_length=300)
    new_password: str = Field(min_length=8, max_length=300)


class LocalNetworkSettings(SQLModel):
    local_network_access_enabled: bool = False
    bind_host: str = "127.0.0.1"
    bind_port: int = 8000
    allowed_origins: list[str] = Field(default_factory=list)
    trusted_networks: list[TrustedNetworkRead] = Field(default_factory=list)
    require_auth_for_local_network: bool = True
    detected_local_url: str | None = None
    warning: str = "Only enable this on trusted networks. Do not expose this app to the public internet."


class LocalNetworkSettingsUpdate(SQLModel):
    local_network_access_enabled: bool | None = None
    bind_host: str | None = Field(default=None, max_length=120)
    bind_port: int | None = Field(default=None, ge=1, le=65535)
    require_auth_for_local_network: bool | None = None


class TodayDashboardSummary(SQLModel):
    date: Date
    daily_autopilot: dict | None = None
    daily_briefing: DailyBriefingRead | None = None
    top_insights: list[InsightRead] = Field(default_factory=list)
    today_time_blocks: list[TimeBlockRead] = Field(default_factory=list)
    top_priority_action_items: list[ActionItemRead] = Field(default_factory=list)
    open_review_items: list[ReviewItemRead] = Field(default_factory=list)
    review_queue_summary: dict | None = None
    conflicts_for_today: list[ScheduleConflictRead] = Field(default_factory=list)
    pending_schedule_requests_due_soon: list[ScheduleRequestRead] = Field(default_factory=list)
    overdue_action_items: list[ActionItemRead] = Field(default_factory=list)
    meals_today: list[dict] = Field(default_factory=list)
    grocery_status: dict | None = None
    shopping_trip_today: dict | None = None
    meal_prep_today: dict | None = None
    meal_review_items: list[ReviewItemRead] = Field(default_factory=list)
    meal_schedule_requests: list[ScheduleRequestRead] = Field(default_factory=list)
    housework_today: list[dict] = Field(default_factory=list)
    quick_housework_jobs: list[dict] = Field(default_factory=list)
    housework_review_items: list[ReviewItemRead] = Field(default_factory=list)
    housework_schedule_requests: list[ScheduleRequestRead] = Field(default_factory=list)
    housework_conflicts: list[ScheduleConflictRead] = Field(default_factory=list)
    skipped_housework_to_reschedule: list[dict] = Field(default_factory=list)
    finance_reminders: list[dict] = Field(default_factory=list)
    finance_review_items: list[ReviewItemRead] = Field(default_factory=list)
    finance_schedule_requests: list[ScheduleRequestRead] = Field(default_factory=list)
    fitness_today: list[dict] = Field(default_factory=list)
    garmin_summary: dict | None = None
    fitness_review_items: list[ReviewItemRead] = Field(default_factory=list)
    fitness_schedule_requests: list[ScheduleRequestRead] = Field(default_factory=list)
    fitness_conflicts: list[ScheduleConflictRead] = Field(default_factory=list)
    next_fitness_block: TimeBlockRead | None = None
    reminders_today: list[ReminderRead] = Field(default_factory=list)
    overdue_reminders: list[ReminderRead] = Field(default_factory=list)
    snoozed_reminders: list[ReminderRead] = Field(default_factory=list)
    calendar_sync_status: dict | None = None
    system_health_summary: SystemHealthSummary
    setup_status: dict | None = None
    setup_warnings: list[dict] = Field(default_factory=list)
    habit_streaks: list[HabitStreakState] = Field(default_factory=list)
    daily_check_in: DailyCheckInRead | None = None
    daily_closeout: DailyCloseoutRead | None = None


class ScheduledBlocksSummary(SQLModel):
    category: str
    planned_minutes: int = 0
    completed_minutes: int = 0
    skipped_minutes: int = 0
    completed_count: int = 0
    skipped_count: int = 0


class DashboardWeeklyReviewSummary(SQLModel):
    week_start_date: Date
    week_end_date: Date
    weekly_insights: list[InsightRead] = Field(default_factory=list)
    scheduled_blocks_summary: list[ScheduledBlocksSummary] = Field(default_factory=list)
    completed_blocks: list[TimeBlockRead] = Field(default_factory=list)
    skipped_blocks: list[TimeBlockRead] = Field(default_factory=list)
    open_review_items: list[ReviewItemRead] = Field(default_factory=list)
    review_queue_summary: dict | None = None
    schedule_conflicts: list[ScheduleConflictRead] = Field(default_factory=list)
    stale_schedule_requests: list[ScheduleRequestRead] = Field(default_factory=list)
    action_items_completed: list[ActionItemRead] = Field(default_factory=list)
    action_items_skipped: list[ActionItemRead] = Field(default_factory=list)
    finance_summary: dict | None = None
    meals_summary: dict | None = None
    housework_summary: dict | None = None
    fitness_summary: dict | None = None
    reminders_summary: dict | None = None
    calendar_sync_summary: dict | None = None
    system_health_summary: SystemHealthSummary
    suggested_next_week_actions: list[ActionItemRead] = Field(default_factory=list)
    existing_weekly_review: WeeklyReviewRead | None = None
    metrics: list[WeeklyReviewMetricRead] = Field(default_factory=list)


class WeeklyReviewGenerateRequest(SQLModel):
    week_start: Date | None = None


class WeeklyReviewSetupRequest(SQLModel):
    week_start: Date | None = None


class WeeklyReviewSetupSummary(SQLModel):
    next_week_start: Date
    next_week_end: Date
    scheduled_requests: int = 0
    pending_requests: int = 0
    conflicts_found: int = 0
    critical_conflicts: int = 0
    routines_verified: list[str] = Field(default_factory=list)
    message: str


class FinancialAccountBase(SQLModel):
    name: str = Field(min_length=1, max_length=160)
    account_type: str = Field(default="checking", max_length=80)
    institution: str | None = Field(default=None, max_length=160)
    balance: float = 0
    currency: str = Field(default="USD", max_length=8)
    include_in_net_worth: bool = True
    active: bool = True
    source: str = Field(default="manual", max_length=40)


class FinancialAccount(FinancialAccountBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class FinancialAccountCreate(FinancialAccountBase):
    pass


class FinancialAccountRead(FinancialAccountBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class FinancialAccountUpdate(SQLModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    account_type: str | None = Field(default=None, max_length=80)
    institution: str | None = Field(default=None, max_length=160)
    balance: float | None = None
    currency: str | None = Field(default=None, max_length=8)
    include_in_net_worth: bool | None = None
    active: bool | None = None
    source: str | None = Field(default=None, max_length=40)


class TransactionCategoryBase(SQLModel):
    name: str = Field(min_length=1, max_length=160)
    parent_category: str | None = Field(default=None, max_length=160)
    category_type: str = Field(default="expense", max_length=40)
    monthly_budget_default: float = 0
    active: bool = True


class TransactionCategory(TransactionCategoryBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class TransactionCategoryCreate(TransactionCategoryBase):
    pass


class TransactionCategoryRead(TransactionCategoryBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class TransactionCategoryUpdate(SQLModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    parent_category: str | None = Field(default=None, max_length=160)
    category_type: str | None = Field(default=None, max_length=40)
    monthly_budget_default: float | None = None
    active: bool | None = None


class TransactionBase(SQLModel):
    account_id: int | None = Field(default=None, foreign_key="financialaccount.id")
    date: Date
    posted_date: Date | None = None
    description: str = Field(min_length=1, max_length=300)
    merchant: str | None = Field(default=None, max_length=160)
    amount: float
    transaction_type: str = Field(default="expense", max_length=40)
    category_id: int | None = Field(default=None, foreign_key="transactioncategory.id")
    currency: str = Field(default="USD", max_length=8)
    source: str = Field(default="manual", max_length=40)
    import_run_id: int | None = Field(default=None, index=True)
    source_file_hash: str | None = Field(default=None, max_length=128, index=True)
    source_row_hash: str | None = Field(default=None, max_length=128, index=True)
    external_transaction_key: str | None = Field(default=None, max_length=200, index=True)
    pending: bool = False
    reviewed: bool = True
    is_recurring: bool = False
    notes: str | None = Field(default=None, max_length=1000)


class Transaction(TransactionBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class TransactionCreate(TransactionBase):
    pass


class TransactionRead(TransactionBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class TransactionUpdate(SQLModel):
    account_id: int | None = None
    date: Date | None = None
    posted_date: Date | None = None
    description: str | None = Field(default=None, min_length=1, max_length=300)
    merchant: str | None = Field(default=None, max_length=160)
    amount: float | None = None
    transaction_type: str | None = Field(default=None, max_length=40)
    category_id: int | None = None
    currency: str | None = Field(default=None, max_length=8)
    source: str | None = Field(default=None, max_length=40)
    import_run_id: int | None = None
    source_file_hash: str | None = Field(default=None, max_length=128)
    source_row_hash: str | None = Field(default=None, max_length=128)
    external_transaction_key: str | None = Field(default=None, max_length=200)
    pending: bool | None = None
    reviewed: bool | None = None
    is_recurring: bool | None = None
    notes: str | None = Field(default=None, max_length=1000)


class BudgetBase(SQLModel):
    month: int = Field(ge=1, le=12)
    year: int = Field(ge=1900, le=3000)
    category_id: int | None = Field(default=None, foreign_key="transactioncategory.id")
    budgeted_amount: float = 0
    actual_amount: float = 0
    notes: str | None = Field(default=None, max_length=1000)


class Budget(BudgetBase, table=True):
    id: int | None = Field(default=None, primary_key=True)


class BudgetCreate(BudgetBase):
    pass


class BudgetRead(BudgetBase):
    id: int


class BudgetUpdate(SQLModel):
    month: int | None = Field(default=None, ge=1, le=12)
    year: int | None = Field(default=None, ge=1900, le=3000)
    category_id: int | None = None
    budgeted_amount: float | None = None
    actual_amount: float | None = None
    notes: str | None = Field(default=None, max_length=1000)


class BillBase(SQLModel):
    name: str = Field(min_length=1, max_length=160)
    amount: float
    due_day: int = Field(ge=1, le=31)
    due_date: Date | None = None
    frequency: str = Field(default="monthly", max_length=40)
    account_id: int | None = Field(default=None, foreign_key="financialaccount.id")
    category_id: int | None = Field(default=None, foreign_key="transactioncategory.id")
    autopay: bool = False
    reminder_days_before: int = Field(default=3, ge=0, le=31)
    active: bool = True


class Bill(BillBase, table=True):
    id: int | None = Field(default=None, primary_key=True)


class BillCreate(BillBase):
    pass


class BillRead(BillBase):
    id: int


class BillUpdate(SQLModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    amount: float | None = None
    due_day: int | None = Field(default=None, ge=1, le=31)
    due_date: Date | None = None
    frequency: str | None = Field(default=None, max_length=40)
    account_id: int | None = None
    category_id: int | None = None
    autopay: bool | None = None
    reminder_days_before: int | None = Field(default=None, ge=0, le=31)
    active: bool | None = None


class DebtBase(SQLModel):
    name: str = Field(min_length=1, max_length=160)
    debt_type: str = Field(default="loan", max_length=80)
    original_balance: float = 0
    current_balance: float = 0
    interest_rate: float = 0
    minimum_payment: float = 0
    due_day: int | None = Field(default=None, ge=1, le=31)
    priority: str = Field(default="medium", max_length=40)
    active: bool = True


class Debt(DebtBase, table=True):
    id: int | None = Field(default=None, primary_key=True)


class DebtCreate(DebtBase):
    pass


class DebtRead(DebtBase):
    id: int


class DebtUpdate(SQLModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    debt_type: str | None = Field(default=None, max_length=80)
    original_balance: float | None = None
    current_balance: float | None = None
    interest_rate: float | None = None
    minimum_payment: float | None = None
    due_day: int | None = Field(default=None, ge=1, le=31)
    priority: str | None = Field(default=None, max_length=40)
    active: bool | None = None


class SavingsGoalBase(SQLModel):
    name: str = Field(min_length=1, max_length=160)
    target_amount: float
    current_amount: float = 0
    target_date: Date | None = None
    monthly_contribution: float = 0
    priority: str = Field(default="medium", max_length=40)
    active: bool = True


class SavingsGoal(SavingsGoalBase, table=True):
    id: int | None = Field(default=None, primary_key=True)


class SavingsGoalCreate(SavingsGoalBase):
    pass


class SavingsGoalRead(SavingsGoalBase):
    id: int


class SavingsGoalUpdate(SQLModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    target_amount: float | None = None
    current_amount: float | None = None
    target_date: Date | None = None
    monthly_contribution: float | None = None
    priority: str | None = Field(default=None, max_length=40)
    active: bool | None = None


class RecipeBase(SQLModel):
    title: str = Field(min_length=1, max_length=220)
    description: str | None = Field(default=None, max_length=2000)
    source_type: str = Field(default="manual", max_length=40)
    source_url: str | None = Field(default=None, max_length=1000)
    canonical_url: str | None = Field(default=None, max_length=1000)
    source_domain: str | None = Field(default=None, max_length=240, index=True)
    source_site_name: str | None = Field(default=None, max_length=200)
    source_import_run_id: int | None = Field(default=None, foreign_key="recipesiteimportrun.id")
    image_url: str | None = Field(default=None, max_length=1000)
    image_generated_at: datetime | None = Field(default=None)
    servings: float = Field(default=1, gt=0)
    prep_minutes: int | None = Field(default=None, ge=0)
    cook_minutes: int | None = Field(default=None, ge=0)
    total_minutes: int | None = Field(default=None, ge=0)
    difficulty: str = Field(default="unknown", max_length=40)
    cuisine: str | None = Field(default=None, max_length=100)
    meal_type: str = Field(default="dinner", max_length=40)
    health_score: int | None = Field(default=None, ge=0, le=100)
    calories_per_serving: float | None = Field(default=None, ge=0)
    protein_grams: float | None = Field(default=None, ge=0)
    carbs_grams: float | None = Field(default=None, ge=0)
    fat_grams: float | None = Field(default=None, ge=0)
    fiber_grams: float | None = Field(default=None, ge=0)
    sugar_grams: float | None = Field(default=None, ge=0)
    sodium_mg: float | None = Field(default=None, ge=0)
    notes: str | None = Field(default=None, max_length=4000)
    favorite: bool = False
    active: bool = True
    user_status: str = Field(default="imported", max_length=40, index=True)
    times_planned: int = Field(default=0, ge=0)
    times_made: int = Field(default=0, ge=0)
    times_skipped: int = Field(default=0, ge=0)
    last_planned_at: datetime | None = None
    last_made_at: datetime | None = None
    last_skipped_at: datetime | None = None
    average_overall_rating: float | None = Field(default=None, ge=0, le=5)
    average_taste_rating: float | None = Field(default=None, ge=0, le=5)
    average_ease_rating: float | None = Field(default=None, ge=0, le=5)
    average_satiety_rating: float | None = Field(default=None, ge=0, le=5)
    average_meal_prep_rating: float | None = Field(default=None, ge=0, le=5)
    average_cost_rating: float | None = Field(default=None, ge=0, le=5)
    would_make_again_score: float | None = Field(default=None, ge=0, le=1)
    thumbs_up_count: int = Field(default=0, ge=0)
    thumbs_down_count: int = Field(default=0, ge=0)
    last_rated_at: datetime | None = None
    recommendation_score: float = Field(default=0, ge=0)
    do_not_suggest: bool = False
    needs_modification: bool = False
    user_notes: str | None = Field(default=None, max_length=4000)
    imported_at: datetime | None = None


class Recipe(RecipeBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class RecipePossibleDuplicate(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    recipe_id: int = Field(foreign_key="recipe.id", index=True)
    candidate_recipe_id: int = Field(foreign_key="recipe.id", index=True)
    similarity_score: float
    status: str = Field(default="pending", max_length=40)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)


class RecipeCreate(RecipeBase):
    pass


class RecipeRead(RecipeBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class RecipePossibleDuplicateRead(SQLModel):
    id: int
    recipe: RecipeRead
    candidate_recipe: RecipeRead
    similarity_score: float
    status: str
    created_at: datetime


class RecipeUpdate(SQLModel):
    title: str | None = Field(default=None, min_length=1, max_length=220)
    description: str | None = Field(default=None, max_length=2000)
    source_type: str | None = Field(default=None, max_length=40)
    source_url: str | None = Field(default=None, max_length=1000)
    canonical_url: str | None = Field(default=None, max_length=1000)
    source_domain: str | None = Field(default=None, max_length=240)
    source_site_name: str | None = Field(default=None, max_length=200)
    source_import_run_id: int | None = None
    image_url: str | None = Field(default=None, max_length=1000)
    image_generated_at: datetime | None = Field(default=None)
    servings: float | None = Field(default=None, gt=0)
    prep_minutes: int | None = Field(default=None, ge=0)
    cook_minutes: int | None = Field(default=None, ge=0)
    total_minutes: int | None = Field(default=None, ge=0)
    difficulty: str | None = Field(default=None, max_length=40)
    cuisine: str | None = Field(default=None, max_length=100)
    meal_type: str | None = Field(default=None, max_length=40)
    health_score: int | None = Field(default=None, ge=0, le=100)
    calories_per_serving: float | None = Field(default=None, ge=0)
    protein_grams: float | None = Field(default=None, ge=0)
    carbs_grams: float | None = Field(default=None, ge=0)
    fat_grams: float | None = Field(default=None, ge=0)
    fiber_grams: float | None = Field(default=None, ge=0)
    sugar_grams: float | None = Field(default=None, ge=0)
    sodium_mg: float | None = Field(default=None, ge=0)
    notes: str | None = Field(default=None, max_length=4000)
    favorite: bool | None = None
    active: bool | None = None
    user_status: str | None = Field(default=None, max_length=40)
    do_not_suggest: bool | None = None
    needs_modification: bool | None = None
    user_notes: str | None = Field(default=None, max_length=4000)


class RecipeIngredientBase(SQLModel):
    recipe_id: int = Field(foreign_key="recipe.id", index=True)
    ingredient_name: str = Field(min_length=1, max_length=220)
    normalized_ingredient_name: str = Field(default="", max_length=220, index=True)
    quantity: float | None = None
    unit: str | None = Field(default=None, max_length=40)
    preparation_note: str | None = Field(default=None, max_length=240)
    optional: bool = False
    grocery_category: str = Field(default="Other", max_length=80)
    pantry_match_id: int | None = Field(default=None, foreign_key="pantryitem.id")


class RecipeIngredient(RecipeIngredientBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class RecipeIngredientCreate(RecipeIngredientBase):
    pass


class RecipeIngredientRead(RecipeIngredientBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class RecipeIngredientUpdate(SQLModel):
    ingredient_name: str | None = Field(default=None, min_length=1, max_length=220)
    normalized_ingredient_name: str | None = Field(default=None, max_length=220)
    quantity: float | None = None
    unit: str | None = Field(default=None, max_length=40)
    preparation_note: str | None = Field(default=None, max_length=240)
    optional: bool | None = None
    grocery_category: str | None = Field(default=None, max_length=80)
    pantry_match_id: int | None = None


class RecipeInstructionBase(SQLModel):
    recipe_id: int = Field(foreign_key="recipe.id", index=True)
    step_number: int = Field(ge=1)
    instruction_text: str = Field(min_length=1, max_length=3000)


class RecipeInstruction(RecipeInstructionBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class RecipeInstructionCreate(RecipeInstructionBase):
    pass


class RecipeInstructionRead(RecipeInstructionBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class RecipeInstructionUpdate(SQLModel):
    step_number: int | None = Field(default=None, ge=1)
    instruction_text: str | None = Field(default=None, min_length=1, max_length=3000)


class RecipeTagBase(SQLModel):
    name: str = Field(min_length=1, max_length=120)
    tag_type: str = Field(default="custom", max_length=40)


class RecipeTag(RecipeTagBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class RecipeTagCreate(RecipeTagBase):
    pass


class RecipeTagRead(RecipeTagBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class RecipeTagLink(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    recipe_id: int = Field(foreign_key="recipe.id", index=True)
    tag_id: int = Field(foreign_key="recipetag.id", index=True)


class RecipeDetail(SQLModel):
    recipe: RecipeRead
    ingredients: list[RecipeIngredientRead]
    instructions: list[RecipeInstructionRead]
    tags: list[RecipeTagRead]


class MealPlanBase(SQLModel):
    week_start_date: Date = Field(index=True)
    name: str = Field(default="Weekly Meal Plan", max_length=180)
    status: str = Field(default="draft", max_length=40)
    notes: str | None = Field(default=None, max_length=3000)


class MealPlan(MealPlanBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class MealPlanCreate(MealPlanBase):
    pass


class MealPlanRead(MealPlanBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class MealPlanUpdate(SQLModel):
    week_start_date: Date | None = None
    name: str | None = Field(default=None, max_length=180)
    status: str | None = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=3000)


class MealMacroTotals(SQLModel):
    calories: float = 0
    protein_g: float = 0
    carbs_g: float = 0
    fat_g: float = 0


class MealMacroTargetComparison(SQLModel):
    actual: float = 0
    target: float
    percent_of_target: float
    deficit_or_surplus: float


class WeeklyMealMacroTotals(MealMacroTotals):
    targets_configured: bool = False
    vs_target: dict[str, MealMacroTargetComparison] = Field(default_factory=dict)


class MealPlanEntryBase(SQLModel):
    meal_plan_id: int = Field(foreign_key="mealplan.id", index=True)
    recipe_id: int | None = Field(default=None, foreign_key="recipe.id")
    date: Date = Field(index=True)
    meal_slot: str = Field(default="dinner", max_length=40)
    servings_planned: float = Field(default=1, gt=0)
    leftovers_expected: bool = False
    status: str = Field(default="planned", max_length=40)
    notes: str | None = Field(default=None, max_length=1000)
    feedback_id: int | None = Field(default=None, foreign_key="recipefeedback.id")
    was_made: bool = False
    was_skipped: bool = False
    made_at: datetime | None = None
    skipped_at: datetime | None = None
    pantry_synced: bool = False
    rating: int | None = Field(default=None, ge=-1, le=1)


class MealPlanEntry(MealPlanEntryBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class MealPlanEntryCreate(MealPlanEntryBase):
    pass


class MealPlanEntryRead(MealPlanEntryBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class MealPlanEntryUpdate(SQLModel):
    recipe_id: int | None = None
    date: Date | None = None
    meal_slot: str | None = Field(default=None, max_length=40)
    servings_planned: float | None = Field(default=None, gt=0)
    leftovers_expected: bool | None = None
    status: str | None = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=1000)
    rating: int | None = Field(default=None, ge=-1, le=1)
    feedback_id: int | None = None
    was_made: bool | None = None
    was_skipped: bool | None = None
    made_at: datetime | None = None
    skipped_at: datetime | None = None
    pantry_synced: bool | None = None


class MealPlanDetail(SQLModel):
    meal_plan: MealPlanRead
    entries: list[MealPlanEntryRead]
    daily_macros: dict[str, MealMacroTotals] = Field(default_factory=dict)
    weekly_macro_totals: WeeklyMealMacroTotals = Field(default_factory=WeeklyMealMacroTotals)


class PantryItemBase(SQLModel):
    name: str = Field(min_length=1, max_length=180)
    normalized_name: str = Field(default="", max_length=180, index=True)
    quantity: float | None = None
    unit: str | None = Field(default=None, max_length=40)
    grocery_category: str = Field(default="Other", max_length=80)
    expiration_date: Date | None = None
    expires_on: Date | None = None
    added_on: Date = Field(default_factory=Date.today, nullable=False)
    staple: bool = False
    low_stock_threshold: float | None = None
    active: bool = True


class PantryItem(PantryItemBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class PantryItemCreate(PantryItemBase):
    pass


class PantryItemRead(PantryItemBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class PantryItemUpdate(SQLModel):
    name: str | None = Field(default=None, min_length=1, max_length=180)
    normalized_name: str | None = Field(default=None, max_length=180)
    quantity: float | None = None
    unit: str | None = Field(default=None, max_length=40)
    grocery_category: str | None = Field(default=None, max_length=80)
    expiration_date: Date | None = None
    expires_on: Date | None = None
    added_on: Date | None = None
    staple: bool | None = None
    low_stock_threshold: float | None = None
    active: bool | None = None


class GroceryListBase(SQLModel):
    meal_plan_id: int | None = Field(default=None, foreign_key="mealplan.id")
    name: str = Field(default="Grocery List", max_length=180)
    week_start_date: Date = Field(index=True)
    status: str = Field(default="draft", max_length=40)


class GroceryList(GroceryListBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class GroceryListCreate(GroceryListBase):
    pass


class GroceryListRead(GroceryListBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class GroceryListUpdate(SQLModel):
    meal_plan_id: int | None = None
    name: str | None = Field(default=None, max_length=180)
    week_start_date: Date | None = None
    status: str | None = Field(default=None, max_length=40)


class GroceryListItemBase(SQLModel):
    grocery_list_id: int = Field(foreign_key="grocerylist.id", index=True)
    ingredient_name: str = Field(min_length=1, max_length=220)
    normalized_ingredient_name: str = Field(default="", max_length=220, index=True)
    quantity: float | None = None
    unit: str | None = Field(default=None, max_length=40)
    grocery_category: str = Field(default="Other", max_length=80)
    source_recipe_ids: str = Field(default="[]", max_length=1000)
    already_in_pantry: bool = False
    checked: bool = False
    pantry_synced: bool = False
    estimated_price: float | None = None
    store: str | None = Field(default=None, max_length=180)
    notes: str | None = Field(default=None, max_length=1000)


class GroceryListItem(GroceryListItemBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class GroceryListItemCreate(GroceryListItemBase):
    pass


class GroceryListItemRead(GroceryListItemBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class GroceryListItemUpdate(SQLModel):
    ingredient_name: str | None = Field(default=None, min_length=1, max_length=220)
    normalized_ingredient_name: str | None = Field(default=None, max_length=220)
    quantity: float | None = None
    unit: str | None = Field(default=None, max_length=40)
    grocery_category: str | None = Field(default=None, max_length=80)
    source_recipe_ids: str | None = Field(default=None, max_length=1000)
    already_in_pantry: bool | None = None
    checked: bool | None = None
    pantry_synced: bool | None = None
    estimated_price: float | None = None
    store: str | None = Field(default=None, max_length=180)
    notes: str | None = Field(default=None, max_length=1000)


class GroceryListDetail(SQLModel):
    grocery_list: GroceryListRead
    items: list[GroceryListItemRead]


class GroceryStoreBase(SQLModel):
    name: str = Field(min_length=1, max_length=180)
    address: str | None = Field(default=None, max_length=300)
    preferred: bool = False
    notes: str | None = Field(default=None, max_length=1000)


class GroceryStore(GroceryStoreBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class GroceryStoreCreate(GroceryStoreBase):
    pass


class GroceryStoreRead(GroceryStoreBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class ShoppingTripBase(SQLModel):
    grocery_list_id: int | None = Field(default=None, foreign_key="grocerylist.id")
    store_id: int | None = Field(default=None, foreign_key="grocerystore.id")
    planned_date: Date
    planned_start_time: time | None = None
    planned_end_time: time | None = None
    status: str = Field(default="planned", max_length=40)
    completed_at: datetime | None = None
    schedule_request_id: int | None = Field(default=None, foreign_key="schedulerequest.id")
    planner_time_block_id: int | None = Field(default=None, foreign_key="timeblock.id")
    notes: str | None = Field(default=None, max_length=1000)


class ShoppingTrip(ShoppingTripBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class ShoppingTripCreate(ShoppingTripBase):
    pass


class ShoppingTripRead(ShoppingTripBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class ShoppingTripUpdate(SQLModel):
    grocery_list_id: int | None = None
    store_id: int | None = None
    planned_date: Date | None = None
    planned_start_time: time | None = None
    planned_end_time: time | None = None
    status: str | None = Field(default=None, max_length=40)
    completed_at: datetime | None = None
    schedule_request_id: int | None = None
    planner_time_block_id: int | None = None
    notes: str | None = Field(default=None, max_length=1000)


class MealPrepSessionBase(SQLModel):
    meal_plan_id: int | None = Field(default=None, foreign_key="mealplan.id")
    planned_date: Date
    planned_start_time: time | None = None
    planned_end_time: time | None = None
    recipes_to_prep: str = Field(default="[]", max_length=2000)
    schedule_request_id: int | None = Field(default=None, foreign_key="schedulerequest.id")
    planner_time_block_id: int | None = Field(default=None, foreign_key="timeblock.id")
    status: str = Field(default="planned", max_length=40)
    notes: str | None = Field(default=None, max_length=1000)


class MealPrepSession(MealPrepSessionBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class MealPrepSessionCreate(MealPrepSessionBase):
    pass


class MealPrepSessionRead(MealPrepSessionBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class MealPrepSessionUpdate(SQLModel):
    meal_plan_id: int | None = None
    planned_date: Date | None = None
    planned_start_time: time | None = None
    planned_end_time: time | None = None
    recipes_to_prep: str | None = Field(default=None, max_length=2000)
    schedule_request_id: int | None = None
    planner_time_block_id: int | None = None
    status: str | None = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=1000)


class RecipeImportRunBase(SQLModel):
    source_url: str = Field(max_length=1000)
    status: str = Field(default="pending", max_length=40, index=True)
    detected_site_name: str | None = Field(default=None, max_length=200)
    parser_name: str | None = Field(default=None, max_length=120)
    extracted_title: str | None = Field(default=None, max_length=240)
    recipe_id: int | None = Field(default=None, foreign_key="recipe.id")
    review_item_id: int | None = Field(default=None, foreign_key="reviewitem.id")
    error_message: str | None = Field(default=None, max_length=4000)
    raw_metadata_json: str | None = None


class RecipeImportRun(RecipeImportRunBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class RecipeImportRunRead(RecipeImportRunBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class RecipeImportRawBase(SQLModel):
    import_run_id: int = Field(foreign_key="recipeimportrun.id", index=True)
    raw_json: str | None = None
    raw_text: str | None = Field(default=None, max_length=4000)
    parsed_title: str | None = Field(default=None, max_length=240)
    parsed_servings: float | None = None
    parsed_ingredients_json: str | None = None
    parsed_instructions_json: str | None = None
    parsed_nutrition_json: str | None = None
    status: str = Field(default="parsed", max_length=40)
    error_message: str | None = Field(default=None, max_length=4000)


class RecipeImportRaw(RecipeImportRawBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class RecipeImportRawRead(RecipeImportRawBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class RecipeImportUrlRequest(SQLModel):
    source_url: str = Field(min_length=1, max_length=1000)


class RecipeSiteImportRunBase(SQLModel):
    source_url: str = Field(max_length=1000)
    normalized_domain: str = Field(max_length=240, index=True)
    status: str = Field(default="pending", max_length=40, index=True)
    discovery_method: str = Field(default="sitemap", max_length=60)
    robots_checked: bool = False
    robots_allowed: bool = True
    sitemap_urls_found: int = 0
    sitemap_total_urls_found: int = 0
    sitemap_urls_skipped: int = 0
    candidate_urls_found: int = 0
    recipe_urls_found: int = 0
    non_recipe_urls_found: int = 0
    recipes_imported: int = 0
    recipes_skipped_duplicate: int = 0
    recipes_failed: int = 0
    max_pages: int = Field(default=50, ge=1, le=5000)
    auto_max_pages: bool = False
    crawl_delay_seconds: float = Field(default=1.5, ge=0, le=30)
    error_message: str | None = Field(default=None, max_length=4000)
    review_item_id: int | None = Field(default=None, foreign_key="reviewitem.id")
    started_at: datetime | None = None
    finished_at: datetime | None = None


class RecipeSiteImportRun(RecipeSiteImportRunBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class RecipeSiteImportRunRead(RecipeSiteImportRunBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class RecipeSiteImportCreateRequest(SQLModel):
    source_url: str = Field(min_length=1, max_length=1000)
    max_pages: int | None = Field(default=None, ge=1, le=5000)
    auto_max_pages: bool = False
    crawl_delay_seconds: float | None = Field(default=None, ge=0, le=30)
    discovery_method: str | None = Field(default=None, max_length=60)
    sitemap_only: bool = False


class RecipeSiteCandidateUrlBase(SQLModel):
    import_run_id: int = Field(foreign_key="recipesiteimportrun.id", index=True)
    url: str = Field(max_length=1000)
    normalized_url: str = Field(max_length=1000, index=True)
    status: str = Field(default="discovered", max_length=40, index=True)
    discovery_source: str = Field(default="sitemap", max_length=60)
    title: str | None = Field(default=None, max_length=240)
    canonical_url: str | None = Field(default=None, max_length=1000)
    recipe_title: str | None = Field(default=None, max_length=240)
    confidence_score: float | None = Field(default=None, ge=0, le=1)
    parser_name: str | None = Field(default=None, max_length=120)
    error_message: str | None = Field(default=None, max_length=4000)


class RecipeSiteCandidateUrl(RecipeSiteCandidateUrlBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class RecipeSiteCandidateUrlRead(RecipeSiteCandidateUrlBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class RecipeBulkImportItemBase(SQLModel):
    import_run_id: int = Field(foreign_key="recipesiteimportrun.id", index=True)
    candidate_url_id: int | None = Field(default=None, foreign_key="recipesitecandidateurl.id", index=True)
    recipe_id: int | None = Field(default=None, foreign_key="recipe.id")
    status: str = Field(default="pending", max_length=40, index=True)
    parsed_title: str | None = Field(default=None, max_length=240)
    parsed_servings: float | None = None
    parsed_time_minutes: int | None = None
    parsed_image_url: str | None = Field(default=None, max_length=1000)
    parsed_ingredients_json: str | None = None
    parsed_instructions_json: str | None = None
    parsed_nutrition_json: str | None = None
    raw_metadata_json: str | None = None
    error_message: str | None = Field(default=None, max_length=4000)


class RecipeBulkImportItem(RecipeBulkImportItemBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class RecipeBulkImportItemRead(RecipeBulkImportItemBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class RecipeSiteImportSelectedRequest(SQLModel):
    candidate_ids: list[int] = Field(default_factory=list)
    item_ids: list[int] = Field(default_factory=list)


class RecipeFeedbackBase(SQLModel):
    recipe_id: int = Field(foreign_key="recipe.id", index=True)
    meal_plan_entry_id: int | None = Field(default=None, foreign_key="mealplanentry.id", index=True)
    date_made: Date | None = None
    overall_rating: int | None = Field(default=None, ge=1, le=5)
    taste_rating: int | None = Field(default=None, ge=1, le=5)
    ease_rating: int | None = Field(default=None, ge=1, le=5)
    satiety_rating: int | None = Field(default=None, ge=1, le=5)
    meal_prep_rating: int | None = Field(default=None, ge=1, le=5)
    cost_rating: int | None = Field(default=None, ge=1, le=5)
    would_make_again: str | None = Field(default=None, max_length=20)
    good_leftovers: bool | None = None
    too_much_effort: bool | None = None
    would_modify: bool | None = None
    modification_notes: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=3000)


class RecipeFeedback(RecipeFeedbackBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class RecipeFeedbackCreate(RecipeFeedbackBase):
    pass


class RecipeFeedbackRead(RecipeFeedbackBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class RecipeFeedbackUpdate(SQLModel):
    date_made: Date | None = None
    overall_rating: int | None = Field(default=None, ge=1, le=5)
    taste_rating: int | None = Field(default=None, ge=1, le=5)
    ease_rating: int | None = Field(default=None, ge=1, le=5)
    satiety_rating: int | None = Field(default=None, ge=1, le=5)
    meal_prep_rating: int | None = Field(default=None, ge=1, le=5)
    cost_rating: int | None = Field(default=None, ge=1, le=5)
    would_make_again: str | None = Field(default=None, max_length=20)
    good_leftovers: bool | None = None
    too_much_effort: bool | None = None
    would_modify: bool | None = None
    modification_notes: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=3000)


class MealPlanEntryFeedbackRequest(SQLModel):
    feedback: RecipeFeedbackCreate | None = None


class RecipeRecommendationRunBase(SQLModel):
    week_start_date: Date | None = None
    status: str = Field(default="pending", max_length=40)
    candidate_count: int = 0
    recommended_count: int = 0
    filters_json: str | None = None


class RecipeRecommendationRun(RecipeRecommendationRunBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class RecipeRecommendationRunRead(RecipeRecommendationRunBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class RecipeRecommendationBase(SQLModel):
    recommendation_run_id: int = Field(foreign_key="reciperecommendationrun.id", index=True)
    recipe_id: int = Field(foreign_key="recipe.id", index=True)
    meal_type: str | None = Field(default=None, max_length=40)
    recommendation_score: float = 0
    reason_json: str | None = None
    status: str = Field(default="suggested", max_length=40)


class RecipeRecommendation(RecipeRecommendationBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class RecipeRecommendationRead(RecipeRecommendationBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class RecipeRecommendationGenerateRequest(SQLModel):
    week_start_date: Date | None = None
    meal_type: str | None = Field(default=None, max_length=40)
    max_cooking_time: int | None = Field(default=None, ge=1)
    include_untried_recipes: bool = True
    exploration_ratio: float = Field(default=0.25, ge=0, le=1)
    limit: int = Field(default=12, ge=1, le=50)


class MealPlanGenerateRequest(SQLModel):
    week_start_date: Date
    breakfasts: int = Field(default=2, ge=0, le=14)
    lunches: int = Field(default=3, ge=0, le=14)
    dinners: int = Field(default=5, ge=0, le=14)
    snacks: int = Field(default=2, ge=0, le=14)
    high_protein: bool = False
    quick_meals: bool = False
    meal_prep_friendly: bool = False
    vegetarian: bool = False
    max_cooking_time: int | None = Field(default=None, ge=1)
    avoid_repeated_recipes: bool = True
    exploration_ratio: float = Field(default=0.25, ge=0, le=1)


class GroceryListGenerateRequest(SQLModel):
    meal_plan_id: int
    remove_pantry_items: bool = False


class PantryStaplesToGroceryListRequest(SQLModel):
    grocery_list_id: int


class CopyTextResult(SQLModel):
    text: str


class MealsDashboardSummary(SQLModel):
    week_start: Date
    active_meal_plan: MealPlanRead | None = None
    upcoming_planned_meals: list[MealPlanEntryRead] = Field(default_factory=list)
    todays_meals: list[MealPlanEntryRead] = Field(default_factory=list)
    grocery_list_status: str | None = None
    grocery_list_id: int | None = None
    pantry_low_stock_count: int = 0
    shopping_trip_status: str | None = None
    meal_prep_status: str | None = None
    favorite_recipes: list[RecipeRead] = Field(default_factory=list)
    recent_recipe_imports: list[RecipeImportRunRead] = Field(default_factory=list)
    recipes_needing_review: list[RecipeImportRunRead] = Field(default_factory=list)
    review_items: list[ReviewItemRead] = Field(default_factory=list)
    schedule_requests: list[ScheduleRequestRead] = Field(default_factory=list)
    shopping_trip_today: ShoppingTripRead | None = None
    meal_prep_today: MealPrepSessionRead | None = None


class HomeRoomBase(SQLModel):
    name: str = Field(min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=1000)
    room_type: str = Field(default="other", max_length=60)
    priority: str = Field(default="medium", max_length=40)
    active: bool = True


class HomeRoom(HomeRoomBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class HomeRoomCreate(HomeRoomBase):
    pass


class HomeRoomRead(HomeRoomBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class HomeRoomUpdate(SQLModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=1000)
    room_type: str | None = Field(default=None, max_length=60)
    priority: str | None = Field(default=None, max_length=40)
    active: bool | None = None


class HomeZoneBase(SQLModel):
    room_id: int = Field(foreign_key="homeroom.id", index=True)
    name: str = Field(min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=1000)
    priority: str = Field(default="medium", max_length=40)
    active: bool = True


class HomeZone(HomeZoneBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class HomeZoneCreate(HomeZoneBase):
    pass


class HomeZoneRead(HomeZoneBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class HomeZoneUpdate(SQLModel):
    room_id: int | None = None
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=1000)
    priority: str | None = Field(default=None, max_length=40)
    active: bool | None = None


class HomePhotoBase(SQLModel):
    room_id: int | None = Field(default=None, foreign_key="homeroom.id", index=True)
    zone_id: int | None = Field(default=None, foreign_key="homezone.id", index=True)
    filename: str = Field(min_length=1, max_length=260)
    original_file_path: str | None = Field(default=None, max_length=1000)
    stored_file_path: str = Field(max_length=1000)
    thumbnail_path: str | None = Field(default=None, max_length=1000)
    file_hash: str = Field(max_length=128, index=True)
    captured_at: datetime | None = None
    uploaded_at: datetime = Field(default_factory=utc_now, nullable=False)
    status: str = Field(default="uploaded", max_length=40)
    privacy_flag: str = Field(default="none", max_length=40)
    notes: str | None = Field(default=None, max_length=2000)


class HomePhoto(HomePhotoBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class HomePhotoCreate(HomePhotoBase):
    pass


class HomePhotoRead(HomePhotoBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class HomePhotoUpdate(SQLModel):
    room_id: int | None = None
    zone_id: int | None = None
    captured_at: datetime | None = None
    status: str | None = Field(default=None, max_length=40)
    privacy_flag: str | None = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=2000)


class HomePhotoAssessmentBase(SQLModel):
    photo_id: int = Field(foreign_key="homephoto.id", index=True)
    room_id: int | None = Field(default=None, foreign_key="homeroom.id", index=True)
    zone_id: int | None = Field(default=None, foreign_key="homezone.id", index=True)
    assessment_source: str = Field(default="manual", max_length=40)
    status: str = Field(default="pending", max_length=40)
    summary: str | None = Field(default=None, max_length=3000)
    clutter_score: int | None = Field(default=None, ge=0, le=100)
    cleanliness_score: int | None = Field(default=None, ge=0, le=100)
    confidence_score: float = Field(default=0, ge=0, le=1)
    raw_model_json: str | None = None
    error_message: str | None = Field(default=None, max_length=4000)
    review_item_id: int | None = Field(default=None, foreign_key="reviewitem.id")


class HomePhotoAssessment(HomePhotoAssessmentBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class HomePhotoAssessmentCreate(HomePhotoAssessmentBase):
    pass


class HomePhotoAssessmentRead(HomePhotoAssessmentBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class HomePhotoAssessmentUpdate(SQLModel):
    room_id: int | None = None
    zone_id: int | None = None
    assessment_source: str | None = Field(default=None, max_length=40)
    status: str | None = Field(default=None, max_length=40)
    summary: str | None = Field(default=None, max_length=3000)
    clutter_score: int | None = Field(default=None, ge=0, le=100)
    cleanliness_score: int | None = Field(default=None, ge=0, le=100)
    confidence_score: float | None = Field(default=None, ge=0, le=1)
    raw_model_json: str | None = None
    error_message: str | None = Field(default=None, max_length=4000)
    review_item_id: int | None = None


class CleaningJobBase(SQLModel):
    room_id: int | None = Field(default=None, foreign_key="homeroom.id", index=True)
    zone_id: int | None = Field(default=None, foreign_key="homezone.id", index=True)
    title: str = Field(min_length=1, max_length=220)
    description: str | None = Field(default=None, max_length=3000)
    job_type: str = Field(default="other", max_length=60)
    source: str = Field(default="manual", max_length=60)
    source_photo_id: int | None = Field(default=None, foreign_key="homephoto.id")
    source_assessment_id: int | None = Field(default=None, foreign_key="homephotoassessment.id")
    priority: str = Field(default="medium", max_length=40)
    effort_level: str = Field(default="small", max_length=40)
    estimated_minutes: int = Field(default=15, ge=1, le=480)
    minimum_chunk_minutes: int = Field(default=10, ge=1, le=120)
    maximum_chunk_minutes: int = Field(default=20, ge=1, le=180)
    recurrence_rule: str | None = Field(default=None, max_length=120)
    status: str = Field(default="approved", max_length=40, index=True)
    due_date: Date | None = None
    last_completed_at: datetime | None = None
    schedule_request_id: int | None = Field(default=None, foreign_key="schedulerequest.id")
    planner_time_block_id: int | None = Field(default=None, foreign_key="timeblock.id")
    notes: str | None = Field(default=None, max_length=2000)


class CleaningJob(CleaningJobBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class CleaningJobCreate(CleaningJobBase):
    pass


class CleaningJobRead(CleaningJobBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class CleaningJobUpdate(SQLModel):
    room_id: int | None = None
    zone_id: int | None = None
    title: str | None = Field(default=None, min_length=1, max_length=220)
    description: str | None = Field(default=None, max_length=3000)
    job_type: str | None = Field(default=None, max_length=60)
    source: str | None = Field(default=None, max_length=60)
    source_photo_id: int | None = None
    source_assessment_id: int | None = None
    priority: str | None = Field(default=None, max_length=40)
    effort_level: str | None = Field(default=None, max_length=40)
    estimated_minutes: int | None = Field(default=None, ge=1, le=480)
    minimum_chunk_minutes: int | None = Field(default=None, ge=1, le=120)
    maximum_chunk_minutes: int | None = Field(default=None, ge=1, le=180)
    recurrence_rule: str | None = Field(default=None, max_length=120)
    status: str | None = Field(default=None, max_length=40)
    due_date: Date | None = None
    last_completed_at: datetime | None = None
    schedule_request_id: int | None = None
    planner_time_block_id: int | None = None
    notes: str | None = Field(default=None, max_length=2000)


class CleaningJobChunkBase(SQLModel):
    cleaning_job_id: int = Field(foreign_key="cleaningjob.id", index=True)
    title: str = Field(min_length=1, max_length=220)
    description: str | None = Field(default=None, max_length=2000)
    estimated_minutes: int = Field(default=10, ge=1, le=180)
    sequence_order: int = Field(default=1, ge=1)
    status: str = Field(default="approved", max_length=40, index=True)
    schedule_request_id: int | None = Field(default=None, foreign_key="schedulerequest.id")
    planner_time_block_id: int | None = Field(default=None, foreign_key="timeblock.id")
    scheduled_date: Date | None = None
    completed_at: datetime | None = None


class CleaningJobChunk(CleaningJobChunkBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class CleaningJobChunkCreate(CleaningJobChunkBase):
    pass


class CleaningJobChunkRead(CleaningJobChunkBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class CleaningJobChunkUpdate(SQLModel):
    title: str | None = Field(default=None, min_length=1, max_length=220)
    description: str | None = Field(default=None, max_length=2000)
    estimated_minutes: int | None = Field(default=None, ge=1, le=180)
    sequence_order: int | None = Field(default=None, ge=1)
    status: str | None = Field(default=None, max_length=40)
    schedule_request_id: int | None = None
    planner_time_block_id: int | None = None
    scheduled_date: Date | None = None
    completed_at: datetime | None = None


class CleaningTemplateBase(SQLModel):
    title: str = Field(min_length=1, max_length=220)
    room_type: str = Field(default="general", max_length=60)
    job_type: str = Field(default="other", max_length=60)
    description: str | None = Field(default=None, max_length=2000)
    default_estimated_minutes: int = Field(default=15, ge=1, le=240)
    default_recurrence_rule: str | None = Field(default=None, max_length=120)
    default_priority: str = Field(default="medium", max_length=40)
    active: bool = True


class CleaningTemplate(CleaningTemplateBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class CleaningTemplateCreate(CleaningTemplateBase):
    pass


class CleaningTemplateRead(CleaningTemplateBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class CleaningTemplateUpdate(SQLModel):
    title: str | None = Field(default=None, min_length=1, max_length=220)
    room_type: str | None = Field(default=None, max_length=60)
    job_type: str | None = Field(default=None, max_length=60)
    description: str | None = Field(default=None, max_length=2000)
    default_estimated_minutes: int | None = Field(default=None, ge=1, le=240)
    default_recurrence_rule: str | None = Field(default=None, max_length=120)
    default_priority: str | None = Field(default=None, max_length=40)
    active: bool | None = None


class HouseworkSupplyBase(SQLModel):
    name: str = Field(min_length=1, max_length=180)
    category: str = Field(default="other", max_length=60)
    room_id: int | None = Field(default=None, foreign_key="homeroom.id")
    quantity: float | None = None
    unit: str | None = Field(default=None, max_length=40)
    low_stock_threshold: float | None = None
    staple: bool = False
    active: bool = True


class HouseworkSupply(HouseworkSupplyBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class HouseworkSupplyCreate(HouseworkSupplyBase):
    pass


class HouseworkSupplyRead(HouseworkSupplyBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class HouseworkSupplyUpdate(SQLModel):
    name: str | None = Field(default=None, min_length=1, max_length=180)
    category: str | None = Field(default=None, max_length=60)
    room_id: int | None = None
    quantity: float | None = None
    unit: str | None = Field(default=None, max_length=40)
    low_stock_threshold: float | None = None
    staple: bool | None = None
    active: bool | None = None


class HouseworkSessionBase(SQLModel):
    date: Date = Field(index=True)
    planned_minutes: int = Field(default=15, ge=1, le=480)
    actual_minutes: int | None = Field(default=None, ge=0, le=480)
    room_id: int | None = Field(default=None, foreign_key="homeroom.id")
    status: str = Field(default="planned", max_length=40)
    schedule_request_id: int | None = Field(default=None, foreign_key="schedulerequest.id")
    planner_time_block_id: int | None = Field(default=None, foreign_key="timeblock.id")
    notes: str | None = Field(default=None, max_length=2000)


class HouseworkSession(HouseworkSessionBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class HouseworkSessionCreate(HouseworkSessionBase):
    pass


class HouseworkSessionRead(HouseworkSessionBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class HouseworkSessionUpdate(SQLModel):
    date: Date | None = None
    planned_minutes: int | None = Field(default=None, ge=1, le=480)
    actual_minutes: int | None = Field(default=None, ge=0, le=480)
    room_id: int | None = None
    status: str | None = Field(default=None, max_length=40)
    schedule_request_id: int | None = None
    planner_time_block_id: int | None = None
    notes: str | None = Field(default=None, max_length=2000)


class HouseworkSettingsBase(SQLModel):
    photo_storage_folder: str = Field(default_factory=lambda: str(housework_photo_dir()), max_length=1000)
    analysis_enabled: bool = False
    analysis_provider: str = Field(default="manual", max_length=80)
    max_housework_minutes_per_day: int = Field(default=30, ge=5, le=240)
    max_housework_days_per_week: int = Field(default=5, ge=1, le=7)
    preferred_housework_days: str = Field(default="[0,1,2,3,4]", max_length=80)
    preferred_housework_time_of_day: str = Field(default="evening", max_length=40)
    default_chunk_minutes: int = Field(default=15, ge=5, le=60)
    require_review_for_photo_jobs: bool = True
    archive_old_photos_days: int = Field(default=0, ge=0)
    keep_only_thumbnails_after_assessment: bool = False


class HouseworkSettings(HouseworkSettingsBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class HouseworkSettingsRead(HouseworkSettingsBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class HouseworkSettingsUpdate(SQLModel):
    photo_storage_folder: str | None = Field(default=None, max_length=1000)
    analysis_enabled: bool | None = None
    analysis_provider: str | None = Field(default=None, max_length=80)
    max_housework_minutes_per_day: int | None = Field(default=None, ge=5, le=240)
    max_housework_days_per_week: int | None = Field(default=None, ge=1, le=7)
    preferred_housework_days: str | None = Field(default=None, max_length=80)
    preferred_housework_time_of_day: str | None = Field(default=None, max_length=40)
    default_chunk_minutes: int | None = Field(default=None, ge=5, le=60)
    require_review_for_photo_jobs: bool | None = None
    archive_old_photos_days: int | None = Field(default=None, ge=0)
    keep_only_thumbnails_after_assessment: bool | None = None


class HomePhotoAnalyzeRequest(SQLModel):
    summary: str | None = Field(default=None, max_length=3000)
    clutter_score: int | None = Field(default=None, ge=0, le=100)
    cleanliness_score: int | None = Field(default=None, ge=0, le=100)


class CleaningJobSplitRequest(SQLModel):
    chunk_minutes: int | None = Field(default=None, ge=5, le=60)


class HouseworkScheduleGenerateRequest(SQLModel):
    week_start: Date | None = None
    date: Date | None = None


class HouseworkScheduleResult(SQLModel):
    week_start: Date | None = None
    date: Date | None = None
    scheduled_chunks: list[CleaningJobChunkRead] = Field(default_factory=list)
    unscheduled_jobs: list[CleaningJobRead] = Field(default_factory=list)
    schedule_requests: list[ScheduleRequestRead] = Field(default_factory=list)
    time_blocks: list[TimeBlockRead] = Field(default_factory=list)
    minutes_by_date: dict[str, int] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)


class HouseworkDashboardSummary(SQLModel):
    today: Date
    todays_jobs: list[CleaningJobChunkRead] = Field(default_factory=list)
    quick_jobs: list[CleaningJobChunkRead] = Field(default_factory=list)
    weekly_scheduled_minutes: int = 0
    rooms_needing_attention: list[HomeRoomRead] = Field(default_factory=list)
    suggested_jobs_needing_review: list[CleaningJobRead] = Field(default_factory=list)
    skipped_jobs: list[CleaningJobRead] = Field(default_factory=list)
    recurring_jobs_due: list[CleaningJobRead] = Field(default_factory=list)
    low_stock_supplies: list[HouseworkSupplyRead] = Field(default_factory=list)
    recent_photos: list[HomePhotoRead] = Field(default_factory=list)
    recent_completed_jobs: list[CleaningJobRead] = Field(default_factory=list)
    review_items: list[ReviewItemRead] = Field(default_factory=list)
    schedule_requests: list[ScheduleRequestRead] = Field(default_factory=list)
    schedule_conflicts: list[ScheduleConflictRead] = Field(default_factory=list)


class HomePhotoUploadResult(SQLModel):
    photo: HomePhotoRead
    duplicate: bool = False
    warning: str | None = None


class FinanceImportSettingsBase(SQLModel):
    default_watch_folder: str = Field(default_factory=lambda: str(finance_import_dir()), max_length=1000)
    watcher_enabled: bool = True
    auto_import_csv: bool = True
    auto_import_ofx_qfx: bool = True
    auto_import_pdf: bool = False
    require_review_for_pdf: bool = True
    archive_retention_days: int = Field(default=90, ge=1)
    pdf_retention_days: int = Field(default=365, ge=1)
    failed_file_retention_days: int = Field(default=0, ge=0)
    duplicate_file_retention_days: int = Field(default=30, ge=1)


class FinanceImportSettings(FinanceImportSettingsBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class FinanceImportSettingsRead(FinanceImportSettingsBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class FinanceImportSettingsUpdate(SQLModel):
    default_watch_folder: str | None = Field(default=None, max_length=1000)
    watcher_enabled: bool | None = None
    auto_import_csv: bool | None = None
    auto_import_ofx_qfx: bool | None = None
    auto_import_pdf: bool | None = None
    require_review_for_pdf: bool | None = None
    archive_retention_days: int | None = Field(default=None, ge=1)
    pdf_retention_days: int | None = Field(default=None, ge=1)
    failed_file_retention_days: int | None = Field(default=None, ge=0)
    duplicate_file_retention_days: int | None = Field(default=None, ge=1)


class FinanceImportSourceBase(SQLModel):
    name: str = Field(min_length=1, max_length=160)
    source_type: str = Field(default="watched_folder", max_length=60)
    watch_folder: str = Field(default_factory=lambda: str(finance_import_dir() / "inbox"), max_length=1000)
    institution: str | None = Field(default=None, max_length=160)
    account_hint: str | None = Field(default=None, max_length=160)
    file_patterns: str = Field(default="", max_length=1000)
    enabled: bool = True
    auto_import_csv: bool = True
    auto_import_pdf: bool = False
    archive_retention_days: int = Field(default=90, ge=1)
    pdf_retention_days: int = Field(default=365, ge=1)
    delete_duplicate_files_after_days: int = Field(default=30, ge=1)


class FinanceImportSource(FinanceImportSourceBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class FinanceImportSourceCreate(FinanceImportSourceBase):
    pass


class FinanceImportSourceRead(FinanceImportSourceBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class FinanceImportSourceUpdate(SQLModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    source_type: str | None = Field(default=None, max_length=60)
    watch_folder: str | None = Field(default=None, max_length=1000)
    institution: str | None = Field(default=None, max_length=160)
    account_hint: str | None = Field(default=None, max_length=160)
    file_patterns: str | None = Field(default=None, max_length=1000)
    enabled: bool | None = None
    auto_import_csv: bool | None = None
    auto_import_pdf: bool | None = None
    archive_retention_days: int | None = Field(default=None, ge=1)
    pdf_retention_days: int | None = Field(default=None, ge=1)
    delete_duplicate_files_after_days: int | None = Field(default=None, ge=1)


class FinanceImportRunBase(SQLModel):
    source_id: int | None = Field(default=None, foreign_key="financeimportsource.id")
    original_filename: str = Field(max_length=500)
    stored_filename: str | None = Field(default=None, max_length=500)
    original_file_path: str | None = Field(default=None, max_length=1000)
    processing_file_path: str | None = Field(default=None, max_length=1000)
    archived_file_path: str | None = Field(default=None, max_length=1000)
    file_hash: str | None = Field(default=None, max_length=128, index=True)
    file_extension: str = Field(max_length=20)
    status: str = Field(default="pending", max_length=60, index=True)
    detected_institution: str | None = Field(default=None, max_length=160)
    selected_account_id: int | None = Field(default=None, foreign_key="financialaccount.id")
    selected_account_name: str | None = Field(default=None, max_length=160)
    detected_account_id: int | None = Field(default=None, foreign_key="financialaccount.id")
    detected_account_name: str | None = Field(default=None, max_length=160)
    final_account_id: int | None = Field(default=None, foreign_key="financialaccount.id")
    account_resolution_status: str = Field(default="unresolved", max_length=60, index=True)
    detected_format: str | None = Field(default=None, max_length=80)
    parser_name: str | None = Field(default=None, max_length=120)
    rows_found: int = 0
    rows_imported: int = 0
    rows_needing_review: int = 0
    rows_skipped_duplicate: int = 0
    rows_failed: int = 0
    error_message: str | None = Field(default=None, max_length=4000)
    review_item_id: int | None = Field(default=None, foreign_key="reviewitem.id")
    started_at: datetime = Field(default_factory=utc_now, nullable=False)
    finished_at: datetime | None = None
    requires_review: bool = False
    statement_id: int | None = None


class FinanceImportRun(FinanceImportRunBase, table=True):
    id: int | None = Field(default=None, primary_key=True)


class FinanceImportRunRead(FinanceImportRunBase):
    id: int


class ImportedTransactionRawBase(SQLModel):
    import_run_id: int = Field(foreign_key="financeimportrun.id", index=True)
    account_id: int | None = Field(default=None, foreign_key="financialaccount.id")
    selected_account_id: int | None = Field(default=None, foreign_key="financialaccount.id")
    final_account_id: int | None = Field(default=None, foreign_key="financialaccount.id")
    raw_row_json: str = Field(default="")
    raw_text: str | None = Field(default=None, max_length=4000)
    parsed_date: Date | None = None
    parsed_posted_date: Date | None = None
    parsed_description: str | None = Field(default=None, max_length=500)
    parsed_merchant: str | None = Field(default=None, max_length=200)
    parsed_amount: float | None = None
    parsed_currency: str | None = Field(default=None, max_length=8)
    parsed_balance: float | None = None
    parsed_transaction_type: str | None = Field(default=None, max_length=40)
    suggested_category_id: int | None = Field(default=None, foreign_key="transactioncategory.id")
    confidence_score: float = 0
    source_row_hash: str | None = Field(default=None, max_length=128, index=True)
    transaction_id: int | None = Field(default=None, index=True)
    status: str = Field(default="parsed", max_length=60, index=True)
    error_message: str | None = Field(default=None, max_length=4000)


class ImportedTransactionRaw(ImportedTransactionRawBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class ImportedTransactionRawRead(ImportedTransactionRawBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class ImportedTransactionRawUpdate(SQLModel):
    account_id: int | None = None
    parsed_date: Date | None = None
    parsed_posted_date: Date | None = None
    parsed_description: str | None = Field(default=None, max_length=500)
    parsed_merchant: str | None = Field(default=None, max_length=200)
    parsed_amount: float | None = None
    parsed_currency: str | None = Field(default=None, max_length=8)
    parsed_balance: float | None = None
    parsed_transaction_type: str | None = Field(default=None, max_length=40)
    suggested_category_id: int | None = None
    status: str | None = Field(default=None, max_length=60)
    error_message: str | None = Field(default=None, max_length=4000)


class FinancialStatementBase(SQLModel):
    account_id: int | None = Field(default=None, foreign_key="financialaccount.id")
    import_run_id: int | None = Field(default=None, foreign_key="financeimportrun.id")
    institution: str | None = Field(default=None, max_length=160)
    statement_type: str = Field(default="unknown_pdf", max_length=60)
    statement_period_start: Date | None = None
    statement_period_end: Date | None = None
    statement_date: Date | None = None
    payment_due_date: Date | None = None
    new_balance: float | None = None
    minimum_payment_due: float | None = None
    account_last4: str | None = Field(default=None, max_length=8)
    currency: str | None = Field(default="CAD", max_length=8)
    source_file_hash: str | None = Field(default=None, max_length=128, index=True)
    archived_file_path: str | None = Field(default=None, max_length=1000)


class FinancialStatement(FinancialStatementBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class FinancialStatementRead(FinancialStatementBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class StatementTransactionRawBase(SQLModel):
    statement_id: int | None = Field(default=None, foreign_key="financialstatement.id")
    import_run_id: int = Field(foreign_key="financeimportrun.id", index=True)
    raw_text: str = Field(default="", max_length=4000)
    parsed_date: Date | None = None
    parsed_posted_date: Date | None = None
    parsed_description: str | None = Field(default=None, max_length=500)
    parsed_amount: float | None = None
    parsed_currency: str | None = Field(default=None, max_length=8)
    parsed_type: str | None = Field(default="unknown", max_length=40)
    confidence_score: float = 0
    source_row_hash: str | None = Field(default=None, max_length=128, index=True)
    transaction_id: int | None = Field(default=None, index=True)
    status: str = Field(default="parsed", max_length=60, index=True)
    error_message: str | None = Field(default=None, max_length=4000)


class StatementTransactionRaw(StatementTransactionRawBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class StatementTransactionRawRead(StatementTransactionRawBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class StatementTransactionRawUpdate(SQLModel):
    parsed_date: Date | None = None
    parsed_posted_date: Date | None = None
    parsed_description: str | None = Field(default=None, max_length=500)
    parsed_amount: float | None = None
    parsed_currency: str | None = Field(default=None, max_length=8)
    parsed_type: str | None = Field(default=None, max_length=40)
    status: str | None = Field(default=None, max_length=60)
    error_message: str | None = Field(default=None, max_length=4000)


class TransactionImportRuleBase(SQLModel):
    name: str = Field(min_length=1, max_length=160)
    merchant_contains: str | None = Field(default=None, max_length=200)
    description_contains: str | None = Field(default=None, max_length=300)
    amount_min: float | None = None
    amount_max: float | None = None
    account_id: int | None = Field(default=None, foreign_key="financialaccount.id")
    category_id: int | None = Field(default=None, foreign_key="transactioncategory.id")
    transaction_type: str | None = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=1000)
    active: bool = True


class TransactionImportRule(TransactionImportRuleBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class TransactionImportRuleCreate(TransactionImportRuleBase):
    pass


class TransactionImportRuleRead(TransactionImportRuleBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class TransactionImportRuleUpdate(SQLModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    merchant_contains: str | None = Field(default=None, max_length=200)
    description_contains: str | None = Field(default=None, max_length=300)
    amount_min: float | None = None
    amount_max: float | None = None
    account_id: int | None = None
    category_id: int | None = None
    transaction_type: str | None = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=1000)
    active: bool | None = None


class AccountImportAliasBase(SQLModel):
    account_id: int = Field(foreign_key="financialaccount.id")
    institution: str | None = Field(default=None, max_length=160)
    alias_type: str = Field(default="filename_contains", max_length=60)
    alias_value: str = Field(min_length=1, max_length=300)
    priority: int = Field(default=100, ge=0)
    active: bool = True


class AccountImportAlias(AccountImportAliasBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class AccountImportAliasCreate(AccountImportAliasBase):
    pass


class AccountImportAliasRead(AccountImportAliasBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class AccountImportAliasUpdate(SQLModel):
    account_id: int | None = None
    institution: str | None = Field(default=None, max_length=160)
    alias_type: str | None = Field(default=None, max_length=60)
    alias_value: str | None = Field(default=None, min_length=1, max_length=300)
    priority: int | None = Field(default=None, ge=0)
    active: bool | None = None


class FinanceImportStatus(SQLModel):
    default_watch_folder: str
    inbox_folder: str
    processing_folder: str
    archive_folder: str
    duplicates_folder: str
    failed_folder: str
    watcher_enabled: bool
    watcher_running: bool
    processing_count: int
    pending_inbox_files: int


class FinanceImportScanResult(SQLModel):
    processed: list[FinanceImportRunRead]
    ignored: list[str]


class FinanceProcessFileRequest(SQLModel):
    file_path: str


class FinanceMapImportRunRequest(SQLModel):
    account_id: int


class FinanceResolveImportRunAccountRequest(SQLModel):
    final_account_id: int
    confirm_mismatch: bool = False


class FinanceCleanupResult(SQLModel):
    deleted_files: int
    message: str


class FinanceOpenInboxResult(SQLModel):
    path: str
    opened: bool
    error: str | None = None


class RawBulkActionRequest(SQLModel):
    raw_ids: list[int]
    category_id: int | None = None
    transaction_type: str | None = None


class BulkActionFailure(SQLModel):
    item_id: int
    reason: str


class BulkActionSummary(SQLModel):
    resolved: int = 0
    affected_ids: list[int] = Field(default_factory=list)
    failed: list[BulkActionFailure] = Field(default_factory=list)


class FinanceImportRowBulkActionRequest(SQLModel):
    item_ids: list[int] = Field(default_factory=list)
    category_id: int | None = None
    transaction_type: str | None = None


class SpendingSummary(SQLModel):
    name: str
    amount: float
    currency: str


class BudgetActualSummary(SQLModel):
    category_id: int | None
    category_name: str
    budgeted_amount: float
    actual_amount: float
    remaining_amount: float


class UpcomingBillSummary(SQLModel):
    id: int
    name: str
    amount: float
    due_date: Date
    autopay: bool


class SavingsGoalProgress(SQLModel):
    id: int
    name: str
    target_amount: float
    current_amount: float
    progress_percent: float


class FinanceDashboardSummary(SQLModel):
    month: str
    total_cash_balance: float
    total_debt_balance: float
    net_worth: float
    monthly_income: float
    monthly_expenses: float
    monthly_surplus: float
    budget_vs_actual: list[BudgetActualSummary]
    upcoming_bills: list[UpcomingBillSummary]
    savings_goal_progress: list[SavingsGoalProgress]
    latest_successful_import_date: datetime | None = None
    latest_td_chequing_import_date: datetime | None = None
    latest_td_infinite_import_date: datetime | None = None
    latest_td_usd_visa_import_date: datetime | None = None
    latest_amex_import_date: datetime | None = None
    uncategorized_imported_transactions: int = 0
    raw_rows_needing_review: int = 0
    failed_imports: int = 0
    last_amex_statement_balance: float | None = None
    last_amex_payment_due_date: Date | None = None
    spending_by_account: list[SpendingSummary] = Field(default_factory=list)
    spending_by_category: list[SpendingSummary] = Field(default_factory=list)
    totals_by_currency: list[SpendingSummary] = Field(default_factory=list)


class FitnessPlanBase(SQLModel):
    name: str = Field(min_length=1, max_length=180)
    plan_type: str = Field(default="hybrid", max_length=40)
    start_date: Date
    end_date: Date | None = None
    status: str = Field(default="draft", max_length=40, index=True)
    weekly_mileage_target: float | None = Field(default=20, ge=0)
    lifting_days_per_week: int | None = Field(default=4, ge=0, le=7)
    running_days_per_week: int | None = Field(default=4, ge=0, le=7)
    notes: str | None = Field(default=None, max_length=4000)


class FitnessPlan(FitnessPlanBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class FitnessPlanCreate(FitnessPlanBase):
    pass


class FitnessPlanRead(FitnessPlanBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class FitnessPlanUpdate(SQLModel):
    name: str | None = Field(default=None, min_length=1, max_length=180)
    plan_type: str | None = Field(default=None, max_length=40)
    start_date: Date | None = None
    end_date: Date | None = None
    status: str | None = Field(default=None, max_length=40)
    weekly_mileage_target: float | None = Field(default=None, ge=0)
    lifting_days_per_week: int | None = Field(default=None, ge=0, le=7)
    running_days_per_week: int | None = Field(default=None, ge=0, le=7)
    notes: str | None = Field(default=None, max_length=4000)


class RunningWorkoutBase(SQLModel):
    fitness_plan_id: int | None = Field(default=None, foreign_key="fitnessplan.id", index=True)
    title: str = Field(min_length=1, max_length=220)
    workout_type: str = Field(default="easy", max_length=40)
    planned_date: Date = Field(index=True)
    planned_distance: float | None = Field(default=None, ge=0)
    planned_distance_unit: str = Field(default="mi", max_length=8)
    planned_duration_minutes: int | None = Field(default=None, ge=1, le=600)
    planned_intensity: str = Field(default="easy", max_length=40)
    target_pace: str | None = Field(default=None, max_length=80)
    status: str = Field(default="planned", max_length=40, index=True)
    schedule_request_id: int | None = Field(default=None, foreign_key="schedulerequest.id")
    planner_time_block_id: int | None = Field(default=None, foreign_key="timeblock.id")
    notes: str | None = Field(default=None, max_length=2000)


class RunningWorkout(RunningWorkoutBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class RunningWorkoutCreate(RunningWorkoutBase):
    pass


class RunningWorkoutRead(RunningWorkoutBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class RunningWorkoutUpdate(SQLModel):
    fitness_plan_id: int | None = None
    title: str | None = Field(default=None, min_length=1, max_length=220)
    workout_type: str | None = Field(default=None, max_length=40)
    planned_date: Date | None = None
    planned_distance: float | None = Field(default=None, ge=0)
    planned_distance_unit: str | None = Field(default=None, max_length=8)
    planned_duration_minutes: int | None = Field(default=None, ge=1, le=600)
    planned_intensity: str | None = Field(default=None, max_length=40)
    target_pace: str | None = Field(default=None, max_length=80)
    status: str | None = Field(default=None, max_length=40)
    schedule_request_id: int | None = None
    planner_time_block_id: int | None = None
    notes: str | None = Field(default=None, max_length=2000)


class RunLogBase(SQLModel):
    running_workout_id: int | None = Field(default=None, foreign_key="runningworkout.id", index=True)
    date: Date = Field(index=True)
    distance: float = Field(ge=0)
    distance_unit: str = Field(default="mi", max_length=8)
    duration_minutes: int | None = Field(default=None, ge=1, le=600)
    average_pace: str | None = Field(default=None, max_length=80)
    average_heart_rate: int | None = Field(default=None, ge=0, le=260)
    max_heart_rate: int | None = Field(default=None, ge=0, le=260)
    perceived_effort: int | None = Field(default=None, ge=1, le=10)
    route_name: str | None = Field(default=None, max_length=180)
    weather: str | None = Field(default=None, max_length=180)
    notes: str | None = Field(default=None, max_length=2000)
    source: str = Field(default="manual", max_length=40)
    garmin_activity_id: str | None = Field(default=None, max_length=120, index=True)
    calories: int | None = Field(default=None, ge=0)
    cadence: float | None = Field(default=None, ge=0)
    elevation_gain: float | None = None
    training_effect: float | None = None
    vo2_max: float | None = None


class RunLog(RunLogBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class RunLogCreate(RunLogBase):
    pass


class RunLogRead(RunLogBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class RunLogUpdate(SQLModel):
    running_workout_id: int | None = None
    date: Date | None = None
    distance: float | None = Field(default=None, ge=0)
    distance_unit: str | None = Field(default=None, max_length=8)
    duration_minutes: int | None = Field(default=None, ge=1, le=600)
    average_pace: str | None = Field(default=None, max_length=80)
    average_heart_rate: int | None = Field(default=None, ge=0, le=260)
    max_heart_rate: int | None = Field(default=None, ge=0, le=260)
    perceived_effort: int | None = Field(default=None, ge=1, le=10)
    route_name: str | None = Field(default=None, max_length=180)
    weather: str | None = Field(default=None, max_length=180)
    notes: str | None = Field(default=None, max_length=2000)
    source: str | None = Field(default=None, max_length=40)
    garmin_activity_id: str | None = Field(default=None, max_length=120)
    calories: int | None = Field(default=None, ge=0)
    cadence: float | None = Field(default=None, ge=0)
    elevation_gain: float | None = None
    training_effect: float | None = None
    vo2_max: float | None = None


class LiftingWorkoutTemplateBase(SQLModel):
    name: str = Field(min_length=1, max_length=180)
    focus: str = Field(default="other", max_length=40)
    description: str | None = Field(default=None, max_length=2000)
    active: bool = True


class LiftingWorkoutTemplate(LiftingWorkoutTemplateBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class LiftingWorkoutTemplateCreate(LiftingWorkoutTemplateBase):
    pass


class LiftingWorkoutTemplateRead(LiftingWorkoutTemplateBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class LiftingWorkoutTemplateUpdate(SQLModel):
    name: str | None = Field(default=None, min_length=1, max_length=180)
    focus: str | None = Field(default=None, max_length=40)
    description: str | None = Field(default=None, max_length=2000)
    active: bool | None = None


class LiftingExerciseTemplateBase(SQLModel):
    workout_template_id: int = Field(foreign_key="liftingworkouttemplate.id", index=True)
    exercise_name: str = Field(min_length=1, max_length=180)
    category: str = Field(default="other", max_length=60)
    default_sets: int | None = Field(default=None, ge=1, le=20)
    default_reps: int | None = Field(default=None, ge=1, le=200)
    default_weight: float | None = Field(default=None, ge=0)
    default_weight_unit: str = Field(default="lb", max_length=8)
    default_rest_seconds: int | None = Field(default=None, ge=0, le=1800)
    notes: str | None = Field(default=None, max_length=1000)
    sequence_order: int = Field(default=1, ge=1)


class LiftingExerciseTemplate(LiftingExerciseTemplateBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class LiftingPlanPrescription(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    workout_template_id: int | None = Field(default=None, foreign_key="liftingworkouttemplate.id", index=True)
    exercise_template_id: int | None = Field(default=None, foreign_key="liftingexercisetemplate.id", index=True)
    lift_name: str = Field(min_length=1, max_length=180, index=True)
    weight_unit: str = Field(default="lb", max_length=8)
    week_loads_json: dict[str, float] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class LiftingExerciseTemplateCreate(LiftingExerciseTemplateBase):
    pass


class LiftingExerciseTemplateRead(LiftingExerciseTemplateBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class LiftingExerciseTemplateUpdate(SQLModel):
    exercise_name: str | None = Field(default=None, min_length=1, max_length=180)
    category: str | None = Field(default=None, max_length=60)
    default_sets: int | None = Field(default=None, ge=1, le=20)
    default_reps: int | None = Field(default=None, ge=1, le=200)
    default_weight: float | None = Field(default=None, ge=0)
    default_weight_unit: str | None = Field(default=None, max_length=8)
    default_rest_seconds: int | None = Field(default=None, ge=0, le=1800)
    notes: str | None = Field(default=None, max_length=1000)
    sequence_order: int | None = Field(default=None, ge=1)


class LiftingWorkoutTemplateDetail(SQLModel):
    template: LiftingWorkoutTemplateRead
    exercises: list[LiftingExerciseTemplateRead] = Field(default_factory=list)


class LiftingWorkoutBase(SQLModel):
    fitness_plan_id: int | None = Field(default=None, foreign_key="fitnessplan.id", index=True)
    workout_template_id: int | None = Field(default=None, foreign_key="liftingworkouttemplate.id")
    title: str = Field(min_length=1, max_length=220)
    planned_date: Date = Field(index=True)
    planned_duration_minutes: int = Field(default=60, ge=1, le=600)
    focus: str = Field(default="other", max_length=40)
    status: str = Field(default="planned", max_length=40, index=True)
    schedule_request_id: int | None = Field(default=None, foreign_key="schedulerequest.id")
    planner_time_block_id: int | None = Field(default=None, foreign_key="timeblock.id")
    notes: str | None = Field(default=None, max_length=2000)


class LiftingWorkout(LiftingWorkoutBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class LiftingWorkoutCreate(LiftingWorkoutBase):
    pass


class LiftingProgressionSuggestionRead(SQLModel):
    exercise_template_id: int
    exercise_name: str
    suggested_weight: float | None = None
    baseline_weight: float | None = None
    previous_weight: float | None = None
    increment_lbs: float | None = None
    source: str
    decision: str
    reason: str


class LiftingWorkoutRead(LiftingWorkoutBase):
    id: int
    prescribed_weights: dict[int, float] = Field(default_factory=dict)
    prescription_week: int | None = None
    prescription_warnings: list[str] = Field(default_factory=list)
    progression_suggestions: dict[int, LiftingProgressionSuggestionRead] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime | None


class LiftingWorkoutUpdate(SQLModel):
    fitness_plan_id: int | None = None
    workout_template_id: int | None = None
    title: str | None = Field(default=None, min_length=1, max_length=220)
    planned_date: Date | None = None
    planned_duration_minutes: int | None = Field(default=None, ge=1, le=600)
    focus: str | None = Field(default=None, max_length=40)
    status: str | None = Field(default=None, max_length=40)
    schedule_request_id: int | None = None
    planner_time_block_id: int | None = None
    notes: str | None = Field(default=None, max_length=2000)


class LiftingSetLogBase(SQLModel):
    lifting_workout_id: int | None = Field(default=None, foreign_key="liftingworkout.id", index=True)
    exercise_name: str = Field(min_length=1, max_length=180)
    set_number: int = Field(default=1, ge=1)
    reps: int | None = Field(default=None, ge=0)
    weight: float | None = Field(default=None, ge=0)
    weight_unit: str = Field(default="lb", max_length=8)
    duration_seconds: int | None = Field(default=None, ge=0)
    distance: float | None = Field(default=None, ge=0)
    distance_unit: str | None = Field(default=None, max_length=8)
    perceived_effort: int | None = Field(default=None, ge=1, le=10)
    completed: bool = True
    notes: str | None = Field(default=None, max_length=1000)


class LiftingSetLog(LiftingSetLogBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class LiftingSetLogCreate(LiftingSetLogBase):
    pass


class LiftingSetLogRead(LiftingSetLogBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class LiftingSetLogUpdate(SQLModel):
    lifting_workout_id: int | None = None
    exercise_name: str | None = Field(default=None, min_length=1, max_length=180)
    set_number: int | None = Field(default=None, ge=1)
    reps: int | None = Field(default=None, ge=0)
    weight: float | None = Field(default=None, ge=0)
    weight_unit: str | None = Field(default=None, max_length=8)
    duration_seconds: int | None = Field(default=None, ge=0)
    distance: float | None = Field(default=None, ge=0)
    distance_unit: str | None = Field(default=None, max_length=8)
    perceived_effort: int | None = Field(default=None, ge=1, le=10)
    completed: bool | None = None
    notes: str | None = Field(default=None, max_length=1000)


class ExerciseHistoryPoint(SQLModel):
    log_id: int
    workout_id: int | None
    date: Date
    exercise_name: str
    set_number: int
    weight: float | None
    reps: int | None
    e1rm: float | None
    rpe: int | None
    is_pr: bool


class WeeklyExerciseSummary(SQLModel):
    week_start: Date
    top_weight: float | None = None
    top_reps: int | None = None
    top_e1rm: float | None = None
    tonnage: float = 0
    session_count: int = 0
    pr_count: int = 0


class PrescriptionDelta(SQLModel):
    exercise_name: str
    set_number: int
    actual_weight: float | None = None
    prescribed_weight: float | None = None
    delta_lbs: float | None = None
    delta_pct: float | None = None


class WorkoutExerciseRollup(SQLModel):
    exercise_name: str
    top_weight: float | None = None
    top_reps: int | None = None
    weight_unit: str = "lb"
    e1rm: float | None = None
    rpe: int | None = None
    pr_flags: list[str] = Field(default_factory=list)


class WorkoutSummary(SQLModel):
    workout_id: int
    title: str
    planned_date: Date
    completed_at: datetime | None = None
    total_tonnage: float = 0
    total_volume: float = 0
    elapsed_seconds: int = 0
    set_count: int = 0
    exercise_count: int = 0
    top_sets: list[dict[str, Any]] = Field(default_factory=list)
    pr_hits: list[str] = Field(default_factory=list)
    per_exercise: list[WorkoutExerciseRollup] = Field(default_factory=list)
    prescription_deltas: list[PrescriptionDelta] = Field(default_factory=list)
    tonnage_vs_last_week: float | None = None
    top_e1rm_vs_last_week: dict[str, float | None] = Field(default_factory=dict)


class PRRecord(SQLModel):
    log_id: int
    workout_id: int | None
    date: Date
    exercise_name: str
    set_number: int
    weight: float | None
    reps: int | None
    weight_unit: str = "lb"
    e1rm: float | None = None


class ExerciseMomentum(SQLModel):
    exercise_name: str
    e1rm_delta_lbs: float
    e1rm_delta_pct: float
    current_e1rm: float


class NextWorkoutPreview(SQLModel):
    title: str
    planned_date: Date
    focus: str


class HeadlineStats(SQLModel):
    tonnage_this_week: float = 0
    tonnage_last_week: float = 0
    tonnage_delta_pct: float | None = None
    pr_count_this_window: int = 0
    pr_count_prior_window: int = 0
    training_streak_weeks: int = 0
    longest_streak_weeks: int = 0
    most_improved_exercise: ExerciseMomentum | None = None
    sessions_this_window: int = 0
    total_tonnage_this_window: float = 0
    days_since_last_workout: int = 0
    next_planned_workout: NextWorkoutPreview | None = None


class AllTimePR(SQLModel):
    exercise_name: str
    weight: float
    reps: int
    e1rm: float
    achieved_on: Date
    weeks_since: int


class FitnessMetricSnapshotBase(SQLModel):
    week_start_date: Date = Field(index=True)
    total_running_distance: float = 0
    total_running_distance_unit: str = Field(default="mi", max_length=8)
    total_running_duration_minutes: int = 0
    total_lifting_sessions: int = 0
    total_lifting_volume: float = 0
    planned_workouts: int = 0
    completed_workouts: int = 0
    skipped_workouts: int = 0
    vo2_max_latest: float | None = None
    vo2_max_previous: float | None = None
    vo2_max_change: float | None = None
    daily_steps_latest: int | None = None
    weekly_steps_total: int = 0
    weekly_steps_average: float | None = None
    step_goal_days_hit: int = 0
    average_sleep_seconds: int | None = None
    average_resting_heart_rate: float | None = None
    average_stress: float | None = None
    average_body_battery_low: float | None = None
    average_training_readiness: float | None = None
    activities_imported_count: int = 0
    notes: str | None = Field(default=None, max_length=2000)


class FitnessMetricSnapshot(FitnessMetricSnapshotBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class FitnessMetricSnapshotRead(FitnessMetricSnapshotBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class FitnessSettingsBase(SQLModel):
    default_distance_unit: str = Field(default="mi", max_length=8)
    default_weight_unit: str = Field(default="lb", max_length=8)
    weekly_running_target: float = Field(default=20, ge=0)
    weekly_lifting_days: int = Field(default=4, ge=0, le=7)
    max_hard_workouts_per_week: int = Field(default=3, ge=0, le=14)
    avoid_hard_workouts_after_night_work: bool = True
    google_calendar_sync_workouts: bool = True
    garmin_sync_window_activities_days: int = Field(default=14, ge=1, le=365)
    garmin_sync_window_health_days: int = Field(default=14, ge=1, le=365)
    garmin_sync_window_body_days: int = Field(default=30, ge=1, le=365)
    garmin_sync_window_vo2max_days: int = Field(default=90, ge=1, le=365)
    garmin_create_review_item_for_unmatched_activities: bool = False
    garmin_use_recovery_metrics_in_scheduling_conflicts: bool = True
    garmin_low_sleep_threshold_hours: float = Field(default=6.0, ge=0, le=24)
    garmin_low_readiness_threshold: int = Field(default=40, ge=0, le=100)
    garmin_low_body_battery_threshold: int = Field(default=30, ge=0, le=100)
    garmin_low_steps_warning_threshold: int = Field(default=3000, ge=0)
    garmin_high_steps_hard_workout_warning_threshold: int = Field(default=18000, ge=0)
    garmin_vo2max_review_enabled: bool = True
    garmin_daily_steps_review_enabled: bool = True
    garmin_show_raw_json: bool = False
    rest_timer_enabled: bool = True
    rest_timer_audio_enabled: bool = True
    program_anchor_date: Date | None = None


class FitnessSettings(FitnessSettingsBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class FitnessSettingsRead(FitnessSettingsBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class FitnessSettingsUpdate(SQLModel):
    default_distance_unit: str | None = Field(default=None, max_length=8)
    default_weight_unit: str | None = Field(default=None, max_length=8)
    weekly_running_target: float | None = Field(default=None, ge=0)
    weekly_lifting_days: int | None = Field(default=None, ge=0, le=7)
    max_hard_workouts_per_week: int | None = Field(default=None, ge=0, le=14)
    avoid_hard_workouts_after_night_work: bool | None = None
    google_calendar_sync_workouts: bool | None = None
    garmin_sync_window_activities_days: int | None = Field(default=None, ge=1, le=365)
    garmin_sync_window_health_days: int | None = Field(default=None, ge=1, le=365)
    garmin_sync_window_body_days: int | None = Field(default=None, ge=1, le=365)
    garmin_sync_window_vo2max_days: int | None = Field(default=None, ge=1, le=365)
    garmin_create_review_item_for_unmatched_activities: bool | None = None
    garmin_use_recovery_metrics_in_scheduling_conflicts: bool | None = None
    garmin_low_sleep_threshold_hours: float | None = Field(default=None, ge=0, le=24)
    garmin_low_readiness_threshold: int | None = Field(default=None, ge=0, le=100)
    garmin_low_body_battery_threshold: int | None = Field(default=None, ge=0, le=100)
    garmin_low_steps_warning_threshold: int | None = Field(default=None, ge=0)
    garmin_high_steps_hard_workout_warning_threshold: int | None = Field(default=None, ge=0)
    garmin_vo2max_review_enabled: bool | None = None
    garmin_daily_steps_review_enabled: bool | None = None
    garmin_show_raw_json: bool | None = None
    rest_timer_enabled: bool | None = None
    rest_timer_audio_enabled: bool | None = None
    program_anchor_date: Date | None = None


class GarminIntegrationBase(SQLModel):
    status: str = Field(default="disconnected", max_length=40, index=True)
    garmin_account_email: str | None = Field(default=None, max_length=240)
    auth_storage_mode: str = Field(default="manual_prompt", max_length=60)
    encrypted_session_json: str | None = None
    encrypted_password: str | None = None
    last_sync_at: datetime | None = None
    last_successful_sync_at: datetime | None = None
    last_error: str | None = Field(default=None, max_length=4000)


class GarminIntegration(GarminIntegrationBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class GarminIntegrationRead(SQLModel):
    id: int
    status: str
    garmin_account_email: str | None
    auth_storage_mode: str
    last_sync_at: datetime | None
    last_successful_sync_at: datetime | None
    last_error: str | None
    created_at: datetime
    updated_at: datetime | None


class GarminConnectRequest(SQLModel):
    email: str | None = Field(default=None, max_length=240)
    password: str | None = Field(default=None, max_length=500)
    store_session: bool = True


class GarminSyncRunBase(SQLModel):
    sync_type: str = Field(default="all", max_length=60, index=True)
    status: str = Field(default="pending", max_length=40, index=True)
    started_at: datetime | None = None
    finished_at: datetime | None = None
    records_found: int = 0
    records_imported: int = 0
    activities_found: int = 0
    activities_imported: int = 0
    health_days_imported: int = 0
    step_days_imported: int = 0
    sleep_days_imported: int = 0
    recovery_days_imported: int = 0
    vo2max_records_imported: int = 0
    hrv_records_imported: int = 0
    body_battery_records_imported: int = 0
    body_records_imported: int = 0
    error_message: str | None = Field(default=None, max_length=4000)


class GarminSyncRun(GarminSyncRunBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class GarminSyncRunRead(GarminSyncRunBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class GarminActivityImportBase(SQLModel):
    garmin_activity_id: str = Field(max_length=120, index=True)
    activity_type: str | None = Field(default=None, max_length=80, index=True)
    activity_name: str | None = Field(default=None, max_length=240)
    start_time: datetime | None = Field(default=None, index=True)
    duration_seconds: int | None = Field(default=None, ge=0)
    distance: float | None = Field(default=None, ge=0)
    distance_unit: str = Field(default="mi", max_length=8)
    average_pace: str | None = Field(default=None, max_length=80)
    average_speed: float | None = Field(default=None, ge=0)
    average_heart_rate: int | None = Field(default=None, ge=0, le=260)
    max_heart_rate: int | None = Field(default=None, ge=0, le=260)
    calories: int | None = Field(default=None, ge=0)
    elevation_gain: float | None = None
    cadence: float | None = Field(default=None, ge=0)
    training_effect: float | None = None
    aerobic_training_effect: float | None = None
    anaerobic_training_effect: float | None = None
    vo2_max: float | None = None
    recovery_time_hours: float | None = None
    source_json: str | None = None
    run_log_id: int | None = Field(default=None, foreign_key="runlog.id")
    lifting_workout_id: int | None = Field(default=None, foreign_key="liftingworkout.id")


class GarminActivityImport(GarminActivityImportBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class GarminActivityImportRead(GarminActivityImportBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class GarminVO2MaxMetricBase(SQLModel):
    date: Date = Field(index=True)
    vo2_max: float
    sport: str | None = Field(default=None, max_length=80)
    source: str = Field(default="unknown", max_length=80)
    garmin_activity_id: str | None = Field(default=None, max_length=120, index=True)
    confidence_score: float = Field(default=0.7, ge=0, le=1)
    raw_json: str | None = None


class GarminVO2MaxMetric(GarminVO2MaxMetricBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class GarminVO2MaxMetricRead(GarminVO2MaxMetricBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class GarminDailyStepMetricBase(SQLModel):
    date: Date = Field(index=True)
    steps: int = Field(default=0, ge=0)
    step_goal: int | None = Field(default=None, ge=0)
    step_goal_percent: float | None = None
    distance_walked: float | None = None
    distance_unit: str = Field(default="mi", max_length=8)
    calories: int | None = Field(default=None, ge=0)
    active_calories: int | None = Field(default=None, ge=0)
    raw_json: str | None = None


class GarminDailyStepMetric(GarminDailyStepMetricBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class GarminDailyStepMetricRead(GarminDailyStepMetricBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class GarminDailyHealthMetricBase(SQLModel):
    date: Date = Field(index=True)
    steps: int | None = Field(default=None, ge=0)
    step_goal: int | None = Field(default=None, ge=0)
    step_goal_percent: float | None = None
    calories: int | None = Field(default=None, ge=0)
    active_calories: int | None = Field(default=None, ge=0)
    resting_heart_rate: int | None = Field(default=None, ge=0, le=260)
    average_stress: float | None = None
    max_stress: float | None = None
    body_battery_high: int | None = Field(default=None, ge=0, le=100)
    body_battery_low: int | None = Field(default=None, ge=0, le=100)
    intensity_minutes: int | None = Field(default=None, ge=0)
    floors_climbed: int | None = Field(default=None, ge=0)
    respiration_avg: float | None = None
    spo2_avg: float | None = None
    raw_json: str | None = None


class GarminDailyHealthMetric(GarminDailyHealthMetricBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class GarminDailyHealthMetricRead(GarminDailyHealthMetricBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class GarminSleepMetricBase(SQLModel):
    sleep_date: Date = Field(index=True)
    start_time: datetime | None = None
    end_time: datetime | None = None
    duration_seconds: int | None = Field(default=None, ge=0)
    sleep_score: int | None = Field(default=None, ge=0, le=100)
    deep_sleep_seconds: int | None = Field(default=None, ge=0)
    light_sleep_seconds: int | None = Field(default=None, ge=0)
    rem_sleep_seconds: int | None = Field(default=None, ge=0)
    awake_seconds: int | None = Field(default=None, ge=0)
    restlessness: float | None = None
    overnight_hrv: float | None = None
    resting_heart_rate: int | None = Field(default=None, ge=0, le=260)
    raw_json: str | None = None


class GarminSleepMetric(GarminSleepMetricBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class GarminSleepMetricRead(GarminSleepMetricBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class GarminRecoveryMetricBase(SQLModel):
    date: Date = Field(index=True)
    training_readiness: int | None = Field(default=None, ge=0, le=100)
    hrv_status: str | None = Field(default=None, max_length=80)
    hrv_average: float | None = None
    hrv_baseline_low: float | None = None
    hrv_baseline_high: float | None = None
    recovery_time_hours: float | None = None
    training_status: str | None = Field(default=None, max_length=120)
    acute_training_load: float | None = None
    body_battery_morning: int | None = Field(default=None, ge=0, le=100)
    stress_avg: float | None = None
    raw_json: str | None = None


class GarminRecoveryMetric(GarminRecoveryMetricBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class GarminRecoveryMetricRead(GarminRecoveryMetricBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class GarminHRVMetricBase(SQLModel):
    date: Date = Field(index=True)
    hrv_average: float | None = None
    hrv_7_day_average: float | None = None
    hrv_status: str | None = Field(default=None, max_length=80)
    baseline_low: float | None = None
    baseline_high: float | None = None
    raw_json: str | None = None


class GarminHRVMetric(GarminHRVMetricBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class GarminHRVMetricRead(GarminHRVMetricBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class GarminBodyBatteryMetricBase(SQLModel):
    date: Date = Field(index=True)
    body_battery_high: int | None = Field(default=None, ge=0, le=100)
    body_battery_low: int | None = Field(default=None, ge=0, le=100)
    body_battery_morning: int | None = Field(default=None, ge=0, le=100)
    body_battery_evening: int | None = Field(default=None, ge=0, le=100)
    raw_json: str | None = None


class GarminBodyBatteryMetric(GarminBodyBatteryMetricBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class GarminBodyBatteryMetricRead(GarminBodyBatteryMetricBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class GarminStressMetricBase(SQLModel):
    date: Date = Field(index=True)
    average_stress: float | None = None
    max_stress: float | None = None
    rest_stress_duration_seconds: int | None = Field(default=None, ge=0)
    low_stress_duration_seconds: int | None = Field(default=None, ge=0)
    medium_stress_duration_seconds: int | None = Field(default=None, ge=0)
    high_stress_duration_seconds: int | None = Field(default=None, ge=0)
    raw_json: str | None = None


class GarminStressMetric(GarminStressMetricBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class GarminStressMetricRead(GarminStressMetricBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class GarminBodyMetricBase(SQLModel):
    date: Date = Field(index=True)
    weight: float | None = None
    weight_unit: str = Field(default="lb", max_length=8)
    body_fat: float | None = None
    bmi: float | None = None
    hydration: float | None = None
    raw_json: str | None = None


class GarminBodyMetric(GarminBodyMetricBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class GarminBodyMetricRead(GarminBodyMetricBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class GarminDeviceSummaryBase(SQLModel):
    device_name: str | None = Field(default=None, max_length=240)
    device_type: str | None = Field(default=None, max_length=120)
    device_id: str | None = Field(default=None, max_length=120, index=True)
    last_sync_time: datetime | None = None
    raw_json: str | None = None


class GarminDeviceSummary(GarminDeviceSummaryBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class GarminDeviceSummaryRead(GarminDeviceSummaryBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class GarminStatus(SQLModel):
    integration: GarminIntegrationRead | None = None
    feature_enabled: bool = False
    package_available: bool = False
    last_sync_run: GarminSyncRunRead | None = None


class GarminSummary(SQLModel):
    start_date: Date
    end_date: Date
    latest_vo2_max: GarminVO2MaxMetricRead | None = None
    previous_vo2_max: GarminVO2MaxMetricRead | None = None
    vo2_max_change: float | None = None
    latest_steps: GarminDailyStepMetricRead | None = None
    weekly_steps_total: int = 0
    weekly_steps_average: float | None = None
    seven_day_average_steps: float | None = None
    highest_step_day: GarminDailyStepMetricRead | None = None
    lowest_step_day: GarminDailyStepMetricRead | None = None
    step_goal_days_hit: int = 0
    latest_sleep: GarminSleepMetricRead | None = None
    latest_recovery: GarminRecoveryMetricRead | None = None
    latest_daily_health: GarminDailyHealthMetricRead | None = None
    latest_hrv: GarminHRVMetricRead | None = None
    latest_body_battery: GarminBodyBatteryMetricRead | None = None
    latest_stress: GarminStressMetricRead | None = None
    latest_body: GarminBodyMetricRead | None = None
    latest_activity: GarminActivityImportRead | None = None
    activities_imported_count: int = 0
    daily_steps: list[GarminDailyStepMetricRead] = Field(default_factory=list)
    vo2_max_history: list[GarminVO2MaxMetricRead] = Field(default_factory=list)


class FitnessDashboardSummary(SQLModel):
    week_start: Date
    active_plan: FitnessPlanRead | None = None
    weekly_mileage_target: float | None = None
    weekly_mileage_completed: float = 0
    planned_workouts_this_week: int = 0
    completed_workouts_this_week: int = 0
    skipped_workouts_this_week: int = 0
    next_running_workout: RunningWorkoutRead | None = None
    next_lifting_workout: LiftingWorkoutRead | None = None
    running_workouts: list[RunningWorkoutRead] = Field(default_factory=list)
    lifting_workouts: list[LiftingWorkoutRead] = Field(default_factory=list)
    recent_run_logs: list[RunLogRead] = Field(default_factory=list)
    recent_lifting_logs: list[LiftingSetLogRead] = Field(default_factory=list)
    metric_snapshot: FitnessMetricSnapshotRead | None = None
    garmin_summary: GarminSummary | None = None
    review_items: list[ReviewItemRead] = Field(default_factory=list)
    schedule_requests: list[ScheduleRequestRead] = Field(default_factory=list)
    schedule_conflicts: list[ScheduleConflictRead] = Field(default_factory=list)


class FitnessDefaultHybridPlanRequest(SQLModel):
    week_start_date: Date | None = None


class ActionItemBase(SQLModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    source_module: str = Field(default="core", max_length=80, index=True)
    source_object_type: str | None = Field(default=None, max_length=120)
    source_object_id: int | None = Field(default=None, index=True)
    status: str = Field(default="suggested", max_length=40, index=True)
    priority: str = Field(default="medium", max_length=40)
    estimated_minutes: int | None = Field(default=None, ge=1, le=1440)
    due_date: Date | None = None
    preferred_time_of_day: str | None = Field(default=None, max_length=40)
    recurrence_rule: str | None = Field(default=None, max_length=240)


class ActionItem(ActionItemBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class ActionItemCreate(ActionItemBase):
    pass


class ActionItemRead(ActionItemBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class ActionItemUpdate(SQLModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    source_module: str | None = Field(default=None, max_length=80)
    source_object_type: str | None = Field(default=None, max_length=120)
    source_object_id: int | None = None
    status: str | None = Field(default=None, max_length=40)
    priority: str | None = Field(default=None, max_length=40)
    estimated_minutes: int | None = Field(default=None, ge=1, le=1440)
    due_date: Date | None = None
    preferred_time_of_day: str | None = Field(default=None, max_length=40)
    recurrence_rule: str | None = Field(default=None, max_length=240)


class ReviewItemBase(SQLModel):
    source_module: str = Field(max_length=80, index=True)
    source_object_type: str | None = Field(default=None, max_length=120)
    source_object_id: int | None = Field(default=None, index=True)
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    severity: str = Field(default="info", max_length=40)
    status: str = Field(default="open", max_length=40, index=True)
    action_url: str | None = Field(default=None, max_length=500)
    snoozed_until: datetime | None = Field(default=None, index=True)
    dismissed_reason: str | None = Field(default=None, max_length=500)
    resolved_reason: str | None = Field(default=None, max_length=500)
    last_seen_at: datetime | None = None
    pinned: bool = Field(default=False, index=True)
    priority_score: int = Field(default=0, index=True)
    action_taken_at: datetime | None = None


class ReviewItem(ReviewItemBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    resolved_at: datetime | None = None


class ReviewItemCreate(ReviewItemBase):
    pass


class ReviewItemRead(ReviewItemBase):
    id: int
    created_at: datetime
    resolved_at: datetime | None


class ReviewItemUpdate(SQLModel):
    source_module: str | None = Field(default=None, max_length=80)
    source_object_type: str | None = Field(default=None, max_length=120)
    source_object_id: int | None = None
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    severity: str | None = Field(default=None, max_length=40)
    status: str | None = Field(default=None, max_length=40)
    action_url: str | None = Field(default=None, max_length=500)
    snoozed_until: datetime | None = None
    dismissed_reason: str | None = Field(default=None, max_length=500)
    resolved_reason: str | None = Field(default=None, max_length=500)
    last_seen_at: datetime | None = None
    pinned: bool | None = None
    priority_score: int | None = None
    action_taken_at: datetime | None = None


class ReviewItemActionBase(SQLModel):
    review_item_id: int = Field(foreign_key="reviewitem.id", index=True)
    action_type: str = Field(max_length=80, index=True)
    actor: str = Field(default="user", max_length=40, index=True)
    notes: str | None = Field(default=None, max_length=1000)


class ReviewItemAction(ReviewItemActionBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False, index=True)


class ReviewItemActionRead(ReviewItemActionBase):
    id: int
    created_at: datetime


class ReviewItemReasonRequest(SQLModel):
    reason: str | None = Field(default=None, max_length=500)


class ReviewItemSnoozeRequest(SQLModel):
    snoozed_until: datetime
    reason: str | None = Field(default=None, max_length=500)


class ReviewItemBulkRequest(SQLModel):
    review_item_ids: list[int] = Field(default_factory=list)
    reason: str | None = Field(default=None, max_length=500)
    snoozed_until: datetime | None = None


class ReviewItemBulkActionRequest(SQLModel):
    item_ids: list[int] = Field(default_factory=list)
    reason: str | None = Field(default=None, max_length=500)
    snooze_until: datetime | None = None


class ReviewItemBulkActionFailure(SQLModel):
    item_id: int
    reason: str


class ReviewItemBulkActionSummary(SQLModel):
    resolved: int = 0
    dismissed: int = 0
    snoozed: int = 0
    affected_ids: list[int] = Field(default_factory=list)
    failed: list[ReviewItemBulkActionFailure] = Field(default_factory=list)


class ReviewItemCreateActionRequest(SQLModel):
    title: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)


class ReviewItemCreateScheduleRequest(SQLModel):
    title: str | None = Field(default=None, max_length=200)
    estimated_minutes: int = Field(default=15, ge=1, le=240)
    requested_category: str = Field(default="admin", max_length=80)
    priority: str | None = Field(default=None, max_length=40)


class ReviewQueueSummary(SQLModel):
    total_open: int = 0
    critical_open: int = 0
    important_open: int = 0
    personal_open: int = 0
    system_open: int = 0
    admin_open: int = 0
    technical_open: int = 0
    snoozed_count: int = 0
    pinned_count: int = 0
    by_source_module: dict[str, int] = Field(default_factory=dict)
    by_severity: dict[str, int] = Field(default_factory=dict)
    by_review_domain: dict[str, int] = Field(default_factory=dict)
    oldest_open_item: ReviewItemRead | None = None
    suggested_next_item: ReviewItemRead | None = None
    resolved_this_week: int = 0
    dismissed_this_week: int = 0
    stale_open_count: int = 0
    preset: str | None = None


class ReviewQueueGrouped(SQLModel):
    group_by: str
    groups: dict[str, list[ReviewItemRead]] = Field(default_factory=dict)
    total: int = 0


class AuditLogBase(SQLModel):
    actor: str = Field(default="user", max_length=40, index=True)
    module: str = Field(max_length=80, index=True)
    action: str = Field(max_length=120)
    object_type: str = Field(max_length=120, index=True)
    object_id: int | None = Field(default=None, index=True)
    before_json: str | None = None
    after_json: str | None = None


class AuditLog(AuditLogBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False, index=True)


class AuditLogCreate(AuditLogBase):
    pass


class AuditLogRead(AuditLogBase):
    id: int
    created_at: datetime


class SystemLogBase(SQLModel):
    level: str = Field(default="info", max_length=40, index=True)
    module: str = Field(max_length=80, index=True)
    message: str = Field(min_length=1, max_length=500)
    details_json: str | None = None


class SystemLog(SystemLogBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False, index=True)


class SystemLogCreate(SystemLogBase):
    pass


class SystemLogRead(SystemLogBase):
    id: int
    created_at: datetime


class FeatureFlagBase(SQLModel):
    key: str = Field(min_length=1, max_length=120, index=True)
    enabled: bool = True
    description: str | None = Field(default=None, max_length=1000)


class FeatureFlag(FeatureFlagBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class FeatureFlagCreate(FeatureFlagBase):
    pass


class FeatureFlagRead(FeatureFlagBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class FeatureFlagUpdate(SQLModel):
    key: str | None = Field(default=None, min_length=1, max_length=120)
    enabled: bool | None = None
    description: str | None = Field(default=None, max_length=1000)


class AppSettingBase(SQLModel):
    key: str = Field(min_length=1, max_length=160, index=True)
    value_json: str = Field(default="null")
    value_type: str = Field(default="json", max_length=40)
    category: str = Field(default="general", max_length=80, index=True)
    description: str | None = Field(default=None, max_length=1000)


class AppSetting(AppSettingBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class AppSettingCreate(AppSettingBase):
    pass


class AppSettingRead(AppSettingBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class AppSettingUpdate(SQLModel):
    value_json: str | None = None
    value_type: str | None = Field(default=None, max_length=40)
    category: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, max_length=1000)


class UserProfileBase(SQLModel):
    display_name: str | None = Field(default=None, max_length=160)
    timezone: str = Field(default="America/Toronto", max_length=120)
    default_week_start_day: int = Field(default=0, ge=0, le=6)
    preferred_units_distance: str = Field(default="mi", max_length=8)
    preferred_units_weight: str = Field(default="lb", max_length=8)
    preferred_currency: str = Field(default="CAD", max_length=8)
    calories_target: float | None = Field(default=None, ge=0)
    protein_target_g: float | None = Field(default=None, ge=0)
    carbs_target_g: float | None = Field(default=None, ge=0)
    fat_target_g: float | None = Field(default=None, ge=0)


class UserProfile(UserProfileBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class UserProfileRead(UserProfileBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class UserProfileUpdate(SQLModel):
    display_name: str | None = Field(default=None, max_length=160)
    timezone: str | None = Field(default=None, max_length=120)
    default_week_start_day: int | None = Field(default=None, ge=0, le=6)
    preferred_units_distance: str | None = Field(default=None, max_length=8)
    preferred_units_weight: str | None = Field(default=None, max_length=8)
    preferred_currency: str | None = Field(default=None, max_length=8)
    calories_target: float | None = Field(default=None, ge=0)
    protein_target_g: float | None = Field(default=None, ge=0)
    carbs_target_g: float | None = Field(default=None, ge=0)
    fat_target_g: float | None = Field(default=None, ge=0)


class OnboardingStateBase(SQLModel):
    started_at: datetime | None = None
    completed_at: datetime | None = None
    current_step: str = Field(default="welcome", max_length=120)
    status: str = Field(default="not_started", max_length=40, index=True)
    completed_steps_json: str = Field(default="[]")
    skipped_steps_json: str = Field(default="[]")


class OnboardingState(OnboardingStateBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class OnboardingStateRead(OnboardingStateBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class OnboardingStepStatusBase(SQLModel):
    step_key: str = Field(min_length=1, max_length=120, index=True)
    title: str = Field(min_length=1, max_length=200)
    status: str = Field(default="pending", max_length=40, index=True)
    required: bool = False
    completed_at: datetime | None = None
    skipped_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=1000)


class OnboardingStepStatus(OnboardingStepStatusBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class OnboardingStepStatusRead(OnboardingStepStatusBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class OnboardingStepUpdate(SQLModel):
    step_key: str = Field(min_length=1, max_length=120)
    notes: str | None = Field(default=None, max_length=1000)


class ScheduleAnchorBase(SQLModel):
    title: str = Field(min_length=1, max_length=200)
    anchor_type: str = Field(default="other", max_length=80, index=True)
    day_of_week: int | None = Field(default=None, ge=0, le=6, index=True)
    start_time: time
    end_time: time
    recurrence_rule: str | None = Field(default=None, max_length=240)
    rigidity: str = Field(default="fixed", max_length=40)
    active: bool = True
    notes: str | None = Field(default=None, max_length=1000)


class ScheduleAnchor(ScheduleAnchorBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class ScheduleAnchorCreate(ScheduleAnchorBase):
    pass


class ScheduleAnchorRead(ScheduleAnchorBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class ScheduleAnchorUpdate(SQLModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    anchor_type: str | None = Field(default=None, max_length=80)
    day_of_week: int | None = Field(default=None, ge=0, le=6)
    start_time: time | None = None
    end_time: time | None = None
    recurrence_rule: str | None = Field(default=None, max_length=240)
    rigidity: str | None = Field(default=None, max_length=40)
    active: bool | None = None
    notes: str | None = Field(default=None, max_length=1000)


class ModuleSettingBase(SQLModel):
    module_key: str = Field(min_length=1, max_length=80, index=True)
    enabled: bool = True
    setup_status: str = Field(default="not_started", max_length=40, index=True)
    setup_notes: str | None = Field(default=None, max_length=1000)


class ModuleSetting(ModuleSettingBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class ModuleSettingRead(ModuleSettingBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class ModuleSettingUpdate(SQLModel):
    enabled: bool | None = None
    setup_status: str | None = Field(default=None, max_length=40)
    setup_notes: str | None = Field(default=None, max_length=1000)


class SetupCheckItem(SQLModel):
    key: str
    title: str
    status: str
    severity: str = "info"
    module_key: str | None = None
    required: bool = False
    action_url: str | None = None
    details: str | None = None


class SetupStatusSummary(SQLModel):
    onboarding: OnboardingStateRead
    profile: UserProfileRead | None = None
    modules: list[ModuleSettingRead] = Field(default_factory=list)
    completion_percentage: int = 0
    required_steps_completed: bool = False
    missing_items: list[SetupCheckItem] = Field(default_factory=list)
    recommended_actions: list[SetupCheckItem] = Field(default_factory=list)


class DataSummary(SQLModel):
    database_path: str | None = None
    backup_folder: str
    finance_import_folder: str | None = None
    housework_photo_folder: str | None = None
    local_storage_folders: list[dict] = Field(default_factory=list)
    external_integrations: dict = Field(default_factory=dict)
    module_counts: dict = Field(default_factory=dict)


class SettingsExportResult(SQLModel):
    file_path: str
    checksum_sha256: str
    exported_keys: list[str] = Field(default_factory=list)


class ResetModuleRequest(SQLModel):
    module_key: str = Field(min_length=1, max_length=80)
    confirm: bool = False


class BackupRunBase(SQLModel):
    status: str = Field(default="pending", max_length=40, index=True)
    backup_type: str = Field(default="database", max_length=40)
    file_path: str | None = Field(default=None, max_length=1000)
    file_size_bytes: int | None = Field(default=None, ge=0)
    checksum_sha256: str | None = Field(default=None, max_length=128)
    included_database: bool = False
    included_files: bool = False
    included_settings: bool = False
    error_message: str | None = Field(default=None, max_length=4000)
    started_at: datetime = Field(default_factory=utc_now, nullable=False)
    finished_at: datetime | None = None
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class BackupRun(BackupRunBase, table=True):
    id: int | None = Field(default=None, primary_key=True)


class BackupRunRead(BackupRunBase):
    id: int


class RestoreRunBase(SQLModel):
    backup_run_id: int | None = Field(default=None, foreign_key="backuprun.id")
    backup_file_path: str = Field(min_length=1, max_length=1000)
    status: str = Field(default="pending", max_length=40, index=True)
    restore_type: str = Field(default="full", max_length=40)
    pre_restore_backup_path: str | None = Field(default=None, max_length=1000)
    validation_summary_json: str | None = None
    error_message: str | None = Field(default=None, max_length=4000)
    started_at: datetime = Field(default_factory=utc_now, nullable=False)
    finished_at: datetime | None = None
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class RestoreRun(RestoreRunBase, table=True):
    id: int | None = Field(default=None, primary_key=True)


class RestoreRunRead(RestoreRunBase):
    id: int


class ExportRunBase(SQLModel):
    status: str = Field(default="pending", max_length=40, index=True)
    export_type: str = Field(default="json", max_length=40)
    file_path: str | None = Field(default=None, max_length=1000)
    file_size_bytes: int | None = Field(default=None, ge=0)
    checksum_sha256: str | None = Field(default=None, max_length=128)
    included_modules_json: str | None = None
    error_message: str | None = Field(default=None, max_length=4000)
    started_at: datetime = Field(default_factory=utc_now, nullable=False)
    finished_at: datetime | None = None
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class ExportRun(ExportRunBase, table=True):
    id: int | None = Field(default=None, primary_key=True)


class ExportRunRead(ExportRunBase):
    id: int


class MigrationRunBase(SQLModel):
    revision_from: str | None = Field(default=None, max_length=120)
    revision_to: str | None = Field(default=None, max_length=120)
    status: str = Field(default="pending", max_length=40, index=True)
    pre_migration_backup_path: str | None = Field(default=None, max_length=1000)
    error_message: str | None = Field(default=None, max_length=4000)
    started_at: datetime = Field(default_factory=utc_now, nullable=False)
    finished_at: datetime | None = None
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class MigrationRun(MigrationRunBase, table=True):
    id: int | None = Field(default=None, primary_key=True)


class MigrationRunRead(MigrationRunBase):
    id: int


class BackupSettingsBase(SQLModel):
    backup_folder: str = Field(default_factory=lambda: str(backup_dir()), max_length=1000)
    automatic_daily_database_backup_enabled: bool = True
    automatic_weekly_full_backup_enabled: bool = True
    backup_retention_days: int = Field(default=90, ge=1, le=3650)
    max_backup_count: int = Field(default=50, ge=1, le=10000)
    include_logs_in_full_backup: bool = False
    include_failed_import_files: bool = True
    include_housework_photos: bool = True


class BackupSettings(BackupSettingsBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class BackupSettingsRead(BackupSettingsBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class BackupSettingsUpdate(SQLModel):
    backup_folder: str | None = Field(default=None, max_length=1000)
    automatic_daily_database_backup_enabled: bool | None = None
    automatic_weekly_full_backup_enabled: bool | None = None
    backup_retention_days: int | None = Field(default=None, ge=1, le=3650)
    max_backup_count: int | None = Field(default=None, ge=1, le=10000)
    include_logs_in_full_backup: bool | None = None
    include_failed_import_files: bool | None = None
    include_housework_photos: bool | None = None


class ReminderBase(SQLModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    source_module: str = Field(default="core", max_length=80, index=True)
    source_object_type: str | None = Field(default=None, max_length=120)
    source_object_id: int | None = Field(default=None, index=True)
    reminder_type: str = Field(default="time_based", max_length=40, index=True)
    trigger_at: datetime | None = Field(default=None, index=True)
    due_at: datetime | None = Field(default=None, index=True)
    recurrence_rule: str | None = Field(default=None, max_length=240)
    priority: str = Field(default="medium", max_length=40, index=True)
    status: str = Field(default="pending", max_length=40, index=True)
    snoozed_until: datetime | None = Field(default=None, index=True)
    action_url: str | None = Field(default=None, max_length=500)
    category: str | None = Field(default=None, max_length=80, index=True)


class Reminder(ReminderBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None
    triggered_at: datetime | None = None
    completed_at: datetime | None = None


class ReminderCreate(ReminderBase):
    pass


class ReminderRead(ReminderBase):
    id: int
    created_at: datetime
    updated_at: datetime | None
    triggered_at: datetime | None
    completed_at: datetime | None


class ReminderUpdate(SQLModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    source_module: str | None = Field(default=None, max_length=80)
    source_object_type: str | None = Field(default=None, max_length=120)
    source_object_id: int | None = None
    reminder_type: str | None = Field(default=None, max_length=40)
    trigger_at: datetime | None = None
    due_at: datetime | None = None
    recurrence_rule: str | None = Field(default=None, max_length=240)
    priority: str | None = Field(default=None, max_length=40)
    status: str | None = Field(default=None, max_length=40)
    snoozed_until: datetime | None = None
    action_url: str | None = Field(default=None, max_length=500)
    category: str | None = Field(default=None, max_length=80)


class ReminderSnoozeRequest(SQLModel):
    minutes: int | None = Field(default=None, ge=1, le=10080)
    snoozed_until: datetime | None = None


class ReminderBulkActionRequest(SQLModel):
    item_ids: list[int] = Field(default_factory=list)
    snooze_until: datetime | None = None


class ReminderRuleBase(SQLModel):
    name: str = Field(min_length=1, max_length=160)
    source_module: str | None = Field(default=None, max_length=80, index=True)
    source_object_type: str | None = Field(default=None, max_length=120, index=True)
    category: str | None = Field(default=None, max_length=80, index=True)
    offset_minutes: int = Field(default=15, ge=0, le=525600)
    offset_direction: str = Field(default="before", max_length=20)
    default_priority: str = Field(default="medium", max_length=40)
    enabled: bool = True


class ReminderRule(ReminderRuleBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class ReminderRuleCreate(ReminderRuleBase):
    pass


class ReminderRuleRead(ReminderRuleBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class ReminderRuleUpdate(SQLModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    source_module: str | None = Field(default=None, max_length=80)
    source_object_type: str | None = Field(default=None, max_length=120)
    category: str | None = Field(default=None, max_length=80)
    offset_minutes: int | None = Field(default=None, ge=0, le=525600)
    offset_direction: str | None = Field(default=None, max_length=20)
    default_priority: str | None = Field(default=None, max_length=40)
    enabled: bool | None = None


class NotificationEventBase(SQLModel):
    reminder_id: int | None = Field(default=None, foreign_key="reminder.id", index=True)
    event_type: str = Field(max_length=40, index=True)
    channel: str = Field(default="in_app", max_length=40)
    status: str = Field(default="pending", max_length=40, index=True)
    message: str | None = Field(default=None, max_length=1000)
    error_message: str | None = Field(default=None, max_length=2000)


class NotificationEvent(NotificationEventBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False, index=True)
    delivered_at: datetime | None = None


class NotificationEventCreate(NotificationEventBase):
    pass


class NotificationEventRead(NotificationEventBase):
    id: int
    created_at: datetime
    delivered_at: datetime | None


class ReminderSettingsBase(SQLModel):
    in_app_enabled: bool = True
    default_snooze_minutes: int = Field(default=30, ge=1, le=10080)
    overdue_grace_minutes: int = Field(default=0, ge=0, le=10080)
    daily_digest_enabled: bool = True
    daily_digest_time: time = Field(default=time(8, 0))
    weekly_digest_enabled: bool = True
    weekly_digest_day: int = Field(default=6, ge=0, le=6)
    weekly_digest_time: time = Field(default=time(17, 0))


class ReminderSettings(ReminderSettingsBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=utc_now, nullable=False)
    updated_at: datetime | None = None


class ReminderSettingsRead(ReminderSettingsBase):
    id: int
    created_at: datetime
    updated_at: datetime | None


class ReminderSettingsUpdate(SQLModel):
    in_app_enabled: bool | None = None
    default_snooze_minutes: int | None = Field(default=None, ge=1, le=10080)
    overdue_grace_minutes: int | None = Field(default=None, ge=0, le=10080)
    daily_digest_enabled: bool | None = None
    daily_digest_time: time | None = None
    weekly_digest_enabled: bool | None = None
    weekly_digest_day: int | None = Field(default=None, ge=0, le=6)
    weekly_digest_time: time | None = None


class ReminderDigest(SQLModel):
    date: Date | None = None
    week_start: Date | None = None
    schedule: list[TimeBlockRead] = Field(default_factory=list)
    top_reminders: list[ReminderRead] = Field(default_factory=list)
    overdue_reminders: list[ReminderRead] = Field(default_factory=list)
    review_items: list[ReviewItemRead] = Field(default_factory=list)
    conflicts: list[ScheduleConflictRead] = Field(default_factory=list)
    module_counts: dict = Field(default_factory=dict)


class BackupRunRequest(SQLModel):
    backup_type: str = Field(default="database", max_length=40)
    backup_folder: str | None = Field(default=None, max_length=1000)
    include_logs: bool | None = None
    include_failed_import_files: bool | None = None
    include_housework_photos: bool | None = None


class BackupRestoreRequest(SQLModel):
    file_path: str = Field(min_length=1, max_length=1000)
    dry_run: bool = True
    restore_type: str = Field(default="full", max_length=40)
    confirm: bool = False


class BackupValidationRequest(SQLModel):
    file_path: str = Field(min_length=1, max_length=1000)


class BackupValidationSummary(SQLModel):
    valid: bool
    file_path: str
    backup_type: str | None = None
    manifest: dict = Field(default_factory=dict)
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    included_files: list[str] = Field(default_factory=list)


class BackupCleanupRequest(SQLModel):
    retention_days: int | None = Field(default=None, ge=1, le=3650)
    max_backup_count: int | None = Field(default=None, ge=1, le=10000)


class BackupCleanupResult(SQLModel):
    deleted_count: int = 0
    deleted_files: list[str] = Field(default_factory=list)
    skipped_files: list[str] = Field(default_factory=list)


class SystemHealthDetail(SQLModel):
    database_reachable: bool
    backup_folder_exists: bool
    backup_folder: str
    last_successful_backup: BackupRunRead | None = None
    failed_backup_count: int = 0
    restore_status: str | None = None
    migration_status: str | None = None
    finance_watcher_status: dict | None = None
    reminder_scheduler_status: dict | None = None
    google_calendar_status: dict | None = None
    open_critical_review_items: int = 0
    failed_imports: int = 0
    storage_folders: list[dict] = Field(default_factory=list)
    disk_free_bytes: int | None = None
    warnings: list[str] = Field(default_factory=list)


class ProductionHealthSummary(SQLModel):
    app_status: str = "ok"
    app_env: str
    production_mode: bool
    database_status: str
    database_type: str
    storage_base_path: str
    storage_writable: bool
    auth_enabled: bool
    auth_required: bool
    cors_configured: bool
    scheduler_enabled: bool
    finance_watcher_enabled: bool
    google_calendar_configured: bool
    google_redirect_uri: str | None = None
    google_redirect_matches_backend: bool | None = None
    garmin_configured: bool
    backup_dir_writable: bool
    backup_folder_writable: bool
    frontend_public_url: str | None = None
    backend_public_url: str | None = None
    data_dir: str
    warnings: list[str] = Field(default_factory=list)
