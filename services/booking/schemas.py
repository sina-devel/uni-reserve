import uuid

from pydantic import AwareDatetime, Field

from services.catalog.api import ResourceOut
from services.platform.schemas import ApiModel, UtcDateTime


class BookingRequest(ApiModel):
    resource_id: uuid.UUID
    start: AwareDatetime
    end: AwareDatetime
    quantity: int = Field(1, ge=1)
    purpose: str | None = Field(None, max_length=500)
    on_behalf_of_user_id: str | None = None
    override: bool = False
    override_reason: str | None = Field(None, max_length=500)


class BookingOut(ApiModel):
    id: uuid.UUID
    resource_id: uuid.UUID
    user_id: str
    start: UtcDateTime
    end: UtcDateTime
    quantity: int
    purpose: str | None
    state: str
    cancel_reason: str | None
    late_cancellation: bool
    decision_comment: str | None
    expires_at: UtcDateTime | None
    created_at: UtcDateTime
    updated_at: UtcDateTime
    version: int


class CancelBody(ApiModel):
    reason: str | None = Field(None, max_length=500)


class ApproveBody(ApiModel):
    comment: str | None = Field(None, max_length=500)
    override: bool = False


class RejectBody(ApiModel):
    reason: str | None = Field(None, max_length=500)


class AvailabilitySlot(ApiModel):
    start: UtcDateTime
    end: UtcDateTime
    remaining_capacity: int
    maintenance: bool = False


class AvailabilityOut(ApiModel):
    resource_id: uuid.UUID
    capacity: int
    intervals: list[AvailabilitySlot]


class SearchHit(ApiModel):
    resource: ResourceOut
    remaining_capacity: int


class AuditEntryOut(ApiModel):
    id: uuid.UUID
    booking_id: uuid.UUID
    actor_id: str
    at: UtcDateTime
    from_state: str | None
    to_state: str
    reason: str | None
    override: bool
