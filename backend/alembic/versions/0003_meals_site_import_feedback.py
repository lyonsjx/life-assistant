"""Add meals site imports, feedback, and recommendations.

Revision ID: 0003_meals_site_feedback
Revises: 0002_finance_account_resolution
Create Date: 2026-05-13
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "0003_meals_site_feedback"
down_revision = "0002_finance_account_resolution"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = inspect(op.get_bind())
    existing_tables = set(inspector.get_table_names())
    recipe_columns = {column["name"] for column in inspector.get_columns("recipe")} if "recipe" in existing_tables else set()
    meal_entry_columns = {column["name"] for column in inspector.get_columns("mealplanentry")} if "mealplanentry" in existing_tables else set()
    if {"recipesiteimportrun", "recipesitecandidateurl", "recipebulkimportitem", "recipefeedback", "reciperecommendationrun", "reciperecommendation"}.issubset(existing_tables) and {
        "canonical_url",
        "source_domain",
        "recommendation_score",
    }.issubset(recipe_columns) and {"feedback_id", "was_made", "was_skipped"}.issubset(meal_entry_columns):
        return

    op.add_column("recipe", sa.Column("canonical_url", sa.String(length=1000), nullable=True))
    op.add_column("recipe", sa.Column("source_domain", sa.String(length=240), nullable=True))
    op.add_column("recipe", sa.Column("source_import_run_id", sa.Integer(), nullable=True))
    op.add_column("recipe", sa.Column("user_status", sa.String(length=40), nullable=False, server_default="imported"))
    op.add_column("recipe", sa.Column("times_planned", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("recipe", sa.Column("times_made", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("recipe", sa.Column("times_skipped", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("recipe", sa.Column("last_planned_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("recipe", sa.Column("last_made_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("recipe", sa.Column("last_skipped_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("recipe", sa.Column("average_overall_rating", sa.Float(), nullable=True))
    op.add_column("recipe", sa.Column("average_taste_rating", sa.Float(), nullable=True))
    op.add_column("recipe", sa.Column("average_ease_rating", sa.Float(), nullable=True))
    op.add_column("recipe", sa.Column("average_satiety_rating", sa.Float(), nullable=True))
    op.add_column("recipe", sa.Column("average_meal_prep_rating", sa.Float(), nullable=True))
    op.add_column("recipe", sa.Column("average_cost_rating", sa.Float(), nullable=True))
    op.add_column("recipe", sa.Column("would_make_again_score", sa.Float(), nullable=True))
    op.add_column("recipe", sa.Column("recommendation_score", sa.Float(), nullable=False, server_default="0"))
    op.add_column("recipe", sa.Column("do_not_suggest", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("recipe", sa.Column("needs_modification", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("recipe", sa.Column("user_notes", sa.String(length=4000), nullable=True))
    op.add_column("recipe", sa.Column("imported_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_recipe_source_domain", "recipe", ["source_domain"])
    op.create_index("ix_recipe_user_status", "recipe", ["user_status"])

    op.add_column("mealplanentry", sa.Column("feedback_id", sa.Integer(), nullable=True))
    op.add_column("mealplanentry", sa.Column("was_made", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("mealplanentry", sa.Column("was_skipped", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("mealplanentry", sa.Column("made_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("mealplanentry", sa.Column("skipped_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "recipesiteimportrun",
        sa.Column("source_url", sa.String(length=1000), nullable=False),
        sa.Column("normalized_domain", sa.String(length=240), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False, server_default="pending"),
        sa.Column("discovery_method", sa.String(length=60), nullable=False, server_default="sitemap"),
        sa.Column("robots_checked", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("robots_allowed", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("sitemap_urls_found", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("candidate_urls_found", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("recipe_urls_found", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("recipes_imported", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("recipes_skipped_duplicate", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("recipes_failed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_pages", sa.Integer(), nullable=False, server_default="50"),
        sa.Column("crawl_delay_seconds", sa.Float(), nullable=False, server_default="1.5"),
        sa.Column("error_message", sa.String(length=4000), nullable=True),
        sa.Column("review_item_id", sa.Integer(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["review_item_id"], ["reviewitem.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_recipesiteimportrun_normalized_domain", "recipesiteimportrun", ["normalized_domain"])
    op.create_index("ix_recipesiteimportrun_status", "recipesiteimportrun", ["status"])

    op.create_table(
        "recipesitecandidateurl",
        sa.Column("import_run_id", sa.Integer(), nullable=False),
        sa.Column("url", sa.String(length=1000), nullable=False),
        sa.Column("normalized_url", sa.String(length=1000), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False, server_default="discovered"),
        sa.Column("discovery_source", sa.String(length=60), nullable=False, server_default="sitemap"),
        sa.Column("title", sa.String(length=240), nullable=True),
        sa.Column("canonical_url", sa.String(length=1000), nullable=True),
        sa.Column("recipe_title", sa.String(length=240), nullable=True),
        sa.Column("confidence_score", sa.Float(), nullable=True),
        sa.Column("parser_name", sa.String(length=120), nullable=True),
        sa.Column("error_message", sa.String(length=4000), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["import_run_id"], ["recipesiteimportrun.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_recipesitecandidateurl_import_run_id", "recipesitecandidateurl", ["import_run_id"])
    op.create_index("ix_recipesitecandidateurl_normalized_url", "recipesitecandidateurl", ["normalized_url"])
    op.create_index("ix_recipesitecandidateurl_status", "recipesitecandidateurl", ["status"])

    op.create_table(
        "recipebulkimportitem",
        sa.Column("import_run_id", sa.Integer(), nullable=False),
        sa.Column("candidate_url_id", sa.Integer(), nullable=True),
        sa.Column("recipe_id", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=40), nullable=False, server_default="pending"),
        sa.Column("parsed_title", sa.String(length=240), nullable=True),
        sa.Column("parsed_servings", sa.Float(), nullable=True),
        sa.Column("parsed_time_minutes", sa.Integer(), nullable=True),
        sa.Column("parsed_image_url", sa.String(length=1000), nullable=True),
        sa.Column("parsed_ingredients_json", sa.Text(), nullable=True),
        sa.Column("parsed_instructions_json", sa.Text(), nullable=True),
        sa.Column("parsed_nutrition_json", sa.Text(), nullable=True),
        sa.Column("raw_metadata_json", sa.Text(), nullable=True),
        sa.Column("error_message", sa.String(length=4000), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["candidate_url_id"], ["recipesitecandidateurl.id"]),
        sa.ForeignKeyConstraint(["import_run_id"], ["recipesiteimportrun.id"]),
        sa.ForeignKeyConstraint(["recipe_id"], ["recipe.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_recipebulkimportitem_candidate_url_id", "recipebulkimportitem", ["candidate_url_id"])
    op.create_index("ix_recipebulkimportitem_import_run_id", "recipebulkimportitem", ["import_run_id"])
    op.create_index("ix_recipebulkimportitem_status", "recipebulkimportitem", ["status"])

    op.create_table(
        "recipefeedback",
        sa.Column("recipe_id", sa.Integer(), nullable=False),
        sa.Column("meal_plan_entry_id", sa.Integer(), nullable=True),
        sa.Column("date_made", sa.Date(), nullable=True),
        sa.Column("overall_rating", sa.Integer(), nullable=True),
        sa.Column("taste_rating", sa.Integer(), nullable=True),
        sa.Column("ease_rating", sa.Integer(), nullable=True),
        sa.Column("satiety_rating", sa.Integer(), nullable=True),
        sa.Column("meal_prep_rating", sa.Integer(), nullable=True),
        sa.Column("cost_rating", sa.Integer(), nullable=True),
        sa.Column("would_make_again", sa.String(length=20), nullable=True),
        sa.Column("good_leftovers", sa.Boolean(), nullable=True),
        sa.Column("too_much_effort", sa.Boolean(), nullable=True),
        sa.Column("would_modify", sa.Boolean(), nullable=True),
        sa.Column("modification_notes", sa.String(length=2000), nullable=True),
        sa.Column("notes", sa.String(length=3000), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["meal_plan_entry_id"], ["mealplanentry.id"]),
        sa.ForeignKeyConstraint(["recipe_id"], ["recipe.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_recipefeedback_meal_plan_entry_id", "recipefeedback", ["meal_plan_entry_id"])
    op.create_index("ix_recipefeedback_recipe_id", "recipefeedback", ["recipe_id"])

    op.create_table(
        "reciperecommendationrun",
        sa.Column("week_start_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=40), nullable=False, server_default="pending"),
        sa.Column("candidate_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("recommended_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("filters_json", sa.Text(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "reciperecommendation",
        sa.Column("recommendation_run_id", sa.Integer(), nullable=False),
        sa.Column("recipe_id", sa.Integer(), nullable=False),
        sa.Column("meal_type", sa.String(length=40), nullable=True),
        sa.Column("recommendation_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("reason_json", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=40), nullable=False, server_default="suggested"),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["recipe_id"], ["recipe.id"]),
        sa.ForeignKeyConstraint(["recommendation_run_id"], ["reciperecommendationrun.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_reciperecommendation_recipe_id", "reciperecommendation", ["recipe_id"])
    op.create_index("ix_reciperecommendation_recommendation_run_id", "reciperecommendation", ["recommendation_run_id"])


def downgrade() -> None:
    op.drop_index("ix_reciperecommendation_recommendation_run_id", table_name="reciperecommendation")
    op.drop_index("ix_reciperecommendation_recipe_id", table_name="reciperecommendation")
    op.drop_table("reciperecommendation")
    op.drop_table("reciperecommendationrun")
    op.drop_index("ix_recipefeedback_recipe_id", table_name="recipefeedback")
    op.drop_index("ix_recipefeedback_meal_plan_entry_id", table_name="recipefeedback")
    op.drop_table("recipefeedback")
    op.drop_index("ix_recipebulkimportitem_status", table_name="recipebulkimportitem")
    op.drop_index("ix_recipebulkimportitem_import_run_id", table_name="recipebulkimportitem")
    op.drop_index("ix_recipebulkimportitem_candidate_url_id", table_name="recipebulkimportitem")
    op.drop_table("recipebulkimportitem")
    op.drop_index("ix_recipesitecandidateurl_status", table_name="recipesitecandidateurl")
    op.drop_index("ix_recipesitecandidateurl_normalized_url", table_name="recipesitecandidateurl")
    op.drop_index("ix_recipesitecandidateurl_import_run_id", table_name="recipesitecandidateurl")
    op.drop_table("recipesitecandidateurl")
    op.drop_index("ix_recipesiteimportrun_status", table_name="recipesiteimportrun")
    op.drop_index("ix_recipesiteimportrun_normalized_domain", table_name="recipesiteimportrun")
    op.drop_table("recipesiteimportrun")

    for column in ["skipped_at", "made_at", "was_skipped", "was_made", "feedback_id"]:
        op.drop_column("mealplanentry", column)

    op.drop_index("ix_recipe_user_status", table_name="recipe")
    op.drop_index("ix_recipe_source_domain", table_name="recipe")
    for column in [
        "imported_at",
        "user_notes",
        "needs_modification",
        "do_not_suggest",
        "recommendation_score",
        "would_make_again_score",
        "average_cost_rating",
        "average_meal_prep_rating",
        "average_satiety_rating",
        "average_ease_rating",
        "average_taste_rating",
        "average_overall_rating",
        "last_skipped_at",
        "last_made_at",
        "last_planned_at",
        "times_skipped",
        "times_made",
        "times_planned",
        "user_status",
        "source_import_run_id",
        "source_domain",
        "canonical_url",
    ]:
        op.drop_column("recipe", column)
