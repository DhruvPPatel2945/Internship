"""Background job that releases stale (expired) reservations."""

from __future__ import annotations

import logging
import threading

from .models import Reservation
from .service import ReservationService

logger = logging.getLogger(__name__)


class ReservationSweeper:
    """Periodically expires reservations whose TTL has passed.

    `run_once()` is the synchronous core, so production can drive it from
    cron / a systemd timer and tests can call it deterministically.
    `start()` runs the same logic on a daemon thread for a long-lived
    process. Safe to run several sweepers at once: the service's guarded
    transitions guarantee each reservation's stock is freed exactly once.
    """

    def __init__(
        self, service: ReservationService, *, interval_seconds: float = 30.0
    ) -> None:
        if interval_seconds <= 0:
            raise ValueError("interval_seconds must be positive")
        self.service = service
        self.interval_seconds = interval_seconds
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def run_once(self) -> list[Reservation]:
        return self.service.expire_due()

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop, name="reservation-sweeper", daemon=True
        )
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout)
            self._thread = None

    def __enter__(self) -> "ReservationSweeper":
        self.start()
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.stop()

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                self.run_once()
            except Exception:  # a failed sweep must not kill the job
                logger.exception("reservation_sweep_failed")
            self._stop_event.wait(self.interval_seconds)
