"""A page of items. `next_cursor` is null until a list grows past one page."""

from pydantic import BaseModel


class Page[T](BaseModel):
    items: list[T]
    next_cursor: str | None = None
