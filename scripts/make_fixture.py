"""Trim a full /<city>/bioscopen sample into a small committed test fixture.

The live sample is ~2.3 MB, too big for the repo, but the bioscopen parser is the
most fragile part of the job and deserves regression coverage. This keeps a few
real cinema blocks verbatim.

    python scripts/make_fixture.py
"""

from pathlib import Path

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "tests" / "samples" / "fl-city-cinemas.html"
OUT = ROOT / "tests" / "fixtures" / "bioscopen-amsterdam.html"
KEEP_CINEMAS = 3
KEEP_HALLS = 4


def main() -> None:
    soup = BeautifulSoup(SRC.read_text(encoding="utf-8"), "html.parser")
    kept = []

    for cinema in soup.select("div.cinema"):
        halls = cinema.select("div.hall")
        if not halls:
            continue  # cinema with nothing playing
        for hall in halls[KEEP_HALLS:]:
            hall.decompose()
        kept.append(str(cinema))
        if len(kept) >= KEEP_CINEMAS:
            break

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(
        "<!doctype html>\n<html lang=\"nl\"><head><meta charset=\"utf-8\">\n"
        "<title>Bioscopen in Amsterdam (trimmed fixture)</title></head><body>\n"
        + "\n".join(kept)
        + "\n</body></html>\n",
        encoding="utf-8",
    )
    print(f"wrote {OUT.relative_to(ROOT)} from {len(kept)} cinemas "
          f"({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
