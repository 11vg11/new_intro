#!/usr/bin/env python3
"""
make_info_card.py — Generate a neofetch-style terminal card SVG.

The card looks like a terminal window running `neofetch`:
  • Window chrome (traffic-light buttons + title bar).
  • A typed prompt line, then identity rows from config.get_info_card_rows().
  • A live "telemetry" block read from data/contributions.json
    (total, current/longest streak, best day, busiest weekday).
  • Terminal colour blocks and a blinking cursor.
  • Lines fade in on a short stagger (CSS; plays once). STATIC=1 disables
    animation, and viewers with prefers-reduced-motion get a static card.

Usage:
    python scripts/make_info_card.py

Reads:   data/contributions.json  (optional — telemetry is skipped if absent)
Writes:  output/info-card.svg
"""

import json
import os
from pathlib import Path
from typing import List, Optional, Tuple
from xml.sax.saxutils import escape

try:
    from .config import (DEFAULT_HANDLE, DEFAULT_HOST, THEME, get_github_user,
                         get_info_card_rows, get_output_paths)
except ImportError:  # pragma: no cover - direct script execution
    from config import (DEFAULT_HANDLE, DEFAULT_HOST, THEME, get_github_user,
                        get_info_card_rows, get_output_paths)

ROOT = Path(__file__).parent.parent
OUTPUT_PATHS = get_output_paths(ROOT)
OUTPUT_PATH = OUTPUT_PATHS["info_card"]
DATA_PATH = OUTPUT_PATHS["contributions"]

CARD_W = 520
FONT = "'JetBrains Mono','Fira Code','SFMono-Regular',Consolas,'Courier New',monospace"
FONT_SIZE = 13
CHAR_W = FONT_SIZE * 0.6          # monospace advance, used to place the cursor

PAD_X = 22
BAR_H = 30                        # title bar height
LINE_H = 21
KEY_W = 11                        # key column width in characters

STAGGER = 0.09
FADE = 0.3

Segment = Tuple[str, str, bool]   # (text, colour, bold)


def _static() -> bool:
    return os.environ.get("STATIC", "") == "1"


def load_stats(path: Path = DATA_PATH) -> Optional[dict]:
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("stats") or None
    except (OSError, ValueError):
        return None


def stats_rows(stats: Optional[dict]) -> List[Tuple[str, str]]:
    if not stats:
        return []
    best = stats.get("best_day") or {}
    rows = [
        ("Contribs", f"{stats.get('total', 0):,} contributions"),
        ("Streak", f"{stats.get('current_streak', 0)}d current · {stats.get('longest_streak', 0)}d longest"),
        ("Peak", f"{best.get('count', 0)} on {best.get('date', '—')}"),
    ]
    if stats.get("busiest_weekday"):
        rows.append(("Active", f"{stats.get('active_days', 0)} days · busiest on {stats['busiest_weekday']}"))
    return rows


def text_line(idx: int, y: float, segments: List[Segment]) -> str:
    bold_attr = ' font-weight="700"'
    spans = "".join(
        f'<tspan fill="{color}"{bold_attr if bold else ""}>{escape(text)}</tspan>'
        for text, color, bold in segments
    )
    return f'  <text class="l" style="animation-delay:{idx * STAGGER:.2f}s" x="{PAD_X}" y="{y:.1f}" xml:space="preserve">{spans}</text>'


def build_svg(rows: List[Tuple[str, str]], stats: Optional[dict], *,
              user: str, handle: str = DEFAULT_HANDLE, host: str = DEFAULT_HOST,
              static: bool = False) -> str:
    t = THEME
    telemetry = stats_rows(stats)
    prompt = f"{handle}@{host}"

    # Line plan: prompt, title, separator, rows, [blank, telemetry header, telemetry], blank, colours, prompt+cursor
    n_lines = 3 + len(rows) + (2 + len(telemetry) if telemetry else 0) + 3
    height = BAR_H + 22 + n_lines * LINE_H + 10

    out: List[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{CARD_W}" height="{height}" '
        f'viewBox="0 0 {CARD_W} {height}" role="img" aria-label="{escape(user)} terminal info card">',
        "  <style>",
        f"    text {{ font-family: {FONT}; font-size: {FONT_SIZE}px; }}",
    ]
    if not static:
        out += [
            f"    .l {{ opacity: 0; animation: in {FADE}s ease-out forwards; }}",
            "    @keyframes in { from { opacity: 0; transform: translateX(-6px); } to { opacity: 1; transform: none; } }",
            "    .cur { animation: blink 1.05s steps(1) infinite; }",
            "    @keyframes blink { 50% { opacity: 0; } }",
            "    @media (prefers-reduced-motion: reduce) { .l { animation: none; opacity: 1; } .cur { animation: none; } }",
        ]
    out += [
        "  </style>",
        "  <defs>",
        '    <linearGradient id="bar" x1="0" y1="0" x2="0" y2="1">',
        '      <stop offset="0" stop-color="#161b22"/><stop offset="1" stop-color="#0d1117"/>',
        "    </linearGradient>",
        '    <pattern id="scan" width="4" height="4" patternUnits="userSpaceOnUse">',
        f'      <rect width="4" height="1" fill="{t["green"]}" opacity="0.035"/>',
        "    </pattern>",
        "  </defs>",
        f'  <rect x="0.5" y="0.5" width="{CARD_W - 1}" height="{height - 1}" rx="10" fill="{t["panel"]}" stroke="{t["border"]}"/>',
        f'  <rect x="0.5" y="0.5" width="{CARD_W - 1}" height="{height - 1}" rx="10" fill="url(#scan)"/>',
        f'  <path d="M0.5 {BAR_H} V10.5 a10 10 0 0 1 10 -10 H{CARD_W - 10.5} a10 10 0 0 1 10 10 V{BAR_H} Z" fill="url(#bar)"/>',
        f'  <line x1="0.5" y1="{BAR_H}" x2="{CARD_W - 0.5}" y2="{BAR_H}" stroke="{t["border"]}"/>',
    ]
    for i, color in enumerate((t["red"], t["yellow"], t["traffic_green"])):
        out.append(f'  <circle cx="{18 + i * 18}" cy="{BAR_H / 2}" r="5.5" fill="{color}"/>')
    out.append(
        f'  <text x="{CARD_W / 2}" y="{BAR_H / 2 + 4}" text-anchor="middle" fill="{t["dim"]}" '
        f'style="font-size:11px">{escape(prompt)}: ~ — neofetch</text>'
    )

    y = BAR_H + 26.0
    idx = 0
    lines: List[List[Segment]] = []

    def prompt_segments(cmd: str) -> List[Segment]:
        return [(prompt, t["green"], True), (":", t["dim"], False), ("~", t["mint"], False),
                ("# ", t["dim"], False), (cmd, t["white"], False)]

    lines.append(prompt_segments(f"neofetch --user {user}"))
    lines.append([(handle, t["green"], True), ("@", t["dim"], False), (f"github/{user}", t["white"], True)])
    lines.append([("─" * (len(handle) + len(user) + 8), t["green_dim"], False)])
    for key, val in rows:
        lines.append([(f"{key:<{KEY_W}}", t["green"], True), (val, t["white"], False)])
    if telemetry:
        lines.append([])
        lines.append([("// live telemetry · auto-updated daily", t["dim"], False)])
        for key, val in telemetry:
            lines.append([(f"{key:<{KEY_W}}", t["amber"], True), (val, t["mint"], False)])
    lines.append([])
    lines.append([])   # colour blocks placeholder
    lines.append(prompt_segments(""))

    blocks_line = len(lines) - 2
    for i, segs in enumerate(lines):
        if i == blocks_line:
            palette = ["#0d1117", t["red"], t["traffic_green"], t["yellow"], "#58a6ff", "#bc8cff", "#39c5cf", t["white"]]
            cells = "".join(
                f'<rect x="{PAD_X + j * 22}" y="{y - 11:.1f}" width="20" height="13" rx="2" fill="{c}"/>'
                for j, c in enumerate(palette)
            )
            out.append(f'  <g class="l" style="animation-delay:{idx * STAGGER:.2f}s">{cells}</g>')
        elif segs:
            out.append(text_line(idx, y, segs))
        if segs or i == blocks_line:
            idx += 1
        y += LINE_H

    # Blinking block cursor after the final prompt.
    cursor_x = PAD_X + (len(prompt) + 4) * CHAR_W
    cursor_y = y - LINE_H - 11
    out.append(
        f'  <g class="l" style="animation-delay:{(idx - 1) * STAGGER:.2f}s">'
        f'<rect class="cur" x="{cursor_x:.1f}" y="{cursor_y:.1f}" width="{CHAR_W:.1f}" height="14" fill="{t["green"]}"/></g>'
    )
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main() -> None:
    static = _static()
    svg = build_svg(get_info_card_rows(), load_stats(), user=get_github_user(), static=static)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(svg, encoding="utf-8")
    print(f"[make_info_card] ✓ Saved → {OUTPUT_PATH}  (static={static})")


if __name__ == "__main__":
    main()
