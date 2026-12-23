"""
HydroCore-RO — Wave 4D Live URLs, DOI, Verification Tags, Brand Assets,
Code-Fence Hygiene & Annotated Screenshot Integration Gate.
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from engines import PROJECT_METADATA, build_export_provenance  # noqa: E402


class TestWave4DLiveLaunchAndAssets(unittest.TestCase):
    def test_01_zero_markdown_links_inside_fenced_code_blocks(self) -> None:
        """Guarantee zero [http...](http...) Markdown link syntax inside any fenced code block."""
        link_in_code = re.compile(r"\[https?://[^\]]+\]\(https?://[^)]+\)")
        skip_dirs = {".git", "venv", ".venv", "site", "node_modules"}
        for md_path in PROJECT_ROOT.rglob("*.md"):
            if any(part in skip_dirs for part in md_path.parts):
                continue
            in_fence = False
            fence_char = ""
            for lineno, line in enumerate(md_path.read_text(encoding="utf-8").splitlines(), start=1):
                stripped = line.lstrip()
                if stripped.startswith("```") or stripped.startswith("~~~"):
                    marker = stripped[:3]
                    if not in_fence:
                        in_fence = True
                        fence_char = marker
                    elif marker == fence_char:
                        in_fence = False
                    continue
                if in_fence:
                    self.assertIsNone(
                        link_in_code.search(line),
                        f"Markdown link found inside code fence in {md_path.relative_to(PROJECT_ROOT)}:{lineno}: {line}",
                    )
                    self.assertIsNone(
                        re.search(r"<https?://[^>]+>", line),
                        f"Autolink found inside code fence in {md_path.relative_to(PROJECT_ROOT)}:{lineno}: {line}",
                    )

    def test_02_live_url_zenodo_doi_and_search_verification_tags(self) -> None:
        """Verify live Streamlit URL, Zenodo DOI, and exact GSC + Bing verification meta tags."""
        live_url = "https://hydrocore-ro.streamlit.app"
        doi = "10.5281/zenodo.25430261"

        self.assertEqual(PROJECT_METADATA["live_app_url"], live_url)
        self.assertEqual(PROJECT_METADATA["doi"], doi)
        prov = build_export_provenance()
        self.assertEqual(prov["live_app_url"], live_url)
        self.assertEqual(prov["doi"], doi)

        import main_app

        self.assertIn(live_url, main_app.APP_ABOUT_MD)
        self.assertIn(doi, main_app.APP_ABOUT_MD)
        self.assertIn(doi, main_app.build_footer_html())
        self.assertEqual(main_app._FAVICON_PATH.name, "favicon-48.png")

        for rel in ("CITATION.cff", "README.md", "docs/llms.txt", "docs/about/governance.md"):
            txt = (PROJECT_ROOT / rel).read_text(encoding="utf-8")
            self.assertIn(doi, txt, f"Missing Zenodo DOI in {rel}")
        for rel in ("README.md", "docs/llms.txt", "docs/index.md", "docs/about/governance.md"):
            txt = (PROJECT_ROOT / rel).read_text(encoding="utf-8")
            self.assertIn(live_url, txt, f"Missing live app URL in {rel}")

        main_html = (PROJECT_ROOT / "docs" / "overrides" / "main.html").read_text(encoding="utf-8")
        self.assertIn('name="google-site-verification" content="73VhMiz7jRuALGMQHfnI6_MiCWF9lCzaXedM2tVB1fE"', main_html)
        self.assertIn('name="msvalidate.01" content="AB8864927490E17BFE38B15A5478DC61"', main_html)
        self.assertIn("og-preview.png", main_html)
        self.assertIn('"@type": "WebSite"', main_html)

    def test_03_branded_assets_and_pypi_trusted_publishing(self) -> None:
        """Verify favicon (>=48x48), logo, 1200x630 og-preview PNGs, and OIDC PyPI workflow."""
        assets_dir = PROJECT_ROOT / "docs" / "assets"
        expected_sizes = {
            "favicon-48.png": (48, 48),
            "favicon-192.png": (192, 192),
            "logo.png": (128, 128),
            "og-preview.png": (1200, 630),
        }
        for fname, exp_dim in expected_sizes.items():
            fpath = assets_dir / fname
            self.assertTrue(fpath.exists(), f"Missing branded asset: {fpath}")
            with Image.open(fpath) as im:
                self.assertEqual(im.size, exp_dim, f"Unexpected dimensions for {fname}: {im.size}")
                if fname != "og-preview.png":
                    rgba = im.convert("RGBA")
                    self.assertEqual(rgba.getpixel((0, 0))[3], 0, f"{fname} corner must be transparent.")

        pypi_yml = PROJECT_ROOT / ".github" / "workflows" / "publish-pypi.yml"
        self.assertTrue(pypi_yml.exists())
        pypi_txt = pypi_yml.read_text(encoding="utf-8")
        self.assertIn("id-token: write", pypi_txt)
        self.assertIn("pypa/gh-action-pypi-publish@release/v1", pypi_txt)

    def test_04_all_seven_annotated_screenshots_present(self) -> None:
        """All 7 live annotated screenshots referenced in docs must exist inside docs/assets/."""
        assets_dir = PROJECT_ROOT / "docs" / "assets"
        required_shots = [
            "01_dispatch_sagir_desktop.png",
            "02_multistage_recycle_pfd.png",
            "03_optimization_lcow.png",
            "04_analytics_2x2_grid.png",
            "05_scaling_autocal_ci.png",
            "06_telemetry_hub.png",
            "07_mobile_pfd_responsive.png",
        ]
        missing = [s for s in required_shots if not (assets_dir / s).exists()]
        self.assertEqual(
            missing,
            [],
            f"Capture & save missing annotated screenshots into docs/assets/ first: {missing}",
        )


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestWave4DLiveLaunchAndAssets)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)