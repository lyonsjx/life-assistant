from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import httpx
from sqlmodel import Session, select

from ..core.audit_log import record_audit_log
from ..core.review_queue import create_review_item, dismiss_review_item, resolve_review_item
from ..core.system_log import record_system_log
from ..models import (
    Recipe,
    RecipeImportRaw,
    RecipeImportRun,
    RecipeIngredient,
    RecipeInstruction,
    RecipeTag,
    RecipeTagLink,
    ReviewItem,
    utc_now,
)
from .article_recipe_parser import article_recipe_to_schema, parse_article_recipe
from .meal_type_classifier import infer_meal_type
from .normalization import parse_ingredient_line
from .recipe_dedupe import find_recipe_duplicate_or_likely, record_possible_duplicate_recipe
from .robots_checker import blocked_access_message, block_private_target, fetch_headers


LOGGER = logging.getLogger(__name__)
BROWSER_RETRY_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Safari/605.1.15"
)


@dataclass
class RecipeListicleOption:
    title: str
    url: str
    image: str | None = None


@dataclass
class RecipeListicleImportResult:
    listicle: bool
    options: list[RecipeListicleOption]


class JsonLdParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._in_json_ld = False
        self._buffer: list[str] = []
        self.scripts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "script":
            return
        attrs_dict = {key.lower(): value or "" for key, value in attrs}
        script_type = attrs_dict.get("type", "").lower()
        if "ld+json" in script_type:
            self._in_json_ld = True
            self._buffer = []

    def handle_data(self, data: str) -> None:
        if self._in_json_ld:
            self._buffer.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "script" and self._in_json_ld:
            self.scripts.append("".join(self._buffer).strip())
            self._in_json_ld = False
            self._buffer = []


def fetch_url(url: str) -> tuple[str, str]:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("Only http and https recipe URLs can be imported.")
    block_private_target(url)
    headers = fetch_headers(url)
    response = httpx.get(
        url,
        follow_redirects=True,
        timeout=15,
        headers=headers,
    )
    if response.status_code in {403, 429}:
        LOGGER.info("Retrying recipe URL fetch with browser headers after HTTP %s: %s", response.status_code, url)
        retry_headers = {**headers, "User-Agent": BROWSER_RETRY_USER_AGENT}
        response = httpx.get(
            url,
            follow_redirects=True,
            timeout=15,
            headers=retry_headers,
        )
    if response.status_code in {401, 402, 403, 429, 451}:
        raise RuntimeError(blocked_access_message(url, response.status_code))
    response.raise_for_status()
    content_type = response.headers.get("content-type", "")
    if "text/html" not in content_type and "application/xhtml" not in content_type and not response.text.lstrip().startswith("<"):
        raise RuntimeError("Recipe importer expects a public HTML page with JSON-LD metadata.")
    return response.text, str(response.url)


def import_recipe_url_or_listicle(session: Session, url: str) -> RecipeImportRun | RecipeListicleImportResult:
    try:
        html, final_url = fetch_url(url)
    except Exception as exc:
        return record_failed_recipe_import(session, url, exc)
    listicle = detect_recipe_listicle(html, final_url)
    if listicle is not None:
        return listicle
    return import_recipe_html(session, url, html, final_url)


def import_recipe_url(session: Session, url: str) -> RecipeImportRun:
    result = import_recipe_url_or_listicle(session, url)
    if isinstance(result, RecipeListicleImportResult):
        return record_failed_recipe_import(
            session,
            url,
            RuntimeError("This page lists multiple recipes. Pick an individual recipe from the listicle options and import that URL."),
        )
    return result


def create_recipe_import_run(session: Session, url: str) -> RecipeImportRun:
    run = RecipeImportRun(source_url=url, status="processing", parser_name="json_ld_recipe")
    session.add(run)
    session.commit()
    session.refresh(run)
    return run


def import_recipe_html(session: Session, url: str, html: str, final_url: str) -> RecipeImportRun:
    run = create_recipe_import_run(session, url)
    try:
        parser_name = "json_ld_recipe"
        recipe_json = extract_recipe_metadata(html, final_url)
        if recipe_json is None:
            article_result = parse_article_recipe(html, final_url)
            if article_result is None:
                recipe_json = extract_regex_article_recipe_schema(html, final_url)
                if recipe_json is None:
                    raise RuntimeError("No schema.org Recipe JSON-LD, supported recipe microdata, or recognizable article recipe sections found.")
            else:
                recipe_json = article_recipe_to_schema(article_result, final_url)
            parser_name = str(recipe_json.get("_life_assistant_parser") or "article_heuristic")
        parsed = parse_recipe_json(recipe_json, final_url)
        run.source_url = final_url
        run.parser_name = parser_name
        run.detected_site_name = parsed["source_site_name"]
        run.extracted_title = parsed["title"]
        run.raw_metadata_json = json.dumps(recipe_json, sort_keys=True)

        raw = RecipeImportRaw(
            import_run_id=run.id,
            raw_json=json.dumps(recipe_json, sort_keys=True),
            raw_text=parsed["title"],
            parsed_title=parsed["title"],
            parsed_servings=parsed["servings"],
            parsed_ingredients_json=json.dumps(parsed["ingredients"]),
            parsed_instructions_json=json.dumps(parsed["instructions"]),
            parsed_nutrition_json=json.dumps(parsed["nutrition"]),
            status="parsed",
        )
        session.add(raw)

        if parsed["confidence_score"] >= 0.75:
            recipe = create_recipe_from_parsed(session, parsed, source_type="url_import")
            run.recipe_id = recipe.id
            run.status = "imported"
            raw.status = "imported"
        else:
            run.status = "needs_review"
            raw.status = "needs_review"
        run.updated_at = utc_now()
        session.add(run)
        session.commit()
        session.refresh(run)
        if run.status == "needs_review":
            try:
                review = create_review_item(
                    session,
                    source_module="meals",
                    source_object_type="recipe_import_run",
                    source_object_id=run.id,
                    title=f"Recipe import needs review: {run.extracted_title or run.source_url}",
                    description=(
                        "The recipe importer found article-style recipe sections, but needs review before creating a recipe."
                        if run.parser_name == "article_heuristic"
                        else "The recipe importer found structured data but needs review before creating a recipe."
                    ),
                    severity="warning",
                    action_url="/meals/imports",
                )
                run.review_item_id = review.id
                session.add(run)
                session.commit()
                session.refresh(run)
            except Exception:
                pass
        if run.status == "imported":
            record_audit_log(
                session,
                actor="system",
                module="meals",
                action="import_recipe",
                object_type="recipe",
                object_id=run.recipe_id,
                after={"import_run_id": run.id, "source_url": run.source_url, "title": run.extracted_title},
            )
        return run
    except Exception as exc:
        return mark_recipe_import_failed(session, run, exc)


def record_failed_recipe_import(session: Session, url: str, exc: Exception) -> RecipeImportRun:
    run = create_recipe_import_run(session, url)
    return mark_recipe_import_failed(session, run, exc)


def mark_recipe_import_failed(session: Session, run: RecipeImportRun, exc: Exception) -> RecipeImportRun:
    run.status = "failed"
    run.error_message = str(exc)
    run.updated_at = utc_now()
    session.add(run)
    session.commit()
    session.refresh(run)
    try:
        record_system_log(
            session,
            level="error",
            module="meals",
            message="Recipe import failed",
            details={"run_id": run.id, "source_url": run.source_url, "error": run.error_message},
        )
    except Exception:
        pass
    try:
        review = create_review_item(
            session,
            source_module="meals",
            source_object_type="recipe_import_run",
            source_object_id=run.id,
            title=f"Recipe import failed: {run.source_url}",
            description=run.error_message or "Recipe import failed and needs review.",
            severity="warning",
            action_url="/meals/imports",
        )
        run.review_item_id = review.id
        session.add(run)
        session.commit()
        session.refresh(run)
    except Exception:
        pass
    return run


def approve_recipe_import(session: Session, run_id: int) -> Recipe:
    run = session.get(RecipeImportRun, run_id)
    if run is None:
        raise ValueError("Recipe import run not found.")
    raw = session.exec(select(RecipeImportRaw).where(RecipeImportRaw.import_run_id == run_id)).first()
    if raw is None or not raw.raw_json:
        raise ValueError("No parsed recipe metadata is available to approve.")
    parsed = parse_recipe_json(json.loads(raw.raw_json), run.source_url)
    recipe = create_recipe_from_parsed(session, parsed, source_type="url_import")
    run.recipe_id = recipe.id
    run.status = "imported"
    run.updated_at = utc_now()
    raw.status = "imported"
    raw.updated_at = utc_now()
    session.add(run)
    session.add(raw)
    session.commit()
    session.refresh(recipe)
    if run.review_item_id is not None:
        review = session.get(ReviewItem, run.review_item_id)
        if review is not None and review.status == "open":
            resolve_review_item(session, review)
    record_audit_log(
        session,
        actor="user",
        module="meals",
        action="approve_recipe_import",
        object_type="recipe_import_run",
        object_id=run.id,
        after={"recipe_id": recipe.id, "source_url": run.source_url},
    )
    return recipe


def reject_recipe_import(session: Session, run_id: int) -> RecipeImportRun:
    run = session.get(RecipeImportRun, run_id)
    if run is None:
        raise ValueError("Recipe import run not found.")
    run.status = "failed"
    run.error_message = "Rejected during review."
    run.updated_at = utc_now()
    raw = session.exec(select(RecipeImportRaw).where(RecipeImportRaw.import_run_id == run_id)).first()
    if raw is not None:
        raw.status = "failed"
        raw.error_message = "Rejected during review."
        raw.updated_at = utc_now()
        session.add(raw)
    session.add(run)
    session.commit()
    session.refresh(run)
    if run.review_item_id is not None:
        review = session.get(ReviewItem, run.review_item_id)
        if review is not None and review.status == "open":
            dismiss_review_item(session, review)
    record_audit_log(
        session,
        actor="user",
        module="meals",
        action="reject_recipe_import",
        object_type="recipe_import_run",
        object_id=run.id,
        after={"source_url": run.source_url, "status": run.status},
    )
    return run


def extract_recipe_json_ld(html: str, source_url: str | None = None) -> dict | None:
    return extract_recipe_metadata(html, source_url)


def extract_recipe_metadata(html: str, source_url: str | None = None) -> dict | None:
    parser = JsonLdParser()
    parser.feed(html)
    candidates: list[dict] = []
    for script in parser.scripts:
        try:
            loaded = json.loads(script)
        except json.JSONDecodeError:
            continue
        candidates.extend(find_recipe_objects(loaded))
    if candidates:
        recipe = choose_recipe_candidate(candidates, source_url)
        if recipe is not None:
            return recipe
    return extract_microdata_recipe(html, source_url)


def extract_recipe_json_ld_candidates(html: str) -> list[dict]:
    parser = JsonLdParser()
    parser.feed(html)
    candidates: list[dict] = []
    for script in parser.scripts:
        try:
            loaded = json.loads(script)
        except json.JSONDecodeError:
            continue
        candidates.extend(find_recipe_objects(loaded))
    return candidates


def find_recipe_object(value) -> dict | None:  # type: ignore[no-untyped-def]
    objects = find_recipe_objects(value)
    return objects[0] if objects else None


def find_recipe_objects(value) -> list[dict]:  # type: ignore[no-untyped-def]
    recipes: list[dict] = []
    if isinstance(value, list):
        for item in value:
            recipes.extend(find_recipe_objects(item))
    if isinstance(value, dict):
        recipe_type = value.get("@type")
        if isinstance(recipe_type, list):
            is_recipe = any(str(item).lower() == "recipe" for item in recipe_type)
        else:
            is_recipe = str(recipe_type).lower() == "recipe"
        if is_recipe:
            recipes.append(value)
        for nested_key in ("@graph", "mainEntity", "mainEntityOfPage", "itemListElement", "about", "hasPart"):
            nested = value.get(nested_key)
            if nested:
                recipes.extend(find_recipe_objects(nested))
    return recipes


def choose_recipe_candidate(candidates: list[dict], source_url: str | None = None) -> dict | None:
    if not source_url or len(candidates) == 1:
        if not source_url:
            return candidates[0]
        explicit_urls = candidate_urls(candidates[0])
        if not explicit_urls:
            return candidates[0]
    source = normalize_url_for_match(source_url)
    source_path = urlparse(source).path.strip("/")
    source_slug = re.sub(r"[^a-z0-9]+", "-", source_path.lower()).strip("-")

    def score(candidate: dict) -> tuple[int, int]:
        score_value = 0
        urls = candidate_urls(candidate)
        for candidate_url in urls:
            normalized_candidate = normalize_url_for_match(candidate_url)
            candidate_path = urlparse(normalized_candidate).path.strip("/")
            if normalized_candidate == source:
                score_value += 100
            elif candidate_path and source_path and candidate_path == source_path:
                score_value += 80
            elif candidate_path and source_path and (candidate_path in source_path or source_path in candidate_path):
                score_value += 40
        title_slug = re.sub(r"[^a-z0-9]+", "-", str(candidate.get("name") or "").lower()).strip("-")
        if title_slug and source_slug:
            title_words = {word for word in title_slug.split("-") if len(word) > 2}
            source_words = {word for word in source_slug.split("-") if len(word) > 2}
            score_value += len(title_words & source_words) * 4
        score_value += 3 if candidate.get("recipeIngredient") else 0
        score_value += 3 if candidate.get("recipeInstructions") else 0
        return score_value, len(str(candidate.get("name") or ""))

    best = max(candidates, key=score)
    best_score = score(best)[0]
    if source_path and candidate_urls(best) and best_score < 8:
        return None
    return best


def candidate_urls(candidate: dict) -> list[str]:
    urls: list[str] = []
    for key in ("url", "@id", "mainEntityOfPage"):
        value = candidate.get(key)
        if isinstance(value, str):
            urls.append(value)
        elif isinstance(value, dict):
            for nested_key in ("url", "@id"):
                nested = value.get(nested_key)
                if isinstance(nested, str):
                    urls.append(nested)
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, str):
                    urls.append(item)
                elif isinstance(item, dict):
                    nested = item.get("url") or item.get("@id")
                    if isinstance(nested, str):
                        urls.append(nested)
    return urls


def normalize_url_for_match(value: str) -> str:
    parsed = urlparse(value)
    scheme = parsed.scheme or "https"
    netloc = parsed.netloc.lower()
    path = parsed.path.rstrip("/")
    return f"{scheme}://{netloc}{path}"


class ArticleOptionParser(HTMLParser):
    def __init__(self, base_url: str) -> None:
        super().__init__()
        self.base_url = base_url
        self.article_count = 0
        self.options: list[RecipeListicleOption] = []
        self._article_depth = 0
        self._tag_stack: list[str] = []
        self._title_parts: list[str] = []
        self._fallback_parts: list[str] = []
        self._url: str | None = None
        self._image: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        normalized = tag.lower()
        attrs_dict = {key.lower(): value or "" for key, value in attrs}
        if normalized == "article":
            if self._article_depth == 0:
                self.article_count += 1
                self._tag_stack = []
                self._title_parts = []
                self._fallback_parts = []
                self._url = None
                self._image = None
            self._article_depth += 1
            return
        if self._article_depth <= 0:
            return
        self._tag_stack.append(normalized)
        if normalized == "a" and not self._url:
            href = attrs_dict.get("href")
            if href:
                self._url = urljoin(self.base_url, href)
        if normalized == "img" and not self._image:
            src = attrs_dict.get("src") or attrs_dict.get("data-src") or attrs_dict.get("data-lazy-src")
            if src:
                self._image = urljoin(self.base_url, src)

    def handle_data(self, data: str) -> None:
        if self._article_depth <= 0:
            return
        if any(tag in {"h1", "h2", "h3", "a"} for tag in self._tag_stack):
            self._title_parts.append(data)
        self._fallback_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        normalized = tag.lower()
        if self._article_depth <= 0:
            return
        if normalized == "article":
            self._article_depth -= 1
            if self._article_depth == 0:
                self._finalize_article()
            return
        for index in range(len(self._tag_stack) - 1, -1, -1):
            if self._tag_stack[index] == normalized:
                self._tag_stack.pop(index)
                return

    def _finalize_article(self) -> None:
        if not self._url:
            return
        title = clean_text(" ".join(self._title_parts)) or clean_text(" ".join(self._fallback_parts))
        title = re.sub(r"\s+", " ", title)
        if len(title) > 140:
            title = re.split(r"\s{2,}|[.!?]\s+", title, maxsplit=1)[0].strip()
        if not title:
            title = "Recipe option"
        self.options.append(RecipeListicleOption(title=title, url=self._url, image=self._image))


class OpenGraphParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.title_parts: list[str] = []
        self._in_title = False
        self.og_title: str | None = None
        self.og_image: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = {key.lower(): value or "" for key, value in attrs}
        if tag.lower() == "title":
            self._in_title = True
        if tag.lower() != "meta":
            return
        property_name = (attrs_dict.get("property") or attrs_dict.get("name") or "").lower()
        content = attrs_dict.get("content") or ""
        if property_name == "og:title" and content:
            self.og_title = clean_text(content)
        if property_name == "og:image" and content:
            self.og_image = content

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title":
            self._in_title = False

    @property
    def title(self) -> str:
        title = self.og_title or clean_text(" ".join(self.title_parts))
        return re.sub(r"\s*[|–-]\s*.+$", "", title).strip() or "Imported recipe"


def detect_recipe_listicle(html: str, source_url: str) -> RecipeListicleImportResult | None:
    recipe_candidates = extract_recipe_json_ld_candidates(html)
    recipe_options = [option for option in (listicle_option_from_recipe(candidate, source_url) for candidate in recipe_candidates) if option is not None]
    article_parser = ArticleOptionParser(source_url)
    article_parser.feed(html)
    article_options = article_parser.options
    if len(recipe_candidates) <= 1 and article_parser.article_count <= 1:
        return None
    options = dedupe_listicle_options([*recipe_options, *article_options])
    if len(options) <= 1:
        return None
    return RecipeListicleImportResult(listicle=True, options=options[:20])


def listicle_option_from_recipe(candidate: dict, source_url: str) -> RecipeListicleOption | None:
    title = clean_text(candidate.get("name") or "")
    urls = candidate_urls(candidate)
    url = urljoin(source_url, urls[0]) if urls else ""
    if not title or not url:
        return None
    image = candidate.get("image")
    if isinstance(image, list):
        image = image[0] if image else None
    if isinstance(image, dict):
        image = image.get("url") or image.get("@id")
    if isinstance(image, str):
        image = urljoin(source_url, image)
    else:
        image = None
    return RecipeListicleOption(title=title, url=url, image=image)


def dedupe_listicle_options(options: list[RecipeListicleOption]) -> list[RecipeListicleOption]:
    seen: set[str] = set()
    deduped: list[RecipeListicleOption] = []
    for option in options:
        key = normalize_url_for_match(option.url)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(option)
    return deduped


class MicrodataRecipeParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.title_parts: list[str] = []
        self._in_title = False
        self.ingredients: list[str] = []
        self.instructions: list[str] = []
        self.site_name: str | None = None
        self.image_url: str | None = None
        self._captures: list[tuple[str, str, list[str]]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = {key.lower(): value or "" for key, value in attrs}
        if tag.lower() == "title":
            self._in_title = True
        if self._captures and tag.lower() in {"p", "li", "br"}:
            self._captures[-1][2].append("\n")
        if tag.lower() == "meta":
            property_name = (attrs_dict.get("property") or attrs_dict.get("name") or "").lower()
            content = attrs_dict.get("content") or ""
            if property_name == "og:site_name" and content:
                self.site_name = clean_text(content)
            if property_name == "og:image" and content:
                self.image_url = content
        itemprop = attrs_dict.get("itemprop", "").lower()
        classes = attrs_dict.get("class", "").lower()
        capture_kind = None
        if "recipeingredient" in itemprop:
            capture_kind = "ingredient"
        elif "recipeinstructions" in itemprop or "recipe-directions" in classes or "e-instructions" in classes:
            capture_kind = "instruction"
        if capture_kind:
            self._captures.append((tag.lower(), capture_kind, []))

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data)
        if self._captures:
            self._captures[-1][2].append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title":
            self._in_title = False
        if self._captures and self._captures[-1][0] == tag.lower():
            _, kind, parts = self._captures.pop()
            raw_text = "".join(parts)
            text = clean_text(raw_text)
            if not text:
                return
            if kind == "ingredient":
                self.ingredients.append(text)
            else:
                self.instructions.extend(split_instruction_text(raw_text))

    @property
    def title(self) -> str:
        title = clean_text(" ".join(part.strip() for part in self.title_parts if part.strip()))
        title = re.sub(r"\s*[|–-]\s*.+$", "", title).strip()
        return title or "Imported recipe"


def extract_microdata_recipe(html: str, source_url: str | None = None) -> dict | None:
    parser = MicrodataRecipeParser()
    parser.feed(html)
    if not parser.ingredients or not parser.instructions:
        return None
    return {
        "@type": "Recipe",
        "name": parser.title,
        "image": parser.image_url,
        "recipeIngredient": parser.ingredients,
        "recipeInstructions": parser.instructions,
        "publisher": {"@type": "Organization", "name": parser.site_name or (urlparse(source_url or "").netloc or None)},
    }


def extract_regex_article_recipe_schema(html: str, source_url: str) -> dict | None:
    metadata = OpenGraphParser()
    metadata.feed(html)
    text = html_to_recipe_text(html)
    ingredients_text = extract_labeled_section(
        text,
        start_labels=("ingredients", "what you'll need", "what you’ll need", "you'll need", "you’ll need"),
        end_labels=("directions", "instructions", "method", "steps", "how to make it", "procedure"),
    )
    instructions_text = extract_labeled_section(
        text,
        start_labels=("directions", "instructions", "method", "steps", "how to make it", "procedure"),
        end_labels=("nutrition", "notes", "serves", "servings", "storage"),
    )
    ingredients = split_regex_ingredients(ingredients_text or "")
    instructions = split_regex_instructions(instructions_text or "")
    if not ingredients or not instructions:
        return None
    confidence = 0.8 if len(ingredients) >= 3 and len(instructions) >= 2 else 0.68
    return {
        "@type": "Recipe",
        "name": metadata.title,
        "image": urljoin(source_url, metadata.og_image) if metadata.og_image else None,
        "recipeIngredient": ingredients,
        "recipeInstructions": instructions,
        "publisher": {"@type": "Organization", "name": urlparse(source_url).netloc.lower() or None},
        "_life_assistant_parser": "article_heuristic",
        "_life_assistant_confidence_score": confidence,
    }


def html_to_recipe_text(html: str) -> str:
    without_scripts = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", html)
    with_breaks = re.sub(r"(?i)<\s*(br|/p|/li|/h[1-6]|/div|/section|/article)\s*[^>]*>", "\n", without_scripts)
    with_breaks = re.sub(r"(?i)<\s*(p|li|h[1-6]|div|section|article)\b[^>]*>", "\n", with_breaks)
    text = re.sub(r"(?s)<[^>]+>", " ", with_breaks)
    text = unescape(text).replace("\xa0", " ").replace("\u202f", " ")
    lines = [clean_text(line) for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def extract_labeled_section(text: str, *, start_labels: tuple[str, ...], end_labels: tuple[str, ...]) -> str | None:
    escaped_start = "|".join(re.escape(label) for label in start_labels)
    start_match = re.search(rf"(?im)^\s*(?:{escaped_start})\s*:?\s*$", text)
    if start_match is None:
        start_match = re.search(rf"(?im)\b(?:{escaped_start})\s*:\s*", text)
    if start_match is None:
        return None
    start = start_match.end()
    escaped_end = "|".join(re.escape(label) for label in end_labels)
    end_match = re.search(rf"(?im)^\s*(?:{escaped_end})\s*:?\s*$", text[start:])
    if end_match is None:
        end_match = re.search(rf"(?im)\b(?:{escaped_end})\s*:\s*", text[start:])
    end = start + end_match.start() if end_match is not None else len(text)
    return text[start:end].strip()


def split_regex_ingredients(text: str) -> list[str]:
    candidates = split_recipe_lines(text)
    kept: list[str] = []
    for candidate in candidates:
        parsed = parse_ingredient_line(candidate)
        if parsed.normalized_name and len(parsed.normalized_name) >= 2:
            kept.append(candidate)
    return kept


def split_regex_instructions(text: str) -> list[str]:
    return [candidate for candidate in split_recipe_lines(text) if len(candidate) >= 8]


def split_recipe_lines(text: str) -> list[str]:
    cleaned = clean_text(text)
    if not cleaned:
        return []
    line_parts = [clean_text(part) for part in re.split(r"\s*(?:\n|\r|•|\u2022)\s*", text) if clean_text(part)]
    if len(line_parts) > 1:
        return line_parts
    numbered = list(re.finditer(r"(?:^|\s)(\d+)[.)]\s*", cleaned))
    if len(numbered) >= 2:
        parts: list[str] = []
        for index, match in enumerate(numbered):
            start = match.end()
            end = numbered[index + 1].start() if index + 1 < len(numbered) else len(cleaned)
            part = clean_text(cleaned[start:end])
            if part:
                parts.append(part)
        return parts
    return [cleaned]


def parse_recipe_json(recipe_json: dict, source_url: str) -> dict:
    publisher = recipe_json.get("publisher") or {}
    if isinstance(publisher, list):
        publisher = publisher[0] if publisher else {}
    source_site_name = (
        publisher.get("name")
        if isinstance(publisher, dict)
        else None
    ) or urlparse(source_url).netloc
    ingredients = recipe_json.get("recipeIngredient") or []
    if isinstance(ingredients, str):
        ingredients = [ingredients]
    instructions = flatten_instructions(recipe_json.get("recipeInstructions") or [])
    nutrition = recipe_json.get("nutrition") or {}
    if not isinstance(nutrition, dict):
        nutrition = {}
    servings = parse_servings(recipe_json.get("recipeYield"))
    keywords = recipe_json.get("keywords") or []
    if isinstance(keywords, str):
        keywords = [keyword.strip() for keyword in re.split(r",|;", keywords) if keyword.strip()]
    recipe_category = recipe_json.get("recipeCategory")
    if isinstance(recipe_category, list):
        recipe_category = recipe_category[0] if recipe_category else None
    normalized_meal_type = normalize_meal_type(recipe_category)
    source_meal_type_explicit = normalized_meal_type in {"breakfast", "lunch", "dinner", "snack"} and bool(recipe_category)

    title = clean_text(recipe_json.get("name") or "")
    confidence = 0
    confidence += 0.35 if title else 0
    confidence += 0.35 if ingredients else 0
    confidence += 0.2 if instructions else 0
    confidence += 0.1 if source_url else 0
    confidence_override = recipe_json.get("_life_assistant_confidence_score")
    if isinstance(confidence_override, (int, float)):
        confidence = max(0.0, min(1.0, float(confidence_override)))

    image = recipe_json.get("image")
    if isinstance(image, list):
        image = image[0] if image else None
    if isinstance(image, dict):
        image = image.get("url") or image.get("@id")
    if isinstance(image, str):
        image = urljoin(source_url, image)
    else:
        image = None

    return {
        "title": title or "Imported recipe",
        "description": clean_text(recipe_json.get("description") or "") or None,
        "source_url": source_url,
        "canonical_url": source_url,
        "source_domain": urlparse(source_url).netloc.lower(),
        "source_site_name": source_site_name,
        "image_url": image,
        "servings": servings or 1,
        "prep_minutes": parse_duration_minutes(recipe_json.get("prepTime")),
        "cook_minutes": parse_duration_minutes(recipe_json.get("cookTime")),
        "total_minutes": parse_duration_minutes(recipe_json.get("totalTime")),
        "cuisine": recipe_json.get("recipeCuisine") if isinstance(recipe_json.get("recipeCuisine"), str) else None,
        "meal_type": normalized_meal_type,
        "meal_type_source": "source" if source_meal_type_explicit else "none",
        "ingredients": [clean_text(str(ingredient)) for ingredient in ingredients if clean_text(str(ingredient))],
        "instructions": instructions,
        "nutrition": {
            "calories_per_serving": parse_number(nutrition.get("calories")),
            "protein_grams": parse_number(nutrition.get("proteinContent")),
            "carbs_grams": parse_number(nutrition.get("carbohydrateContent")),
            "fat_grams": parse_number(nutrition.get("fatContent")),
            "fiber_grams": parse_number(nutrition.get("fiberContent")),
            "sugar_grams": parse_number(nutrition.get("sugarContent")),
            "sodium_mg": parse_number(nutrition.get("sodiumContent")),
        },
        "tags": keywords,
        "confidence_score": confidence,
    }


def create_recipe_from_parsed(session: Session, parsed: dict, source_type: str = "url_import") -> Recipe:
    duplicate = find_recipe_duplicate_or_likely(
        session,
        source_url=parsed.get("source_url"),
        canonical_url=parsed.get("canonical_url") or parsed.get("source_url"),
        title=parsed.get("title"),
        source_domain=parsed.get("source_domain") or urlparse(parsed.get("source_url") or "").netloc.lower() or None,
    )
    if duplicate is not None:
        return duplicate

    nutrition = parsed.get("nutrition") or {}
    parsed_meal_type = parsed.get("meal_type")
    if parsed.get("meal_type_source") == "source" and parsed_meal_type in {"breakfast", "lunch", "dinner", "snack"}:
        meal_type = parsed_meal_type
    elif parsed_meal_type in {None, "", "other", "dinner"}:
        meal_type = infer_meal_type(
            parsed.get("title") or "",
            [str(item) for item in parsed.get("ingredients", [])],
            {str(tag) for tag in parsed.get("tags", [])},
        )
    else:
        meal_type = parsed_meal_type
    recipe = Recipe(
        title=parsed["title"],
        description=parsed.get("description"),
        source_type=source_type,
        source_url=parsed.get("source_url"),
        canonical_url=parsed.get("canonical_url") or parsed.get("source_url"),
        source_domain=parsed.get("source_domain") or urlparse(parsed.get("source_url") or "").netloc.lower() or None,
        source_site_name=parsed.get("source_site_name"),
        image_url=parsed.get("image_url"),
        servings=parsed.get("servings") or 1,
        prep_minutes=parsed.get("prep_minutes"),
        cook_minutes=parsed.get("cook_minutes"),
        total_minutes=parsed.get("total_minutes"),
        cuisine=parsed.get("cuisine"),
        meal_type=meal_type or "dinner",
        calories_per_serving=nutrition.get("calories_per_serving"),
        protein_grams=nutrition.get("protein_grams"),
        carbs_grams=nutrition.get("carbs_grams"),
        fat_grams=nutrition.get("fat_grams"),
        fiber_grams=nutrition.get("fiber_grams"),
        sugar_grams=nutrition.get("sugar_grams"),
        sodium_mg=nutrition.get("sodium_mg"),
        user_status="candidate" if source_type == "site_import" else "imported",
        imported_at=utc_now() if source_type in {"url_import", "site_import"} else None,
        active=True,
    )
    session.add(recipe)
    session.flush()
    for ingredient_line in parsed.get("ingredients", []):
        parsed_ingredient = parse_ingredient_line(ingredient_line)
        session.add(
            RecipeIngredient(
                recipe_id=recipe.id,
                ingredient_name=parsed_ingredient.ingredient_name,
                normalized_ingredient_name=parsed_ingredient.normalized_name,
                quantity=parsed_ingredient.quantity,
                unit=parsed_ingredient.unit,
                preparation_note=parsed_ingredient.preparation_note,
                grocery_category=parsed_ingredient.grocery_category,
            )
        )
    for index, instruction in enumerate(parsed.get("instructions", []), start=1):
        session.add(RecipeInstruction(recipe_id=recipe.id, step_number=index, instruction_text=instruction))
    for tag_name in parsed.get("tags", []):
        add_recipe_tag(session, recipe.id, tag_name, "custom")
    session.commit()
    session.refresh(recipe)
    record_possible_duplicate_recipe(session, recipe)
    session.commit()
    session.refresh(recipe)
    return recipe


def add_recipe_tag(session: Session, recipe_id: int, name: str, tag_type: str = "custom") -> None:
    cleaned = " ".join(name.lower().strip().split())
    if not cleaned:
        return
    tag = session.exec(select(RecipeTag).where(RecipeTag.name == cleaned)).first()
    if tag is None:
        tag = RecipeTag(name=cleaned, tag_type=tag_type)
        session.add(tag)
        session.flush()
    existing = session.exec(select(RecipeTagLink).where(RecipeTagLink.recipe_id == recipe_id, RecipeTagLink.tag_id == tag.id)).first()
    if existing is None:
        session.add(RecipeTagLink(recipe_id=recipe_id, tag_id=tag.id))


def flatten_instructions(value) -> list[str]:  # type: ignore[no-untyped-def]
    instructions: list[str] = []
    if isinstance(value, str):
        return split_instruction_text(value)
    if isinstance(value, list):
        for item in value:
            instructions.extend(flatten_instructions(item))
    if isinstance(value, dict):
        if "itemListElement" in value:
            instructions.extend(flatten_instructions(value["itemListElement"]))
        elif "text" in value:
            instructions.extend(split_instruction_text(str(value["text"])))
        elif "name" in value:
            instructions.extend(split_instruction_text(str(value["name"])))
    return instructions


def clean_text(value: object) -> str:
    text = unescape(str(value or "")).replace("\xa0", " ").replace("\u202f", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def split_instruction_text(value: str) -> list[str]:
    text = clean_text(value)
    if not text:
        return []
    if "\n" in value:
        lines = [clean_text(line) for line in value.splitlines()]
        lines = [line for line in lines if line]
        if len(lines) > 1:
            return lines
    text = re.sub(r"(?<=[a-zA-Z0-9°.!?])(?=\d+[.)]\s*[A-Z])", " ", text)
    matches = list(re.finditer(r"(?:^|\s)(\d+)[.)]\s*", text))
    if len(matches) >= 2:
        parts: list[str] = []
        for index, match in enumerate(matches):
            start = match.end()
            end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
            part = clean_text(text[start:end])
            if part:
                parts.append(part)
        if parts:
            return parts
    return [text]


def parse_duration_minutes(value) -> int | None:  # type: ignore[no-untyped-def]
    if not value:
        return None
    text = str(value)
    match = re.match(r"P(?:T)?(?:(\d+)H)?(?:(\d+)M)?", text)
    if match:
        hours = int(match.group(1) or 0)
        minutes = int(match.group(2) or 0)
        return hours * 60 + minutes
    return int(parse_number(text) or 0) or None


def parse_servings(value) -> float | None:  # type: ignore[no-untyped-def]
    if isinstance(value, list):
        value = value[0] if value else None
    return parse_number(value)


def parse_number(value) -> float | None:  # type: ignore[no-untyped-def]
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    match = re.search(r"\d+(?:\.\d+)?", str(value).replace(",", ""))
    return float(match.group(0)) if match else None


def normalize_meal_type(value) -> str:
    text = str(value or "").lower()
    for meal_type in ["breakfast", "lunch", "dinner", "snack", "dessert"]:
        if meal_type in text:
            return meal_type
    if "prep" in text:
        return "meal_prep"
    return "other"
