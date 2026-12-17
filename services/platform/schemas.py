"""Shared API schema helpers: camelCase JSON and UTC timestamps ending in "Z"."""

from datetime import UTC, datetime
from typing import Annotated, Generic, TypeVar

from pydantic import BaseModel, ConfigDict, PlainSerializer
from pydantic.alias_generators import to_camel


def _utc_z(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


UtcDateTime = Annotated[datetime, PlainSerializer(_utc_z, return_type=str)]


class ApiModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


T = TypeVar("T")


class Page(ApiModel, Generic[T]):  # noqa: UP046
    items: list[T]
    next_cursor: str | None = None


def decode_cursor(cursor: str | None) -> int:
    """Opaque cursor; an offset for now (keyset pagination later if lists grow)."""
    if not cursor:
        return 0
    try:
        return max(0, int(cursor))
    except ValueError:
        return 0


def next_cursor(offset: int, limit: int, returned: int) -> str | None:
    return str(offset + limit) if returned == limit else None
