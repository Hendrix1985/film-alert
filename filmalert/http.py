"""One shared HTTP client: plain user agent, polite delay, no bot-check workarounds."""

from __future__ import annotations

import time

import httpx


class Fetcher:
    """Sequential fetcher that pauses between requests."""

    #: Markers that mean a site is challenging us. We never work around these.
    BOT_CHECK_MARKERS = (
        "cf-browser-verification",
        "just a moment",
        "checking your browser",
        "attention required",
        "enable javascript and cookies to continue",
    )

    def __init__(self, user_agent: str, delay_seconds: float = 3.0) -> None:
        self.delay_seconds = delay_seconds
        self._last_request = 0.0
        self._client = httpx.Client(
            headers={"User-Agent": user_agent, "Accept-Language": "nl,en;q=0.8"},
            timeout=30.0,
            follow_redirects=True,
        )

    def __enter__(self) -> "Fetcher":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def get(self, url: str) -> str:
        """Fetch a page, pausing so we never hammer a host. Raises on error."""
        wait = self.delay_seconds - (time.monotonic() - self._last_request)
        if wait > 0:
            time.sleep(wait)

        response = self._client.get(url)
        self._last_request = time.monotonic()
        response.raise_for_status()

        body = response.text
        lowered = body.lower()
        for marker in self.BOT_CHECK_MARKERS:
            if marker in lowered:
                raise BotCheckError(f"{url} returned a bot check ({marker!r})")
        return body


class BotCheckError(RuntimeError):
    """A source is challenging us; it must be replaced, not worked around."""
