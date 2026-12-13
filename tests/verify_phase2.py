"""
HydroCore-RO v1.0 — Phase 2 Automated Verification & Acceptance Gate.
Verifies backward compatibility, constrained optimization, auto-calibration,
ASTM diagnostics, utility economics / VFD physics, and parametric sweeps.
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
    CLEAN_START_SETPOINTS,
    OperatingSetpoints,
    PlantMeasurementRecord,
    SAGIR_BASELINE_SETPOINTS,
    SKID_LIBRARY,
    WATER_PRESETS,
    ChemicalDosingConfig,
    OptimizationConstraints,
    UtilityTariffConfig,
    auto_calibrate_plant,
    compare_skid_configurations,
    evaluate_economics,
    extract_axial_profile,
    optimize_operating_point,
    run_membrane_diagnostics,
    serialize_economic_summary,
    serialize_optimization_summary,
    serialize_simulation_summary,
    simulate_ro_skid,
    sweep_feed_flow,
    sweep_feed_pressure,
    sweep_recovery_frontier,
    sweep_temperature,
)


class TestPhase2OptimizationAndIntelligence(unittest.TestCase):
    def test_01_salt_passage_factor_backward_compatibility(self) -> None:
        """Default salt_passage_factor=1.0 must reproduce Phase 1 results; SPF>1 increases Cp."""
        water = WATER_PRESETS["Sagir Enterprises (Sifawa, Sokoto) Borehole Baseline"]
        skid = SKID_LIBRARY["Sagir Enterprises Calibrated Skid (2 PV x 2 El | CDLF 8-16)"]
        res_base = simulate_ro_skid(water, skid, SAGIR_BASELINE_SETPOINTS)

        sp_2x = OperatingSetpoints(
            feed_pressure_bar=SAGIR_BASELINE_SETPOINTS.feed_pressure_bar,
            feed_flow_m3_hr=SAGIR_BASELINE_SETPOINTS.feed_flow_m3_hr,
            permeate_pressure_bar=SAGIR_BASELINE_SETPOINTS.permeate_pressure_bar,
            fouling_factor=SAGIR_BASELINE_SETPOINTS.fouling_factor,
            salt_passage_factor=2.5,
        )
        res_2x = simulate_ro_skid(water, skid, sp_2x)
        self.assertGreater(res_2x.permeate_stream.tds_mg_L, res_base.permeate_stream.tds_mg_L * 2.0)
        self.assertLess(res_2x.salt_balance_error_pct, 0.01)

    def test_02_constrained_optimization_sagir_and_high_salinity(self) -> None:
        """Optimizer reduces SEC/cost while strictly honoring LSI, Cp, Qp, and hydraulic limits."""
        water = WATER_PRESETS["Sagir Enterprises (Sifawa, Sokoto) Borehole Baseline"]
        skid = SKID_LIBRARY["Sagir Enterprises Calibrated Skid (2 PV x 2 El | CDLF 8-16)"]
        chem_on = ChemicalDosingConfig(antiscalant_enabled=True, dose_mg_L=3.5, chemical_cost_per_kg=4500.0)
        util = UtilityTariffConfig(utility_model="prepaid_grid", vfd_enabled=True)

        cons = OptimizationConstraints(
            min_permeate_flow_m3_hr=4.2,
            max_permeate_tds_mg_L=25.0,
            max_lsi=chem_on.effective_lsi_limit,
        )
        opt_sec = optimize_operating_point(water, skid, SAGIR_BASELINE_SETPOINTS, cons, util, chem_on, "min_sec")
        self.assertTrue(opt_sec.feasible, opt_sec.guidance)
        self.assertGreaterEqual(opt_sec.optimal_result.permeate_stream.flow_m3_hr, 4.19)
        self.assertLessEqual(opt_sec.optimal_result.tail_wall_lsi.lsi, 1.51)
        self.assertLessEqual(opt_sec.optimal_result.sec_kwh_m3, opt_sec.baseline_result.sec_kwh_m3 + 1e-4)

        # High-salinity balanced multi-objective test
        brackish = WATER_PRESETS["High-Salinity Hard Brackish Feed (5,000 mg/L TDS)"]
        ind_skid = SKID_LIBRARY["Standard Industrial 2:1 Array (2 PV x 4 El | BW30-400)"]
        base_hi = OperatingSetpoints(24.0, 16.0, 0.5, 0.85)
        cons_hi = OptimizationConstraints(
            min_permeate_flow_m3_hr=6.0,
            max_permeate_tds_mg_L=120.0,
            max_pressure_bar=30.0,
        )
        opt_multi = optimize_operating_point(brackish, ind_skid, base_hi, cons_hi, util, chem_on, "balanced_multi")
        self.assertTrue(opt_multi.feasible, opt_multi.guidance)
        self.assertLessEqual(opt_multi.optimal_result.permeate_stream.tds_mg_L, 120.1)

        # Impossible target must cleanly return feasible=False with constraint diagnostics
        cons_imp = OptimizationConstraints(min_permeate_flow_m3_hr=25.0, max_permeate_tds_mg_L=5.0)
        opt_imp = optimize_operating_point(water, skid, SAGIR_BASELINE_SETPOINTS, cons_imp, util, chem_on, "min_sec")
        self.assertFalse(opt_imp.feasible)
        self.assertGreater(len(opt_imp.violated_constraints), 0)
        self.assertIn("infeasible", opt_imp.guidance.lower())

        print(
            f"\n[OPT SAGIR] P={opt_sec.optimal_setpoints.feed_pressure_bar:.2f} bar | "
            f"Qf={opt_sec.optimal_setpoints.feed_flow_m3_hr:.2f} m3/hr | "
            f"SEC={opt_sec.optimal_result.sec_kwh_m3:.3f} kWh/m3 ({opt_sec.sec_reduction_pct:+.1f}%)"
        )

    def test_03_multi_skid_comparison_ranking(self) -> None:
        """Candidate skid comparison ranks feasible configurations by objective."""
        water = WATER_PRESETS["Moderate Brackish Municipal Well (2,500 mg/L TDS)"]
        cons = OptimizationConstraints(min_permeate_flow_m3_hr=6.5, max_permeate_tds_mg_L=80.0, max_pressure_bar=26.0)
        chem = ChemicalDosingConfig(antiscalant_enabled=True)
        ranked = compare_skid_configurations(water, SKID_LIBRARY, CLEAN_START_SETPOINTS, cons, chemical=chem)
        self.assertEqual(len(ranked), len(SKID_LIBRARY))
        self.assertTrue(ranked[0].feasible)

    def test_04_auto_calibration_and_astm_diagnostics(self) -> None:
        """Auto-calibration recovers hidden FF & SPF within <1% error; diagnostics identify CIP."""
        water = WATER_PRESETS["Sagir Enterprises (Sifawa, Sokoto) Borehole Baseline"]
        skid = SKID_LIBRARY["Sagir Enterprises Calibrated Skid (2 PV x 2 El | CDLF 8-16)"]

        true_ff = 0.63
        true_spf = 1.65
        records = []
        for p_bar, q_hr in [(15.0, 7.2), (17.5, 8.0), (19.0, 8.5)]:
            sim_true = simulate_ro_skid(
                water,
                skid,
                OperatingSetpoints(p_bar, q_hr, 0.5, true_ff, salt_passage_factor=true_spf),
            )
            records.append(
                PlantMeasurementRecord(
                    feed_pressure_bar=p_bar,
                    feed_flow_m3_hr=q_hr,
                    permeate_flow_m3_hr=sim_true.permeate_stream.flow_m3_hr,
                    feed_tds_mg_L=water.tds_mg_L,
                    permeate_tds_mg_L=sim_true.permeate_stream.tds_mg_L,
                    temperature_c=water.temperature_c,
                    ph=water.ph,
                    calcium_hardness_mg_L_caco3=water.calcium_hardness_mg_L_caco3,
                    alkalinity_mg_L_caco3=water.alkalinity_mg_L_caco3,
                )
            )

        cal = auto_calibrate_plant(records, skid)
        self.assertTrue(cal.converged)
        self.assertAlmostEqual(cal.fitted_fouling_factor, true_ff, delta=0.005)
        self.assertAlmostEqual(cal.fitted_salt_passage_factor, true_spf, delta=0.02)
        self.assertLess(cal.qp_mape_pct, 0.5)
        self.assertLess(cal.cp_mape_pct, 0.5)

        # Noisy/inverted rejection edge case must warn without crashing
        bad_rec = PlantMeasurementRecord(16.0, 7.5, 4.0, 385.0, 420.0, 28.0)
        cal_bad = auto_calibrate_plant([bad_rec], skid)
        self.assertTrue(any("negative rejection" in w.lower() for w in cal_bad.warnings))

        # ASTM Diagnostics: Scaling + Oxidative Damage detection
        clean_sp = OperatingSetpoints(16.5, 7.5, 0.5, 1.0, salt_passage_factor=1.0)
        curr_sp = OperatingSetpoints(16.5, 7.5, 0.5, true_ff, salt_passage_factor=true_spf)
        clean_res = simulate_ro_skid(water, skid, clean_sp)
        curr_res = simulate_ro_skid(water, skid, curr_sp)
        diag = run_membrane_diagnostics(curr_res, clean_res, curr_sp, clean_sp)
        self.assertEqual(diag.health_status, "Urgent Integrity Check")
        self.assertGreater(diag.normalized_productivity_loss_pct, 30.0)
        self.assertTrue(any("Acid CIP" in a for a in diag.recommended_actions))

        # Thermal (25 -> 40 °C) and pressure (10.0 -> 11.5 bar) invariance on a healthy membrane
        from engines import FeedWaterChemistry

        w_25 = FeedWaterChemistry("Non-Scaling 25C", 385.0, 6.4, 60.0, 60.0, 25.0)
        w_40 = FeedWaterChemistry("Non-Scaling 40C", 385.0, 6.4, 60.0, 60.0, 40.0)
        sp_25 = OperatingSetpoints(10.0, 9.5, 0.5, 1.0, salt_passage_factor=1.0)
        sp_40 = OperatingSetpoints(11.5, 16.0, 0.5, 1.0, salt_passage_factor=1.0)
        res_25 = simulate_ro_skid(w_25, skid, sp_25)
        res_40 = simulate_ro_skid(w_40, skid, sp_40)
        self.assertLess(res_25.tail_wall_lsi.lsi, 0.0)
        self.assertLess(res_40.tail_wall_lsi.lsi, 0.0)

        diag_healthy = run_membrane_diagnostics(res_40, res_25, sp_40, sp_25)
        self.assertEqual(diag_healthy.health_status, "Healthy", diag_healthy.summary)
        self.assertLess(diag_healthy.normalized_productivity_loss_pct, 5.0)
        self.assertLess(abs(diag_healthy.normalized_salt_passage_shift_pct), 10.0)
        self.assertLess(abs(diag_healthy.normalized_dp_rise_pct), 5.0)

        # Yield-matched fouled baseline (FF=0.54, SPF=1.00): near-zero salt shift & Acid CIP
        from scipy.optimize import brentq
        sp_sagir = SAGIR_BASELINE_SETPOINTS
        res_sagir = simulate_ro_skid(water, skid, sp_sagir)
        p_clean = float(
            brentq(
                lambda p: simulate_ro_skid(
                    water,
                    skid,
                    OperatingSetpoints(float(p), sp_sagir.feed_flow_m3_hr, sp_sagir.permeate_pressure_bar, 1.0, salt_passage_factor=1.0),
                ).permeate_stream.flow_m3_hr
                - res_sagir.permeate_stream.flow_m3_hr,
                1.0,
                25.0,
                xtol=1e-4,
            )
        )
        sp_clean_ym = OperatingSetpoints(p_clean, sp_sagir.feed_flow_m3_hr, sp_sagir.permeate_pressure_bar, 1.0, salt_passage_factor=1.0)
        res_clean_ym = simulate_ro_skid(water, skid, sp_clean_ym)
        diag_sagir = run_membrane_diagnostics(res_sagir, res_clean_ym, sp_sagir, sp_clean_ym)
        self.assertEqual(diag_sagir.health_status, "CIP Recommended", diag_sagir.summary)
        self.assertLess(abs(diag_sagir.normalized_salt_passage_shift_pct), 3.0)
        self.assertTrue(any("Acid CIP" in a for a in diag_sagir.recommended_actions))

    def test_05_economics_three_utilities_vfd_and_antiscalant(self) -> None:
        """Verify Prepaid, Flat-Fee, Diesel models, VFD throttling savings, and Antiscalant cost."""
        water = WATER_PRESETS["Sagir Enterprises (Sifawa, Sokoto) Borehole Baseline"]
        skid = SKID_LIBRARY["Sagir Enterprises Calibrated Skid (2 PV x 2 El | CDLF 8-16)"]
        sp = OperatingSetpoints(15.0, 7.5, 0.5, 0.54)
        sim = simulate_ro_skid(water, skid, sp)

        chem_off = ChemicalDosingConfig(antiscalant_enabled=False)
        chem_on = ChemicalDosingConfig(antiscalant_enabled=True, dose_mg_L=4.0, chemical_cost_per_kg=5000.0)
        self.assertEqual(chem_off.effective_lsi_limit, 0.0)
        self.assertEqual(chem_on.effective_lsi_limit, 1.5)

        # 1. Prepaid VFD vs Fixed-Speed Throttled
        u_vfd = UtilityTariffConfig("prepaid_grid", "NGN", 10.0, 26.0, prepaid_tariff_per_kwh=200.0, vfd_enabled=True, fixed_speed_pump_pressure_bar=20.0)
        u_fix = UtilityTariffConfig("prepaid_grid", "NGN", 10.0, 26.0, prepaid_tariff_per_kwh=200.0, vfd_enabled=False, fixed_speed_pump_pressure_bar=20.0)
        e_vfd = evaluate_economics(sim, skid, u_vfd, chem_off)
        e_fix = evaluate_economics(sim, skid, u_fix, chem_off)
        self.assertAlmostEqual(e_vfd.throttled_dp_bar, 5.0, places=3)
        self.assertGreater(e_fix.active_total_power_kw, e_vfd.active_total_power_kw)
        self.assertGreater(e_vfd.annual_vfd_kwh_savings, 3000.0)
        self.assertGreater(e_fix.total_unit_cost_per_m3, e_vfd.total_unit_cost_per_m3)

        # 2. Flat-fee allocation
        u_flat = UtilityTariffConfig("flat_fee_grid", "NGN", 10.0, 26.0, flat_monthly_bill=260000.0)
        e_flat = evaluate_economics(sim, skid, u_flat, chem_off)
        self.assertAlmostEqual(e_flat.hourly_energy_cost, 1000.0, places=4)

        # 3. Diesel + Antiscalant
        u_dsl = UtilityTariffConfig("diesel_generator", "NGN", 10.0, 26.0, diesel_bsfc_L_per_kwh=0.30, diesel_price_per_L=1200.0)
        e_dsl = evaluate_economics(sim, skid, u_dsl, chem_on)
        self.assertAlmostEqual(e_dsl.diesel_burn_L_per_hr, e_dsl.active_total_power_kw * 0.30, places=5)
        self.assertGreater(e_dsl.chemical_cost_per_m3, 0.0)
        self.assertAlmostEqual(e_dsl.total_unit_cost_per_m3, e_dsl.energy_cost_per_m3 + e_dsl.chemical_cost_per_m3, places=6)

    def test_06_parametric_sweeps_and_serialization(self) -> None:
        """All 5 parametric sweeps run cleanly without NaN and preserve expected physics trends."""
        water = WATER_PRESETS["Moderate Brackish Municipal Well (2,500 mg/L TDS)"]
        skid = SKID_LIBRARY["Standard Industrial 2:1 Array (2 PV x 4 El | BW30-400)"]
        sp = OperatingSetpoints(16.0, 14.0, 0.5, 0.85)

        s_p = sweep_feed_pressure(water, skid, sp, 8.0, 24.0, 9)
        self.assertEqual(len(s_p), 9)
        self.assertGreater(s_p[-1]["permeate_flow_m3_hr"], s_p[0]["permeate_flow_m3_hr"])

        s_t = sweep_temperature(water, skid, sp, 10.0, 45.0, 8)
        self.assertLess(s_t[-1]["viscosity_mpa_s"], s_t[0]["viscosity_mpa_s"])
        self.assertGreater(s_t[-1]["tcf_water"], s_t[0]["tcf_water"])

        s_q = sweep_feed_flow(water, skid, sp, 6.0, 18.0, 7)
        self.assertGreater(s_q[-1]["avg_reynolds"], s_q[0]["avg_reynolds"])
        self.assertLess(s_q[-1]["peak_beta"], s_q[0]["peak_beta"])

        frontier = sweep_recovery_frontier(
            water,
            skid,
            sp,
            chemical=ChemicalDosingConfig(antiscalant_enabled=False),
            target_permeate_flow_m3_hr=7.0,
            rec_min_pct=40.0,
            rec_max_pct=85.0,
            n_points=10,
        )
        self.assertEqual(len(frontier.points), 10)
        self.assertIsNotNone(frontier.unconstrained_min_sec_point)
        for pt in frontier.points:
            self.assertFalse(math.isnan(pt["sec_kwh_m3"]))
            self.assertFalse(math.isnan(pt["tail_wall_lsi"]))

        sim = simulate_ro_skid(water, skid, sp)
        axial = extract_axial_profile(sim)
        self.assertEqual(len(axial), skid.elements_per_vessel * sp.sub_nodes_per_element)
        self.assertLess(axial[-1]["feed_pressure_bar"], axial[0]["feed_pressure_bar"])

        # Export serialization smoke check
        flat_sim = serialize_simulation_summary(sim)
        econ = evaluate_economics(sim, skid, UtilityTariffConfig(), ChemicalDosingConfig())
        flat_econ = serialize_economic_summary(econ)
        opt = optimize_operating_point(
            water, skid, sp, OptimizationConstraints(min_permeate_flow_m3_hr=6.0, max_permeate_tds_mg_L=100.0)
        )
        flat_opt = serialize_optimization_summary(opt)
        self.assertIn("sec_kwh_m3", flat_sim)
        self.assertIn("total_unit_cost_per_m3", flat_econ)
        self.assertIn("sec_reduction_pct", flat_opt)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestPhase2OptimizationAndIntelligence)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)