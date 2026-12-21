# Inventory Reservation Engine — Non-profit

A concurrency-safe stock reservation module for an NGO running rural
education drives. Field teams reserve limited stock (books, kits, tablets)
against orders; the engine guarantees the same unit is never promised twice,
even when many teams order at the same moment, and automatically releases
reservations that expire unconfirmed.

**Stage 1 · Core Engineering** — design note first ([DESIGN.md](DESIGN.md)),
then clean modular code, automated tests, and English/Hindi/Gujarati
localisation from day one (no hard-coded user-facing strings).

## Features

- **No overselling under concurrency** — stock is claimed with a single
  conditional, version-checked `UPDATE` inside a `BEGIN IMMEDIATE`
  transaction (locking + optimistic versioning together). Proven by tests
  where 50 parallel orders race for 25 units and exactly 25 succeed.
- **Automatic expiry** — a background sweeper thread releases stale
  reservations after their TTL; the same logic is exposed as `run_once()`
  for cron/systemd timers and deterministic tests.
- **Idempotent orders** — retrying with the same idempotency key returns the
  original reservation and claims stock once, even under parallel retries.
- **Guarded state transitions** — confirm/release/expire race safely;
  exactly one wins and stock is adjusted exactly once.
- **Localised from day one** — every user-facing string lives in
  `locales/en.json`, `locales/hi.json`, `locales/gu.json`. Errors carry a
  message key + parameters and render in any supported locale with English
  fallback. A test enforces identical keys across all locales.
- **Zero dependencies** — Python 3.11+ standard library only (SQLite).

## Project layout

```
DESIGN.md                     design note: data model, algorithms, edge cases
src/inventory_reservation/
  models.py                   StockItem, Reservation, ReservationStatus
  errors.py                   typed errors carrying localisation keys
  i18n.py                     MessageCatalog (en / hi / gu, English fallback)
  locales/{en,hi,gu}.json     all user-facing strings
  repository.py               SQLite schema + all SQL (conditional updates)
  service.py                  business rules + transaction boundaries
  sweeper.py                  background expiry job (thread + run_once)
  cli.py                      small CLI demo, fully localised output
tests/
  test_reservations.py        core flows, validation, idempotency
  test_concurrency.py         parallel orders: the no-overselling proof
  test_expiry_and_i18n.py     sweeper behaviour + localisation guarantees
docs/test-report.png          screenshot of the passing test report
```

## Setup

Requires Python 3.11 or newer. No packages to install.

```bash
git clone <your-repository-url>
cd inventory-reservation-engine
```

Optionally install it as a package (provides the `inventory-reservation`
command):

```bash
python -m pip install -e .
```

## Run the demo

```bash
PYTHONPATH=src python -m inventory_reservation demo
PYTHONPATH=src python -m inventory_reservation --locale hi demo
PYTHONPATH=src python -m inventory_reservation --locale gu demo
```

The demo stocks 5 book kits, lets field teams race for them (the order that
would oversell is refused with a localised message), then shows the expiry
sweeper freeing the unconfirmed reservations.

## Use the CLI

```bash
export PYTHONPATH=src
python -m inventory_reservation --db inventory.db add-stock BOOK-MATH-5 100
python -m inventory_reservation --db inventory.db reserve order-42 BOOK-MATH-5 30 order-42-key 900
python -m inventory_reservation --db inventory.db stock BOOK-MATH-5
python -m inventory_reservation --db inventory.db confirm <reservation-id>
python -m inventory_reservation --db inventory.db release <reservation-id>
python -m inventory_reservation --db inventory.db sweep
# add --locale hi or --locale gu to any command for Hindi / Gujarati output
```

## Use it as a library

```python
from inventory_reservation import (
    InsufficientStockError, MessageCatalog, ReservationService, ReservationSweeper,
)

catalog = MessageCatalog()
service = ReservationService("inventory.db", catalog=catalog)
service.add_stock("BOOK-MATH-5", 100)

try:
    reservation = service.reserve(
        order_id="order-42",
        sku="BOOK-MATH-5",
        quantity=30,
        idempotency_key="order-42:BOOK-MATH-5",  # safe to retry
        ttl_seconds=900,                          # auto-release after 15 min
    )
except InsufficientStockError as error:
    print(error.render(catalog, "gu"))  # localised, ready to show the user
else:
    service.confirm(reservation.id)     # dispatch confirmed

# Background job: expire stale reservations every 30 seconds.
sweeper = ReservationSweeper(service, interval_seconds=30)
sweeper.start()
```

## Run the tests

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

The suite covers core reserve/confirm/release flows, validation,
idempotency (including parallel retries), expiry via the sweeper thread and
`run_once()`, localisation key parity across en/hi/gu, and the concurrency
proofs:

- 50 parallel orders for 25 units → exactly 25 succeed, 25 are refused,
  `reserved = 25`, `available = 0`.
- 40 parallel orders of 3 units against 100 → exactly 33 succeed,
  `reserved = 99`, never above `on_hand`.
- Parallel confirm vs release on one reservation → exactly one transition
  wins and stock accounting matches the winner.

![Passing test report](docs/test-report.png)

## How overselling is prevented

1. Every write runs in `BEGIN IMMEDIATE`, so writers serialise at the
   database — across threads *and* processes sharing the file.
2. Stock is claimed by one atomic conditional update
   (`... WHERE version = ? AND on_hand - reserved >= ?`), so the
   availability check and the increment cannot be split by a race.
3. Confirm/release/expire are guarded status transitions; only the caller
   whose update touches the row adjusts stock, exactly once.
4. Any failure rolls the whole transaction back — no half-claimed stock.

See [DESIGN.md](DESIGN.md) for the full data model, algorithms, edge cases,
and the deliberate Stage-1 scope limits (one SKU per reservation, SQLite
with a PostgreSQL-ready design, library + CLI ahead of an HTTP layer).

## Submission checklist

- [x] Design note before code — `DESIGN.md`
- [x] Concurrency-safe reservation logic (locking + optimistic versioning)
- [x] Background job releasing stale reservations — `sweeper.py`
- [x] Tests simulating parallel orders proving no overselling
- [x] English/Hindi/Gujarati localisation, no hard-coded user-facing strings
- [x] README with setup + run instructions
- [x] Screenshot of the passing test report — `docs/test-report.png`
- [ ] Push to GitHub and submit the repository link
