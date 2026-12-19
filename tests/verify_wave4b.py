"""
HydroCore-RO — Wave 4B Documentation, Discovery Metadata & Stability Verification Gate.
Verifies MkDocs configuration, strict build, sitemap/robots/llms outputs,
Schema.org JSON-LD validity, isolated docs requirements, and zero placeholders.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from engines import PROJECT_METADATA, __version__  # noqa: E402


class TestWave4BDocsAndStability(unittest.TestCase):
    def test_01_docs_files_and_requirements_isolation(self) -> None:
        """All MkDocs files exist with zero placeholder handles; root requirements stays free of mkdocs."""
        root_reqs = (PROJECT_ROOT / "requirements.txt").read_text(encoding="utf-8").lower()
        self.assertNotIn("mkdocs", root_reqs)
        self.assertIn("pyparsing", root_reqs)

        docs_reqs = (PROJECT_ROOT / "docs" / "requirements.txt").read_text(encoding="utf-8").lower()
        self.assertIn("mkdocs-material", docs_reqs)

        required = [
            "mkdocs.yml",
            ".github/workflows/docs.yml",
            "docs/requirements.txt",
            "docs/robots.txt",
            "docs/llms.txt",
            "docs/SCREENSHOT_CAPTURE_SHEET.md",
            "docs/overrides/main.html",
            "docs/stylesheets/extra.css",
            "docs/javascripts/mathjax.js",
            "docs/index.md",
            "docs/getting-started/quickstart.md",
            "docs/getting-started/installation.md",
            "docs/user-guide/configuration.md",
            "docs/user-guide/workspaces.md",
            "docs/tutorials/sagir-vfd-savings.md",
            "docs/tutorials/multistage-recycle.md",
            "docs/tutorials/auto-calibration-csv.md",
            "docs/reference/equations.md",
            "docs/reference/benchmarks.md",
            "docs/reference/python-api.md",
            "docs/about/governance.md",
        ]
        for rel in required:
            p = PROJECT_ROOT / rel
            self.assertTrue(p.exists(), f"Missing docs artifact: {rel}")
            txt = p.read_text(encoding="utf-8")
            self.assertNotIn("github.com/hydrocore-ro", txt, f"Placeholder URL in {rel}")

    def test_02_schema_org_json_ld_and_discovery_files(self) -> None:
        """Verify Schema.org SoftwareApplication JSON-LD, robots.txt, and llms.txt alignment."""
        main_html = (PROJECT_ROOT / "docs" / "overrides" / "main.html").read_text(encoding="utf-8")
        m = re.search(
            r'<script\s+type="application/ld\+json">\s*(.*?)\s*</script>',
            main_html,
            re.DOTALL,
        )
        self.assertIsNotNone(m, "Missing JSON-LD block in docs/overrides/main.html")
        ld = json.loads(m.group(1))
        self.assertEqual(ld["@type"], "SoftwareApplication")
        self.assertEqual(ld["name"], "HydroCore-RO")
        self.assertEqual(ld["softwareVersion"], __version__)
        self.assertEqual(ld["author"]["name"], PROJECT_METADATA["author"])
        self.assertIn(PROJECT_METADATA["orcid"], ld["author"]["identifier"])
        self.assertEqual(ld["codeRepository"], PROJECT_METADATA["repository"])

        robots_txt = (PROJECT_ROOT / "docs" / "robots.txt").read_text(encoding="utf-8")
        self.assertIn("Sitemap: https://sagirsifawa.github.io/hydrocore-ro/sitemap.xml", robots_txt)

        llms_txt = (PROJECT_ROOT / "docs" / "llms.txt").read_text(encoding="utf-8")
        self.assertTrue(llms_txt.startswith("# HydroCore-RO"))
        self.assertIn(PROJECT_METADATA["orcid"], llms_txt)

    def test_03_mkdocs_strict_build_and_outputs(self) -> None:
        """Run `python -m mkdocs build --strict` into a temp directory and verify sitemap/robots/llms."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            env = {**os.environ, "NO_MKDOCS_2_WARNING": "1"}
            proc = subprocess.run(
                [sys.executable, "-m", "mkdocs", "build", "--strict", "-d", tmp_dir],
                cwd=str(PROJECT_ROOT),
                capture_output=True,
                text=True,
                timeout=90,
            )
            self.assertEqual(
                proc.returncode,
                0,
                f"mkdocs build --strict failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}",
            )
            built = Path(tmp_dir)
            for out_file in ("index.html", "sitemap.xml", "robots.txt", "llms.txt"):
                self.assertTrue((built / out_file).exists(), f"Missing built file: {out_file}")
            idx_html = (built / "index.html").read_text(encoding="utf-8")
            self.assertIn("application/ld+json", idx_html)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestWave4BDocsAndStability)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)