from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from bpium_edu.domain.scenario import Graph


class ScenarioSubmission(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["fill", "configure", "order", "connect", "repair", "build"]
    request_id: UUID
    graph: Graph


class ScenarioAttempt(ScenarioSubmission):
    id: UUID
    checks: dict[str, bool]
    score: int
    created_at: datetime
