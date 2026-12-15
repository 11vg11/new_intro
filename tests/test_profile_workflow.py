import tempfile
import unittest
import xml.dom.minidom
from datetime import date, datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from scripts.config import get_info_card_rows, get_output_paths
from scripts.fetch_contributions import compute_stats, parse_days, tooltip_to_count
from scripts.make_info_card import build_svg as build_card
from scripts.render_heatmap_svg import build_svg as build_heatmap, build_week_grid, month_labels
from scripts.run_profile import build_plan
from scripts.update_readme import END, START, render_block, update_text


class FetchContributionsTests(unittest.TestCase):
    def test_parse_days_uses_data_level_fallback(self) -> None:
        html = (
            "<html><body>"
            "<td data-date='2024-01-01' data-level='3' aria-label='3 contributions'></td>"
            "<td data-date='2024-01-02' data-level='1'></td>"
            "</body></html>"
        )

        days = parse_days(html)

        self.assertEqual(days["2024-01-01"], 3)
        self.assertEqual(days["2024-01-02"], 1)

    def test_parse_days_prefers_exact_tooltip_counts(self) -> None:
        # Current GitHub markup: counts live in <tool-tip for="cell-id">, not on the <td>.
        html = (
            "<table><tr>"
            "<td data-date='2026-11-03' id='c-0-1' data-level='4'></td>"
            "<td data-date='2026-11-04' id='c-0-2' data-level='0'></td>"
            "<td data-date='2026-11-05' id='c-0-3' data-level='1'></td>"
            "</tr></table>"
            "<tool-tip for='c-0-1'>17 contributions on November 3rd.</tool-tip>"
            "<tool-tip for='c-0-2'>No contributions on November 4th.</tool-tip>"
            "<tool-tip for='c-0-3'>1 contribution on November 5th.</tool-tip>"
        )
        self.assertEqual(parse_days(html), {"2026-11-03": 17, "2026-11-04": 0, "2026-11-05": 1})

    def test_tooltip_to_count_handles_thousands_and_garbage(self) -> None:
        self.assertEqual(tooltip_to_count("1,204 contributions on May 1st."), 1204)
        self.assertIsNone(tooltip_to_count("something else"))


class StatsTests(unittest.TestCase):
    def test_current_streak_ignores_empty_today(self) -> None:
        days = {"2026-12-12": 0, "2026-12-13": 2, "2026-12-14": 1, "2026-12-15": 0}
        stats = compute_stats(days, today=date(2026, 12, 15))
        self.assertEqual(stats["current_streak"], 2)
        self.assertEqual(stats["longest_streak"], 2)
        self.assertEqual(stats["active_days"], 2)
        self.assertEqual(stats["best_day"], {"date": "2026-12-13", "count": 2})

    def test_longest_streak_breaks_on_missing_dates(self) -> None:
        stats = compute_stats({"2026-01-01": 1, "2026-01-02": 1, "2026-01-05": 1}, today=date(2026, 1, 6))
        self.assertEqual(stats["longest_streak"], 2)
        self.assertEqual(stats["current_streak"], 1)


class RenderTests(unittest.TestCase):
    def test_grid_ends_today_and_omits_future_days(self) -> None:
        today = date(2026, 12, 15)  # a Tuesday
        grid = build_week_grid({}, today)
        self.assertEqual(len(grid), 53)
        last = grid[-1]
        self.assertEqual(last[2][0], "2026-12-15")
        self.assertTrue(all(cell is None for cell in last[3:]))

    def test_month_labels_keep_both_decembers(self) -> None:
        labels = [name for _, name in month_labels(build_week_grid({}, date(2026, 12, 15)))]
        self.assertEqual(labels[-1], "Dec")
        self.assertEqual(labels.count("Dec"), 2)

    def test_generated_svgs_are_well_formed(self) -> None:
        data = {"username": "u", "days": {"2026-12-14": 3},
                "stats": compute_stats({"2026-12-14": 3}, today=date(2026, 12, 15))}
        for static in (False, True):
            xml.dom.minidom.parseString(build_heatmap(data, today=date(2026, 12, 15), static=static))
            xml.dom.minidom.parseString(build_card(get_info_card_rows(), data["stats"], user="u", static=static))


class ReadmeTests(unittest.TestCase):
    def test_recent_block_skips_forks_and_escapes_pipes(self) -> None:
        now = datetime(2026, 12, 15, tzinfo=timezone.utc)
        repos = [
            {"name": "a", "html_url": "https://x/a", "description": "x | y", "language": "Python",
             "pushed_at": "2026-12-14T00:00:00Z", "fork": False},
            {"name": "f", "html_url": "https://x/f", "description": None, "language": None,
             "pushed_at": "2026-12-15T00:00:00Z", "fork": True},
        ]
        block = render_block(repos, now=now)
        self.assertIn("x \\| y", block)
        self.assertIn("`1d ago`", block)
        self.assertNotIn("https://x/f", block)

        readme = f"head\n{START}\nold\n{END}\ntail"
        updated = update_text(readme, block)
        self.assertTrue(updated.startswith("head\n") and updated.endswith("\ntail"))
        self.assertNotIn("old", updated)


class RunnerTests(unittest.TestCase):
    def test_build_plan_uses_photo_from_photos_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            scripts_dir = root / "scripts"
            photos_dir = root / "photos"
            scripts_dir.mkdir(parents=True)
            photos_dir.mkdir(parents=True)
            (photos_dir / "avatar.jpg").write_bytes(b"fake-image")

            steps = build_plan(
                SimpleNamespace(photo=None, skip_heatmap=True, skip_info=True, skip_ascii=False),
                root_dir=root,
                scripts_dir=scripts_dir,
                photos_dir=photos_dir,
                prepared_photo_exists=False,
            )

            self.assertTrue(any(label == "prepare portrait photo" for label, _ in steps))


class ConfigTests(unittest.TestCase):
    def test_output_paths_are_grouped_in_output_directory(self) -> None:
        root = Path("/tmp/profile-root").resolve()  # /tmp is a symlink on macOS
        output_paths = get_output_paths(root)

        self.assertEqual(output_paths["heatmap"], root / "output" / "contrib-heatmap.svg")
        self.assertEqual(output_paths["ascii"], root / "output" / "avi-ascii.svg")
        self.assertEqual(output_paths["info_card"], root / "output" / "info-card.svg")


if __name__ == "__main__":
    unittest.main()
