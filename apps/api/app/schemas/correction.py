import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

CorrectionField = Literal[
    "title",
    "author_name",
    "author_affiliation",
    "container_title",
    "publication_date",
    "volume_issue_pages",
    "identifier",
    "other_bibliographic",
]
CorrectionStatus = Literal["pending", "accepted", "rejected"]


def _bounded_text(value: str, *, minimum: int, maximum: int) -> str:
    normalized = value.strip()
    if not minimum <= len(normalized) <= maximum:
        raise ValueError(f"Text length must be between {minimum} and {maximum}")
    if any(ord(character) < 32 and character not in "\t\n\r" for character in normalized):
        raise ValueError("Control characters are not allowed")
    return normalized


class CorrectionCreate(BaseModel):
    paper_id: Annotated[int, Field(gt=0)]
    field_name: CorrectionField
    claimed_value: str = Field(min_length=1, max_length=500)
    reason: str = Field(min_length=10, max_length=1000)

    @field_validator("claimed_value")
    @classmethod
    def validate_claimed_value(cls, value: str) -> str:
        return _bounded_text(value, minimum=1, maximum=500)

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        return _bounded_text(value, minimum=10, maximum=1000)


class CorrectionResolve(BaseModel):
    status: Literal["accepted", "rejected"]
    resolution_note: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_resolution(self) -> "CorrectionResolve":
        if self.resolution_note is not None:
            self.resolution_note = _bounded_text(self.resolution_note, minimum=1, maximum=500)
        if self.status == "rejected" and self.resolution_note is None:
            raise ValueError("Rejected corrections require a resolution note")
        return self


class CorrectionResponse(BaseModel):
    id: uuid.UUID
    paper_id: int
    paper_title: str
    field_name: CorrectionField
    claimed_value: str
    reason: str
    status: CorrectionStatus
    resolution_note: str | None
    resolved_at: datetime | None
    created_at: datetime
    updated_at: datetime


class CorrectionListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[CorrectionResponse]


class AdminCorrectionResponse(CorrectionResponse):
    user_id: uuid.UUID
    resolved_by: uuid.UUID | None


class AdminCorrectionListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[AdminCorrectionResponse]
