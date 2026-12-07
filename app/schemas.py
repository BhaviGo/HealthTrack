"""Pydantic request and response schemas (the validation layer)."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr, field_validator

PATIENT_ID_PATTERN = r"^[A-Za-z0-9_-]{1,32}$"
MAX_DESCRIPTION_LENGTH = 500

PatientId = Annotated[str, Field(pattern=PATIENT_ID_PATTERN, examples=["PAT001"])]


class SymptomCreate(BaseModel):
    """Body of POST /symptoms. Strict types: no coercion of strings, floats or booleans."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"description": "Mild headache", "severity": 4}]},
    )

    description: StrictStr
    severity: Annotated[StrictInt, Field(ge=1, le=10)]

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str) -> str:
        """Trim first, then require 1-500 characters."""
        value = value.strip()
        if not value:
            raise ValueError("Description must not be empty.")
        if len(value) > MAX_DESCRIPTION_LENGTH:
            raise ValueError(f"Description must be at most {MAX_DESCRIPTION_LENGTH} characters.")
        return value


class SymptomOut(BaseModel):
    """A stored symptom log."""

    id: int
    patient_id: str
    description: str
    severity: int
    created_at: str


class SymptomCreated(BaseModel):
    """Response of a successful submission."""

    message: str
    data: SymptomOut


class TrendSummary(BaseModel):
    """Statistics over the same 30-day window as the daily series."""

    total_logs: int
    average_severity: float | None
    highest_severity: int | None


class DailyTrend(BaseModel):
    """One calendar day (UTC). Days without logs have average_severity = null."""

    date: str
    average_severity: float | None
    log_count: int


class TrendsOut(BaseModel):
    """Response of the trends endpoint."""

    patient_id: str
    period_days: int
    timezone: str
    summary: TrendSummary
    daily_trends: list[DailyTrend]


class ErrorDetail(BaseModel):
    """A single validation problem (never echoes the submitted value)."""

    field: str
    message: str


class ErrorOut(BaseModel):
    """Uniform error envelope."""

    message: str
    errors: list[ErrorDetail] = []
