from pydantic import BaseModel, ConfigDict


class Entity(BaseModel):
    """Immutable, and rejects fields it does not declare."""

    model_config = ConfigDict(frozen=True, extra="forbid")
