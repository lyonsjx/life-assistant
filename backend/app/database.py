from collections.abc import Generator

from sqlalchemy import inspect, text
from sqlmodel import Session, SQLModel, create_engine

from .config import database_type, database_url


DATABASE_URL = database_url()

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine_options = {
    "connect_args": connect_args,
    "pool_pre_ping": not DATABASE_URL.startswith("sqlite"),
}
if not DATABASE_URL.startswith("sqlite"):
    # Do not let an overloaded request wave tie up the phone UI for half a minute
    # per connection. Planner callers have their own short retryable timeout too.
    engine_options["pool_timeout"] = 8
    engine_options["pool_recycle"] = 1800

engine = create_engine(DATABASE_URL, **engine_options)


def create_db_and_tables() -> None:
    SQLModel.metadata.create_all(engine)
    apply_lightweight_migrations()


def apply_lightweight_migrations() -> None:
    """Keep older local SQLite databases usable after small model additions."""
    if database_type() != "sqlite":
        return
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())

    migrations: dict[str, list[tuple[str, str]]] = {
        "financialaccount": [
            ("source", "VARCHAR(40) NOT NULL DEFAULT 'manual'"),
        ],
        "transactioncategory": [
            ("created_at", "DATETIME DEFAULT CURRENT_TIMESTAMP"),
            ("updated_at", "DATETIME"),
        ],
        "bill": [
            ("due_date", "DATE"),
        ],
        "transaction": [
            ("posted_date", "DATE"),
            ("currency", "VARCHAR(8) NOT NULL DEFAULT 'USD'"),
            ("source", "VARCHAR(40) NOT NULL DEFAULT 'manual'"),
            ("import_run_id", "INTEGER"),
            ("source_file_hash", "VARCHAR(128)"),
            ("source_row_hash", "VARCHAR(128)"),
            ("external_transaction_key", "VARCHAR(200)"),
            ("pending", "BOOLEAN NOT NULL DEFAULT 0"),
            ("reviewed", "BOOLEAN NOT NULL DEFAULT 1"),
        ],
        "timeblock": [
            ("source_schedule_request_id", "INTEGER"),
            ("sync_to_google_calendar", "BOOLEAN NOT NULL DEFAULT 0"),
            ("google_sync_status", "VARCHAR(40) NOT NULL DEFAULT 'not_synced'"),
            ("google_calendar_event_id", "VARCHAR(240)"),
            ("last_google_sync_at", "DATETIME"),
            ("google_sync_error", "VARCHAR(4000)"),
        ],
        "calendarintegration": [
            ("life_assistant_calendar_name", "VARCHAR(240) DEFAULT 'Life Assistant'"),
            ("busy_sync_token", "VARCHAR(2000)"),
            ("app_calendar_sync_token", "VARCHAR(2000)"),
            ("last_busy_import_at", "DATETIME"),
        ],
        "calendarsyncmapping": [
            ("error_message", "VARCHAR(4000)"),
        ],
        "financeimportrun": [
            ("review_item_id", "INTEGER"),
            ("selected_account_id", "INTEGER"),
            ("selected_account_name", "VARCHAR(160)"),
            ("final_account_id", "INTEGER"),
            ("account_resolution_status", "VARCHAR(60) NOT NULL DEFAULT 'unresolved'"),
        ],
        "importedtransactionraw": [
            ("selected_account_id", "INTEGER"),
            ("final_account_id", "INTEGER"),
        ],
        "shoppingtrip": [
            ("schedule_request_id", "INTEGER"),
        ],
        "mealprepsession": [
            ("schedule_request_id", "INTEGER"),
        ],
        "recipeimportrun": [
            ("review_item_id", "INTEGER"),
        ],
        "recipe": [
            ("canonical_url", "VARCHAR(1000)"),
            ("source_domain", "VARCHAR(240)"),
            ("source_import_run_id", "INTEGER"),
            ("user_status", "VARCHAR(40) NOT NULL DEFAULT 'imported'"),
            ("times_planned", "INTEGER NOT NULL DEFAULT 0"),
            ("times_made", "INTEGER NOT NULL DEFAULT 0"),
            ("times_skipped", "INTEGER NOT NULL DEFAULT 0"),
            ("last_planned_at", "DATETIME"),
            ("last_made_at", "DATETIME"),
            ("last_skipped_at", "DATETIME"),
            ("average_overall_rating", "FLOAT"),
            ("average_taste_rating", "FLOAT"),
            ("average_ease_rating", "FLOAT"),
            ("average_satiety_rating", "FLOAT"),
            ("average_meal_prep_rating", "FLOAT"),
            ("average_cost_rating", "FLOAT"),
            ("would_make_again_score", "FLOAT"),
            ("recommendation_score", "FLOAT NOT NULL DEFAULT 0"),
            ("do_not_suggest", "BOOLEAN NOT NULL DEFAULT 0"),
            ("needs_modification", "BOOLEAN NOT NULL DEFAULT 0"),
            ("user_notes", "VARCHAR(4000)"),
            ("imported_at", "DATETIME"),
        ],
        "mealplanentry": [
            ("feedback_id", "INTEGER"),
            ("was_made", "BOOLEAN NOT NULL DEFAULT 0"),
            ("was_skipped", "BOOLEAN NOT NULL DEFAULT 0"),
            ("made_at", "DATETIME"),
            ("skipped_at", "DATETIME"),
        ],
        "homephotoassessment": [
            ("review_item_id", "INTEGER"),
        ],
        "cleaningjob": [
            ("schedule_request_id", "INTEGER"),
            ("planner_time_block_id", "INTEGER"),
        ],
        "cleaningjobchunk": [
            ("schedule_request_id", "INTEGER"),
        ],
        "houseworksession": [
            ("schedule_request_id", "INTEGER"),
        ],
        "weeklyreview": [
            ("week_start_date", "DATE"),
            ("week_end_date", "DATE"),
            ("status", "VARCHAR(40) NOT NULL DEFAULT 'draft'"),
            ("summary", "VARCHAR(4000)"),
            ("wins", "VARCHAR(4000)"),
            ("blockers", "VARCHAR(4000)"),
            ("too_heavy_categories", "VARCHAR(1000)"),
            ("needs_more_structure", "VARCHAR(1000)"),
            ("needs_less_structure", "VARCHAR(1000)"),
            ("next_week_focus", "VARCHAR(2000)"),
            ("completed_at", "DATETIME"),
            ("updated_at", "DATETIME"),
        ],
        "backuprun": [
            ("file_size_bytes", "INTEGER"),
            ("checksum_sha256", "VARCHAR(128)"),
            ("included_database", "BOOLEAN NOT NULL DEFAULT 0"),
            ("included_files", "BOOLEAN NOT NULL DEFAULT 0"),
            ("included_settings", "BOOLEAN NOT NULL DEFAULT 0"),
            ("created_at", "DATETIME DEFAULT CURRENT_TIMESTAMP"),
            ("updated_at", "DATETIME"),
        ],
        "runlog": [
            ("garmin_activity_id", "VARCHAR(120)"),
            ("calories", "INTEGER"),
            ("cadence", "FLOAT"),
            ("elevation_gain", "FLOAT"),
            ("training_effect", "FLOAT"),
            ("vo2_max", "FLOAT"),
        ],
        "fitnessmetricsnapshot": [
            ("vo2_max_latest", "FLOAT"),
            ("vo2_max_previous", "FLOAT"),
            ("vo2_max_change", "FLOAT"),
            ("daily_steps_latest", "INTEGER"),
            ("weekly_steps_total", "INTEGER NOT NULL DEFAULT 0"),
            ("weekly_steps_average", "FLOAT"),
            ("step_goal_days_hit", "INTEGER NOT NULL DEFAULT 0"),
            ("average_sleep_seconds", "INTEGER"),
            ("average_resting_heart_rate", "FLOAT"),
            ("average_stress", "FLOAT"),
            ("average_body_battery_low", "FLOAT"),
            ("average_training_readiness", "FLOAT"),
            ("activities_imported_count", "INTEGER NOT NULL DEFAULT 0"),
        ],
        "garminintegration": [
            ("encrypted_password", "TEXT"),
        ],
        "fitnesssettings": [
            ("garmin_sync_window_activities_days", "INTEGER NOT NULL DEFAULT 14"),
            ("garmin_sync_window_health_days", "INTEGER NOT NULL DEFAULT 14"),
            ("garmin_sync_window_body_days", "INTEGER NOT NULL DEFAULT 30"),
            ("garmin_sync_window_vo2max_days", "INTEGER NOT NULL DEFAULT 90"),
            ("garmin_create_review_item_for_unmatched_activities", "BOOLEAN NOT NULL DEFAULT 0"),
            ("garmin_use_recovery_metrics_in_scheduling_conflicts", "BOOLEAN NOT NULL DEFAULT 1"),
            ("garmin_low_sleep_threshold_hours", "FLOAT NOT NULL DEFAULT 6"),
            ("garmin_low_readiness_threshold", "INTEGER NOT NULL DEFAULT 40"),
            ("garmin_low_body_battery_threshold", "INTEGER NOT NULL DEFAULT 30"),
            ("garmin_low_steps_warning_threshold", "INTEGER NOT NULL DEFAULT 3000"),
            ("garmin_high_steps_hard_workout_warning_threshold", "INTEGER NOT NULL DEFAULT 18000"),
            ("garmin_vo2max_review_enabled", "BOOLEAN NOT NULL DEFAULT 1"),
            ("garmin_daily_steps_review_enabled", "BOOLEAN NOT NULL DEFAULT 1"),
            ("garmin_show_raw_json", "BOOLEAN NOT NULL DEFAULT 0"),
        ],
    }

    with engine.begin() as connection:
        for table_name, columns in migrations.items():
            if table_name not in existing_tables:
                continue
            existing_columns = {column["name"] for column in inspector.get_columns(table_name)}
            quoted_table = f'"{table_name}"'
            for column_name, definition in columns:
                if column_name not in existing_columns:
                    connection.execute(text(f'ALTER TABLE {quoted_table} ADD COLUMN "{column_name}" {definition}'))


def get_session() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session
