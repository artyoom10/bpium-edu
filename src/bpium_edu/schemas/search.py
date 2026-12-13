from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, HttpUrl


class SourceFragment(BaseModel):
    id: UUID
    topic_id: UUID
    title: str
    content: str
    source_url: HttpUrl
    verified_at: date
    content_sha256: str
    rank: float


class SearchResults(BaseModel):
    method: Literal["postgres_fts_ru", "e5_int8", "lexical_fallback"] = "postgres_fts_ru"
    fragments: list[SourceFragment]


class Alignment(BaseModel):
    quotes: tuple[str, str, str]
