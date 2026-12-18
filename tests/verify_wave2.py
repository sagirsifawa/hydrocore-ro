"""
HydroCore-RO — Wave 2 Automated Verification & Invariance Gate.
Validates LCOW/CRF & SEC boundary separation, calibration uncertainty &
identifiability warnings, ASTM D4516 salt-passage invariance, multi-stage
interstage booster optimization, pump-curve/dryout rejection, and sweeps.
"""

from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from engines import (  # noqa: E402
    SAGIR_BASELINE_SETPOINTS,
    SKID_LIBRARY,
    WATER_PRESETS,
    ChemicalDosingConfig,
    FeedWaterChemistry,
    LifecycleCapexConfig,
    OperatingSetpoints,
    OptimizationConstraints,
    PlantMeasurementRecord,
    UtilityTariffConfig,
    auto_calibrate_plant,
    evaluate_economics,
    optimize_operating_point,
    run_membrane_diagnostics,
    serialize_economic_summary,
    serialize_optimization_summary,
    serialize_simulation_summary,
    simulate_ro_skid,
    sweep_feed_flow,
    sweep_recovery_frontier,
)


class TestWave2DecisionIntelligence(unittest.TestCase):
    def test_01_lcow_crf_sec_boundary_and_antiscalant_validation(self) -> None:
        """Verify CRF math, LCOW breakdown, Pump-Only vs Total-Plant SEC, and active antiscalant dose check."""
        water = WATER_PRESETS["Sagir Enterprises (Sifawa, Sokoto) Borehole Baseline"]
        skid = SKID_LIBRARY["Sagir Enterprises Calibrated Skid (2 PV x 2 El | CDLF 8-16)"]
        sim = simulate_ro_skid(water, skid, SAGIR_BASELINE_SETPOINTS)

        capex_zero = LifecycleCapexConfig(
            installed_capex=15_000_000.0,
            plant_lifetime_years=15.0,
            real_discount_rate=0.0,
            membrane_element_unit_cost=400_000.0,
            membrane_replacement_interval_years=4.0,
            annual_om_pct_of_capex=0.04,
            brine_disposal_cost_per_m3=25.0,
        )
        self.assertAlmostEqual(capex_zero.capital_recovery_factor(), 1.0 / 15.0, places=8)

        capex = LifecycleCapexConfig(
            installed_capex=15_000_000.0,
            plant_lifetime_years=15.0,
            real_discount_rate=0.08,
            membrane_element_unit_cost=400_000.0,
            membrane_replacement_interval_years=4.0,
            annual_om_pct_of_capex=0.04,
            brine_disposal_cost_per_m3=25.0,
        )
        util = UtilityTariffConfig(auxiliary_power_kw=0.40)
        chem = ChemicalDosingConfig(antiscalant_enabled=True, dose_mg_L=3.5, chemical_cost_per_kg=4500.0)
        econ = evaluate_economics(sim, skid, util, chem, capex=capex)

        self.assertGreater(econ.total_plant_sec_kwh_m3, econ.pump_sec_kwh_m3)
        self.assertAlmostEqual(
            econ.lcow_per_m3,
            econ.total_unit_cost_per_m3
            + econ.brine_disposal_cost_per_m3_permeate
            + econ.capex_cost_per_m3
            + econ.replacement_cost_per_m3
            + econ.om_cost_per_m3,
            places=6,
        )
        self.assertGreater(econ.brine_disposal_cost_per_m3_permeate, 0.0)
        self.assertIn("screening limit", econ.scaling_limit_note.lower())

        with self.assertRaises(ValueError):
            ChemicalDosingConfig(antiscalant_enabled=True, dose_mg_L=0.0).validate()

    def test_02_calibration_uncertainty_identifiability_and_astm_invariance(self) -> None:
        """Verify 95% CI on noisy multi-point fit, single-point/collinear warnings, dP tracking, and T/P/Q invariance."""
        water = WATER_PRESETS["Sagir Enterprises (Sifawa, Sokoto) Borehole Baseline"]
        skid = SKID_LIBRARY["Sagir Enterprises Calibrated Skid (2 PV x 2 El | CDLF 8-16)"]

        # 1. Single-snapshot must warn about 0 DoF and identifiability=False
        single_sim = simulate_ro_skid(water, skid, SAGIR_BASELINE_SETPOINTS)
        single_rec = PlantMeasurementRecord(
            feed_pressure_bar=16.5,
            feed_flow_m3_hr=7.5,
            permeate_flow_m3_hr=single_sim.permeate_stream.flow_m3_hr,
            feed_tds_mg_L=385.0,
            permeate_tds_mg_L=single_sim.permeate_stream.tds_mg_L,
            temperature_c=28.0,
            observed_dp_bar=0.25,
        )
        cal_single = auto_calibrate_plant([single_rec], skid)
        self.assertFalse(cal_single.identifiable)
        self.assertIsNone(cal_single.ff_ci95)
        self.assertEqual(cal_single.observed_dp_count, 1)
        self.assertAlmostEqual(cal_single.mean_observed_dp_bar, 0.25, places=4)

        # 2. Collinear repeated operating snapshots must flag identifiability warning
        cal_col = auto_calibrate_plant([single_rec, single_rec, single_rec], skid)
        self.assertFalse(cal_col.identifiable)
        self.assertIn("Collinear", cal_col.identifiability_status)

        # 3. Diverse multi-point noisy observations produce finite non-zero 95% CI covering truth
        true_ff, true_spf = 0.68, 1.45
        noisy_records = []
        perturb = [(0.03, -0.10), (-0.02, 0.12), (0.02, 0.08), (-0.03, -0.09)]
        for (p_b, q_h), (dq, dc) in zip([(14.0, 6.5), (16.5, 7.5), (18.5, 8.8), (20.0, 9.5)], perturb):
            sim_t = simulate_ro_skid(
                water, skid, OperatingSetpoints(p_b, q_h, 0.5, true_ff, salt_passage_factor=true_spf)
            )
            noisy_records.append(
                PlantMeasurementRecord(
                    feed_pressure_bar=p_b,
                    feed_flow_m3_hr=q_h,
                    permeate_flow_m3_hr=sim_t.permeate_stream.flow_m3_hr + dq,
                    feed_tds_mg_L=water.tds_mg_L,
                    permeate_tds_mg_L=max(0.5, sim_t.permeate_stream.tds_mg_L + dc),
                    temperature_c=water.temperature_c,
                    ph=water.ph,
                    calcium_hardness_mg_L_caco3=water.calcium_hardness_mg_L_caco3,
                    alkalinity_mg_L_caco3=water.alkalinity_mg_L_caco3,
                )
            )
        cal_multi = auto_calibrate_plant(noisy_records, skid)
        self.assertTrue(cal_multi.identifiable, cal_multi.warnings)
        self.assertIsNotNone(cal_multi.ff_ci95)
        self.assertIsNotNone(cal_multi.spf_ci95)
        self.assertGreater(cal_multi.ff_std_err, 0.0)
        self.assertTrue(cal_multi.ff_ci95[0] <= true_ff <= cal_multi.ff_ci95[1])
        self.assertTrue(cal_multi.spf_ci95[0] <= true_spf <= cal_multi.spf_ci95[1])

        # 4. Elevated observed dP triggers CIP diagnostic even at low productivity loss
        clean_sp = OperatingSetpoints(16.5, 7.5, 0.5, 1.0)
        clean_res = simulate_ro_skid(water, skid, clean_sp)
        diag_dp = run_membrane_diagnostics(
            clean_res, clean_res, clean_sp, clean_sp, observed_dp_bar=clean_res.total_dp_bar * 1.40
        )
        self.assertEqual(diag_dp.health_status, "CIP Recommended")
        self.assertIn("OEM", diag_dp.screening_disclaimer)

        # 5. Simultaneous T (20->40 C), P, and Q invariance lock for healthy non-scaling membrane
        w_20 = FeedWaterChemistry("Invar 20C", 500.0, 6.4, 50.0, 50.0, 20.0)
        w_40 = FeedWaterChemistry("Invar 40C", 500.0, 6.4, 50.0, 50.0, 40.0)
        sp_20 = OperatingSetpoints(12.0, 8.0, 0.5, 1.0, salt_passage_factor=1.0)
        sp_40 = OperatingSetpoints(13.5, 12.0, 0.5, 1.0, salt_passage_factor=1.0)
        diag_inv = run_membrane_diagnostics(
            simulate_ro_skid(w_40, skid, sp_40),
            simulate_ro_skid(w_20, skid, sp_20),
            sp_40,
            sp_20,
        )
        self.assertEqual(diag_inv.health_status, "Healthy", diag_inv.summary)
        self.assertLess(abs(diag_inv.normalized_salt_passage_shift_pct), 10.0)

    def test_03_multistage_booster_lcow_and_pump_curve_optimization(self) -> None:
        """Optimize P, Q, and interstage boost on 2:1 tapered array; verify LCOW & pump-curve enforcement."""
        water = WATER_PRESETS["Moderate Brackish Municipal Well (2,500 mg/L TDS)"]
        skid_2to1 = SKID_LIBRARY["Industrial 2:1 Tapered Two-Stage Array (2->1 PV x 4 El | BW30-400)"]
        base_sp = OperatingSetpoints(18.0, 15.0, 0.5, 0.85)
        chem = ChemicalDosingConfig(antiscalant_enabled=True, dose_mg_L=3.5, chemical_cost_per_kg=4500.0)
        util = UtilityTariffConfig(vfd_enabled=True)
        capex = LifecycleCapexConfig(installed_capex=35_000_000.0)

        cons = OptimizationConstraints(
            min_permeate_flow_m3_hr=9.0,
            max_permeate_tds_mg_L=80.0,
            max_pressure_bar=26.0,
            optimize_interstage_boost=True,
            min_interstage_boost_bar=0.0,
            max_interstage_boost_bar=5.0,
        )
        opt_lcow = optimize_operating_point(
            water, skid_2to1, base_sp, cons, util, chem, objective="min_lcow", capex=capex
        )
        self.assertTrue(opt_lcow.feasible, opt_lcow.guidance)
        self.assertTrue(opt_lcow.optimizer_success)
        self.assertLess(opt_lcow.elapsed_ms, 10000.0)
        self.assertIsNotNone(opt_lcow.optimal_skid)
        self.assertGreaterEqual(opt_lcow.optimal_interstage_boost_bar, 0.0)

        # Pump-curve bound enforcement: impossible target exceeding pump curve head/flow must be infeasible
        sagir = SKID_LIBRARY["Sagir Enterprises Calibrated Skid (2 PV x 2 El | CDLF 8-16)"]
        cons_over_pump = OptimizationConstraints(
            min_permeate_flow_m3_hr=9.5,
            max_permeate_tds_mg_L=50.0,
            max_pressure_bar=28.0,
        )
        opt_over = optimize_operating_point(
            WATER_PRESETS["Sagir Enterprises (Sifawa, Sokoto) Borehole Baseline"],
            sagir,
            SAGIR_BASELINE_SETPOINTS,
            cons_over_pump,
            util,
            chem,
        )
        self.assertFalse(opt_over.feasible)
        self.assertGreater(len(opt_over.violated_constraints), 0)

    def test_04_recycle_sweeps_and_expanded_serialization(self) -> None:
        """Sweeps forward recycle/suction/LCOW cleanly without NaNs; serializers preserve and add Wave 1/2 keys."""
        water = WATER_PRESETS["Moderate Brackish Municipal Well (2,500 mg/L TDS)"]
        skid = SKID_LIBRARY["Industrial 2:1 Tapered Two-Stage Array (2->1 PV x 4 El | BW30-400)"]
        sp_rec = OperatingSetpoints(18.0, 14.0, 0.5, 0.85, suction_pressure_bar=1.5, concentrate_recycle_fraction=0.25)
        capex = LifecycleCapexConfig(installed_capex=32_000_000.0)

        s_q = sweep_feed_flow(water, skid, sp_rec, 10.0, 18.0, 5)
        self.assertEqual(len(s_q), 5)

        fr = sweep_recovery_frontier(
            water,
            skid,
            sp_rec,
            UtilityTariffConfig(),
            ChemicalDosingConfig(antiscalant_enabled=True),
            capex=capex,
            target_permeate_flow_m3_hr=8.5,
            rec_min_pct=45.0,
            rec_max_pct=78.0,
            n_points=6,
        )
        self.assertEqual(len(fr.points), 6)
        for pt in fr.points:
            self.assertIn("lcow_per_m3", pt)
            self.assertIn("pump_sec_kwh_m3", pt)
            self.assertFalse(math.isnan(pt["lcow_per_m3"]))

        sim = simulate_ro_skid(water, skid, sp_rec)
        econ = evaluate_economics(sim, skid, UtilityTariffConfig(), ChemicalDosingConfig(), capex=capex)
        opt = optimize_operating_point(
            water,
            skid,
            sp_rec,
            OptimizationConstraints(min_permeate_flow_m3_hr=8.0, max_permeate_tds_mg_L=100.0),
            capex=capex,
        )
        flat_sim = serialize_simulation_summary(sim)
        flat_econ = serialize_economic_summary(econ)
        flat_opt = serialize_optimization_summary(opt)
        self.assertEqual(flat_sim["stage_count"], 2)
        self.assertGreater(flat_sim["recycle_flow_m3_hr"], 0.0)
        self.assertIn("lcow_per_m3", flat_econ)
        self.assertIn("pump_sec_kwh_m3", flat_econ)
        self.assertIn("optimizer_success", flat_opt)
        self.assertIn("optimal_lcow_per_m3", flat_opt)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestWave2DecisionIntelligence)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)