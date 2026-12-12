"""Validate model drafts without publishing or trusting text outside the JSON object."""

from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator


class GeneratedQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    prompt: str = Field(min_length=1, max_length=2000)
    options: list[str] = Field(min_length=2, max_length=8)
    correct_index: StrictInt = Field(ge=0)
    explanation: str = Field(min_length=1, max_length=2000)

    @model_validator(mode="after")
    def check_options(self):
        if self.correct_index >= len(self.options):
            raise ValueError("Answer absent")
        if not all(0 < len(s) <= 500 for s in self.options):
            raise ValueError("Invalid option")
        if len(set(s.casefold() for s in self.options)) != len(self.options):
            raise ValueError("Duplicate options")
        return self


def parse_draft(raw: str) -> GeneratedQuestion:
    """Allow only a single enclosing JSON fence, without prose or corrections."""
    value = raw.strip()
    if len(value) > 16000:
        raise ValueError("Generation too long")
    lines = value.splitlines()
    if len(lines) >= 3 and lines[0].lower() in {"```json", "```"} and lines[-1] == "```":
        value = "\n".join(lines[1:-1])
    return GeneratedQuestion.model_validate_json(value)
