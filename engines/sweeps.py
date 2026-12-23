"""
Parametric engineering sweep generators and structured audit serialization
for Phase 3 visualization and thesis validation exports.
"""

from __future__ import annotations

from datetime import datetime, timezone

from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional

import numpy as np
from scipy.optimize import brentq

from engines.economics import (
    ChemicalDosingConfig,
    EconomicSummary,
    LifecycleCapexConfig,
    UtilityTariffConfig,
    evaluate_economics,
)
from engines.fluid_mechanics import simulate_ro_skid
from engines.models import (
    FeedWaterChemistry,
    OperatingSetpoints,
    SimulationResult,
    SkidConfiguration,
)
from engines.optimization import OptimizationResult
from engines.thermodynamics import compute_osmotic_pressure_bar, speciate_feed_water

APP_VERSION: str = "1.0.0"

PROJECT_METADATA: Dict[str, str] = {
    "software": "HydroCore-RO",
    "version": APP_VERSION,
    "author": "Sagir Mansur Sifawa",
    "orcid": "0009-0001-8515-6092",
    "orcid_url": "https://orcid.org/0009-0001-8515-6092",
    "affiliation": "Department of Chemical Engineering, Nile University of Nigeria, Abuja",
    "license": "MIT",
    "repository": "https://github.com/sagirsifawa/hydrocore-ro",
    "docs_url": "https://sagirsifawa.github.io/hydrocore-ro/",
    "live_app_url": "https://hydrocore-ro.streamlit.app",
    "doi": "10.5281/zenodo.25430261",
    "doi_url": "https://doi.org/10.5281/zenodo.25430261",
}


def build_export_provenance() -> Dict[str, str]:
    """Return dynamic UTC export provenance metadata for JSON serialization."""
    return {
        "software": PROJECT_METADATA["software"],
        "version": PROJECT_METADATA["version"],
        "author": PROJECT_METADATA["author"],
        "orcid": PROJECT_METADATA["orcid"],
        "license": PROJECT_METADATA["license"],
        "repository": PROJECT_METADATA["repository"],
        "live_app_url": PROJECT_METADATA["live_app_url"],
        "doi": PROJECT_METADATA["doi"],
        "doi_url": PROJECT_METADATA["doi_url"],
        "exported_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


@dataclass(frozen=True)
class RecoveryFrontierResult:
    """Recovery frontier curve with unconstrained energy minimum and LSI-safe optimum."""

    points: List[Dict[str, Any]]
    unconstrained_min_sec_point: Optional[Dict[str, Any]]
    lsi_safe_optimum_point: Optional[Dict[str, Any]]
    lsi_limit: float


def sweep_feed_pressure(
    feed_water: FeedWaterChemistry,
    skid: SkidConfiguration,
    base_setpoints: OperatingSetpoints,
    p_min_bar: float = 8.0,
    p_max_bar: float = 24.0,
    n_points: int = 15,
) -> List[Dict[str, Any]]:
    """Sweep 1: Hydraulic performance across feed pressure."""
    rows: List[Dict[str, Any]] = []
    for p in np.linspace(p_min_bar, p_max_bar, n_points):
        sp = OperatingSetpoints(
            feed_pressure_bar=float(p),
            feed_flow_m3_hr=base_setpoints.feed_flow_m3_hr,
            permeate_pressure_bar=base_setpoints.permeate_pressure_bar,
            fouling_factor=base_setpoints.fouling_factor,
            sub_nodes_per_element=base_setpoints.sub_nodes_per_element,
            salt_passage_factor=base_setpoints.salt_passage_factor,
            suction_pressure_bar=base_setpoints.suction_pressure_bar,
            concentrate_recycle_fraction=base_setpoints.concentrate_recycle_fraction,
        )
        res = simulate_ro_skid(feed_water, skid, sp)
        rows.append(
            {
                "feed_pressure_bar": float(p),
                "average_flux_lmh": res.average_flux_lmh,
                "permeate_flow_m3_hr": res.permeate_stream.flow_m3_hr,
                "recovery_pct": res.recovery_pct,
                "permeate_tds_mg_L": res.permeate_stream.tds_mg_L,
                "salt_rejection_pct": res.overall_salt_rejection_pct,
                "sec_kwh_m3": res.sec_kwh_m3,
                "tail_wall_lsi": res.tail_wall_lsi.lsi,
            }
        )
    return rows


def sweep_temperature(
    feed_water: FeedWaterChemistry,
    skid: SkidConfiguration,
    base_setpoints: OperatingSetpoints,
    t_min_c: float = 10.0,
    t_max_c: float = 45.0,
    n_points: int = 15,
) -> List[Dict[str, Any]]:
    """Sweep 2: Thermal viscosity & Arrhenius normalization across 10-45 °C."""
    rows: List[Dict[str, Any]] = []
    for t_c in np.linspace(t_min_c, t_max_c, n_points):
        w_t = FeedWaterChemistry(
            name=feed_water.name,
            tds_mg_L=feed_water.tds_mg_L,
            ph=feed_water.ph,
            calcium_hardness_mg_L_caco3=feed_water.calcium_hardness_mg_L_caco3,
            alkalinity_mg_L_caco3=feed_water.alkalinity_mg_L_caco3,
            temperature_c=float(t_c),
            magnesium_mg_L=feed_water.magnesium_mg_L,
            sodium_mg_L=feed_water.sodium_mg_L,
            chloride_mg_L=feed_water.chloride_mg_L,
            sulfate_mg_L=feed_water.sulfate_mg_L,
        )
        res = simulate_ro_skid(w_t, skid, base_setpoints)
        rows.append(
            {
                "temperature_c": float(t_c),
                "viscosity_mpa_s": res.feed_stream.viscosity_pa_s * 1e3,
                "tcf_water": res.tcf_water,
                "tcf_salt": res.tcf_salt,
                "permeate_flow_m3_hr": res.permeate_stream.flow_m3_hr,
                "permeate_tds_mg_L": res.permeate_stream.tds_mg_L,
                "salt_rejection_pct": res.overall_salt_rejection_pct,
                "sec_kwh_m3": res.sec_kwh_m3,
                "tail_wall_lsi": res.tail_wall_lsi.lsi,
            }
        )
    return rows


def sweep_feed_flow(
    feed_water: FeedWaterChemistry,
    skid: SkidConfiguration,
    base_setpoints: OperatingSetpoints,
    q_min_m3_hr: float = 3.5,
    q_max_m3_hr: float = 16.0,
    n_points: int = 15,
) -> List[Dict[str, Any]]:
    """Sweep 3: Cross-flow hydrodynamics, mass transfer k, and concentration polarization."""
    rows: List[Dict[str, Any]] = []
    for q_f in np.linspace(q_min_m3_hr, q_max_m3_hr, n_points):
        sp = OperatingSetpoints(
            feed_pressure_bar=base_setpoints.feed_pressure_bar,
            feed_flow_m3_hr=float(q_f),
            permeate_pressure_bar=base_setpoints.permeate_pressure_bar,
            fouling_factor=base_setpoints.fouling_factor,
            sub_nodes_per_element=base_setpoints.sub_nodes_per_element,
            salt_passage_factor=base_setpoints.salt_passage_factor,
            suction_pressure_bar=base_setpoints.suction_pressure_bar,
            concentrate_recycle_fraction=base_setpoints.concentrate_recycle_fraction,
        )
        res = simulate_ro_skid(feed_water, skid, sp)
        avg_re = float(np.mean([n.reynolds_number for n in res.nodes]))
        avg_k = float(np.mean([n.mass_transfer_coeff_m_s for n in res.nodes]))
        peak_beta = max((n.concentration_polarization_beta for n in res.nodes), default=1.0)
        rows.append(
            {
                "feed_flow_m3_hr": float(q_f),
                "avg_reynolds": avg_re,
                "avg_mass_transfer_k_m_s": avg_k,
                "peak_beta": peak_beta,
                "recovery_pct": res.recovery_pct,
                "total_dp_bar": res.total_dp_bar,
                "sec_kwh_m3": res.sec_kwh_m3,
                "tail_wall_lsi": res.tail_wall_lsi.lsi,
            }
        )
    return rows


def sweep_recovery_frontier(
    feed_water: FeedWaterChemistry,
    skid: SkidConfiguration,
    base_setpoints: OperatingSetpoints,
    utility: UtilityTariffConfig | None = None,
    chemical: ChemicalDosingConfig | None = None,
    capex: LifecycleCapexConfig | None = None,
    target_permeate_flow_m3_hr: float | None = None,
    rec_min_pct: float = 40.0,
    rec_max_pct: float = 85.0,
    n_points: int = 15,
) -> RecoveryFrontierResult:
    """
    Sweep 4: Recovery optimization frontier at fixed permeate yield (varying Q_f = Q_p / Y
    and solving required P_f), identifying unconstrained SEC minimum and LSI-safe optimum.
    """
    util_cfg = utility or UtilityTariffConfig()
    chem_cfg = chemical or ChemicalDosingConfig()
    lsi_lim = chem_cfg.effective_lsi_limit

    if target_permeate_flow_m3_hr is None:
        base_res = simulate_ro_skid(feed_water, skid, base_setpoints)
        qp_target = max(1.0, base_res.permeate_stream.flow_m3_hr)
    else:
        qp_target = float(target_permeate_flow_m3_hr)

    feed_elec = speciate_feed_water(feed_water)
    pi_feed = compute_osmotic_pressure_bar(
        feed_water.tds_mg_L, feed_water.temperature_c, feed_elec, feed_water.tds_mg_L
    )
    p_lo = max(1.0, pi_feed + base_setpoints.permeate_pressure_bar + 0.1)
    p_hi = skid.membrane.max_operating_pressure_bar

    rows: List[Dict[str, Any]] = []
    prev_p_req: Optional[float] = None
    for rec_pct in np.linspace(rec_min_pct, rec_max_pct, n_points):
        y_frac = float(rec_pct) / 100.0
        q_f = qp_target / y_frac

        def _qp_err(p_bar: float) -> float:
            sp_i = OperatingSetpoints(
                feed_pressure_bar=float(p_bar),
                feed_flow_m3_hr=q_f,
                permeate_pressure_bar=base_setpoints.permeate_pressure_bar,
                fouling_factor=base_setpoints.fouling_factor,
                sub_nodes_per_element=base_setpoints.sub_nodes_per_element,
                salt_passage_factor=base_setpoints.salt_passage_factor,
                suction_pressure_bar=base_setpoints.suction_pressure_bar,
                concentrate_recycle_fraction=base_setpoints.concentrate_recycle_fraction,
            )
            return simulate_ro_skid(feed_water, skid, sp_i).permeate_stream.flow_m3_hr - qp_target

        if prev_p_req is not None:
            b_lo = max(p_lo, prev_p_req - 2.0)
            b_hi = min(p_hi, prev_p_req + 5.0)
            f_blo = _qp_err(b_lo)
            f_bhi = _qp_err(b_hi)
            if f_blo <= 0.0 <= f_bhi:
                p_req = float(brentq(_qp_err, b_lo, b_hi, xtol=5e-3, maxiter=35))
                achievable = True
                prev_p_req = p_req
            else:
                f_lo = _qp_err(p_lo) if b_lo > p_lo else f_blo
                f_hi = _qp_err(p_hi) if b_hi < p_hi else f_bhi
                if f_lo <= 0.0 <= f_hi:
                    p_req = float(brentq(_qp_err, p_lo, p_hi, xtol=5e-3, maxiter=40))
                    achievable = True
                    prev_p_req = p_req
                else:
                    p_req = p_hi if f_hi < 0.0 else p_lo
                    achievable = False
        else:
            f_lo = _qp_err(p_lo)
            f_hi = _qp_err(p_hi)
            if f_lo <= 0.0 <= f_hi:
                p_req = float(brentq(_qp_err, p_lo, p_hi, xtol=5e-3, maxiter=40))
                achievable = True
                prev_p_req = p_req
            else:
                p_req = p_hi if f_hi < 0.0 else p_lo
                achievable = False

        sp_sol = OperatingSetpoints(
            feed_pressure_bar=p_req,
            feed_flow_m3_hr=q_f,
            permeate_pressure_bar=base_setpoints.permeate_pressure_bar,
            fouling_factor=base_setpoints.fouling_factor,
            sub_nodes_per_element=base_setpoints.sub_nodes_per_element,
            salt_passage_factor=base_setpoints.salt_passage_factor,
            suction_pressure_bar=base_setpoints.suction_pressure_bar,
            concentrate_recycle_fraction=base_setpoints.concentrate_recycle_fraction,
        )
        res_sol = simulate_ro_skid(feed_water, skid, sp_sol)
        econ_sol = evaluate_economics(res_sol, skid, util_cfg, chem_cfg, capex=capex)

        rows.append(
            {
                "target_recovery_pct": float(rec_pct),
                "actual_recovery_pct": res_sol.recovery_pct,
                "feed_flow_m3_hr": q_f,
                "required_pressure_bar": p_req,
                "permeate_flow_m3_hr": res_sol.permeate_stream.flow_m3_hr,
                "sec_kwh_m3": res_sol.sec_kwh_m3,
                "unit_water_cost_per_m3": econ_sol.total_unit_cost_per_m3,
                "pump_sec_kwh_m3": econ_sol.pump_sec_kwh_m3,
                "total_plant_sec_kwh_m3": econ_sol.total_plant_sec_kwh_m3,
                "lcow_per_m3": econ_sol.lcow_per_m3,
                "tail_wall_lsi": res_sol.tail_wall_lsi.lsi,
                "lsi_safe": res_sol.tail_wall_lsi.lsi <= lsi_lim,
                "pressure_achievable": achievable,
            }
        )

    achievable_rows = [r for r in rows if r["pressure_achievable"] and r["sec_kwh_m3"] > 0.0]
    unconstrained = (
        min(achievable_rows, key=lambda r: r["sec_kwh_m3"]) if achievable_rows else None
    )
    safe_rows = [r for r in achievable_rows if r["lsi_safe"]]
    lsi_safe_opt = min(safe_rows, key=lambda r: r["sec_kwh_m3"]) if safe_rows else None

    return RecoveryFrontierResult(
        points=rows,
        unconstrained_min_sec_point=unconstrained,
        lsi_safe_optimum_point=lsi_safe_opt,
        lsi_limit=lsi_lim,
    )


def extract_axial_profile(sim_result: SimulationResult) -> List[Dict[str, Any]]:
    """Sweep 5: Axial node-by-node and element profile extraction."""
    return [asdict(n) for n in sim_result.nodes]


def serialize_simulation_summary(sim_result: SimulationResult) -> Dict[str, Any]:
    """Flatten SimulationResult KPIs, stage counts, and mineral indicators for CSV/JSON export."""
    tail_m = sim_result.tail_wall_mineral_scaling
    return {
        "converged": sim_result.converged,
        "stage_count": len(sim_result.stage_summaries),
        "feed_flow_m3_hr": sim_result.feed_stream.flow_m3_hr,
        "mixed_feed_flow_m3_hr": sim_result.mixed_feed_flow_m3_hr,
        "recycle_flow_m3_hr": sim_result.recycle_flow_m3_hr,
        "feed_pressure_bar": sim_result.feed_stream.pressure_bar,
        "pump_differential_pressure_bar": sim_result.pump_differential_pressure_bar,
        "feed_tds_mg_L": sim_result.feed_stream.tds_mg_L,
        "feed_temp_c": sim_result.feed_stream.temperature_c,
        "permeate_flow_m3_hr": sim_result.permeate_stream.flow_m3_hr,
        "permeate_tds_mg_L": sim_result.permeate_stream.tds_mg_L,
        "concentrate_flow_m3_hr": sim_result.concentrate_stream.flow_m3_hr,
        "concentrate_tds_mg_L": sim_result.concentrate_stream.tds_mg_L,
        "recovery_pct": sim_result.recovery_pct,
        "array_pass_recovery_pct": sim_result.array_pass_recovery_pct,
        "salt_rejection_pct": sim_result.overall_salt_rejection_pct,
        "average_flux_lmh": sim_result.average_flux_lmh,
        "total_dp_bar": sim_result.total_dp_bar,
        "peak_element_dp_bar": sim_result.peak_element_dp_bar,
        "tcf_water": sim_result.tcf_water,
        "tcf_salt": sim_result.tcf_salt,
        "electrical_power_kw": sim_result.electrical_power_kw,
        "sec_kwh_m3": sim_result.sec_kwh_m3,
        "feed_lsi": sim_result.feed_lsi.lsi,
        "concentrate_lsi": sim_result.concentrate_lsi.lsi,
        "tail_wall_lsi": sim_result.tail_wall_lsi.lsi,
        "tail_sdsi": tail_m.calcite_sdsi if tail_m else sim_result.tail_wall_lsi.lsi,
        "tail_gypsum_pct_sat": tail_m.gypsum_pct_saturation if tail_m else 0.0,
        "tail_silica_pct_sat": tail_m.amorphous_silica_pct_saturation if tail_m else 0.0,
        "tail_barite_pct_sat": tail_m.barite_pct_saturation if tail_m else 0.0,
        "tail_celestite_pct_sat": tail_m.celestite_pct_saturation if tail_m else 0.0,
        "mass_balance_error_pct": sim_result.mass_balance_error_pct,
        "salt_balance_error_pct": sim_result.salt_balance_error_pct,
    }


def serialize_economic_summary(econ: EconomicSummary) -> Dict[str, Any]:
    """Flatten EconomicSummary (including SEC splits and LCOW) for CSV/JSON export."""
    return asdict(econ)


def serialize_optimization_summary(opt: OptimizationResult) -> Dict[str, Any]:
    """Flatten OptimizationResult comparison metrics for CSV/JSON export."""
    return {
        "feasible": opt.feasible,
        "optimizer_success": opt.optimizer_success,
        "optimizer_message": opt.optimizer_message,
        "elapsed_ms": opt.elapsed_ms,
        "objective_mode": opt.objective_mode,
        "baseline_pressure_bar": opt.baseline_result.feed_stream.pressure_bar,
        "baseline_feed_flow_m3_hr": opt.baseline_result.feed_stream.flow_m3_hr,
        "baseline_permeate_m3_hr": opt.baseline_result.permeate_stream.flow_m3_hr,
        "baseline_sec_kwh_m3": opt.baseline_result.sec_kwh_m3,
        "baseline_unit_cost_per_m3": opt.baseline_economics.total_unit_cost_per_m3,
        "baseline_lcow_per_m3": opt.baseline_economics.lcow_per_m3,
        "baseline_tail_lsi": opt.baseline_result.tail_wall_lsi.lsi,
        "optimal_pressure_bar": opt.optimal_setpoints.feed_pressure_bar,
        "optimal_feed_flow_m3_hr": opt.optimal_setpoints.feed_flow_m3_hr,
        "optimal_interstage_boost_bar": opt.optimal_interstage_boost_bar,
        "optimal_permeate_m3_hr": opt.optimal_result.permeate_stream.flow_m3_hr,
        "optimal_sec_kwh_m3": opt.optimal_result.sec_kwh_m3,
        "optimal_pump_sec_kwh_m3": opt.optimal_economics.pump_sec_kwh_m3,
        "optimal_unit_cost_per_m3": opt.optimal_economics.total_unit_cost_per_m3,
        "optimal_lcow_per_m3": opt.optimal_economics.lcow_per_m3,
        "optimal_tail_lsi": opt.optimal_result.tail_wall_lsi.lsi,
        "sec_reduction_pct": opt.sec_reduction_pct,
        "unit_cost_reduction_pct": opt.unit_cost_reduction_pct,
        "yield_change_pct": opt.yield_change_pct,
        "lsi_shift": opt.lsi_shift,
        "active_constraints": "; ".join(opt.active_constraints),
        "violated_constraints": "; ".join(opt.violated_constraints),
        "guidance": opt.guidance,
    }