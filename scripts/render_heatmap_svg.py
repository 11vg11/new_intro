#!/usr/bin/env python3
"""
render_heatmap_svg.py — Render data/contributions.json as an animated heatmap SVG.

Features:
  • 53-week × 7-day contribution grid in the profile's matrix-green theme.
  • Exact per-day tooltips (<title>), today's cell outlined, future days omitted.
  • One-shot column reveal + a single scanner sweep (CSS, plays once).
    Viewers with prefers-reduced-motion get a static graph.
  • Header with live stat chips, Less→More legend and a weekday activity bar.

Usage:
    python scripts/render_heatmap_svg.py

Reads:   data/contributions.json  (produced by fetch_contributions.py)
Writes:  output/contrib-heatmap.svg
"""

import json
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import List, Optional, Tuple
from xml.sax.saxutils import escape

try:
    from .config import THEME, get_output_paths
except ImportError:  # pragma: no cover - direct script execution
    from config import THEME, get_output_paths

ROOT = Path(__file__).parent.parent
OUTPUT_PATHS = get_output_paths(ROOT)
IN_PATH = OUTPUT_PATHS["contributions"]
OUT_PATH = OUTPUT_PATHS["heatmap"]

# Colour ramp: none → level 1 → … → level 5 (neon top tier glows)
PALETTE = ["#0f1a12", "#0a3d1c", "#0f6b2e", "#1fa443", "#39d353", "#00ff41"]

FONT = "'JetBrains Mono','Fira Code','SFMono-Regular',Consolas,monospace"

# Grid geometry
BOX = 12
GAP = 3
RADIUS = 2
PAD_LEFT = 40
PAD_TOP = 64          # title + stat chips + month labels
PAD_BOT = 46          # legend + weekday bar
PAD_RIGHT = 16

WEEKS = 53
DAYS = 7

GRID_W = WEEKS * (BOX + GAP) - GAP
GRID_H = DAYS * (BOX + GAP) - GAP
SVG_W = PAD_LEFT + GRID_W + PAD_RIGHT
SVG_H = PAD_TOP + GRID_H + PAD_BOT

COL_STAGGER = 0.022
DOW_LABELS = {1: "Mon", 3: "Wed", 5: "Fri"}
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

Cell = Tuple[str, int]


def count_to_level(count: int) -> int:
    if count == 0:  return 0
    if count <= 2:  return 1
    if count <= 5:  return 2
    if count <= 9:  return 3
    if count <= 15: return 4
    return 5


def build_week_grid(days_data: dict, today: Optional[date] = None) -> List[List[Optional[Cell]]]:
    """
    WEEKS columns of DAYS rows (Sun..Sat). The last column is the current week;
    days after `today` are None so they are not drawn.
    """
    today = today or date.today()
    days_since_sunday = (today.weekday() + 1) % 7
    start = today - timedelta(days=days_since_sunday) - timedelta(weeks=WEEKS - 1)

    grid: List[List[Optional[Cell]]] = []
    cur = start
    for _ in range(WEEKS):
        col: List[Optional[Cell]] = []
        for _ in range(DAYS):
            col.append(None if cur > today else (cur.isoformat(), int(days_data.get(cur.isoformat(), 0))))
            cur += timedelta(days=1)
        grid.append(col)
    return grid


def month_labels(grid: List[List[Optional[Cell]]]) -> List[Tuple[int, str]]:
    """[(week_idx, 'Jan'), …] at each month change, skipping labels that would collide."""
    result: List[Tuple[int, str]] = []
    prev_key = None
    for w_idx, col in enumerate(grid):
        first = next((c for c in col if c is not None), None)
        if first is None:
            continue
        y, m = int(first[0][:4]), int(first[0][5:7])
        if (y, m) != prev_key:
            prev_key = (y, m)
            if result and w_idx - result[-1][0] < 3:
                result[-1] = (w_idx, MONTHS[m - 1]) if result[-1][0] == 0 else result[-1]
                continue
            result.append((w_idx, MONTHS[m - 1]))
    return result


def _text(x: float, y: float, body: str, fill: str, size: int = 10, anchor: str = "start",
          weight: str = "400", cls: str = "") -> str:
    c = f' class="{cls}"' if cls else ""
    return (f'  <text{c} x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" '
            f'font-weight="{weight}" text-anchor="{anchor}">{escape(body)}</text>')


def build_svg(data: dict, today: Optional[date] = None, static: bool = False) -> str:
    t = THEME
    days_data = data.get("days", {})
    stats = data.get("stats", {}) or {}
    username = data.get("username", "")
    today = today or date.today()

    grid = build_week_grid(days_data, today)
    parts: List[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{SVG_W}" height="{SVG_H}" '
        f'viewBox="0 0 {SVG_W} {SVG_H}" role="img" '
        f'aria-label="{escape(username)} contribution heatmap: {stats.get("total", 0)} contributions in the last year">',
        "  <style>",
        f"    text {{ font-family: {FONT}; }}",
    ]
    if not static:
        parts += [
            "    .col { opacity: 0; animation: rise .35s ease-out forwards; }",
            "    @keyframes rise { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: none; } }",
            "    .scan { opacity: 0; animation: sweep 2.2s .2s ease-in-out 1 forwards; }",
            f"    @keyframes sweep {{ 0% {{ opacity: .9; transform: translateX(0); }} 90% {{ opacity: .9; }} "
            f"100% {{ opacity: 0; transform: translateX({GRID_W}px); }} }}",
            "    .today { animation: pulse 2s ease-in-out infinite; }",
            "    @keyframes pulse { 50% { stroke-opacity: .25; } }",
            "    @media (prefers-reduced-motion: reduce) { .col { animation: none; opacity: 1; } .scan { display: none; } .today { animation: none; } }",
        ]
    parts += [
        "  </style>",
        "  <defs>",
        '    <filter id="glow" x="-50%" y="-50%" width="200%" height="200%">',
        '      <feGaussianBlur stdDeviation="1.6" result="b"/>',
        '      <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>',
        "    </filter>",
        '    <linearGradient id="beam" x1="0" x2="1">',
        f'      <stop offset="0" stop-color="{t["green"]}" stop-opacity="0"/>',
        f'      <stop offset="1" stop-color="{t["green"]}" stop-opacity=".55"/>',
        "    </linearGradient>",
        "  </defs>",
        f'  <rect x=".5" y=".5" width="{SVG_W - 1}" height="{SVG_H - 1}" rx="10" fill="{t["panel"]}" stroke="{t["border"]}"/>',
    ]

    # ── Header: command line + stat chips ─────────────────────────────────────
    parts.append(
        f'  <text x="{PAD_LEFT - 22}" y="22" font-size="12">'
        f'<tspan fill="{t["green"]}" font-weight="700">$</tspan>'
        f'<tspan fill="{t["white"]}"> git log --author={escape(username)} --since="1 year ago"</tspan>'
        f'<tspan fill="{t["dim"]}"> | heatmap</tspan></text>'
    )
    best = stats.get("best_day") or {}
    chips = [
        ("TOTAL", f'{stats.get("total", 0):,}'),
        ("STREAK", f'{stats.get("current_streak", 0)}d'),
        ("LONGEST", f'{stats.get("longest_streak", 0)}d'),
        ("PEAK", f'{best.get("count", 0)}'),
        ("ACTIVE", f'{stats.get("active_days", 0)}d'),
    ]
    cx = SVG_W - PAD_RIGHT
    for label, value in reversed(chips):
        w = 10 + (len(label) + len(value) + 1) * 6.6
        cx -= w
        parts.append(f'  <rect x="{cx:.1f}" y="9" width="{w:.1f}" height="18" rx="4" fill="#0b2614" stroke="{t["border"]}"/>')
        parts.append(
            f'  <text x="{cx + 5:.1f}" y="22" font-size="11"><tspan fill="{t["dim"]}">{label} </tspan>'
            f'<tspan fill="{t["green"]}" font-weight="700">{escape(value)}</tspan></text>'
        )
        cx -= 6

    # ── Month + weekday labels ────────────────────────────────────────────────
    for w_idx, name in month_labels(grid):
        parts.append(_text(PAD_LEFT + w_idx * (BOX + GAP), PAD_TOP - 7, name, t["dim"]))
    for dow, label in DOW_LABELS.items():
        parts.append(_text(PAD_LEFT - 7, PAD_TOP + dow * (BOX + GAP) + BOX - 2, label, t["dim"], anchor="end"))

    # ── Grid ──────────────────────────────────────────────────────────────────
    today_s = today.isoformat()
    for w_idx, col in enumerate(grid):
        gx = PAD_LEFT + w_idx * (BOX + GAP)
        style = "" if static else f' style="animation-delay:{w_idx * COL_STAGGER:.3f}s"'
        parts.append(f'  <g class="col"{style}>')
        for d_idx, cell in enumerate(col):
            if cell is None:
                continue
            ds, count = cell
            gy = PAD_TOP + d_idx * (BOX + GAP)
            level = count_to_level(count)
            glow = ' filter="url(#glow)"' if level == 5 else ""
            extra = (f' stroke="{t["green"]}" stroke-width="1.5" class="today"' if ds == today_s else "")
            tip = f"{'No' if count == 0 else count} contribution{'' if count == 1 else 's'} on {ds}"
            parts.append(
                f'    <rect x="{gx}" y="{gy}" width="{BOX}" height="{BOX}" rx="{RADIUS}" '
                f'fill="{PALETTE[level]}"{glow}{extra}><title>{escape(tip)}</title></rect>'
            )
        parts.append("  </g>")

    if not static:
        parts.append(
            f'  <rect class="scan" x="{PAD_LEFT - 40}" y="{PAD_TOP - 2}" width="40" height="{GRID_H + 4}" fill="url(#beam)"/>'
        )

    # ── Legend (left) + weekday activity bar (right) ──────────────────────────
    ly = PAD_TOP + GRID_H + 16
    parts.append(_text(PAD_LEFT, ly + BOX - 2, "Less", t["dim"]))
    for i, color in enumerate(PALETTE):
        parts.append(f'  <rect x="{PAD_LEFT + 32 + i * (BOX + 3)}" y="{ly}" width="{BOX}" height="{BOX}" rx="{RADIUS}" fill="{color}"/>')
    parts.append(_text(PAD_LEFT + 36 + len(PALETTE) * (BOX + 3), ly + BOX - 2, "More", t["dim"]))

    weekday = stats.get("weekday") or {}
    if weekday and any(weekday.values()):
        peak = max(weekday.values())
        names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        bar_w, bar_gap, max_h = 26, 6, 14
        x0 = SVG_W - PAD_RIGHT - len(names) * (bar_w + bar_gap) + bar_gap
        parts.append(_text(x0 - 10, ly + BOX - 2, "by weekday", t["dim"], anchor="end"))
        for i, n in enumerate(names):
            v = weekday.get(n, 0)
            h = max(2, round(max_h * v / peak))
            bx = x0 + i * (bar_w + bar_gap)
            fill = t["green"] if v == peak else t["green_dim"]
            parts.append(f'  <rect x="{bx}" y="{ly + max_h - h - 2}" width="{bar_w}" height="{h}" rx="2" fill="{fill}">'
                         f'<title>{n}: {v} contributions</title></rect>')
            parts.append(_text(bx + bar_w / 2, ly + max_h + 11, n, t["dim"], size=9, anchor="middle"))

    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def main() -> None:
    if not IN_PATH.exists():
        print(f"[render_heatmap_svg] ERROR: {IN_PATH} not found.")
        print("  Run fetch_contributions.py first.")
        sys.exit(1)

    data = json.loads(IN_PATH.read_text(encoding="utf-8"))
    svg = build_svg(data)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(svg, encoding="utf-8")
    total = data.get("stats", {}).get("total", "?")
    print(f"[render_heatmap_svg] ✓ {len(data.get('days', {}))} days · {total} contributions → {OUT_PATH} "
          f"({len(svg) // 1024} KB)")


if __name__ == "__main__":
    main()
