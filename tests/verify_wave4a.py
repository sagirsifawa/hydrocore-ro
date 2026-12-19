"""
HydroCore-RO — Wave 4A Packaging, Governance, Provenance & Benchmark Verification Gate.
"""

from __future__ import annotations

import io
import json
import re
import sys
import tomllib
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from benchmarks.run_benchmarks import run_all_benchmarks  # noqa: E402
from engines import (  # noqa: E402
    PROJECT_METADATA,
    SAGIR_BASELINE_SETPOINTS,
    SKID_LIBRARY,
    WATER_PRESETS,
    ChemicalDosingConfig,
    UtilityTariffConfig,
    __version__,
    build_export_provenance,
    evaluate_economics,
    optimize_operating_point,
    OptimizationConstraints,
    serialize_optimization_summary,
    serialize_simulation_summary,
    simulate_ro_skid,
    sweep_feed_flow,
    sweep_feed_pressure,
    sweep_recovery_frontier,
    sweep_temperature,
)


class TestWave4APackagingAndBenchmarks(unittest.TestCase):
    def test_01_version_and_governance_files_consistency(self) -> None:
        """Verify canonical __version__ matches pyproject.toml & CITATION.cff and zero placeholder handles exist."""
        self.assertEqual(__version__, "1.0.0")
        self.assertEqual(PROJECT_METADATA["author"], "Sagir Mansur Sifawa")
        self.assertEqual(PROJECT_METADATA["orcid"], "0009-0001-8515-6092")

        pyproject_data = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertEqual(pyproject_data["project"]["version"], __version__)
        self.assertEqual(pyproject_data["project"]["name"], "hydrocore-ro")

        cff_text = (PROJECT_ROOT / "CITATION.cff").read_text(encoding="utf-8")
        self.assertIn(f'version: "{__version__}"', cff_text)
        self.assertIn("0009-0001-8515-6092", cff_text)

        required_files = [
            "LICENSE",
            "CITATION.cff",
            "README.md",
            "CHANGELOG.md",
            "CONTRIBUTING.md",
            "SECURITY.md",
            "pyproject.toml",
            ".github/workflows/ci.yml",
            ".github/ISSUE_TEMPLATE/bug_report.yml",
            ".github/ISSUE_TEMPLATE/feature_feedback.md",
            ".github/ISSUE_TEMPLATE/validation_dataset.md",
            "benchmarks/run_benchmarks.py",
            "benchmarks/README.md",
        ]
        for rel in required_files:
            p = PROJECT_ROOT / rel
            self.assertTrue(p.exists(), f"Missing governance/packaging file: {rel}")
            content = p.read_text(encoding="utf-8")
            self.assertNotIn("github.com/hydrocore-ro", content, f"Placeholder URL found in {rel}")

    def test_02_attribution_footer_commonmark_and_links(self) -> None:
        """Verify real repository/docs URLs and CommonMark-safe footer HTML in main_app.py."""
        import main_app

        self.assertEqual(main_app.APP_REPO_URL, "https://github.com/sagirsifawa/hydrocore-ro")
        self.assertEqual(main_app.APP_HELP_URL, "https://sagirsifawa.github.io/hydrocore-ro/")
        self.assertIn("Sagir Mansur Sifawa", main_app.APP_ABOUT_MD)
        self.assertIn("Nile University of Nigeria", main_app.APP_ABOUT_MD)

        footer_html = main_app.build_footer_html()
        self.assertIn("Sagir Mansur Sifawa", footer_html)
        self.assertIn("0009-0001-8515-6092", footer_html)
        for line in footer_html.splitlines():
            self.assertNotEqual(line.strip(), "")
            self.assertLess(len(line) - len(line.lstrip(" ")), 4)

    def test_03_export_provenance_and_chart_rendering(self) -> None:
        """Verify JSON provenance structure, flat CSV keys, and Matplotlib chart export with subtle caption."""
        import matplotlib.pyplot as plt
        from views.analytics_view import (
            build_axial_profile_figure,
            build_sensitivity_grid_figure,
            build_stage_breakdown_figure,
        )

        prov = build_export_provenance()
        self.assertEqual(prov["version"], __version__)
        self.assertEqual(prov["author"], "Sagir Mansur Sifawa")
        self.assertEqual(prov["orcid"], "0009-0001-8515-6092")
        self.assertRegex(prov["exported_at_utc"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")

        water = WATER_PRESETS["Sagir Enterprises (Sifawa, Sokoto) Borehole Baseline"]
        skid_2to1 = SKID_LIBRARY["Industrial 2:1 Tapered Two-Stage Array (2->1 PV x 4 El | BW30-400)"]
        sp = SAGIR_BASELINE_SETPOINTS
        sim = simulate_ro_skid(water, skid_2to1, sp)
        flat_sim = serialize_simulation_summary(sim)
        json_sim = json.loads(json.dumps({"provenance": prov, **flat_sim}))
        self.assertIn("provenance", json_sim)
        self.assertIn("sec_kwh_m3", json_sim)

        util = UtilityTariffConfig()
        chem = ChemicalDosingConfig()
        s_p = sweep_feed_pressure(water, skid_2to1, sp, 8.0, 20.0, 5)
        s_t = sweep_temperature(water, skid_2to1, sp, 15.0, 40.0, 5)
        s_q = sweep_feed_flow(water, skid_2to1, sp, 8.0, 16.0, 5)
        fr = sweep_recovery_frontier(water, skid_2to1, sp, util, chem, n_points=5)
        fig1 = build_sensitivity_grid_figure(
            s_p, s_t, s_q, {"points": fr.points, "unconstrained": fr.unconstrained_min_sec_point, "lsi_safe": fr.lsi_safe_optimum_point, "lsi_limit": fr.lsi_limit}
        )
        fig2 = build_stage_breakdown_figure(sim.stage_summaries)
        for fig in (fig1, fig2):
            buf = io.BytesIO()
            fig.savefig(buf, format="png", dpi=180)
            self.assertGreater(buf.tell(), 2000)
            plt.close(fig)

    def test_04_independent_external_benchmarks_pass(self) -> None:
        """All four non-circular external reference benchmarks must pass parity thresholds."""
        checks = run_all_benchmarks()
        self.assertGreaterEqual(len(checks), 10)
        failures = [f"{c.case_name} -> {c.metric}: {c.predicted} vs {c.reference}" for c in checks if not c.passed]
        self.assertEqual(failures, [], f"External benchmark failure(s): {failures}")


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestWave4APackagingAndBenchmarks)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)