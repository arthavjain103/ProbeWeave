"""Shared model base with id and timestamps."""

from datetime import datetime
from typing import Annotated

from sqlalchemy import DateTime, func
from sqlalchemy.orm import mapped_column

from app.core.database import Base

#: Primary key column (integer, autoincrement).
IntPK = Annotated[int, mapped_column(primary_key=True, autoincrement=True)]
#: Created-at timestamp (server default now).
CreatedAt = Annotated[
    datetime,
    mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False),
]
#: Updated-at timestamp (server default now, onupdate now).
UpdatedAt = Annotated[
    datetime,
    mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    ),
]

__all__ = ["Base", "IntPK", "CreatedAt", "UpdatedAt"]
