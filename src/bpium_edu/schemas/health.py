from typing import Literal

from pydantic import BaseModel, ConfigDict


class Health(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["ok"] = "ok"
    service: Literal["bpium-edu-api"] = "bpium-edu-api"
    version: str


class SystemStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")
    api: Literal["available"] = "available"
    storage: Literal["not_configured", "configured_unverified", "available", "unavailable"] = (
        "not_configured"
    )
    ml: Literal["not_configured", "available", "unavailable"] = "not_configured"
    ml_mode: Literal["local", "colab", "external"]
    learning_available: bool = False
    semantic_installed: bool = False
