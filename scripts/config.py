from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
DATA_DIR = ROOT / "data"
PHOTOS_DIR = ROOT / "photos"
OUTPUT_DIR = ROOT / "output"

DEFAULT_GITHUB_USER = "11vg11"
DEFAULT_HANDLE = "root"
DEFAULT_HOST = "gevorgyan"
DEFAULT_PHOTO_CANDIDATES = [
    "avatar.jpg",
    "avatar.jpeg",
    "photo.jpg",
    "photo.jpeg",
    "profile.jpg",
    "profile.jpeg",
    "portrait.jpg",
    "portrait.jpeg",
    "image.jpg",
    "image.jpeg",
]
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}


def get_output_paths(root: Optional[Path] = None) -> dict[str, Path]:
    base = (root or ROOT).resolve()
    output_dir = base / "output"
    return {
        "dir": output_dir,
        "heatmap": output_dir / "contrib-heatmap.svg",
        "ascii": output_dir / "avi-ascii.svg",
        "info_card": output_dir / "info-card.svg",
        "prepared_photo": base / "source-prepped.png",
        "contributions": base / "data" / "contributions.json",
    }


def get_github_user() -> str:
    return os.environ.get("GITHUB_USER", DEFAULT_GITHUB_USER)


# ── Shared "matrix" theme used by every generated SVG ────────────────────────
THEME = {
    "bg": "#0d1117",
    "panel": "#010409",
    "border": "#1f6f3f",
    "green": "#00ff41",
    "green_soft": "#39ff14",
    "green_dim": "#2ea043",
    "mint": "#7dff9a",
    "white": "#e6edf3",
    "dim": "#7d8590",
    "amber": "#ffb000",
    "red": "#ff5f56",
    "yellow": "#ffbd2e",
    "traffic_green": "#27c93f",
}


def get_info_card_rows() -> list[tuple[str, str]]:
    """(key, value) rows for the neofetch-style card. Edit to personalise."""
    return [
        ("OS", "Linux · macOS"),
        ("Host", "Picsart Academy — Cybersecurity Track"),
        ("Uni", "Sapienza University of Rome — Erasmus"),
        ("Focus", "Secure infra · Linux · Automation"),
        ("Shell", "bash · python · C · javascript"),
        ("Tooling", "Docker · Terraform · Wireshark · Git"),
        ("Location", "Yerevan, Armenia"),
    ]
