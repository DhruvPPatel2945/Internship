import tempfile
import time
import unittest
from pathlib import Path

from inventory_reservation import (
    InsufficientStockError,
    MessageCatalog,
    ReservationNotActiveError,
    ReservationService,
    ReservationStatus,
    ReservationSweeper,
)
try:
    from test_reservations import FakeClock
except ImportError:  # running as tests.test_expiry_and_i18n
    from tests.test_reservations import FakeClock


class ExpiryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.clock = FakeClock()
        self.service = ReservationService(
            Path(self.tmp.name) / "inventory.db", clock=self.clock
        )
        self.service.add_stock("TABLET", 5)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def reserve(self, qty=5, ttl=60, key="key-1", order="order-1"):
        return self.service.reserve(
            order_id=order,
            sku="TABLET",
            quantity=qty,
            idempotency_key=key,
            ttl_seconds=ttl,
        )

    def test_sweeper_releases_expired_reservation_stock(self):
        reservation = self.reserve()
        self.assertEqual(self.service.get_stock("TABLET").available, 0)

        self.clock.advance(61)
        expired = ReservationSweeper(self.service).run_once()

        self.assertEqual([r.id for r in expired], [reservation.id])
        self.assertEqual(expired[0].status, ReservationStatus.EXPIRED)
        stock = self.service.get_stock("TABLET")
        self.assertEqual((stock.reserved, stock.available), (0, 5))

    def test_sweeper_leaves_live_reservations_alone_and_is_repeatable(self):
        self.reserve(ttl=600)
        sweeper = ReservationSweeper(self.service)
        self.assertEqual(sweeper.run_once(), [])
        self.clock.advance(601)
        self.assertEqual(len(sweeper.run_once()), 1)
        # Second sweep: nothing left to expire, stock returned exactly once.
        self.assertEqual(sweeper.run_once(), [])
        self.assertEqual(self.service.get_stock("TABLET").available, 5)

    def test_expired_stock_can_be_reserved_by_another_order(self):
        self.reserve()
        self.clock.advance(61)
        ReservationSweeper(self.service).run_once()
        second = self.reserve(key="key-2", order="order-2")
        self.assertEqual(second.status, ReservationStatus.ACTIVE)

    def test_confirm_after_ttl_fails_and_frees_stock_even_without_sweep(self):
        reservation = self.reserve()
        self.clock.advance(61)
        with self.assertRaises(ReservationNotActiveError):
            self.service.confirm(reservation.id)
        final = self.service.get_reservation(reservation.id)
        self.assertEqual(final.status, ReservationStatus.EXPIRED)
        self.assertEqual(self.service.get_stock("TABLET").available, 5)

    def test_background_sweeper_thread_expires_automatically(self):
        service = ReservationService(Path(self.tmp.name) / "live.db")
        service.add_stock("TABLET", 2)
        reservation = service.reserve(
            order_id="order-live",
            sku="TABLET",
            quantity=2,
            idempotency_key="key-live",
            ttl_seconds=0.2,
        )
        with ReservationSweeper(service, interval_seconds=0.02):
            deadline = time.time() + 5
            while time.time() < deadline:
                if service.get_stock("TABLET").available == 2:
                    break
                time.sleep(0.02)
        final = service.get_reservation(reservation.id)
        self.assertEqual(final.status, ReservationStatus.EXPIRED)
        self.assertEqual(service.get_stock("TABLET").available, 2)


class LocalisationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.catalog = MessageCatalog()

    def test_all_locales_define_exactly_the_same_keys(self):
        english = self.catalog.keys("en")
        self.assertTrue(english)
        for locale in ("hi", "gu"):
            with self.subTest(locale=locale):
                self.assertEqual(self.catalog.keys(locale), english)

    def test_error_renders_in_english_hindi_and_gujarati(self):
        error = InsufficientStockError(sku="BOOK-KIT", available=2, requested=5)
        rendered = {
            locale: error.render(self.catalog, locale)
            for locale in ("en", "hi", "gu")
        }
        for text in rendered.values():
            self.assertIn("BOOK-KIT", text)
            self.assertIn("2", text)
            self.assertIn("5", text)
        # Three genuinely different translations, not copies of English.
        self.assertEqual(len(set(rendered.values())), 3)

    def test_unknown_locale_falls_back_to_english(self):
        text = self.catalog.render("status.active", "fr")
        self.assertEqual(text, self.catalog.render("status.active", "en"))

    def test_status_labels_are_localised(self):
        labels = {
            self.catalog.render(ReservationStatus.ACTIVE.message_key, locale)
            for locale in ("en", "hi", "gu")
        }
        self.assertEqual(len(labels), 3)


if __name__ == "__main__":
    unittest.main()
