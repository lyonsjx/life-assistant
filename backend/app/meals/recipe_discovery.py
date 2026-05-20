from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlparse

from sqlmodel import Session, select

from ..core.audit_log import record_audit_log
from ..core.review_queue import create_review_item
from ..core.system_log import record_system_log
from ..models import RecipeSiteCandidateUrl, RecipeSiteImportRun, utc_now
from .recipe_page_parser import parse_page_metadata
from .robots_checker import block_private_target, fetch_robots, fetch_text, normalized_domain, normalized_url, path_is_allowed, same_domain
from .sitemap_parser import looks_like_recipe_url, parse_sitemap_xml


AUTO_MAX_PAGES_LIMIT = 5000


@dataclass
class SitemapDiscoveryInventory:
    urls: list[tuple[str, str]] = field(default_factory=list)
    sitemap_files_checked: int = 0
    total_urls_found: int = 0
    skipped_urls: int = 0


def create_site_import_run(
    session: Session,
    source_url: str,
    *,
    max_pages: int | None = None,
    auto_max_pages: bool = False,
    crawl_delay_seconds: float | None = None,
    discovery_method: str | None = None,
) -> RecipeSiteImportRun:
    normalized = normalized_url(source_url)
    # Keep run creation fast. Full DNS/private-network validation still happens
    # before any external fetch in fetch_text().
    block_private_target(normalized, resolve_dns=False)
    run = RecipeSiteImportRun(
        source_url=normalized,
        normalized_domain=normalized_domain(normalized),
        discovery_method=discovery_method or "sitemap",
        max_pages=max_pages or 50,
        auto_max_pages=auto_max_pages,
        crawl_delay_seconds=1.5 if crawl_delay_seconds is None else crawl_delay_seconds,
    )
    session.add(run)
    session.commit()
    session.refresh(run)
    record_audit_log(session, actor="user", module="meals", action="create_recipe_site_import", object_type="recipe_site_import_run", object_id=run.id, after=run.model_dump())
    return run


def discover_recipe_candidates(session: Session, run_id: int, *, sitemap_only: bool = False) -> RecipeSiteImportRun:
    run = session.get(RecipeSiteImportRun, run_id)
    if run is None:
        raise ValueError("Recipe site import run not found.")
    run.status = "discovering"
    run.started_at = run.started_at or utc_now()
    run.updated_at = utc_now()
    session.add(run)
    session.commit()
    try:
        robots = fetch_robots(run.source_url)
        run.robots_checked = robots.checked
        run.robots_allowed = robots.allowed
        if not robots.allowed:
            run.status = "needs_review"
            run.error_message = "robots.txt does not allow access to the submitted recipe site URL."
            session.add(run)
            session.commit()
            create_review_item(
                session,
                source_module="meals",
                source_object_type="recipe_site_import_run",
                source_object_id=run.id,
                title=f"Recipe site import blocked by robots.txt: {run.normalized_domain}",
                description=run.error_message,
                severity="warning",
                action_url="/meals/imports",
            )
            return run

        source_path = urlparse(run.source_url).path.lower()
        submitted_sitemap = [run.source_url] if "sitemap" in source_path and source_path.endswith((".xml", ".xml.gz", ".txt")) else []
        sitemap_urls = list(dict.fromkeys([*submitted_sitemap, *robots.sitemaps, urljoin(run.source_url, "/sitemap.xml")]))
        sitemap_inventory = discover_from_sitemaps_with_inventory(run, sitemap_urls, robots, queue_limit=AUTO_MAX_PAGES_LIMIT if run.auto_max_pages else run.max_pages)
        discovered = sitemap_inventory.urls
        run.sitemap_urls_found = sitemap_inventory.sitemap_files_checked
        run.sitemap_total_urls_found = sitemap_inventory.total_urls_found
        run.sitemap_urls_skipped = sitemap_inventory.skipped_urls
        if run.auto_max_pages:
            run.max_pages = max(1, len(discovered))
        if len(discovered) < 5 and not sitemap_only:
            if run.auto_max_pages:
                run.max_pages = AUTO_MAX_PAGES_LIMIT
            discovered.extend(discover_from_shallow_links(run, robots))
            if run.auto_max_pages:
                run.max_pages = max(1, len(discovered))
            run.discovery_method = "mixed"
        added = add_candidate_urls(session, run, discovered)
        run.candidate_urls_found = len(list(session.exec(select(RecipeSiteCandidateUrl).where(RecipeSiteCandidateUrl.import_run_id == run.id)).all()))
        run.status = "discovered"
        run.updated_at = utc_now()
        session.add(run)
        session.commit()
        session.refresh(run)
        record_audit_log(
            session,
            actor="system",
            module="meals",
            action="discover_recipe_site_urls",
            object_type="recipe_site_import_run",
            object_id=run.id,
            after={
                "sitemap_urls_found": run.sitemap_urls_found,
                "sitemap_total_urls_found": run.sitemap_total_urls_found,
                "sitemap_urls_skipped": run.sitemap_urls_skipped,
                "candidate_urls_found": run.candidate_urls_found,
                "candidates_added": added,
            },
        )
        return run
    except Exception as exc:
        run.status = "failed"
        run.error_message = str(exc)
        run.updated_at = utc_now()
        run.finished_at = utc_now()
        session.add(run)
        session.commit()
        record_system_log(session, level="error", module="meals", message="Recipe site discovery failed", details={"run_id": run.id, "error": run.error_message})
        review = create_review_item(
            session,
            source_module="meals",
            source_object_type="recipe_site_import_run",
            source_object_id=run.id,
            title=f"Recipe site import failed: {run.normalized_domain}",
            description=run.error_message,
            severity="warning",
            action_url="/meals/imports",
        )
        run.review_item_id = review.id
        session.add(run)
        session.commit()
        session.refresh(run)
        return run


def discover_from_sitemaps(run: RecipeSiteImportRun, sitemap_urls: list[str], robots) -> list[tuple[str, str]]:
    return discover_from_sitemaps_with_inventory(run, sitemap_urls, robots).urls


def discover_from_sitemaps_with_inventory(run: RecipeSiteImportRun, sitemap_urls: list[str], robots, *, queue_limit: int | None = None) -> SitemapDiscoveryInventory:
    inventory = SitemapDiscoveryInventory()
    visited: set[str] = set()
    queue = list(sitemap_urls)
    candidate_limit = queue_limit if queue_limit is not None else run.max_pages
    while queue and len(visited) < 100:
        sitemap_url = queue.pop(0)
        if sitemap_url in visited:
            continue
        visited.add(sitemap_url)
        if not same_domain(sitemap_url, run.normalized_domain):
            continue
        if not path_is_allowed(sitemap_url, robots):
            continue
        try:
            xml_text, _, _ = fetch_text(sitemap_url, timeout=15)
            parsed = parse_sitemap_xml(xml_text)
        except Exception:
            continue
        inventory.sitemap_files_checked += 1
        queue.extend([url for url in parsed.sitemap_indexes if same_domain(url, run.normalized_domain)])
        trust_content_urls = sitemap_is_likely_recipe_catalog(sitemap_url)
        for url in parsed.urls:
            same_site = same_domain(url, run.normalized_domain)
            if same_site:
                inventory.total_urls_found += 1
            allowed = same_site and path_is_allowed(url, robots) and not is_obvious_non_recipe_url(url)
            likely_candidate = allowed and (trust_content_urls or looks_like_recipe_url(url))
            if likely_candidate and len(inventory.urls) < candidate_limit:
                inventory.urls.append((normalized_url(url), "sitemap"))
            elif same_site and not likely_candidate:
                inventory.skipped_urls += 1
    return inventory


def sitemap_is_likely_recipe_catalog(sitemap_url: str) -> bool:
    """Return true for sitemap files that usually contain content posts.

    Many recipe sites are WordPress sites whose actual recipe URLs are plain post
    slugs like /egg-roll-in-a-bowl/. Those do not look recipe-specific until the
    page is fetched and its Recipe JSON-LD is parsed, so we accept post/recipe
    sitemap entries as candidates and let preview parsing validate them.
    """
    path = urlparse(sitemap_url).path.lower()
    filename = path.rsplit("/", 1)[-1]
    return (
        filename.startswith("post-sitemap")
        or filename.startswith("recipe-sitemap")
        or filename.startswith("recipes-sitemap")
        or "/recipe-sitemap" in path
        or "/recipes-sitemap" in path
    )


def is_obvious_non_recipe_url(url: str) -> bool:
    parsed_path = urlparse(url).path.lower()
    path = parsed_path.strip("/")
    if not path:
        return True
    if "/recipe/" in parsed_path or path.startswith("recipe/"):
        return False
    first_segment = path.split("/", 1)[0]
    slug = path.rsplit("/", 1)[-1]
    if path == "recipes" or slug == "recipes":
        return True
    if re.search(r"-recipes-\d+$", slug):
        return True
    if slug.endswith("-recipes"):
        return True
    if re.search(r"/(?:best|top|easy-weeknight|quick|healthy)-[^/]*-recipes(?:-\d+)?/?$", parsed_path):
        return True
    blocked_exact = {
        "about",
        "blog",
        "contact",
        "privacy",
        "privacy-policy",
        "terms",
        "terms-of-use",
        "shop",
        "store",
        "cart",
        "checkout",
        "login",
        "recipe-index",
    }
    blocked_prefixes = ("author", "category", "tag", "page", "search", "wp-admin")
    return first_segment in blocked_exact or first_segment.startswith(blocked_prefixes)


def discover_from_shallow_links(run: RecipeSiteImportRun, robots) -> list[tuple[str, str]]:
    if not path_is_allowed(run.source_url, robots):
        return []
    try:
        html, final_url, _ = fetch_text(run.source_url, timeout=15)
    except Exception:
        return []
    metadata = parse_page_metadata(html, final_url)
    links = metadata.get("links")
    if not isinstance(links, list):
        return []
    found: list[tuple[str, str]] = []
    for link in links:
        if len(found) >= run.max_pages:
            break
        if not isinstance(link, str):
            continue
        try:
            normalized = normalized_url(link)
        except ValueError:
            continue
        if same_domain(normalized, run.normalized_domain) and looks_like_recipe_url(normalized) and path_is_allowed(normalized, robots):
            found.append((normalized, "html_link"))
    return found


def add_candidate_urls(session: Session, run: RecipeSiteImportRun, urls: list[tuple[str, str]]) -> int:
    added = 0
    seen: set[str] = set()
    for url, source in urls:
        if url in seen:
            continue
        seen.add(url)
        existing = session.exec(select(RecipeSiteCandidateUrl).where(RecipeSiteCandidateUrl.import_run_id == run.id, RecipeSiteCandidateUrl.normalized_url == url)).first()
        if existing is not None:
            continue
        session.add(RecipeSiteCandidateUrl(import_run_id=run.id, url=url, normalized_url=url, discovery_source=source, status="discovered"))
        added += 1
    session.commit()
    return added
