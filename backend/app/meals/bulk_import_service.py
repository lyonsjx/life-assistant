from __future__ import annotations

import json
import time

from sqlmodel import Session, select

from ..core.audit_log import record_audit_log
from ..core.review_queue import create_review_item
from ..core.system_log import record_system_log
from ..models import Recipe, RecipeBulkImportItem, RecipeSiteCandidateUrl, RecipeSiteImportRun, utc_now
from .importer import create_recipe_from_parsed, parse_recipe_json
from .recipe_dedupe import find_recipe_duplicate_or_likely
from .recipe_discovery import add_candidate_urls, is_obvious_non_recipe_url
from .recipe_page_parser import extract_item_list_recipe_urls_from_html, parse_page_metadata, parse_recipe_page
from .robots_checker import fetch_text, normalized_url, same_domain


DEFAULT_PREVIEW_BATCH_SIZE = 5


def parse_site_import_previews(session: Session, run_id: int, *, limit: int | None = None) -> RecipeSiteImportRun:
    run = get_run(session, run_id)
    batch_limit = limit or min(run.max_pages, DEFAULT_PREVIEW_BATCH_SIZE)
    candidates = list(
        session.exec(
            select(RecipeSiteCandidateUrl)
            .where(RecipeSiteCandidateUrl.import_run_id == run.id, RecipeSiteCandidateUrl.status.in_(["discovered", "candidate"]))
            .order_by(RecipeSiteCandidateUrl.id)
            .limit(batch_limit)
        ).all()
    )
    run.status = "importing"
    run.updated_at = utc_now()
    session.add(run)
    session.commit()
    failures = 0
    recipe_count = 0
    for candidate in candidates:
        if failures >= 20:
            record_system_log(session, level="warning", module="meals", message="Recipe preview parsing stopped after too many failures", details={"run_id": run.id})
            break
        try:
            item = parse_candidate_preview(session, run, candidate)
            if item.status in {"previewed", "duplicate"}:
                recipe_count += 1
        except Exception as exc:
            failures += 1
            candidate.status = "failed"
            candidate.error_message = str(exc)
            candidate.updated_at = utc_now()
            run.recipes_failed += 1
            session.add(candidate)
            session.add(run)
            session.commit()
        if run.crawl_delay_seconds > 0:
            time.sleep(run.crawl_delay_seconds)
    if failures >= 20:
        review = create_review_item(
            session,
            source_module="meals",
            source_object_type="recipe_site_import_run",
            source_object_id=run.id,
            title=f"Recipe site import has many failed previews: {run.normalized_domain}",
            description="Preview parsing stopped after too many failures. The site may block automated access or lack recipe metadata.",
            severity="warning",
            action_url="/meals/imports",
        )
        run.review_item_id = review.id
    run.recipe_urls_found = len(list(session.exec(select(RecipeSiteCandidateUrl).where(RecipeSiteCandidateUrl.import_run_id == run.id, RecipeSiteCandidateUrl.status.in_(["parsed_recipe", "skipped_duplicate_url"]))).all()))
    run.non_recipe_urls_found = len(list(session.exec(select(RecipeSiteCandidateUrl).where(RecipeSiteCandidateUrl.import_run_id == run.id, RecipeSiteCandidateUrl.status == "not_recipe")).all()))
    run.status = "discovered"
    run.updated_at = utc_now()
    session.add(run)
    session.commit()
    session.refresh(run)
    return run


def parse_candidate_preview(session: Session, run: RecipeSiteImportRun, candidate: RecipeSiteCandidateUrl) -> RecipeBulkImportItem:
    existing_item = session.exec(select(RecipeBulkImportItem).where(RecipeBulkImportItem.candidate_url_id == candidate.id)).first()
    if existing_item is not None and existing_item.status in {"previewed", "duplicate", "imported", "selected"}:
        return existing_item
    html, final_url, _ = fetch_text(candidate.url, timeout=15)
    metadata = parse_page_metadata(html, final_url)
    parsed, raw_json = parse_recipe_page(html, candidate.url, final_url)
    candidate.title = metadata.get("title") if isinstance(metadata.get("title"), str) else candidate.title
    candidate.canonical_url = parsed.get("canonical_url") if parsed else (metadata.get("canonical_url") if isinstance(metadata.get("canonical_url"), str) else None)
    if parsed is None or raw_json is None:
        aggregate_urls: list[str] = []
        for url in extract_item_list_recipe_urls_from_html(html, final_url):
            try:
                normalized = normalized_url(url)
            except ValueError:
                continue
            if same_domain(normalized, run.normalized_domain) and not is_obvious_non_recipe_url(normalized):
                aggregate_urls.append(normalized)
        if aggregate_urls:
            added = add_candidate_urls(session, run, [(url, "item_list") for url in aggregate_urls])
            candidate.status = "aggregate"
            candidate.error_message = f"Aggregate recipe list page; queued {added} linked recipe URL{'' if added == 1 else 's'}."
            candidate.updated_at = utc_now()
            run.candidate_urls_found = len(list(session.exec(select(RecipeSiteCandidateUrl).where(RecipeSiteCandidateUrl.import_run_id == run.id)).all()))
            session.add(candidate)
            session.add(run)
            session.commit()
            item = existing_item or RecipeBulkImportItem(import_run_id=run.id, candidate_url_id=candidate.id)
            item.status = "excluded"
            item.error_message = candidate.error_message
            item.updated_at = utc_now()
            session.add(item)
            session.commit()
            session.refresh(item)
            return item
        candidate.status = "not_recipe"
        candidate.error_message = "No schema.org Recipe JSON-LD metadata found."
        candidate.updated_at = utc_now()
        session.add(candidate)
        session.commit()
        item = existing_item or RecipeBulkImportItem(import_run_id=run.id, candidate_url_id=candidate.id)
        item.status = "failed"
        item.error_message = candidate.error_message
        item.updated_at = utc_now()
        session.add(item)
        session.commit()
        session.refresh(item)
        return item

    candidate.status = "parsed_recipe"
    candidate.recipe_title = parsed["title"]
    candidate.confidence_score = parsed["confidence_score"]
    candidate.parser_name = "json_ld_recipe"
    candidate.updated_at = utc_now()
    duplicate = find_recipe_duplicate_or_likely(
        session,
        source_url=parsed.get("source_url"),
        canonical_url=parsed.get("canonical_url"),
        title=parsed.get("title"),
        source_domain=parsed.get("source_domain") or run.normalized_domain,
    )
    item = existing_item or RecipeBulkImportItem(import_run_id=run.id, candidate_url_id=candidate.id)
    missing_ingredients = not parsed.get("ingredients")
    item.status = "duplicate" if duplicate else "needs_review" if missing_ingredients else "previewed"
    item.recipe_id = duplicate.id if duplicate else None
    item.parsed_title = parsed["title"]
    item.parsed_servings = parsed.get("servings")
    item.parsed_time_minutes = parsed.get("total_minutes") or parsed.get("cook_minutes") or parsed.get("prep_minutes")
    item.parsed_image_url = parsed.get("image_url")
    item.parsed_ingredients_json = json.dumps(parsed.get("ingredients", []))
    item.parsed_instructions_json = json.dumps(parsed.get("instructions", []))
    item.parsed_nutrition_json = json.dumps(parsed.get("nutrition", {}))
    item.raw_metadata_json = json.dumps(raw_json, sort_keys=True)
    item.error_message = "Duplicate recipe already exists." if duplicate else "Recipe metadata did not include ingredients." if missing_ingredients else None
    item.updated_at = utc_now()
    if duplicate:
        candidate.status = "skipped_duplicate_url"
        run.recipes_skipped_duplicate += 1
    session.add(candidate)
    session.add(item)
    session.add(run)
    session.commit()
    session.refresh(item)
    if missing_ingredients and item.id is not None:
        create_review_item(
            session,
            source_module="meals",
            source_object_type="recipe_bulk_import_item",
            source_object_id=item.id,
            title=f"Imported recipe needs ingredients: {item.parsed_title or candidate.url}",
            description="The recipe page had structured recipe data, but no ingredient rows were found.",
            severity="warning",
            action_url="/meals/imports",
        )
    return item


def import_selected_recipes(session: Session, run_id: int, *, candidate_ids: list[int] | None = None, item_ids: list[int] | None = None) -> list[RecipeBulkImportItem]:
    run = get_run(session, run_id)
    selected_items = resolve_selected_items(session, run, candidate_ids or [], item_ids or [])
    imported: list[RecipeBulkImportItem] = []
    for item in selected_items:
        if item.status == "imported":
            imported.append(item)
            continue
        if item.status == "duplicate":
            imported.append(item)
            continue
        candidate = session.get(RecipeSiteCandidateUrl, item.candidate_url_id) if item.candidate_url_id else None
        if candidate is None or not item.raw_metadata_json:
            item.status = "failed"
            item.error_message = "Preview metadata is missing. Parse previews before importing."
            run.recipes_failed += 1
            session.add(item)
            continue
        try:
            raw_json = json.loads(item.raw_metadata_json)
            parsed = parse_recipe_json(raw_json, candidate.url)
            if candidate.canonical_url:
                parsed["canonical_url"] = candidate.canonical_url
            parsed["source_domain"] = run.normalized_domain
            duplicate = find_recipe_duplicate_or_likely(session, source_url=parsed.get("source_url"), canonical_url=parsed.get("canonical_url"), title=parsed.get("title"), source_domain=run.normalized_domain)
            if duplicate:
                item.status = "duplicate"
                item.recipe_id = duplicate.id
                run.recipes_skipped_duplicate += 1
            else:
                recipe = create_recipe_from_parsed(session, parsed, source_type="site_import")
                recipe.source_import_run_id = run.id
                recipe.source_domain = run.normalized_domain
                recipe.user_status = "candidate"
                recipe.imported_at = utc_now()
                recipe.recommendation_score = 0
                recipe.updated_at = utc_now()
                session.add(recipe)
                session.commit()
                session.refresh(recipe)
                item.recipe_id = recipe.id
                item.status = "imported"
                candidate.status = "imported"
                candidate.updated_at = utc_now()
                run.recipes_imported += 1
                record_audit_log(session, actor="user", module="meals", action="import_site_recipe", object_type="recipe", object_id=recipe.id, after={"run_id": run.id, "source_url": recipe.source_url, "title": recipe.title})
            item.updated_at = utc_now()
            session.add(item)
            if candidate:
                session.add(candidate)
        except Exception as exc:
            item.status = "failed"
            item.error_message = str(exc)
            run.recipes_failed += 1
            session.add(item)
            record_system_log(session, level="error", module="meals", message="Recipe bulk import item failed", details={"run_id": run.id, "item_id": item.id, "error": str(exc)})
        imported.append(item)
    run.status = "imported" if run.recipes_imported > 0 else "needs_review"
    run.finished_at = utc_now()
    run.updated_at = utc_now()
    session.add(run)
    session.commit()
    session.refresh(run)
    if run.status == "needs_review":
        review = create_review_item(
            session,
            source_module="meals",
            source_object_type="recipe_site_import_run",
            source_object_id=run.id,
            title=f"Recipe site import needs review: {run.normalized_domain}",
            description="No selected recipes were imported. Check duplicates, failed previews, or import selections.",
            severity="info",
            action_url="/meals/imports",
        )
        run.review_item_id = review.id
        session.add(run)
        session.commit()
    return imported


def resolve_selected_items(session: Session, run: RecipeSiteImportRun, candidate_ids: list[int], item_ids: list[int]) -> list[RecipeBulkImportItem]:
    items: list[RecipeBulkImportItem] = []
    if item_ids:
        items.extend(session.exec(select(RecipeBulkImportItem).where(RecipeBulkImportItem.import_run_id == run.id, RecipeBulkImportItem.id.in_(item_ids))).all())
    for candidate_id in candidate_ids:
        candidate = session.get(RecipeSiteCandidateUrl, candidate_id)
        if candidate is None or candidate.import_run_id != run.id:
            continue
        item = session.exec(select(RecipeBulkImportItem).where(RecipeBulkImportItem.candidate_url_id == candidate.id)).first()
        if item is None or item.status == "failed":
            item = parse_candidate_preview(session, run, candidate)
        items.append(item)
    deduped: dict[int, RecipeBulkImportItem] = {}
    for item in items:
        if item.id is not None:
            deduped[item.id] = item
    for item in deduped.values():
        if item.status == "previewed":
            item.status = "selected"
            item.updated_at = utc_now()
            session.add(item)
    session.commit()
    return list(deduped.values())


def get_run(session: Session, run_id: int) -> RecipeSiteImportRun:
    run = session.get(RecipeSiteImportRun, run_id)
    if run is None:
        raise ValueError("Recipe site import run not found.")
    return run
