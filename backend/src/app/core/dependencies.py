"""Core dependencies."""
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from .db.database import get_db
from .security import oauth2_scheme

DBDependency = Annotated[AsyncSession, Depends(get_db)]
TokenDependency = Annotated[str, Depends(oauth2_scheme)] 