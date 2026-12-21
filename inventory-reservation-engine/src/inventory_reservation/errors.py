"""Typed errors. Each carries a localisation key, never display text."""

from __future__ import annotations

from typing import Any

from .i18n import DEFAULT_LOCALE, MessageCatalog


class ReservationError(Exception):
    """Base error: render it in any supported locale via the catalog."""

    message_key = "error.reservation_not_active"

    def __init__(self, **params: Any) -> None:
        self.params = params
        # The exception's own text is the stable key, so logs stay
        # language-neutral; user-facing text comes from render().
        super().__init__(self.message_key)

    def render(self, catalog: MessageCatalog, locale: str = DEFAULT_LOCALE) -> str:
        return catalog.render(self.message_key, locale, **self.params)


class InsufficientStockError(ReservationError):
    message_key = "error.insufficient_stock"


class UnknownSkuError(ReservationError):
    message_key = "error.unknown_sku"


class UnknownReservationError(ReservationError):
    message_key = "error.unknown_reservation"


class InvalidQuantityError(ReservationError):
    message_key = "error.invalid_quantity"


class InvalidTtlError(ReservationError):
    message_key = "error.invalid_ttl"


class EmptyFieldError(ReservationError):
    """Raised with an explicit message_key for the empty field."""

    def __init__(self, message_key: str) -> None:
        self.message_key = message_key
        super().__init__()


class IdempotencyConflictError(ReservationError):
    message_key = "error.idempotency_conflict"


class ReservationNotActiveError(ReservationError):
    message_key = "error.reservation_not_active"
