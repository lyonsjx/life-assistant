from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass, field


@dataclass
class SitemapParseResult:
    urls: list[str] = field(default_factory=list)
    sitemap_indexes: list[str] = field(default_factory=list)


def parse_sitemap_xml(xml_text: str) -> SitemapParseResult:
    root = ET.fromstring(xml_text.encode("utf-8"))
    result = SitemapParseResult()
    tag = strip_namespace(root.tag)
    if tag == "sitemapindex":
        for sitemap in root:
            if strip_namespace(sitemap.tag) != "sitemap":
                continue
            loc = child_text(sitemap, "loc")
            if loc:
                result.sitemap_indexes.append(loc.strip())
    elif tag == "urlset":
        for url in root:
            if strip_namespace(url.tag) != "url":
                continue
            loc = child_text(url, "loc")
            if loc:
                result.urls.append(loc.strip())
    return result


def strip_namespace(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def child_text(element: ET.Element, name: str) -> str | None:
    for child in element:
        if strip_namespace(child.tag) == name:
            return child.text
    return None


def looks_like_recipe_url(url: str) -> bool:
    text = url.lower()
    recipe_hints = (
        "/recipe/",
        "/recipes/",
        "/food/",
        "/dinner/",
        "/breakfast/",
        "/lunch/",
        "/meal-prep/",
        "/dessert/",
        "recipe",
        "dinner",
        "breakfast",
        "lunch",
        "meal-prep",
    )
    blocked_hints = ("/tag/", "/category/", "/author/", "/about", "/contact", "/privacy", "/shop", "/cart", "/login", "/search")
    return any(hint in text for hint in recipe_hints) and not any(hint in text for hint in blocked_hints)
