"""Shared database and pagination dependencies."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Query, Request
from sqlalchemy import Engine

MAX_PAGE = 500
PageLimit = Annotated[int | None, Query(ge=1, le=MAX_PAGE)]
PageOffset = Annotated[int, Query(ge=0)]


def _page[T](rows: list[T], limit: int | None, offset: int) -> list[T]:
    end = None if limit is None else offset + limit
    return rows[offset:end]


def _engine(request: Request) -> Engine:
    return request.app.state.engine


Db = Annotated[Engine, Depends(_engine)]
