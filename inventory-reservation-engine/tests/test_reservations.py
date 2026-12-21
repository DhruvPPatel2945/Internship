import tempfile
import unittest
from pathlib import Path

from inventory_reservation import (
    IdempotencyConflictError,
    InsufficientStockError,
    InvalidQuantityError,
    InvalidTtlError,
    ReservationNotActiveError,
    ReservationService,
    ReservationStatus,
    UnknownReservationError,
    UnknownSkuError,
)


class FakeClock:
    def __init__(self, now: float = 1_700_000_000.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class ReservationServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.clock = FakeClock()
        self.service = ReservationService(
            Path(self.tmp.name) / "inventory.db", clock=self.clock
        )
        self.service.add_stock("BOOK-MATH-5", 10)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def reserve(self, order="order-1", qty=3, key="key-1", ttl=900):
        return self.service.reserve(
            order_id=order,
            sku="BOOK-MATH-5",
            quantity=qty,
            idempotency_key=key,
            ttl_seconds=ttl,
        )

    def test_reserve_reduces_available_but_not_on_hand(self):
        reservation = self.reserve()
        stock = self.service.get_stock("BOOK-MATH-5")
        self.assertEqual(reservation.status, ReservationStatus.ACTIVE)
        self.assertEqual((stock.on_hand, stock.reserved, stock.available), (10, 3, 7))

    def test_reserve_more_than_available_is_rejected_without_side_effects(self):
        with self.assertRaises(InsufficientStockError) as ctx:
            self.reserve(qty=11)
        self.assertEqual(ctx.exception.params["available"], 10)
        stock = self.service.get_stock("BOOK-MATH-5")
        self.assertEqual((stock.reserved, stock.available), (0, 10))

    def test_exactly_all_stock_can_be_reserved_then_nothing_more(self):
        self.reserve(qty=10)
        with self.assertRaises(InsufficientStockError):
            self.reserve(order="order-2", qty=1, key="key-2")

    def test_confirm_moves_units_out_of_on_hand(self):
        reservation = self.reserve()
        confirmed = self.service.confirm(reservation.id)
        stock = self.service.get_stock("BOOK-MATH-5")
        self.assertEqual(confirmed.status, ReservationStatus.CONFIRMED)
        self.assertEqual((stock.on_hand, stock.reserved, stock.available), (7, 0, 7))

    def test_double_confirm_is_idempotent_and_decrements_once(self):
        reservation = self.reserve()
        self.service.confirm(reservation.id)
        again = self.service.confirm(reservation.id)
        stock = self.service.get_stock("BOOK-MATH-5")
        self.assertEqual(again.status, ReservationStatus.CONFIRMED)
        self.assertEqual(stock.on_hand, 7)

    def test_release_returns_units_and_double_release_is_noop(self):
        reservation = self.reserve()
        released = self.service.release(reservation.id)
        again = self.service.release(reservation.id)
        stock = self.service.get_stock("BOOK-MATH-5")
        self.assertEqual(released.status, ReservationStatus.RELEASED)
        self.assertEqual(again.status, ReservationStatus.RELEASED)
        self.assertEqual((stock.reserved, stock.available), (0, 10))

    def test_confirmed_reservation_cannot_be_released(self):
        reservation = self.reserve()
        self.service.confirm(reservation.id)
        with self.assertRaises(ReservationNotActiveError):
            self.service.release(reservation.id)

    def test_released_reservation_cannot_be_confirmed(self):
        reservation = self.reserve()
        self.service.release(reservation.id)
        with self.assertRaises(ReservationNotActiveError):
            self.service.confirm(reservation.id)

    def test_idempotent_retry_returns_same_reservation_and_claims_once(self):
        first = self.reserve()
        retry = self.reserve()
        stock = self.service.get_stock("BOOK-MATH-5")
        self.assertEqual(first.id, retry.id)
        self.assertEqual(stock.reserved, 3)

    def test_idempotency_key_reused_for_different_payload_conflicts(self):
        self.reserve()
        with self.assertRaises(IdempotencyConflictError):
            self.reserve(order="order-2", qty=1)  # same key, different order

    def test_add_stock_tops_up_existing_sku(self):
        stock = self.service.add_stock("BOOK-MATH-5", 5)
        self.assertEqual(stock.on_hand, 15)

    def test_unknown_sku_and_reservation_raise_typed_errors(self):
        with self.assertRaises(UnknownSkuError):
            self.service.get_stock("NOPE")
        with self.assertRaises(UnknownSkuError):
            self.service.reserve(
                order_id="o", sku="NOPE", quantity=1, idempotency_key="k"
            )
        with self.assertRaises(UnknownReservationError):
            self.service.confirm("missing-id")

    def test_invalid_inputs_are_rejected(self):
        for bad_qty in (0, -1, 1.5, True, "3"):
            with self.subTest(quantity=bad_qty):
                with self.assertRaises(InvalidQuantityError):
                    self.reserve(qty=bad_qty, key=f"bad-{bad_qty!r}")
        with self.assertRaises(InvalidTtlError):
            self.reserve(ttl=0)
        with self.assertRaises(InvalidTtlError):
            self.reserve(ttl=-5, key="key-neg-ttl")
        stock = self.service.get_stock("BOOK-MATH-5")
        self.assertEqual(stock.reserved, 0)


if __name__ == "__main__":
    unittest.main()
