#!/usr/bin/env python3
"""
update_readme.py — Keep the README's "recent operations" block fresh.

Fetches the user's public, non-fork repositories from the GitHub REST API,
takes the most recently pushed ones, and rewrites the text between

    <!-- RECENT_REPOS:START -->  …  <!-- RECENT_REPOS:END -->

in README.md. Anything outside the markers is left untouched, and the file is
only written when the block actually changes.

Usage:
    python scripts/update_readme.py

Env:
    GITHUB_USER   — account to list (default: config.DEFAULT_GITHUB_USER)
    GITHUB_TOKEN  — optional; raises the API rate limit (set automatically in Actions)
    RECENT_LIMIT  — number of repos to show (default: 5)
"""

import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

try:
    from .config import ROOT, get_github_user
except ImportError:  # pragma: no cover - direct script execution
    from config import ROOT, get_github_user

README = ROOT / "README.md"
START = "<!-- RECENT_REPOS:START -->"
END = "<!-- RECENT_REPOS:END -->"
BLOCK_RE = re.compile(re.escape(START) + r".*?" + re.escape(END), re.DOTALL)

# Repos that should never appear in the list (profile/meta repos).
EXCLUDE = {"new_intro", "volodya_gevorgyan", "11vg11"}


def fetch_repos(user: str, token: Optional[str] = None) -> List[dict]:
    url = f"https://api.github.com/users/{user}/repos?per_page=100&sort=pushed&type=owner"
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-readme-updater"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=20) as resp:
        return json.load(resp)


def relative_time(iso: str, now: Optional[datetime] = None) -> str:
    now = now or datetime.now(timezone.utc)
    then = datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    secs = max(0, int((now - then).total_seconds()))
    for unit, size in (("y", 31536000), ("mo", 2592000), ("d", 86400), ("h", 3600), ("m", 60)):
        if secs >= size:
            return f"{secs // size}{unit} ago"
    return "just now"


def _cell(text: str) -> str:
    return (text or "").replace("|", "\\|").replace("\n", " ").strip()


def render_block(repos: List[dict], limit: int = 5, now: Optional[datetime] = None) -> str:
    picked = [
        r for r in repos
        if not r.get("fork") and not r.get("archived") and r.get("name", "").lower() not in EXCLUDE
    ]
    picked.sort(key=lambda r: r.get("pushed_at") or "", reverse=True)
    picked = picked[:limit]

    lines = [START, "", "| Repository | Brief | Lang | Last push |", "|:---|:---|:---:|:---:|"]
    for r in picked:
        desc = _cell(r.get("description") or "—")
        if len(desc) > 80:
            desc = desc[:77].rstrip() + "…"
        lang = f"`{_cell(r['language']).upper()}`" if r.get("language") else "—"
        lines.append(
            f"| **[{_cell(r['name'])}]({r['html_url']})** | {desc} | {lang} | "
            f"`{relative_time(r['pushed_at'], now)}` |"
        )
    if not picked:
        lines.append("| — | No public repositories yet | — | — |")
    lines += ["", END]
    return "\n".join(lines)


def update_text(readme: str, block: str) -> str:
    if not BLOCK_RE.search(readme):
        raise ValueError(f"README is missing the {START} / {END} markers")
    return BLOCK_RE.sub(lambda _: block, readme, count=1)


def main() -> int:
    user = get_github_user()
    limit = int(os.environ.get("RECENT_LIMIT", "5"))
    try:
        repos = fetch_repos(user, os.environ.get("GITHUB_TOKEN"))
    except Exception as exc:  # network/API failure must not break the daily job
        print(f"[update_readme] WARNING: could not list repos for {user}: {exc}; README left unchanged.")
        return 0

    text = README.read_text(encoding="utf-8")
    new_text = update_text(text, render_block(repos, limit))
    if new_text == text:
        print("[update_readme] README already up to date.")
        return 0
    README.write_text(new_text, encoding="utf-8")
    print(f"[update_readme] ✓ Recent operations refreshed ({min(limit, len(repos))} repos max).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
