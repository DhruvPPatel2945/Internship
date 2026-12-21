"""Reservation service: the business rules and transaction boundaries.

Concurrency strategy (see DESIGN.md): every write runs inside
`BEGIN IMMEDIATE` so writers serialise at the database, and stock is claimed
with a single conditional, version-checked UPDATE so the availability test
and the increment can never be split by a racing request.
"""

from __future__ import annotations

import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Callable, Iterator

from .errors import (
    EmptyFieldError,
    IdempotencyConflictError,
    InsufficientStockError,
    InvalidQuantityError,
    InvalidTtlError,
    ReservationNotActiveError,
    UnknownReservationError,
    UnknownSkuError,
)
from .i18n import MessageCatalog
from .models import Reservation, ReservationStatus, StockItem
from .repository import InventoryRepository

DEFAULT_TTL_SECONDS = 15 * 60


class ReservationService:
    def __init__(
        self,
        db_path: str | Path,
        *,
        clock: Callable[[], float] = time.time,
        catalog: MessageCatalog | None = None,
    ) -> None:
        self.repository = InventoryRepository(db_path)
        self.clock = clock
        self.catalog = catalog or MessageCatalog()

    # -- stock -----------------------------------------------------------

    def add_stock(self, sku: str, quantity: int) -> StockItem:
        sku = _require_text(sku, "error.empty_sku")
        quantity = _require_positive_int(quantity)
        with self._write_transaction() as conn:
            self.repository.add_stock(conn, sku, quantity)
            stock = self.repository.fetch_stock(conn, sku)
        assert stock is not None
        return stock

    def get_stock(self, sku: str) -> StockItem:
        sku = _require_text(sku, "error.empty_sku")
        conn = self.repository.connect()
        try:
            stock = self.repository.fetch_stock(conn, sku)
        finally:
            conn.close()
        if stock is None:
            raise UnknownSkuError(sku=sku)
        return stock

    # -- reservations ------------------------------------------------------

    def reserve(
        self,
        *,
        order_id: str,
        sku: str,
        quantity: int,
        idempotency_key: str,
        ttl_seconds: float = DEFAULT_TTL_SECONDS,
    ) -> Reservation:
        """Reserve `quantity` units, or raise InsufficientStockError.

        Safe to retry: the same idempotency key with the same payload
        returns the original reservation and claims stock only once.
        """
        order_id = _require_text(order_id, "error.empty_order_id")
        sku = _require_text(sku, "error.empty_sku")
        idempotency_key = _require_text(
            idempotency_key, "error.empty_idempotency_key"
        )
        quantity = _require_positive_int(quantity)
        if (
            isinstance(ttl_seconds, bool)
            or not isinstance(ttl_seconds, (int, float))
            or ttl_seconds <= 0
        ):
            raise InvalidTtlError()

        now = self.clock()
        with self._write_transaction() as conn:
            existing = self.repository.fetch_by_idempotency_key(conn, idempotency_key)
            if existing is not None:
                if (
                    existing.order_id != order_id
                    or existing.sku != sku
                    or existing.quantity != quantity
                ):
                    raise IdempotencyConflictError()
                return existing

            stock = self.repository.fetch_stock(conn, sku)
            if stock is None:
                raise UnknownSkuError(sku=sku)

            claimed = self.repository.claim_stock(
                conn, sku, quantity, expected_version=stock.version
            )
            if not claimed:
                raise InsufficientStockError(
                    sku=sku, available=stock.available, requested=quantity
                )

            reservation = Reservation(
                id=str(uuid.uuid4()),
                order_id=order_id,
                idempotency_key=idempotency_key,
                sku=sku,
                quantity=quantity,
                status=ReservationStatus.ACTIVE,
                created_at=now,
                expires_at=now + float(ttl_seconds),
            )
            self.repository.insert_reservation(conn, reservation)
            return reservation

    def get_reservation(self, reservation_id: str) -> Reservation:
        conn = self.repository.connect()
        try:
            reservation = self.repository.fetch_reservation(conn, reservation_id)
        finally:
            conn.close()
        if reservation is None:
            raise UnknownReservationError(reservation_id=reservation_id)
        return reservation

    def confirm(self, reservation_id: str) -> Reservation:
        """Confirm an ACTIVE reservation: units leave on-hand stock.

        Confirming twice is an idempotent no-op. Confirming after the TTL
        has passed expires the reservation (freeing its units) and raises
        ReservationNotActiveError, even if the sweeper has not run yet.
        """
        expired = False
        with self._write_transaction() as conn:
            reservation = self._fetch_or_raise(conn, reservation_id)
            if reservation.status is ReservationStatus.CONFIRMED:
                return reservation
            if reservation.status is not ReservationStatus.ACTIVE:
                raise ReservationNotActiveError()
            if reservation.expires_at <= self.clock():
                self._expire_locked(conn, reservation)
                expired = True
            else:
                won = self.repository.transition_reservation(
                    conn,
                    reservation.id,
                    ReservationStatus.ACTIVE,
                    ReservationStatus.CONFIRMED,
                )
                if not won:  # lost a race with release/expire
                    raise ReservationNotActiveError()
                self.repository.confirm_stock(
                    conn, reservation.sku, reservation.quantity
                )
                return self._fetch_or_raise(conn, reservation_id)
        if expired:
            raise ReservationNotActiveError()
        raise AssertionError("unreachable")  # pragma: no cover

    def release(self, reservation_id: str) -> Reservation:
        """Release an ACTIVE reservation back to the available pool.

        Releasing an already released/expired reservation is a no-op;
        releasing a confirmed one is an error.
        """
        with self._write_transaction() as conn:
            reservation = self._fetch_or_raise(conn, reservation_id)
            if reservation.status in (
                ReservationStatus.RELEASED,
                ReservationStatus.EXPIRED,
            ):
                return reservation
            if reservation.status is ReservationStatus.CONFIRMED:
                raise ReservationNotActiveError()
            if reservation.expires_at <= self.clock():
                self._expire_locked(conn, reservation)
            else:
                won = self.repository.transition_reservation(
                    conn,
                    reservation.id,
                    ReservationStatus.ACTIVE,
                    ReservationStatus.RELEASED,
                )
                if won:
                    self.repository.release_stock(
                        conn, reservation.sku, reservation.quantity
                    )
            return self._fetch_or_raise(conn, reservation_id)

    def expire_due(self, now: float | None = None) -> list[Reservation]:
        """Expire every ACTIVE reservation past its TTL; return those expired.

        Each reservation expires in its own transaction with a guarded
        status transition, so running several sweepers at once (or racing a
        confirm) can never return the same units twice.
        """
        moment = self.clock() if now is None else now
        conn = self.repository.connect()
        try:
            candidate_ids = self.repository.fetch_expired_ids(conn, moment)
        finally:
            conn.close()

        expired: list[Reservation] = []
        for reservation_id in candidate_ids:
            with self._write_transaction() as write_conn:
                reservation = self.repository.fetch_reservation(
                    write_conn, reservation_id
                )
                if (
                    reservation is None
                    or reservation.status is not ReservationStatus.ACTIVE
                    or reservation.expires_at > moment
                ):
                    continue
                if self._expire_locked(write_conn, reservation):
                    expired.append(
                        self._fetch_or_raise(write_conn, reservation_id)
                    )
        return expired

    # -- internals ---------------------------------------------------------

    def _expire_locked(
        self, conn: sqlite3.Connection, reservation: Reservation
    ) -> bool:
        """Expire inside an open write transaction. True if this call won."""
        won = self.repository.transition_reservation(
            conn,
            reservation.id,
            ReservationStatus.ACTIVE,
            ReservationStatus.EXPIRED,
        )
        if won:
            self.repository.release_stock(conn, reservation.sku, reservation.quantity)
        return won

    def _fetch_or_raise(
        self, conn: sqlite3.Connection, reservation_id: str
    ) -> Reservation:
        reservation = self.repository.fetch_reservation(conn, reservation_id)
        if reservation is None:
            raise UnknownReservationError(reservation_id=reservation_id)
        return reservation

    @contextmanager
    def _write_transaction(self) -> Iterator[sqlite3.Connection]:
        conn = self.repository.connect()
        try:
            # Take the write lock up front: writers serialise here instead
            # of failing midway with "database is locked".
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            else:
                conn.execute("COMMIT")
        finally:
            conn.close()


def _require_text(value: object, message_key: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise EmptyFieldError(message_key)
    return value.strip()


def _require_positive_int(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise InvalidQuantityError()
    return value
