"""
HydroCore-RO v1.0 — Phase 1 Automated Verification & Acceptance Gate.
Validates thermodynamic properties, osmotic pressure, TCF, LSI, mass/salt conservation,
Sagir Enterprises baseline calibration, and boundary/error guardrails.
"""

from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

# Ensure project root is importable regardless of working directory
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from engines import (  # noqa: E402
    FeedWaterChemistry,
    OperatingSetpoints,
    SAGIR_BASELINE_SETPOINTS,
    SKID_LIBRARY,
    WATER_PRESETS,
    compute_dynamic_viscosity,
    compute_lsi,
    compute_osmotic_pressure_bar,
    compute_temperature_correction_factors,
    compute_water_density,
    simulate_ro_skid,
    speciate_feed_water,
)


class TestPhase1PhysicsAndROEngine(unittest.TestCase):
    def test_01_thermophysical_properties_nist_alignment(self) -> None:
        """Verify water density and viscosity at 25 °C and 40 °C against NIST benchmarks."""
        rho_25 = compute_water_density(25.0, 0.0)
        mu_25 = compute_dynamic_viscosity(25.0, 0.0)
        self.assertAlmostEqual(rho_25, 997.05, delta=0.20)
        self.assertAlmostEqual(mu_25 * 1e3, 0.890, delta=0.005)

        rho_sw = compute_water_density(25.0, 35000.0)
        self.assertAlmostEqual(rho_sw, 1023.3, delta=0.6)

        mu_40 = compute_dynamic_viscosity(40.0, 0.0)
        self.assertLess(mu_40, mu_25)
        self.assertAlmostEqual(mu_40 * 1e3, 0.653, delta=0.006)

    def test_02_tcf_normalization_and_activation(self) -> None:
        """TCF must equal 1.000 at 25 °C pure water and reflect higher salt activation at 40 °C."""
        tcf_w25, tcf_s25 = compute_temperature_correction_factors(25.0, 0.0)
        self.assertAlmostEqual(tcf_w25, 1.0, places=5)
        self.assertAlmostEqual(tcf_s25, 1.0, places=5)

        tcf_w15, tcf_s15 = compute_temperature_correction_factors(15.0, 500.0)
        tcf_w40, tcf_s40 = compute_temperature_correction_factors(40.0, 500.0)
        self.assertTrue(0.65 < tcf_w15 < 0.78)
        self.assertTrue(1.42 < tcf_w40 < 1.62)
        self.assertGreater(tcf_s40, tcf_w40)
        self.assertLess(tcf_s15, tcf_w15)

    def test_03_multi_ionic_osmotic_pressure_benchmarks(self) -> None:
        """Verify Van 't Hoff osmotic pressure for NaCl (1,000 mg/L) and Seawater (35,000 mg/L)."""
        nacl_1000 = FeedWaterChemistry("NaCl 1000", 1000.0, 7.0, 0.0, 0.0, 25.0)
        elec_1000 = speciate_feed_water(nacl_1000)
        pi_1000 = compute_osmotic_pressure_bar(1000.0, 25.0, elec_1000, 1000.0)
        self.assertAlmostEqual(pi_1000, 0.81, delta=0.06)

        seawater = FeedWaterChemistry("Seawater", 35000.0, 8.1, 1000.0, 140.0, 25.0)
        elec_sw = speciate_feed_water(seawater)
        pi_sw = compute_osmotic_pressure_bar(35000.0, 25.0, elec_sw, 35000.0)
        self.assertTrue(22.0 <= pi_sw <= 27.5)

    def test_04_lsi_scaling_and_temperature_physics(self) -> None:
        """Verify LSI detects scaling propensity and increases at elevated temperature."""
        lsi_25 = compute_lsi("25C", 7.8, 25.0, 250.0, 220.0, 800.0)
        lsi_40 = compute_lsi("40C", 7.8, 40.0, 250.0, 220.0, 800.0)
        self.assertGreater(lsi_25.lsi, 0.0)
        self.assertGreater(lsi_40.lsi, lsi_25.lsi)

        # Edge-case zero hardness/alkalinity must not crash with log10(0)
        lsi_zero = compute_lsi("DI", 6.5, 25.0, 0.0, 0.0, 0.0)
        self.assertLess(lsi_zero.lsi, -2.0)
        self.assertFalse(math.isnan(lsi_zero.lsi))

    def test_05_sagir_enterprises_baseline_calibration(self) -> None:
        """Verify Sagir Borehole (385 mg/L, 16.5 bar) aligns with ~4.2 m3/hr yield & >98% rejection."""
        water = WATER_PRESETS["Sagir Enterprises (Sifawa, Sokoto) Borehole Baseline"]
        skid = SKID_LIBRARY["Sagir Enterprises Calibrated Skid (2 PV x 2 El | CDLF 8-16)"]
        res = simulate_ro_skid(water, skid, SAGIR_BASELINE_SETPOINTS)

        self.assertTrue(res.converged)
        self.assertLess(res.mass_balance_error_pct, 0.01)
        self.assertLess(res.salt_balance_error_pct, 0.01)
        self.assertTrue(3.7 <= res.permeate_stream.flow_m3_hr <= 4.7, f"Yield={res.permeate_stream.flow_m3_hr}")
        self.assertGreater(res.overall_salt_rejection_pct, 98.0)
        self.assertTrue(0.8 <= res.sec_kwh_m3 <= 2.2, f"SEC={res.sec_kwh_m3}")
        self.assertGreater(res.tail_wall_lsi.lsi, res.concentrate_lsi.lsi)
        self.assertGreater(res.concentrate_lsi.lsi, res.feed_lsi.lsi)

        print(
            f"\n[SAGIR BASELINE] Qp={res.permeate_stream.flow_m3_hr:.3f} m3/hr | "
            f"Rec={res.recovery_pct:.1f}% | Cp={res.permeate_stream.tds_mg_L:.2f} mg/L | "
            f"Rej={res.overall_salt_rejection_pct:.2f}% | SEC={res.sec_kwh_m3:.2f} kWh/m3 | "
            f"Tail LSI={res.tail_wall_lsi.lsi:+.2f}"
        )

    def test_06_conservation_across_operating_regimes(self) -> None:
        """Verify <0.01% mass and salt balance closure across cold, hot, and high-TDS regimes."""
        skid_ind = SKID_LIBRARY["Standard Industrial 2:1 Array (2 PV x 4 El | BW30-400)"]
        cases = [
            (WATER_PRESETS["Cold Temperated Surface/Well Water (15 °C)"], OperatingSetpoints(14.0, 12.0, 0.5, 0.85)),
            (WATER_PRESETS["Sokoto Hot-Season Peak Borehole (40 °C Thermal Stress)"], OperatingSetpoints(14.0, 12.0, 0.5, 0.85)),
            (WATER_PRESETS["High-Salinity Hard Brackish Feed (5,000 mg/L TDS)"], OperatingSetpoints(22.0, 14.0, 0.5, 0.85)),
        ]
        for water, sp in cases:
            res = simulate_ro_skid(water, skid_ind, sp)
            self.assertTrue(res.converged)
            self.assertLess(res.mass_balance_error_pct, 0.01)
            self.assertLess(res.salt_balance_error_pct, 0.01)
            self.assertGreater(res.permeate_stream.flow_m3_hr, 0.0)
            self.assertGreater(res.total_dp_bar, 0.0)

    def test_07_edge_cases_and_guardrails(self) -> None:
        """Verify graceful handling of sub-osmotic pressure, extreme recovery, and invalid inputs."""
        skid = SKID_LIBRARY["Sagir Enterprises Calibrated Skid (2 PV x 2 El | CDLF 8-16)"]

        # Sub-osmotic stall: 5,000 mg/L water (~3.6 bar osmotic) at 2.0 bar feed pressure
        salty = WATER_PRESETS["High-Salinity Hard Brackish Feed (5,000 mg/L TDS)"]
        res_stall = simulate_ro_skid(salty, skid, OperatingSetpoints(2.0, 6.0, 0.5, 0.85))
        self.assertEqual(res_stall.permeate_stream.flow_m3_hr, 0.0)
        self.assertEqual(res_stall.sec_kwh_m3, 0.0)
        self.assertLess(res_stall.mass_balance_error_pct, 0.01)
        self.assertTrue(any(w.code == "SUB_OSMOTIC_STALL" for w in res_stall.warnings))

        # Extreme low-flow dryout guard
        low_tds = WATER_PRESETS["Sagir Enterprises (Sifawa, Sokoto) Borehole Baseline"]
        res_low_q = simulate_ro_skid(low_tds, skid, OperatingSetpoints(18.0, 0.5, 0.5, 0.90))
        self.assertLess(res_low_q.mass_balance_error_pct, 0.01)
        self.assertLess(res_low_q.salt_balance_error_pct, 0.01)
        self.assertTrue(any(w.code == "LOW_CONCENTRATE_FLOW" for w in res_low_q.warnings))

        # Invalid inputs must raise clear ValueError
        with self.assertRaises(ValueError):
            FeedWaterChemistry("Bad TDS", -10.0, 7.0, 50.0, 50.0, 25.0).validate()
        with self.assertRaises(ValueError):
            OperatingSetpoints(15.0, -2.0).validate()


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestPhase1PhysicsAndROEngine)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)