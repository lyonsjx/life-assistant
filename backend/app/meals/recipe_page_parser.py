from __future__ import annotations

import json
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

from .importer import JsonLdParser, extract_recipe_json_ld, find_recipe_object, parse_recipe_json


class PageMetadataParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.title_parts: list[str] = []
        self._in_title = False
        self.canonical_url: str | None = None
        self.links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = {key.lower(): value or "" for key, value in attrs}
        if tag.lower() == "title":
            self._in_title = True
        if tag.lower() == "link" and attrs_dict.get("rel", "").lower() == "canonical":
            self.canonical_url = attrs_dict.get("href") or None
        if tag.lower() == "a":
            href = attrs_dict.get("href")
            if href:
                self.links.append(href)

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title":
            self._in_title = False

    @property
    def title(self) -> str | None:
        title = " ".join(part.strip() for part in self.title_parts if part.strip())
        return title or None


def parse_page_metadata(html: str, base_url: str) -> dict[str, str | list[str] | None]:
    parser = PageMetadataParser()
    parser.feed(html)
    canonical = urljoin(base_url, parser.canonical_url) if parser.canonical_url else None
    links = [urljoin(base_url, link) for link in parser.links]
    return {"title": parser.title, "canonical_url": canonical, "links": links}


def parse_recipe_page(html: str, source_url: str, final_url: str | None = None) -> tuple[dict | None, dict | None]:
    """Return parsed recipe fields plus raw schema metadata when the page is clearly a recipe."""
    effective_url = final_url or source_url
    recipe_json = extract_recipe_json_ld(html, effective_url)
    if recipe_json is None:
        return None, None
    parsed = parse_recipe_json(recipe_json, effective_url)
    metadata = parse_page_metadata(html, effective_url)
    canonical_url = metadata.get("canonical_url")
    if isinstance(canonical_url, str):
        parsed["canonical_url"] = canonical_url
    parsed["source_domain"] = urlparse(effective_url).netloc.lower()
    return parsed, recipe_json


def extract_item_list_recipe_urls_from_html(html: str, base_url: str) -> list[str]:
    parser = JsonLdParser()
    parser.feed(html)
    urls: list[str] = []
    for script in parser.scripts:
        try:
            loaded = json.loads(script)
        except json.JSONDecodeError:
            continue
        urls.extend(extract_item_list_recipe_urls(loaded, base_url))
    return list(dict.fromkeys(urls))


def extract_item_list_recipe_urls(value, base_url: str) -> list[str]:  # type: ignore[no-untyped-def]
    urls: list[str] = []
    if isinstance(value, list):
        for item in value:
            urls.extend(extract_item_list_recipe_urls(item, base_url))
    if isinstance(value, dict):
        item_type = value.get("@type")
        is_item_list = str(item_type).lower() == "itemlist" or (isinstance(item_type, list) and any(str(item).lower() == "itemlist" for item in item_type))
        if is_item_list:
            for element in value.get("itemListElement") or []:
                if isinstance(element, dict):
                    candidate = element.get("url") or element.get("item") or element.get("@id")
                    if isinstance(candidate, dict):
                        candidate = candidate.get("url") or candidate.get("@id")
                    if isinstance(candidate, str):
                        urls.append(urljoin(base_url, candidate))
        for nested_key in ("@graph", "mainEntity", "mainEntityOfPage", "itemListElement", "hasPart"):
            nested = value.get(nested_key)
            if nested:
                urls.extend(extract_item_list_recipe_urls(nested, base_url))
    return urls


def find_recipe_in_json(value) -> dict | None:  # type: ignore[no-untyped-def]
    return find_recipe_object(value)
