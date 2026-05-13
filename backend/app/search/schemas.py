from __future__ import annotations

from sqlmodel import Field, SQLModel


class GlobalSearchResult(SQLModel):
    source_module: str
    source_object_type: str
    source_object_id: int | None = None
    title: str
    subtitle: str | None = None
    status: str | None = None
    date_value: str | None = None
    route: str
    matched_fields: list[str] = Field(default_factory=list)


class GlobalSearchResponse(SQLModel):
    query: str
    results: list[GlobalSearchResult] = Field(default_factory=list)
    grouped_counts: dict[str, int] = Field(default_factory=dict)

