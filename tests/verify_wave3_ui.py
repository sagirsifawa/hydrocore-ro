"""
HydroCore-RO — Wave 3 Interactive Streamlit AppTest Verification Gate.
Exercises real UI state transitions, widget bounds, callbacks, multi-stage custom
skid building, LCOW optimization, analytics, auto-calibration, telemetry modes,
and code vault inspection without exceptions.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

APP_FILE = str(PROJECT_ROOT / "main_app.py")


class TestWave3InteractiveApp(unittest.TestCase):
    def _assert_clean(self, at: AppTest, step_label: str) -> None:
        self.assertEqual(
            len(at.exception),
            0,
            f"Unexpected Streamlit exception at [{step_label}]: {[e.value for e in at.exception]}",
        )
        self.assertEqual(
            len(at.error),
            0,
            f"Unexpected Streamlit error at [{step_label}]: {[e.value for e in at.error]}",
        )

    def test_01_boot_quickstart_dismiss_restore_and_sidebar_controls(self) -> None:
        """Initial Sagir boot, Quick-Start dismiss/restore, Custom 2-stage + LCOW + trace ions + recycle."""
        at = AppTest.from_file(APP_FILE, default_timeout=30)
        at.run()
        self._assert_clean(at, "initial boot")

        # Quick-Start dismiss -> restore cycle
        at.button(key="qs_dismiss_btn").click().run()
        self._assert_clean(at, "dismiss quickstart")
        self.assertFalse(at.session_state["cfg_show_quickstart"])
        at.sidebar.button(key="qs_restore_btn").click().run()
        self._assert_clean(at, "restore quickstart")
        self.assertTrue(at.session_state["cfg_show_quickstart"])

        # Enable trace ions, custom 2-stage builder, pump curve, recycle, and CAPEX settings
        at.sidebar.checkbox(key="cfg_adv_ions_on").check().run()
        self._assert_clean(at, "adv ions on")
        at.sidebar.number_input(key="cfg_so4").set_value(250.0).run()
        at.sidebar.number_input(key="cfg_sio2").set_value(35.0).run()

        at.sidebar.radio(key="cfg_skid_mode").set_value("Custom Builder").run()
        self._assert_clean(at, "custom builder")
        at.sidebar.selectbox(key="cfg_custom_stages").set_value(2).run()
        self._assert_clean(at, "2-stage custom")
        at.sidebar.number_input(key="cfg_stg2_boost").set_value(2.0).run()
        at.sidebar.checkbox(key="cfg_use_pump_curve").check().run()
        self._assert_clean(at, "pump curve on")

        at.sidebar.slider(key="cfg_recycle_frac").set_value(0.20).run()
        at.sidebar.checkbox(key="cfg_show_capex_opts").check().run()
        self._assert_clean(at, "recycle + capex")

        # Switch to Analytics to verify multi-stage breakdown renders cleanly
        at.radio(key="active_workspace").set_value("Analytics & Sensitivity").run()
        self._assert_clean(at, "analytics multi-stage")

    def test_02_all_six_workspaces_and_callbacks(self) -> None:
        """Walk through all 6 workspaces triggering real optimization, calibration, telemetry & vault callbacks."""
        at = AppTest.from_file(APP_FILE, default_timeout=30)
        at.run()
        self._assert_clean(at, "start tour")

        # 1. Dispatch & PFD preset load
        at.selectbox(key="dash_preset_select").set_value("Moderate Brackish Municipal Well (2,500 mg/L TDS)").run()
        at.button(key="dash_preset_load_btn").click().run()
        self._assert_clean(at, "preset switch")
        self.assertAlmostEqual(at.session_state["cfg_tds"], 2500.0, places=1)

        # Return to Sagir baseline for feasible optimization & calibration tour
        at.selectbox(key="dash_preset_select").set_value("Sagir Enterprises (Sifawa, Sokoto) Borehole Baseline").run()
        at.button(key="dash_preset_load_btn").click().run()
        self._assert_clean(at, "sagir restore")

        # 2. Optimization & Skids (LCOW objective + Apply Optimal Setpoints)
        at.radio(key="active_workspace").set_value("Optimization & Skids").run()
        self._assert_clean(at, "open optimization")
        at.selectbox(key="opt_obj_select").set_value("Minimize Lifecycle Cost (LCOW)").run()
        at.button(key="opt_run_btn").click().run()
        self._assert_clean(at, "run lcow opt")
        self.assertFalse(at.session_state["last_opt_result"].feasible)
        self.assertIn("antiscalant", at.session_state["last_opt_result"].guidance.lower())
        at.button(key="opt_enable_anti_btn").click().run()
        self._assert_clean(at, "enable antiscalant")
        self.assertTrue(at.session_state["cfg_anti_on"])
        at.button(key="opt_run_btn").click().run()
        self._assert_clean(at, "run lcow opt with antiscalant")
        self.assertTrue(at.session_state["last_opt_result"].feasible)
        at.button(key="opt_apply_btn").click().run()
        self._assert_clean(at, "apply opt setpoints")
        self.assertEqual(at.radio(key="active_workspace").value, "Dispatch & PFD")

        # 3. Scaling, Calibration & CIP
        at.radio(key="active_workspace").set_value("Scaling, Calibration & CIP").run()
        self._assert_clean(at, "open diagnostics")
        at.button(key="cal_run_btn").click().run()
        self._assert_clean(at, "run calibration")
        self.assertIn("last_cal_result", at.session_state)
        at.button(key="cal_sync_btn").click().run()
        self._assert_clean(at, "sync calibrated ff/spf")
        at.number_input(key="diag_obs_dp_override").set_value(2.5).run()
        self._assert_clean(at, "dp override cip")

        # 4. Telemetry & Historian Hub
        at.radio(key="active_workspace").set_value("Telemetry & Historian").run()
        self._assert_clean(at, "open telemetry")
        at.radio(key="tel_mode_radio").set_value("Plant Historian CSV Ingestion & Replay").run()
        self._assert_clean(at, "telemetry csv mode")
        at.radio(key="tel_mode_radio").set_value("Live IIoT HTTP/JSON REST Endpoint").run()
        self._assert_clean(at, "telemetry rest mode")

        # 5. Equations & Code Vault
        at.radio(key="active_workspace").set_value("Equations & Code Vault").run()
        self._assert_clean(at, "open code vault")
        at.selectbox(key="vault_mod_select").set_value("engines/optimization.py — Constrained Multi-Variable & Booster Optimizer").run()
        self._assert_clean(at, "switch vault module")


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestWave3InteractiveApp)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)