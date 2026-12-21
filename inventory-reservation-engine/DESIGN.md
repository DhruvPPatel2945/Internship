# Design Note — Inventory Reservation Engine

## Problem

An NGO runs rural education drives. Field teams place orders for limited
stock (books, kits, tablets). Many teams may order at the same moment, so the
system must never promise more units than physically exist, and a reservation
that is never confirmed must return its units to the pool automatically.

## Data model

Two tables (SQLite for this stage; the schema ports directly to PostgreSQL):

### `stock_items`
| Column      | Type    | Notes                                             |
|-------------|---------|---------------------------------------------------|
| `sku`       | TEXT PK | Stable item code, e.g. `BOOK-MATH-5`              |
| `on_hand`   | INTEGER | Physical units owned, `CHECK (on_hand >= 0)`      |
| `reserved`  | INTEGER | Units held by ACTIVE reservations, `>= 0`         |
| `version`   | INTEGER | Optimistic-locking counter, bumped on every write |

Invariant at all times: `0 <= reserved <= on_hand`.
Available-to-promise is derived, never stored: `available = on_hand - reserved`.

### `reservations`
| Column            | Type    | Notes                                            |
|-------------------|---------|--------------------------------------------------|
| `id`              | TEXT PK | UUID4                                            |
| `order_id`        | TEXT    | Caller's order reference                         |
| `idempotency_key` | TEXT    | `UNIQUE`; safe client retries                    |
| `sku`             | TEXT FK | References `stock_items(sku)`                    |
| `quantity`        | INTEGER | `CHECK (quantity > 0)`                           |
| `status`          | TEXT    | `ACTIVE`, `CONFIRMED`, `RELEASED`, `EXPIRED`     |
| `created_at`      | REAL    | Epoch seconds (UTC)                              |
| `expires_at`      | REAL    | Epoch seconds (UTC); only meaningful while ACTIVE|

## Key algorithms

### Reserve (the concurrency-critical path)
1. Open a connection and take the write lock immediately
   (`BEGIN IMMEDIATE`), so writers are serialised at the database, not by
   hope or by a process-local lock. This also protects multiple processes
   sharing one database file.
2. Idempotency check inside the same transaction: if the
   `idempotency_key` already exists with the same order/SKU/quantity, return
   the existing reservation unchanged; if it exists with a *different*
   payload, raise a conflict error.
3. Claim stock with a single conditional, version-checked update:

   ```sql
   UPDATE stock_items
      SET reserved = reserved + :qty, version = version + 1
    WHERE sku = :sku
      AND version = :expected_version
      AND on_hand - reserved >= :qty;
   ```

   The availability test and the increment are one atomic statement, so two
   racing requests cannot both see "enough stock" and both succeed. If the
   update touches 0 rows, the request is rejected as insufficient stock
   (or retried if only the version moved).
4. Insert the reservation row and `COMMIT`. Any failure rolls the whole
   transaction back — stock is never half-claimed.

This is defence in depth: `BEGIN IMMEDIATE` serialises writers, the
conditional update makes overselling impossible even if isolation is later
relaxed (e.g. on PostgreSQL with `READ COMMITTED`), and `version` gives
optimistic-locking detection for callers that read-then-write.

### Confirm / release / expire (guarded state transitions)
Every transition is a conditional update on the current status:

```sql
UPDATE reservations SET status = 'CONFIRMED'
 WHERE id = :id AND status = 'ACTIVE';
```

Only the caller whose update touches 1 row adjusts stock
(confirm: `on_hand -= qty, reserved -= qty`; release/expire:
`reserved -= qty`), inside the same transaction. A double-confirm, a
release racing the expiry sweeper, or two sweepers at once can therefore
never decrement stock twice. Confirming an already-confirmed reservation is
an idempotent no-op that returns the reservation; confirming an expired or
released one is an error.

### Expiry sweeper (background job)
`ReservationSweeper` runs a daemon thread that wakes every
`interval_seconds`, selects ACTIVE reservations with `expires_at <= now`,
and expires them one transaction each using the guarded transition above.
The sweep logic is also exposed as a synchronous `run_once()` so it can be
driven by cron/systemd timers in production and tested deterministically
without sleeping. Time comes from an injectable clock.

### Localisation (English / Hindi / Gujarati from day one)
No user-facing string is hard-coded in logic. Errors carry a stable
`message_key` plus parameters; `MessageCatalog` renders them from
`locales/en.json`, `locales/hi.json`, `locales/gu.json` with English
fallback for a missing key or unknown locale. Adding a language is adding
one JSON file — no code change. A test asserts every locale defines exactly
the same keys, so a translation can never silently drift.

## Edge cases handled

- **Parallel orders for the last units** — exactly `on_hand` units are
  promised; the rest get a localised insufficient-stock error (proven by
  thread-barrier tests).
- **Client retry after a timeout** — same idempotency key returns the same
  reservation; stock is claimed once, even under parallel retries.
- **Idempotency key reused for a different order** — explicit conflict error.
- **Reservation expires while being confirmed** — guarded transition lets
  exactly one of confirm/expire win; the loser sees a clean error or no-op.
- **Double release / double sweep** — stock is returned exactly once.
- **Invalid input** — non-positive or non-integer quantity, empty SKU/order,
  non-positive TTL, unknown SKU, unknown reservation: all rejected with
  typed, localisable errors before any write.
- **Crash mid-transaction** — SQLite rollback leaves stock and reservations
  consistent; WAL mode + `busy_timeout` absorb writer contention.
- **Clock** — all timestamps are UTC epoch seconds from an injectable clock,
  so expiry behaviour is deterministic in tests.

## Deliberate scope limits (Stage 1)

- One SKU per reservation. Multi-line orders compose by reserving each line
  with keys derived from the order id (`order-42:BOOK-MATH-5`); a future
  stage can wrap lines in one transaction for all-or-nothing orders.
- SQLite suits a single-node NGO deployment. The conditional-update design
  moves to PostgreSQL unchanged; only the connection layer changes.
- No HTTP layer yet: the service is a library plus a small CLI demo, ready
  to sit behind FastAPI in a later stage.
