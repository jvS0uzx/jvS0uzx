import os
import sys
import tempfile
import unittest
import urllib.error
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import generate_profile  # noqa: E402
import render  # noqa: E402

NOW = datetime(2026, 12, 11, 12, tzinfo=timezone.utc)
SVG_NS = "{http://www.w3.org/2000/svg}"

PROJECTS = {
    "dock_keeper": {"release": "v1.0.0", "ci": "success", "pushed_at": "2026-12-10T10:00:00Z"},
    "dockkeeper_collector": {"release": "v1.0.0", "ci": "failure", "pushed_at": "2026-12-08T10:00:00Z"},
    "docdrift": {"release": None, "ci": None, "pushed_at": "2026-12-06T10:00:00Z"},
}
CALENDAR = {
    "start": "2026-11-22",
    "weeks": [[0, 1, 2, 0, 0, 0, 0], [3, 3, 3, 0, 0, 0, 0], [0, 0, 0, 0, 0, 0, 4027]],
    "private": 3212,
}
EXPECTED_FILES = sorted(
    [f"{name}-{theme}.svg" for name in ("hero", "intro", "stack", "contributions", "certs",
                                        "repo-dockkeeper", "repo-docdrift") for theme in ("dark", "light")]
    + ["contact-linkedin.svg", "contact-email.svg"]
)


def fake_api(path):
    name = path.split("/")[2]
    if path.endswith("/releases/latest"):
        if name == "docdrift":
            raise urllib.error.HTTPError(path, 404, "Not Found", None, None)
        return {"tag_name": "v1.0.0"}
    if "/actions/workflows/" in path:
        return {"workflow_runs": [{"conclusion": "failure" if name == "dockkeeper_collector" else "success"}]}
    return {"default_branch": "main", "pushed_at": "2026-12-10T10:00:00Z"}


def fake_graphql(query, **variables):
    def private(n):
        return [{"repository": {"isPrivate": True}, "contributions": {"totalCount": n}},
                {"repository": {"isPrivate": False}, "contributions": {"totalCount": 99}}]

    days = [{"date": f"2026-12-{d:02d}", "contributionCount": d} for d in range(6, 13)]
    return {"user": {"contributionsCollection": {
        "contributionCalendar": {"weeks": [{"contributionDays": days}]},
        "restrictedContributionsCount": 10,
        "commitContributionsByRepository": private(5),
        "issueContributionsByRepository": [],
        "pullRequestContributionsByRepository": private(2),
        "pullRequestReviewContributionsByRepository": [],
        "repositoryContributions": {"nodes": [{"repository": {"isPrivate": True}}]},
    }}}


class RenderTest(unittest.TestCase):
    def test_hero_shows_failed_ci_and_missing_release(self):
        svg = render.hero("dark", PROJECTS, NOW)
        self.assertIn("CI falhou", svg)
        self.assertIn("sem release", svg)
        self.assertIn("1/2 CI verde na main", svg)

    def test_contribution_numbers_come_from_the_calendar(self):
        self.assertEqual(
            render.contribution_stats(CALENDAR),
            {"total": 4039, "private": 3212, "active_days": 6, "longest_streak": 3, "best_week": 4027},
        )
        self.assertIn("4.039", render.contributions("dark", CALENDAR))

    def test_pills_stay_inside_the_image(self):
        for svg in (render.stack("dark"), render.certs("dark")):
            root = ET.fromstring(svg)
            width = float(root.get("width"))
            for rect in root.iter(f"{SVG_NS}rect"):
                x = float(rect.get("x", 0))
                self.assertGreaterEqual(x, 0)
                self.assertLessEqual(x + float(rect.get("width")), width)

    def test_animations_stop_under_reduced_motion(self):
        for name, svg in render.all_assets(PROJECTS, CALENDAR, NOW).items():
            if "@keyframes" in svg:
                self.assertIn("@media (prefers-reduced-motion:reduce)", svg, name)

    def test_no_animation_runs_forever(self):
        for name, svg in render.all_assets(PROJECTS, CALENDAR, NOW).items():
            self.assertNotIn("infinite", svg, name)

    def test_shadows_are_drawn_without_svg_filters(self):
        for name, svg in render.all_assets(PROJECTS, CALENDAR, NOW).items():
            self.assertNotIn("<filter", svg, name)

    def test_text_uses_embedded_fonts(self):
        for name, svg in render.all_assets(PROJECTS, CALENDAR, NOW).items():
            self.assertIn("data:font/woff2;base64,", svg, name)


class GeneratorTest(unittest.TestCase):
    def test_writes_every_asset_from_github_data(self):
        with tempfile.TemporaryDirectory() as out, \
                mock.patch.object(generate_profile, "api", fake_api), \
                mock.patch.object(generate_profile, "graphql", fake_graphql):
            generate_profile.main(out, NOW)
            self.assertEqual(sorted(os.listdir(out)), EXPECTED_FILES)
            for name in EXPECTED_FILES:
                data = Path(out, name).read_bytes()
                ET.fromstring(data)
                self.assertLessEqual(len(data), 150 * 1024, name)
            hero = Path(out, "hero-dark.svg").read_text()
            self.assertIn("CI falhou", hero)
            self.assertIn("sem release", hero)
            self.assertIn(">18<", Path(out, "contributions-dark.svg").read_text())

    def test_keeps_previous_assets_when_github_fails(self):
        def offline(*args, **kwargs):
            raise urllib.error.URLError("sem rede")

        with tempfile.TemporaryDirectory() as out:
            Path(out, "hero-dark.svg").write_text("anterior")
            with mock.patch.object(generate_profile, "api", offline), \
                    mock.patch.object(generate_profile, "graphql", offline):
                with self.assertRaises(urllib.error.URLError):
                    generate_profile.main(out, NOW)
            self.assertEqual(os.listdir(out), ["hero-dark.svg"])
            self.assertEqual(Path(out, "hero-dark.svg").read_text(), "anterior")


if __name__ == "__main__":
    unittest.main()
