from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class User(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    username: str
    role: Literal["learner", "admin"]
