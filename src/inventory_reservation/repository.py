"""SQLite persistence layer.

All SQL lives here. The service layer owns transactions and passes an open
connection in, so multi-statement operations stay atomic. Every stock
mutation is a conditional update (availability + version check in the same
statement), which is what makes overselling impossible under concurrency.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from .models import Reservation, ReservationStatus, StockItem

_SCHEMA = """
CREATE TABLE IF NOT EXISTS stock_items (
    sku      TEXT PRIMARY KEY,
    on_hand  INTEGER NOT NULL CHECK (on_hand >= 0),
    reserved INTEGER NOT NULL DEFAULT 0 CHECK (reserved >= 0),
    version  INTEGER NOT NULL DEFAULT 0,
    CHECK (reserved <= on_hand)
);
CREATE TABLE IF NOT EXISTS reservations (
    id              TEXT PRIMARY KEY,
    order_id        TEXT NOT NULL,
    idempotency_key TEXT NOT NULL UNIQUE,
    sku             TEXT NOT NULL REFERENCES stock_items(sku),
    quantity        INTEGER NOT NULL CHECK (quantity > 0),
    status          TEXT NOT NULL CHECK (status IN
                        ('ACTIVE', 'CONFIRMED', 'RELEASED', 'EXPIRED')),
    created_at      REAL NOT NULL,
    expires_at      REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_reservations_expiry
    ON reservations (status, expires_at);
"""


class InventoryRepository:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = str(db_path)
        if self.db_path != ":memory:":
            Path(self.db_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def connect(self) -> sqlite3.Connection:
        """A fresh connection per operation: safe to use from any thread."""
        conn = sqlite3.connect(self.db_path, timeout=30.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA busy_timeout = 30000")
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def initialize(self) -> None:
        conn = self.connect()
        try:
            conn.executescript(_SCHEMA)
        finally:
            conn.close()

    # -- stock -----------------------------------------------------------

    def fetch_stock(self, conn: sqlite3.Connection, sku: str) -> StockItem | None:
        row = conn.execute(
            "SELECT sku, on_hand, reserved, version FROM stock_items WHERE sku = ?",
            (sku,),
        ).fetchone()
        return _to_stock_item(row) if row else None

    def add_stock(self, conn: sqlite3.Connection, sku: str, quantity: int) -> None:
        conn.execute(
            """
            INSERT INTO stock_items (sku, on_hand, reserved, version)
            VALUES (?, ?, 0, 0)
            ON CONFLICT (sku) DO UPDATE
               SET on_hand = on_hand + excluded.on_hand,
                   version = version + 1
            """,
            (sku, quantity),
        )

    def claim_stock(
        self, conn: sqlite3.Connection, sku: str, quantity: int, expected_version: int
    ) -> bool:
        """Atomically claim units. False = not enough available (or stale version)."""
        cursor = conn.execute(
            """
            UPDATE stock_items
               SET reserved = reserved + ?, version = version + 1
             WHERE sku = ?
               AND version = ?
               AND on_hand - reserved >= ?
            """,
            (quantity, sku, expected_version, quantity),
        )
        return cursor.rowcount == 1

    def confirm_stock(self, conn: sqlite3.Connection, sku: str, quantity: int) -> None:
        conn.execute(
            """
            UPDATE stock_items
               SET on_hand = on_hand - ?, reserved = reserved - ?,
                   version = version + 1
             WHERE sku = ?
            """,
            (quantity, quantity, sku),
        )

    def release_stock(self, conn: sqlite3.Connection, sku: str, quantity: int) -> None:
        conn.execute(
            """
            UPDATE stock_items
               SET reserved = reserved - ?, version = version + 1
             WHERE sku = ?
            """,
            (quantity, sku),
        )

    # -- reservations ------------------------------------------------------

    def fetch_reservation(
        self, conn: sqlite3.Connection, reservation_id: str
    ) -> Reservation | None:
        row = conn.execute(
            "SELECT * FROM reservations WHERE id = ?", (reservation_id,)
        ).fetchone()
        return _to_reservation(row) if row else None

    def fetch_by_idempotency_key(
        self, conn: sqlite3.Connection, idempotency_key: str
    ) -> Reservation | None:
        row = conn.execute(
            "SELECT * FROM reservations WHERE idempotency_key = ?",
            (idempotency_key,),
        ).fetchone()
        return _to_reservation(row) if row else None

    def insert_reservation(
        self, conn: sqlite3.Connection, reservation: Reservation
    ) -> None:
        conn.execute(
            """
            INSERT INTO reservations
                (id, order_id, idempotency_key, sku, quantity, status,
                 created_at, expires_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                reservation.id,
                reservation.order_id,
                reservation.idempotency_key,
                reservation.sku,
                reservation.quantity,
                reservation.status.value,
                reservation.created_at,
                reservation.expires_at,
            ),
        )

    def transition_reservation(
        self,
        conn: sqlite3.Connection,
        reservation_id: str,
        from_status: ReservationStatus,
        to_status: ReservationStatus,
    ) -> bool:
        """Guarded transition: True only for the caller that wins the race."""
        cursor = conn.execute(
            "UPDATE reservations SET status = ? WHERE id = ? AND status = ?",
            (to_status.value, reservation_id, from_status.value),
        )
        return cursor.rowcount == 1

    def fetch_expired_ids(
        self, conn: sqlite3.Connection, now: float, limit: int = 500
    ) -> list[str]:
        rows = conn.execute(
            """
            SELECT id FROM reservations
             WHERE status = 'ACTIVE' AND expires_at <= ?
             ORDER BY expires_at
             LIMIT ?
            """,
            (now, limit),
        ).fetchall()
        return [row["id"] for row in rows]


def _to_stock_item(row: sqlite3.Row) -> StockItem:
    return StockItem(
        sku=row["sku"],
        on_hand=row["on_hand"],
        reserved=row["reserved"],
        version=row["version"],
    )


def _to_reservation(row: sqlite3.Row) -> Reservation:
    return Reservation(
        id=row["id"],
        order_id=row["order_id"],
        idempotency_key=row["idempotency_key"],
        sku=row["sku"],
        quantity=row["quantity"],
        status=ReservationStatus(row["status"]),
        created_at=row["created_at"],
        expires_at=row["expires_at"],
    )
