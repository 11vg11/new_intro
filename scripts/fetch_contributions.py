#!/usr/bin/env python3
"""
fetch_contributions.py — Scrape GitHub contribution data without a token.

GitHub serves your public contribution calendar as HTML at:
  https://github.com/users/<username>/contributions

This script:
  1. Fetches that page with requests.
  2. Parses each <td data-date="..."> cell and its <tool-tip> for the exact count.
  3. Derives stats: current streak, longest streak, best day, monthly totals.
  4. Writes data/contributions.json consumed by render_heatmap_svg.py.

Usage:
    python scripts/fetch_contributions.py

Env:
    GITHUB_USER  — GitHub username (default: 11vg11)
"""

import json
import re
import urllib.request
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Optional

try:
    from .config import DATA_DIR, get_github_user
except ImportError:  # pragma: no cover - direct script execution
    from config import DATA_DIR, get_github_user

try:
    import requests
    from bs4 import BeautifulSoup
except ImportError:
    requests = None
    BeautifulSoup = None

# ── Config ────────────────────────────────────────────────────────────────────
ROOT      = Path(__file__).parent.parent
OUT_PATH  = DATA_DIR / "contributions.json"
USERNAME  = get_github_user()
URL       = f"https://github.com/users/{USERNAME}/contributions"
HEADERS   = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml",
}
TIMEOUT   = 20   # seconds


_TOOLTIP_COUNT = re.compile(r"^\s*(\d[\d,]*|No)\s+contributions?", re.IGNORECASE)
_LEVEL_GUESS = [0, 1, 3, 6, 10]


def tooltip_to_count(text: str) -> Optional[int]:
    """'3 contributions on May 1st.' -> 3, 'No contributions on …' -> 0."""
    match = _TOOLTIP_COUNT.match(text or "")
    if not match:
        return None
    raw = match.group(1)
    return 0 if raw.lower() == "no" else int(raw.replace(",", ""))


def level_to_count(raw_level: Optional[str]) -> int:
    """Last-resort estimate when GitHub gives only the colour level."""
    try:
        level = int(raw_level or 0)
    except ValueError:
        level = 0
    return _LEVEL_GUESS[level] if 0 <= level < len(_LEVEL_GUESS) else 0


class ContributionHTMLParser(HTMLParser):
    """Stdlib fallback parser: collects day cells and their <tool-tip> labels."""

    def __init__(self):
        super().__init__()
        self.cells: list[dict] = []          # {date, id, level, label}
        self.tooltips: dict[str, str] = {}   # td id -> tooltip text
        self._tooltip_for: Optional[str] = None
        self._tooltip_buf: list[str] = []

    def handle_starttag(self, tag, attrs):
        attr_dict = dict(attrs)
        tag = tag.lower()
        if tag == "td" and attr_dict.get("data-date"):
            self.cells.append({
                "date": attr_dict["data-date"],
                "id": attr_dict.get("id"),
                "level": attr_dict.get("data-level"),
                "label": attr_dict.get("aria-label"),
            })
        elif tag == "tool-tip" and attr_dict.get("for"):
            self._tooltip_for = attr_dict["for"]
            self._tooltip_buf = []

    def handle_data(self, data):
        if self._tooltip_for is not None:
            self._tooltip_buf.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "tool-tip" and self._tooltip_for is not None:
            self.tooltips[self._tooltip_for] = "".join(self._tooltip_buf).strip()
            self._tooltip_for = None


# ── Helpers ───────────────────────────────────────────────────────────────────

def fetch_html() -> str:
    print(f"[fetch_contributions] Fetching {URL} …")
    try:
        if requests is not None:
            resp = requests.get(URL, headers=HEADERS, timeout=TIMEOUT)
            resp.raise_for_status()
            return resp.text

        req = urllib.request.Request(URL, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            charset = resp.headers.get_content_charset("utf-8")
            return resp.read().decode(charset, "replace")
    except Exception as exc:
        raise RuntimeError(f"Unable to fetch contribution data for {USERNAME}: {exc}") from exc


def _resolve(cells: list[dict], tooltips: dict[str, str]) -> tuple[dict[str, int], int]:
    """Turn raw cells into {date: count}. Returns (days, n_estimated)."""
    days: dict[str, int] = {}
    estimated = 0
    for cell in cells:
        count = None
        if cell.get("id") and cell["id"] in tooltips:
            count = tooltip_to_count(tooltips[cell["id"]])
        if count is None and cell.get("label"):
            count = tooltip_to_count(cell["label"])
        if count is None:
            count = level_to_count(cell.get("level"))
            estimated += 1
        days[cell["date"]] = count
    return days, estimated


def parse_days(html: str) -> dict[str, int]:
    """Return {date_str: count} using GitHub's exact tooltip counts when present."""
    if BeautifulSoup is not None:
        soup = BeautifulSoup(html, "html.parser")
        tooltips = {
            tip.get("for"): tip.get_text(strip=True)
            for tip in soup.find_all("tool-tip")
            if tip.get("for")
        }
        cells = [
            {
                "date": td.get("data-date"),
                "id": td.get("id"),
                "level": td.get("data-level"),
                "label": td.get("aria-label"),
            }
            for td in soup.find_all("td", attrs={"data-date": True})
        ]
    else:
        parser = ContributionHTMLParser()
        parser.feed(html)
        cells, tooltips = parser.cells, parser.tooltips

    days, estimated = _resolve(cells, tooltips)
    if estimated:
        print(f"[fetch_contributions] WARNING: {estimated} day(s) had no exact count; "
              "estimated from colour level.")
    return days


def compute_stats(days: dict[str, int], today: Optional[date] = None) -> dict:
    if not days:
        return {}

    today = today or date.today()
    sorted_dates = sorted(days.keys())
    total        = sum(days.values())
    best_day     = max(sorted_dates, key=days.__getitem__)
    active_days  = sum(1 for c in days.values() if c > 0)

    # ── Current streak ────────────────────────────────────────────────────────
    # Today still counts as "in progress": if it has no contributions yet, the
    # streak is measured up to yesterday (same rule GitHub streak cards use).
    check = today
    if days.get(check.isoformat(), 0) == 0:
        check -= timedelta(days=1)
    current_streak = 0
    while days.get(check.isoformat(), 0) > 0:
        current_streak += 1
        check -= timedelta(days=1)

    # ── Longest streak (consecutive calendar days, not consecutive keys) ──────
    longest_streak = streak = 0
    prev: Optional[date] = None
    for ds in sorted_dates:
        d = date.fromisoformat(ds)
        if days[ds] > 0:
            streak = streak + 1 if prev is not None and (d - prev).days == 1 and days[prev.isoformat()] > 0 else 1
            longest_streak = max(longest_streak, streak)
        else:
            streak = 0
        prev = d

    # ── Monthly + weekday totals ──────────────────────────────────────────────
    monthly: dict[str, int] = {}
    weekday = [0] * 7   # Mon..Sun
    for ds, cnt in days.items():
        monthly[ds[:7]] = monthly.get(ds[:7], 0) + cnt
        weekday[date.fromisoformat(ds).weekday()] += cnt

    names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    busiest = max(range(7), key=weekday.__getitem__)

    return {
        "total": total,
        "active_days": active_days,
        "avg_per_active_day": round(total / active_days, 2) if active_days else 0,
        "best_day": {"date": best_day, "count": days[best_day]},
        "current_streak": current_streak,
        "longest_streak": longest_streak,
        "monthly": monthly,
        "weekday": dict(zip(names, weekday)),
        "busiest_weekday": names[busiest] if total else None,
    }


def main() -> None:
    try:
        html = fetch_html()
    except RuntimeError as exc:
        print(f"[fetch_contributions] ERROR: {exc}")
        raise

    days = parse_days(html)

    if not days:
        print("[fetch_contributions] WARNING: no day cells found — "
              "GitHub may have changed their markup.")

    if not any(days.values()):
        print("[fetch_contributions] INFO: the scraped calendar contains no contributions for this account.")

    stats = compute_stats(days)
    out = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "username": USERNAME,
        "days": days,
        "stats": stats,
    }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(out, indent=2, sort_keys=True), encoding="utf-8")
    print(
        f"[fetch_contributions] ✓ {len(days)} days · "
        f"total={stats.get('total', '?')} · "
        f"streak={stats.get('current_streak', '?')} · "
        f"best={stats.get('best_day', {}).get('date', '?')}"
        f"({stats.get('best_day', {}).get('count', '?')})"
    )
    print(f"[fetch_contributions] → {OUT_PATH}")


if __name__ == "__main__":
    main()
