"""Domain models returned by the reservation service."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class ReservationStatus(str, Enum):
    ACTIVE = "ACTIVE"
    CONFIRMED = "CONFIRMED"
    RELEASED = "RELEASED"
    EXPIRED = "EXPIRED"

    @property
    def message_key(self) -> str:
        return f"status.{self.value.lower()}"


@dataclass(frozen=True)
class StockItem:
    sku: str
    on_hand: int
    reserved: int
    version: int

    @property
    def available(self) -> int:
        """Units that can still be promised. Derived, never stored."""
        return self.on_hand - self.reserved


@dataclass(frozen=True)
class Reservation:
    id: str
    order_id: str
    idempotency_key: str
    sku: str
    quantity: int
    status: ReservationStatus
    created_at: float  # epoch seconds, UTC
    expires_at: float  # epoch seconds, UTC
