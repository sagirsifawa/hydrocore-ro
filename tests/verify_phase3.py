"""
HydroCore-RO — Phase 3 Automated Headless Verification Gate.
Verifies telemetry adapters (Open-Meteo tank exchange + offline fallback,
CSV historian parsing/malformed row isolation, REST JSON error isolation),
design token integrity (zero raw hex colors outside design_tokens.py),
headless Matplotlib figure generation, and UI module import safety.
"""

from __future__ import annotations

import io
import json
import re
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from adapters.telemetry import (  # noqa: E402
    compute_tank_feed_temperature,
    fetch_open_meteo_thermal_state,
    fetch_rest_telemetry,
    generate_sample_historian_csv,
    parse_historian_csv,
)
from engines import (  # noqa: E402
    SAGIR_BASELINE_SETPOINTS,
    SKID_LIBRARY,
    WATER_PRESETS,
    ChemicalDosingConfig,
    UtilityTariffConfig,
    extract_axial_profile,
    simulate_ro_skid,
    sweep_feed_flow,
    sweep_feed_pressure,
    sweep_recovery_frontier,
    sweep_temperature,
)


class _FakeHttpResponse:
    def __init__(self, body: str, status: int = 200) -> None:
        self._buf = io.BytesIO(body.encode("utf-8"))
        self.status = status

    def read(self) -> bytes:
        return self._buf.read()

    def __enter__(self) -> "_FakeHttpResponse":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        return None


class TestPhase3AdaptersAndUI(unittest.TestCase):
    def test_01_open_meteo_thermal_physics_and_offline_fallback(self) -> None:
        """Verify tank thermal exchange physics and graceful offline fallback."""
        t_hot, alpha = compute_tank_feed_temperature(26.5, 40.0, 33.0, 4.0, 12.0)
        self.assertTrue(26.5 < t_hot < 33.0)
        self.assertTrue(0.20 < alpha < 0.35)

        fake_meteo_json = json.dumps(
            {
                "current": {"time": "2025-03-10T14:00", "temperature_2m": 39.5},
                "hourly": {"temperature_2m": [30.0] * 12 + [36.0] * 12},
            }
        )
        with patch("urllib.request.urlopen", return_value=_FakeHttpResponse(fake_meteo_json)):
            est = fetch_open_meteo_thermal_state(12.88, 5.02, 26.5, 4.0, 12.0)
        self.assertTrue(est.success)
        self.assertFalse(est.offline_fallback)
        self.assertAlmostEqual(est.ambient_temp_c, 39.5)
        self.assertGreater(est.estimated_feed_temp_c, 26.5)

        # Simulate network outage -> offline fallback without exception
        with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("offline")):
            est_off = fetch_open_meteo_thermal_state(12.88, 5.02, 26.5, 4.0, 12.0)
        self.assertFalse(est_off.success)
        self.assertTrue(est_off.offline_fallback)
        self.assertEqual(est_off.effective_feed_temp_c, 26.5)

    def test_02_csv_historian_parsing_and_malformed_resilience(self) -> None:
        """Sample CSV parses cleanly; malformed/impossible rows isolate without crashing."""
        sample_csv = generate_sample_historian_csv()
        parsed = parse_historian_csv(sample_csv)
        self.assertEqual(len(parsed.rows), 6)
        self.assertEqual(len(parsed.row_errors), 0)

        dirty_csv = (
            "\ufefftimestamp,feed_pressure_bar,feed_flow_m3_hr,permeate_flow_m3_hr,feed_tds_mg_L,permeate_tds_mg_L,temperature_c\n"
            "2025-03-10 08:00,16.5,7.5,4.2,385,6.1,28.0\n"
            "2025-03-10 09:00,bad_num,7.5,4.2,385,6.1,28.0\n"
            "2025-03-10 10:00,16.5,4.0,5.0,385,6.1,28.0\n"  # Qp >= Qf impossible
        )
        dirty_res = parse_historian_csv(dirty_csv)
        self.assertEqual(len(dirty_res.rows), 1)
        self.assertEqual(len(dirty_res.row_errors), 2)

    def test_03_rest_telemetry_adapter_and_error_isolation(self) -> None:
        """REST endpoint extracts nested JSON paths and isolates unsafe URLs/timeouts."""
        bad_scheme = fetch_rest_telemetry("file:///etc/passwd")
        self.assertFalse(bad_scheme.success)
        self.assertIn("http://", bad_scheme.error_message)

        nested_payload = json.dumps(
            {
                "sensors": {
                    "pressure_bar": 17.2,
                    "flow_m3_hr": 7.8,
                    "tds": 395.0,
                    "temp": 29.1,
                }
            }
        )
        with patch("urllib.request.urlopen", return_value=_FakeHttpResponse(nested_payload)):
            res_ok = fetch_rest_telemetry(
                "https://gateway.example.com/telemetry",
                field_map={
                    "feed_pressure_bar": "sensors.pressure_bar",
                    "feed_flow_m3_hr": "sensors.flow_m3_hr",
                    "feed_tds_mg_L": "sensors.tds",
                    "temperature_c": "sensors.temp",
                },
            )
        self.assertTrue(res_ok.success)
        self.assertAlmostEqual(res_ok.mapped_values["feed_pressure_bar"], 17.2)

        with patch("urllib.request.urlopen", side_effect=TimeoutError("timed out")):
            res_to = fetch_rest_telemetry("https://gateway.example.com/telemetry")
        self.assertFalse(res_to.success)

    def test_04_centralized_design_token_hygiene(self) -> None:
        """Verify TOKENS exist and zero raw hex color codes appear in view modules outside design_tokens.py."""
        from views.design_tokens import TOKENS, brand_emblem_svg, get_global_css

        self.assertTrue(TOKENS.accent_primary.startswith("#"))
        self.assertIn("<svg", brand_emblem_svg())
        self.assertIn(TOKENS.bg_app, get_global_css())
        
        import main_app
        from views.pfd_schematic import render_pfd_svg

        sample_water = WATER_PRESETS["Sagir Enterprises (Sifawa, Sokoto) Borehole Baseline"]
        sample_skid = SKID_LIBRARY["Sagir Enterprises Calibrated Skid (2 PV x 2 El | CDLF 8-16)"]
        sample_sim = simulate_ro_skid(sample_water, sample_skid, SAGIR_BASELINE_SETPOINTS)
        html_blocks = {
            "get_global_css": get_global_css(),
            "brand_emblem_svg": brand_emblem_svg(),
            "render_pfd_svg": render_pfd_svg(sample_sim, sample_skid, UtilityTariffConfig(), ChemicalDosingConfig()),
            "build_header_html": main_app.build_header_html(sample_skid.skid_name, "Engineering Design", sample_sim.tail_wall_lsi.lsi, 0.0),
        }
        for name, html_str in html_blocks.items():
            for line in html_str.splitlines():
                self.assertNotEqual(line.strip(), "", f"Blank line found inside {name} CommonMark HTML block.")
                leading = len(line) - len(line.lstrip(" "))
                self.assertLess(leading, 4, f">=4 leading spaces found in {name}: {line!r}")
        css_text = get_global_css()
        for required_css in (
            "padding-top: 3.5rem;",
            "padding-left: clamp(1.0rem, 1.8vw, 1.75rem);",
            "[data-testid=\"stAppViewContainer\"] > section.main",
            "container-type: inline-size;",
            "grid-template-columns: repeat(6, minmax(max-content, 1fr));",
            "@container (max-width: 979px) and (min-width: 580px)",
            "[data-testid=\"stMarkdownContainer\"]:has(.hc-banner-inline)",
            ".hc-grid-host",
            ".hc-kpi-grid",
            ".hc-diag-grid",
            ".hc-banner-inline",
            ".hc-conservation-anchor",
            ".hc-pill-lsi",
            "border-top: 1.5px solid",
            "[data-testid=\"stMetricValue\"]",
            "[data-testid=\"stHorizontalBlock\"]:has([data-testid=\"stMetric\"])",
            "@media (max-width: 600px)",
        ):
            self.assertIn(required_css, css_text)
        self.assertNotIn("header[data-testid=\"stHeader\"]", css_text)
        self.assertNotIn('[data-testid="stDataFrame"],\n[data-testid="stDataEditor"],\n[data-testid="stCodeBlock"]', css_text)

        hex_pattern = re.compile(r"#[0-9A-Fa-f]{6}\b")
        views_dir = PROJECT_ROOT / "views"
        for py_file in views_dir.glob("*.py"):
            if py_file.name == "design_tokens.py":
                continue
            content = py_file.read_text(encoding="utf-8")
            matches = hex_pattern.findall(content)
            self.assertEqual(
                matches,
                [],
                f"Raw hex color(s) {matches} found in {py_file.name}; use TOKENS instead.",
            )

    def test_05_headless_svg_matplotlib_and_module_imports(self) -> None:
        """Verify SVG PFD, headless Agg Matplotlib charts, and all Phase 3 view imports cleanly."""
        import matplotlib.pyplot as plt
        import main_app  # noqa: F401
        import views  # noqa: F401
        from views.analytics_view import build_axial_profile_figure, build_sensitivity_grid_figure
        from views.diagnostics_view import build_lsi_spectrum_figure
        from views.pfd_schematic import render_pfd_svg

        water = WATER_PRESETS["Sagir Enterprises (Sifawa, Sokoto) Borehole Baseline"]
        skid = SKID_LIBRARY["Sagir Enterprises Calibrated Skid (2 PV x 2 El | CDLF 8-16)"]
        util = UtilityTariffConfig()
        chem = ChemicalDosingConfig()
        sim = simulate_ro_skid(water, skid, SAGIR_BASELINE_SETPOINTS)

        svg = render_pfd_svg(sim, skid, util, chem)
        self.assertIn("<svg", svg)
        self.assertIn("4.29 m3/hr", svg)

        util_throttled = UtilityTariffConfig(vfd_enabled=False, fixed_speed_pump_pressure_bar=20.0)
        svg_throttled = render_pfd_svg(sim, skid, util_throttled, chem)
        self.assertIn("VALVE THROTTLED", svg_throttled)
        self.assertIn("6.81 kW", svg_throttled)
        self.assertIn("1.59 kWh/m3", svg_throttled)
        self.assertIn("hc-pfd-desktop", svg)
        self.assertIn("hc-pfd-mobile", svg)

        s_p = sweep_feed_pressure(water, skid, SAGIR_BASELINE_SETPOINTS, 8.0, 22.0, 6)
        s_t = sweep_temperature(water, skid, SAGIR_BASELINE_SETPOINTS, 10.0, 45.0, 6)
        s_q = sweep_feed_flow(water, skid, SAGIR_BASELINE_SETPOINTS, 4.0, 14.0, 6)
        fr = sweep_recovery_frontier(water, skid, SAGIR_BASELINE_SETPOINTS, util, chem, n_points=6)
        frontier_dict = {
            "points": fr.points,
            "unconstrained": fr.unconstrained_min_sec_point,
            "lsi_safe": fr.lsi_safe_optimum_point,
            "lsi_limit": fr.lsi_limit,
        }

        fig1 = build_sensitivity_grid_figure(s_p, s_t, s_q, frontier_dict)
        fig2 = build_axial_profile_figure(extract_axial_profile(sim))
        fig3 = build_lsi_spectrum_figure(sim, chem.effective_lsi_limit)
        for fig in (fig1, fig2, fig3):
            buf = io.BytesIO()
            fig.savefig(buf, format="png")
            self.assertGreater(buf.tell(), 1000)
            plt.close(fig)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestPhase3AdaptersAndUI)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
