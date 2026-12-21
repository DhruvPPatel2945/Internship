"""Parallel-order tests: the no-overselling proof.

Every worker waits on a barrier so all requests hit the database at the
same moment — the worst case for race conditions, not a polite queue.
"""

import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from inventory_reservation import (
    InsufficientStockError,
    ReservationService,
)


class ConcurrencyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "inventory.db"
        self.service = ReservationService(self.db_path)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_parallel_orders(self, *, workers: int, quantity_each: int):
        barrier = threading.Barrier(workers)

        def place_order(index: int):
            # A separate service instance per worker simulates separate
            # field-team processes sharing one database.
            service = ReservationService(self.db_path)
            barrier.wait(timeout=30)
            try:
                return service.reserve(
                    order_id=f"order-{index}",
                    sku="BOOK-KIT",
                    quantity=quantity_each,
                    idempotency_key=f"key-{index}",
                    ttl_seconds=900,
                )
            except InsufficientStockError:
                return None

        with ThreadPoolExecutor(max_workers=workers) as pool:
            return list(pool.map(place_order, range(workers)))

    def test_50_parallel_orders_for_25_units_never_oversell(self):
        self.service.add_stock("BOOK-KIT", 25)
        results = self.run_parallel_orders(workers=50, quantity_each=1)
        successes = [r for r in results if r is not None]
        failures = [r for r in results if r is None]

        self.assertEqual(len(successes), 25)
        self.assertEqual(len(failures), 25)
        self.assertEqual(len({r.id for r in successes}), 25)

        stock = self.service.get_stock("BOOK-KIT")
        self.assertEqual((stock.on_hand, stock.reserved, stock.available), (25, 25, 0))

    def test_parallel_multi_unit_orders_respect_the_limit(self):
        # 40 teams x 3 kits against 100 kits: floor(100/3) = 33 orders fit.
        self.service.add_stock("BOOK-KIT", 100)
        results = self.run_parallel_orders(workers=40, quantity_each=3)
        successes = [r for r in results if r is not None]

        self.assertEqual(len(successes), 33)
        stock = self.service.get_stock("BOOK-KIT")
        self.assertEqual(stock.reserved, 99)
        self.assertEqual(stock.available, 1)
        self.assertLessEqual(stock.reserved, stock.on_hand)

    def test_parallel_retries_with_same_idempotency_key_claim_once(self):
        self.service.add_stock("BOOK-KIT", 10)
        workers = 20
        barrier = threading.Barrier(workers)

        def retry_same_order(_index: int):
            service = ReservationService(self.db_path)
            barrier.wait(timeout=30)
            return service.reserve(
                order_id="order-shared",
                sku="BOOK-KIT",
                quantity=4,
                idempotency_key="shared-key",
                ttl_seconds=900,
            )

        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(retry_same_order, range(workers)))

        self.assertEqual(len({r.id for r in results}), 1)
        stock = self.service.get_stock("BOOK-KIT")
        self.assertEqual(stock.reserved, 4)

    def test_parallel_confirm_and_release_only_one_wins(self):
        self.service.add_stock("BOOK-KIT", 10)
        reservation = self.service.reserve(
            order_id="order-1",
            sku="BOOK-KIT",
            quantity=6,
            idempotency_key="key-1",
            ttl_seconds=900,
        )
        barrier = threading.Barrier(2)
        outcomes = {}

        def act(name, fn):
            service = ReservationService(self.db_path)
            barrier.wait(timeout=30)
            try:
                outcomes[name] = fn(service, reservation.id).status
            except Exception as error:  # loser of the race
                outcomes[name] = type(error).__name__

        threads = [
            threading.Thread(
                target=act, args=("confirm", lambda s, rid: s.confirm(rid))
            ),
            threading.Thread(
                target=act, args=("release", lambda s, rid: s.release(rid))
            ),
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)

        final = self.service.get_reservation(reservation.id)
        stock = self.service.get_stock("BOOK-KIT")
        # Whichever transition won, stock accounting must match it exactly:
        # confirmed -> 4 on hand, 0 reserved; released -> 10 on hand, 0 reserved.
        self.assertEqual(stock.reserved, 0)
        if final.status.value == "CONFIRMED":
            self.assertEqual(stock.on_hand, 4)
        else:
            self.assertEqual(final.status.value, "RELEASED")
            self.assertEqual(stock.on_hand, 10)


if __name__ == "__main__":
    unittest.main()
