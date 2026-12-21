"""Small CLI demo. All printed text comes from the message catalog."""

from __future__ import annotations

import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from .errors import ReservationError
from .i18n import DEFAULT_LOCALE, SUPPORTED_LOCALES, MessageCatalog
from .models import Reservation
from .service import ReservationService
from .sweeper import ReservationSweeper


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    catalog = MessageCatalog()
    locale = DEFAULT_LOCALE
    db_path = "inventory.db"

    # Pull global options out wherever they appear before the command.
    remaining: list[str] = []
    index = 0
    while index < len(args):
        arg = args[index]
        if arg == "--locale" and index + 1 < len(args):
            locale = args[index + 1] if args[index + 1] in SUPPORTED_LOCALES else DEFAULT_LOCALE
            index += 2
        elif arg == "--db" and index + 1 < len(args):
            db_path = args[index + 1]
            index += 2
        else:
            remaining.append(arg)
            index += 1

    if not remaining:
        print(catalog.render("cli.usage", locale))
        return 2

    command, params = remaining[0], remaining[1:]
    try:
        if command == "demo":
            return _demo(catalog, locale)
        service = ReservationService(db_path, catalog=catalog)
        return _dispatch(service, catalog, locale, command, params)
    except ReservationError as error:
        print(error.render(catalog, locale))
        return 1
    except (ValueError, IndexError):
        print(catalog.render("cli.usage", locale))
        return 2


def _dispatch(
    service: ReservationService,
    catalog: MessageCatalog,
    locale: str,
    command: str,
    params: list[str],
) -> int:
    if command == "add-stock":
        stock = service.add_stock(params[0], int(params[1]))
        print(
            catalog.render(
                "cli.stock_added",
                locale,
                sku=stock.sku,
                on_hand=stock.on_hand,
                reserved=stock.reserved,
                available=stock.available,
            )
        )
    elif command == "reserve":
        ttl = float(params[4]) if len(params) > 4 else 900.0
        reservation = service.reserve(
            order_id=params[0],
            sku=params[1],
            quantity=int(params[2]),
            idempotency_key=params[3],
            ttl_seconds=ttl,
        )
        print(_reservation_line(catalog, locale, reservation, created=True))
    elif command == "confirm":
        reservation = service.confirm(params[0])
        print(_reservation_line(catalog, locale, reservation, created=False))
    elif command == "release":
        reservation = service.release(params[0])
        print(_reservation_line(catalog, locale, reservation, created=False))
    elif command == "stock":
        stock = service.get_stock(params[0])
        print(
            catalog.render(
                "cli.stock_report",
                locale,
                sku=stock.sku,
                on_hand=stock.on_hand,
                reserved=stock.reserved,
                available=stock.available,
            )
        )
    elif command == "sweep":
        expired = ReservationSweeper(service).run_once()
        print(catalog.render("cli.sweep_done", locale, count=len(expired)))
    else:
        print(catalog.render("cli.usage", locale))
        return 2
    return 0


def _reservation_line(
    catalog: MessageCatalog, locale: str, reservation: Reservation, *, created: bool
) -> str:
    status = catalog.render(reservation.status.message_key, locale)
    if created:
        expires = datetime.fromtimestamp(
            reservation.expires_at, tz=timezone.utc
        ).isoformat()
        return catalog.render(
            "cli.reservation_created",
            locale,
            reservation_id=reservation.id,
            order_id=reservation.order_id,
            quantity=reservation.quantity,
            sku=reservation.sku,
            status=status,
            expires_at=expires,
        )
    return catalog.render(
        "cli.reservation_updated",
        locale,
        reservation_id=reservation.id,
        quantity=reservation.quantity,
        sku=reservation.sku,
        status=status,
    )


def _demo(catalog: MessageCatalog, locale: str) -> int:
    print(catalog.render("cli.demo_heading", locale))
    with tempfile.TemporaryDirectory() as tmp:
        service = ReservationService(Path(tmp) / "demo.db", catalog=catalog)
        service.add_stock("BOOK-KIT", 5)
        held = None
        for team in ("team-a", "team-b", "team-c", "team-d"):
            try:
                reservation = service.reserve(
                    order_id=team,
                    sku="BOOK-KIT",
                    quantity=2,
                    idempotency_key=f"demo-{team}",
                    ttl_seconds=1,
                )
                held = held or reservation
                print(_reservation_line(catalog, locale, reservation, created=True))
            except ReservationError as error:
                print(error.render(catalog, locale))
        stock = service.get_stock("BOOK-KIT")
        print(
            catalog.render(
                "cli.stock_report",
                locale,
                sku=stock.sku,
                on_hand=stock.on_hand,
                reserved=stock.reserved,
                available=stock.available,
            )
        )
        time.sleep(1.1)
        expired = ReservationSweeper(service).run_once()
        print(catalog.render("cli.sweep_done", locale, count=len(expired)))
        stock = service.get_stock("BOOK-KIT")
        print(
            catalog.render(
                "cli.stock_report",
                locale,
                sku=stock.sku,
                on_hand=stock.on_hand,
                reserved=stock.reserved,
                available=stock.available,
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
