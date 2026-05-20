from __future__ import annotations

import re
from dataclasses import dataclass, field
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urlparse

from .normalization import parse_ingredient_line


INGREDIENT_HEADING_PATTERNS = (
    re.compile(r"\bingredients?\b", re.IGNORECASE),
    re.compile(r"\byou(?:'|')?ll need\b", re.IGNORECASE),
    re.compile(r"\bwhat you(?:'|')?ll need\b", re.IGNORECASE),
    re.compile(r"^for (?:the )?[\w\s-]+$", re.IGNORECASE),
)
INSTRUCTION_HEADING_PATTERNS = (
    re.compile(r"\bmethod\b", re.IGNORECASE),
    re.compile(r"\binstructions?\b", re.IGNORECASE),
    re.compile(r"\bdirections?\b", re.IGNORECASE),
    re.compile(r"\bhow to make\b", re.IGNORECASE),
    re.compile(r"\bsteps?\b", re.IGNORECASE),
    re.compile(r"\bprocedure\b", re.IGNORECASE),
)
STRUCTURAL_TAGS = {"h1", "h2", "h3", "p", "li", "title"}


@dataclass
class ArticleBlock:
    kind: str
    text: str


@dataclass
class ArticleRecipeResult:
    title: str
    ingredients: list[str]
    instructions: list[str]
    confidence: float


class ArticleRecipeHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.blocks: list[ArticleBlock] = []
        self._stack: list[tuple[str, list[str]]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        normalized = tag.lower()
        if normalized in STRUCTURAL_TAGS:
            self._stack.append((normalized, []))
        elif self._stack and normalized in {"br", "strong", "em"}:
            self._stack[-1][1].append(" ")

    def handle_data(self, data: str) -> None:
        if self._stack:
            self._stack[-1][1].append(data)

    def handle_endtag(self, tag: str) -> None:
        normalized = tag.lower()
        if not self._stack:
            return
        for index in range(len(self._stack) - 1, -1, -1):
            if self._stack[index][0] == normalized:
                tag_name, parts = self._stack.pop(index)
                text = clean_article_text(" ".join(parts))
                if text:
                    kind = "heading" if tag_name in {"h2", "h3"} else tag_name
                    self.blocks.append(ArticleBlock(kind=kind, text=text))
                return


def parse_article_recipe(html: str, source_url: str) -> ArticleRecipeResult | None:
    parser = ArticleRecipeHTMLParser()
    parser.feed(html)
    title = article_title(parser.blocks, source_url)
    ingredients: list[str] = []
    instructions: list[str] = []
    found_ingredient_section = False
    found_instruction_section = False
    current_section: str | None = None

    for block in parser.blocks:
        if block.kind == "heading":
            if is_ingredient_heading(block.text):
                current_section = "ingredients"
                found_ingredient_section = True
            elif is_instruction_heading(block.text):
                current_section = "instructions"
                found_instruction_section = True
            else:
                current_section = None
            continue

        if current_section == "ingredients":
            ingredients.extend(extract_ingredient_candidates(block))
        elif current_section == "instructions":
            instructions.extend(extract_instruction_candidates(block))

    ingredients = dedupe_preserve_order(ingredients)
    instructions = dedupe_preserve_order(instructions)
    if not ingredients and not instructions:
        return None
    confidence = article_confidence(title, ingredients, instructions, found_ingredient_section, found_instruction_section)
    return ArticleRecipeResult(title=title, ingredients=ingredients, instructions=instructions, confidence=confidence)


def article_recipe_to_schema(result: ArticleRecipeResult, source_url: str) -> dict:
    return {
        "@type": "Recipe",
        "name": result.title,
        "recipeIngredient": result.ingredients,
        "recipeInstructions": result.instructions,
        "publisher": {"@type": "Organization", "name": urlparse(source_url).netloc.lower() or None},
        "_life_assistant_parser": "article_heuristic",
        "_life_assistant_confidence_score": result.confidence,
    }


def is_ingredient_heading(text: str) -> bool:
    normalized = clean_article_text(text).lower().rstrip(":")
    return any(pattern.search(normalized) for pattern in INGREDIENT_HEADING_PATTERNS)


def is_instruction_heading(text: str) -> bool:
    normalized = clean_article_text(text).lower().rstrip(":")
    return any(pattern.search(normalized) for pattern in INSTRUCTION_HEADING_PATTERNS)


def extract_ingredient_candidates(block: ArticleBlock) -> list[str]:
    if block.kind == "p" and len(block.text) > 220:
        return []
    candidates = split_article_lines(block.text)
    kept: list[str] = []
    for candidate in candidates:
        parsed = parse_ingredient_line(candidate)
        if parsed.normalized_name and len(parsed.normalized_name) >= 2:
            kept.append(candidate)
    return kept


def extract_instruction_candidates(block: ArticleBlock) -> list[str]:
    if block.kind == "p" and len(block.text) > 700:
        return []
    return [candidate for candidate in split_article_lines(block.text) if len(candidate) >= 8]


def split_article_lines(text: str) -> list[str]:
    cleaned = clean_article_text(text)
    if not cleaned:
        return []
    parts = [clean_article_text(part) for part in re.split(r"\s*(?:\n|\r|•|\u2022)\s*", cleaned)]
    parts = [part for part in parts if part]
    if len(parts) > 1:
        return parts
    numbered = list(re.finditer(r"(?:^|\s)(\d+)[.)]\s*", cleaned))
    if len(numbered) >= 2:
        split_parts: list[str] = []
        for index, match in enumerate(numbered):
            start = match.end()
            end = numbered[index + 1].start() if index + 1 < len(numbered) else len(cleaned)
            part = clean_article_text(cleaned[start:end])
            if part:
                split_parts.append(part)
        return split_parts
    return [cleaned]


def article_title(blocks: list[ArticleBlock], source_url: str) -> str:
    for kind in ("h1", "title"):
        title = next((block.text for block in blocks if block.kind == kind), None)
        if title:
            return re.sub(r"\s*[|–-]\s*.+$", "", title).strip() or "Imported recipe"
    slug = urlparse(source_url).path.strip("/").rsplit("/", 1)[-1]
    if slug:
        return " ".join(word.capitalize() for word in re.split(r"[-_]+", slug) if word)
    return "Imported recipe"


def article_confidence(title: str, ingredients: list[str], instructions: list[str], found_ingredient_section: bool, found_instruction_section: bool) -> float:
    confidence = 0.1 if title else 0
    confidence += 0.35 if found_ingredient_section and ingredients else 0
    confidence += 0.35 if found_instruction_section and instructions else 0
    confidence += 0.1 if len(ingredients) >= 3 else 0
    confidence += 0.05 if len(instructions) >= 2 else 0
    if ingredients and instructions:
        confidence = max(confidence, 0.8)
    return min(confidence, 0.95)


def clean_article_text(value: object) -> str:
    text = unescape(str(value or "")).replace("\xa0", " ").replace("\u202f", " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def dedupe_preserve_order(values: list[str]) -> list[str]:
    seen: set[str] = set()
    deduped: list[str] = []
    for value in values:
        key = value.lower()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(value)
    return deduped
