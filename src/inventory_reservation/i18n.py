"""Localisation: every user-facing string lives in locales/*.json.

Logic code never contains display text. Errors and CLI output carry a
stable message key plus parameters, and this catalog renders them in the
requested locale (English / Hindi / Gujarati today; a new language is one
new JSON file, no code change).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

_LOCALES_DIR = Path(__file__).parent / "locales"
DEFAULT_LOCALE = "en"
SUPPORTED_LOCALES = ("en", "hi", "gu")


class MessageCatalog:
    """Loads locale files once and renders messages by key."""

    def __init__(self, locales_dir: Path | None = None) -> None:
        directory = locales_dir or _LOCALES_DIR
        self._messages: dict[str, dict[str, str]] = {}
        for locale in SUPPORTED_LOCALES:
            path = directory / f"{locale}.json"
            with path.open(encoding="utf-8") as handle:
                self._messages[locale] = json.load(handle)

    @property
    def locales(self) -> tuple[str, ...]:
        return tuple(self._messages)

    def keys(self, locale: str) -> set[str]:
        return set(self._messages.get(locale, {}))

    def render(self, key: str, locale: str = DEFAULT_LOCALE, **params: Any) -> str:
        """Render `key` in `locale`, falling back to English, then the key."""
        template = self._messages.get(locale, {}).get(key)
        if template is None:
            template = self._messages[DEFAULT_LOCALE].get(key, key)
        try:
            return template.format(**params)
        except (KeyError, IndexError, ValueError):
            # A broken template must never crash a reservation flow.
            return template
