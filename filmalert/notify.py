"""Send the weekly push through ntfy.sh with a scheduled delivery time.

The job may run any time on Tuesday morning; ntfy holds the message until
Tuesday 12:00 Europe/Amsterdam, so the push lands at noon in both summer and
winter time.
"""

from __future__ import annotations

import unicodedata
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import httpx

AMSTERDAM = ZoneInfo("Europe/Amsterdam")
TUESDAY = 1  # Monday is 0
NTFY_BASE = "https://ntfy.sh"


def next_tuesday_noon(now: datetime | None = None) -> datetime:
    """The next Tuesday 12:00 Amsterdam time, or today at 12:00 if still ahead."""
    now = (now or datetime.now(AMSTERDAM)).astimezone(AMSTERDAM)
    noon_today = now.replace(hour=12, minute=0, second=0, microsecond=0)

    if now.weekday() == TUESDAY and now < noon_today:
        return noon_today

    days = (TUESDAY - now.weekday()) % 7 or 7
    return (now + timedelta(days=days)).replace(
        hour=12, minute=0, second=0, microsecond=0
    )


def _ascii_header(value: str) -> str:
    """ntfy headers must be latin-1 safe; fold accents and drop the rest."""
    folded = "".join(
        c for c in unicodedata.normalize("NFKD", value) if not unicodedata.combining(c)
    )
    return folded.encode("ascii", "ignore").decode("ascii")


def build_message(matches: list[dict], problems: list[str]) -> tuple[str, str]:
    """Return (title, body) for the push."""
    count = len(matches)
    noun = "film" if count == 1 else "films"
    title = f"Film Alert: {count} {noun} this week"

    lines: list[str] = []
    for match in matches:
        film = match["film"]
        first = match["showings"][0]
        when = datetime.fromisoformat(first["start"]).astimezone(AMSTERDAM)
        mark = " (check)" if match.get("check") else ""
        year = f" ({film['year']})" if film.get("year") else ""
        lines.append(
            f"{film['title']}{year} - {first['cinema']}, {first['city']}, "
            f"{when:%a %d %b %H:%M}{mark}"
        )

    if not lines:
        lines.append("No films from your list are showing in the region.")

    if problems:
        lines.append("")
        lines.append("Problems: " + "; ".join(problems))

    return title, "\n".join(lines)


def send(
    topic: str,
    title: str,
    body: str,
    *,
    click_url: str = "",
    deliver_at: datetime | None = None,
    priority: str = "default",
) -> dict:
    """Publish to an ntfy topic. Returns the server's JSON response."""
    headers = {
        "Title": _ascii_header(title),
        "Priority": priority,
        "Tags": "clapper",
    }
    if click_url:
        headers["Click"] = click_url
    if deliver_at is not None:
        headers["At"] = str(int(deliver_at.timestamp()))

    response = httpx.post(
        f"{NTFY_BASE}/{topic}",
        content=body.encode("utf-8"),
        headers=headers,
        timeout=30.0,
    )
    response.raise_for_status()
    return response.json()
