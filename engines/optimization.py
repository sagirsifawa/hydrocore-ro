"""
Constrained multi-variable RO process optimization and candidate skid advisory
ranking engine for HydroCore-RO v1.0.
"""

from __future__ import annotations

import dataclasses
import time

from dataclasses import dataclass, field
from typing import Dict, List, Literal, Optional, Tuple

import numpy as np
from scipy.optimize import minimize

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
    StageSpec,
)
from engines.thermodynamics import compute_osmotic_pressure_bar, speciate_feed_water

ObjectiveMode = Literal["min_sec", "min_unit_cost", "min_lcow", "balanced_multi"]


@dataclass(frozen=True)
class OptimizationConstraints:
    """Hard engineering and hydraulic bounds for constrained RO optimization."""

    min_permeate_flow_m3_hr: float
    max_permeate_flow_m3_hr: Optional[float] = None
    max_permeate_tds_mg_L: float = 50.0
    max_lsi: Optional[float] = None  # Defaults to chemical.effective_lsi_limit
    min_concentrate_per_vessel_m3_hr: Optional[float] = None
    max_beta: Optional[float] = None
    max_flux_lmh: float = 45.0
    min_pressure_bar: Optional[float] = None
    max_pressure_bar: Optional[float] = None
    min_feed_flow_m3_hr: Optional[float] = None
    max_feed_flow_m3_hr: Optional[float] = None
    weight_sec: float = 0.40
    weight_cost: float = 0.30
    weight_purity: float = 0.15
    weight_safety: float = 0.15
    optimize_interstage_boost: bool = False
    min_interstage_boost_bar: float = 0.0
    max_interstage_boost_bar: float = 8.0
    max_gypsum_pct_saturation: Optional[float] = None
    max_silica_pct_saturation: Optional[float] = None
    max_barite_pct_saturation: Optional[float] = None
    max_celestite_pct_saturation: Optional[float] = None
    max_evaluations: int = 260
    max_runtime_sec: float = 25.0

    def validate(self) -> None:
        if self.min_permeate_flow_m3_hr <= 0.0:
            raise ValueError("min_permeate_flow_m3_hr must be > 0.")
        if (
            self.max_permeate_flow_m3_hr is not None
            and self.max_permeate_flow_m3_hr < self.min_permeate_flow_m3_hr
        ):
            raise ValueError("max_permeate_flow_m3_hr cannot be less than min_permeate_flow_m3_hr.")
        if self.max_permeate_tds_mg_L <= 0.0 or self.max_flux_lmh <= 0.0:
            raise ValueError("max_permeate_tds_mg_L and max_flux_lmh must be > 0.")


@dataclass(frozen=True)
class OptimizationResult:
    """Complete optimization report including deltas, active constraints, and guidance."""

    feasible: bool
    objective_mode: str
    optimal_setpoints: OperatingSetpoints
    baseline_result: SimulationResult
    optimal_result: SimulationResult
    baseline_economics: EconomicSummary
    optimal_economics: EconomicSummary
    sec_reduction_pct: float
    unit_cost_reduction_pct: float
    yield_change_pct: float
    lsi_shift: float
    active_constraints: List[str] = field(default_factory=list)
    violated_constraints: List[str] = field(default_factory=list)
    guidance: str = ""
    evaluations_count: int = 0
    optimizer_success: bool = True
    optimizer_message: str = "Converged"
    elapsed_ms: float = 0.0
    optimal_interstage_boost_bar: float = 0.0
    optimal_skid: Optional[SkidConfiguration] = None


@dataclass(frozen=True)
class SkidComparisonEntry:
    """Ranked candidate skid evaluation under identical water and production targets."""

    skid_name: str
    feasible: bool
    optimal_pressure_bar: float
    optimal_feed_flow_m3_hr: float
    permeate_flow_m3_hr: float
    recovery_pct: float
    permeate_tds_mg_L: float
    sec_kwh_m3: float
    unit_cost_per_m3: float
    tail_wall_lsi: float
    guidance: str
    lcow_per_m3: float = 0.0
    optimizer_success: bool = True


def _resolve_bounds(
    feed_water: FeedWaterChemistry,
    skid: SkidConfiguration,
    baseline_setpoints: OperatingSetpoints,
    constraints: OptimizationConstraints,
) -> Tuple[float, float, float, float]:
    feed_elec = speciate_feed_water(feed_water)
    pi_feed = compute_osmotic_pressure_bar(
        feed_water.tds_mg_L, feed_water.temperature_c, feed_elec, feed_water.tds_mg_L
    )
    p_lo = (
        constraints.min_pressure_bar
        if constraints.min_pressure_bar is not None
        else max(4.0, pi_feed + baseline_setpoints.permeate_pressure_bar + 1.0)
    )
    p_hi = (
        constraints.max_pressure_bar
        if constraints.max_pressure_bar is not None
        else min(skid.membrane.max_operating_pressure_bar, max(skid.pump_max_pressure_bar, baseline_setpoints.feed_pressure_bar))
    )
    if p_hi <= p_lo:
        p_hi = min(skid.membrane.max_operating_pressure_bar, p_lo + 4.0)

    min_conc_pv = (
        constraints.min_concentrate_per_vessel_m3_hr
        if constraints.min_concentrate_per_vessel_m3_hr is not None
        else skid.min_concentrate_per_vessel_m3_hr
    )
    q_lo = (
        constraints.min_feed_flow_m3_hr
        if constraints.min_feed_flow_m3_hr is not None
        else max(
            skid.parallel_vessels * min_conc_pv + 0.5 * constraints.min_permeate_flow_m3_hr,
            0.35 * baseline_setpoints.feed_flow_m3_hr,
        )
    )
    q_hi = (
        constraints.max_feed_flow_m3_hr
        if constraints.max_feed_flow_m3_hr is not None
        else max(
            2.2 * skid.pump_nominal_flow_m3_hr,
            2.0 * baseline_setpoints.feed_flow_m3_hr,
            q_lo + 2.0,
        )
    )
    return p_lo, p_hi, q_lo, q_hi


def _skid_with_boost(skid: SkidConfiguration, boost_bar: float) -> SkidConfiguration:
    if len(skid.stages) <= 1:
        return skid
    new_stages = tuple(
        dataclasses.replace(s, interstage_boost_bar=float(boost_bar)) if idx == 1 else s
        for idx, s in enumerate(skid.stages)
    )
    return dataclasses.replace(skid, stages=new_stages)


def optimize_operating_point(
    feed_water: FeedWaterChemistry,
    skid: SkidConfiguration,
    baseline_setpoints: OperatingSetpoints,
    constraints: OptimizationConstraints,
    utility: UtilityTariffConfig | None = None,
    chemical: ChemicalDosingConfig | None = None,
    objective: ObjectiveMode = "min_sec",
    capex: LifecycleCapexConfig | None = None,
) -> OptimizationResult:
    """
    Simultaneously optimize feed pressure, feed flow rate, and (optionally on
    multi-stage arrays) interstage booster pressure under strict physical,
    hydraulic, pump-curve, convergence, and multi-mineral scaling constraints.
    """
    t_start = time.perf_counter()
    feed_water.validate()
    skid.validate()
    baseline_setpoints.validate()
    constraints.validate()

    util_cfg = utility or UtilityTariffConfig()
    chem_cfg = chemical or ChemicalDosingConfig()
    capex_cfg = capex or LifecycleCapexConfig()
    util_cfg.validate()
    chem_cfg.validate()
    capex_cfg.validate()

    lsi_limit = constraints.max_lsi if constraints.max_lsi is not None else chem_cfg.effective_lsi_limit
    min_conc_pv = (
        constraints.min_concentrate_per_vessel_m3_hr
        if constraints.min_concentrate_per_vessel_m3_hr is not None
        else skid.min_concentrate_per_vessel_m3_hr
    )
    beta_limit = constraints.max_beta if constraints.max_beta is not None else skid.max_beta_limit
    max_el_dp = min((s.membrane or skid.membrane).max_element_dp_bar for s in skid.stages)
    tail_pv_count = skid.stages[-1].parallel_vessels

    base_res = simulate_ro_skid(feed_water, skid, baseline_setpoints)
    base_econ = evaluate_economics(base_res, skid, util_cfg, chem_cfg, capex=capex_cfg)

    p_lo, p_hi, q_lo, q_hi = _resolve_bounds(feed_water, skid, baseline_setpoints, constraints)
    use_boost = bool(constraints.optimize_interstage_boost and len(skid.stages) > 1)
    b_lo = float(constraints.min_interstage_boost_bar)
    b_hi = max(b_lo + 0.5, float(constraints.max_interstage_boost_bar))
    base_boost = skid.stages[1].interstage_boost_bar if len(skid.stages) > 1 else 0.0

    cache: Dict[Tuple[float, float, float], Tuple[SimulationResult, EconomicSummary, SkidConfiguration]] = {}
    eval_counter = 0

    def _eval(p_bar: float, q_hr: float, b_bar: float = base_boost) -> Tuple[SimulationResult, EconomicSummary, SkidConfiguration]:
        nonlocal eval_counter
        p_c = max(0.5, float(p_bar))
        q_c = max(0.2, float(q_hr))
        b_c = max(0.0, float(b_bar)) if use_boost else float(base_boost)
        key = (round(p_c, 6), round(q_c, 6), round(b_c, 6))
        if key not in cache:
            skid_eval = _skid_with_boost(skid, b_c) if use_boost else skid
            sp = OperatingSetpoints(
                feed_pressure_bar=p_c,
                feed_flow_m3_hr=q_c,
                permeate_pressure_bar=baseline_setpoints.permeate_pressure_bar,
                fouling_factor=baseline_setpoints.fouling_factor,
                sub_nodes_per_element=baseline_setpoints.sub_nodes_per_element,
                salt_passage_factor=baseline_setpoints.salt_passage_factor,
                suction_pressure_bar=baseline_setpoints.suction_pressure_bar,
                concentrate_recycle_fraction=baseline_setpoints.concentrate_recycle_fraction,
            )
            sr = simulate_ro_skid(feed_water, skid_eval, sp)
            ec = evaluate_economics(sr, skid_eval, util_cfg, chem_cfg, capex=capex_cfg)
            cache[key] = (sr, ec, skid_eval)
            eval_counter += 1
        return cache[key]

    def _carbonate_val(sr: SimulationResult) -> float:
        m = sr.tail_wall_mineral_scaling
        if m is not None and m.preferred_carbonate_index == "S&DSI":
            return m.calcite_sdsi
        return sr.tail_wall_lsi.lsi

    def _constraints_vec(sr: SimulationResult, skid_eval: SkidConfiguration) -> np.ndarray:
        """All entries >= 0 indicate strict feasibility, scaled to O(1)."""
        qp = sr.permeate_stream.flow_m3_hr
        cp = sr.permeate_stream.tds_mg_L if qp > 1e-6 else 1e6
        conc_array_hr = sr.concentrate_stream.flow_m3_hr + sr.recycle_flow_m3_hr
        conc_pv = conc_array_hr / tail_pv_count
        peak_beta = max((n.concentration_polarization_beta for n in sr.nodes), default=1.0)
        peak_flux = max((n.water_flux_lmh for n in sr.nodes), default=0.0)
        carb_idx = _carbonate_val(sr)

        g_list = [
            (qp - constraints.min_permeate_flow_m3_hr) / max(constraints.min_permeate_flow_m3_hr, 1.0),
            (constraints.max_permeate_tds_mg_L - cp) / max(constraints.max_permeate_tds_mg_L, 10.0),
            (lsi_limit - carb_idx),
            (conc_pv - min_conc_pv) / max(min_conc_pv, 0.5),
            (beta_limit - peak_beta) / max(beta_limit - 1.0, 0.1),
            (constraints.max_flux_lmh - peak_flux) / constraints.max_flux_lmh,
            (max_el_dp - sr.peak_element_dp_bar) / max(max_el_dp, 0.2),
            1.0 if sr.converged else -1.0,
        ]
        if skid_eval.pump_curve is not None:
            q_pump = sr.mixed_feed_flow_m3_hr if sr.mixed_feed_flow_m3_hr > 0.0 else sr.feed_stream.flow_m3_hr
            pc = skid_eval.pump_curve
            h_avail = pc.head_at_flow_bar(q_pump)
            g_list.extend(
                [
                    (q_pump - pc.min_flow_m3_hr) / max(pc.design_flow_m3_hr, 1.0),
                    (pc.max_flow_m3_hr - q_pump) / max(pc.design_flow_m3_hr, 1.0),
                    (h_avail - sr.pump_differential_pressure_bar) / max(pc.design_head_bar, 1.0),
                ]
            )
        m_ind = sr.tail_wall_mineral_scaling
        if m_ind is not None:
            if constraints.max_gypsum_pct_saturation is not None:
                g_list.append((constraints.max_gypsum_pct_saturation - m_ind.gypsum_pct_saturation) / 100.0)
            if constraints.max_silica_pct_saturation is not None:
                g_list.append((constraints.max_silica_pct_saturation - m_ind.amorphous_silica_pct_saturation) / 100.0)
            if constraints.max_barite_pct_saturation is not None:
                g_list.append((constraints.max_barite_pct_saturation - m_ind.barite_pct_saturation) / 100.0)
            if constraints.max_celestite_pct_saturation is not None:
                g_list.append((constraints.max_celestite_pct_saturation - m_ind.celestite_pct_saturation) / 100.0)
        if constraints.max_permeate_flow_m3_hr is not None:
            g_list.append(
                (constraints.max_permeate_flow_m3_hr - qp)
                / max(constraints.max_permeate_flow_m3_hr, 1.0)
            )
        return np.array(g_list, dtype=float)

    sec_ref = max(base_res.sec_kwh_m3, 1.0)
    cost_ref = max(base_econ.total_unit_cost_per_m3, 1.0)

    def _objective_val(sr: SimulationResult, ec: EconomicSummary) -> float:
        if not sr.converged or sr.permeate_stream.flow_m3_hr <= 1e-6:
            return 1.0e6
        if objective == "min_sec":
            return ec.pump_sec_kwh_m3 if ec.pump_sec_kwh_m3 > 0.0 else sr.sec_kwh_m3
        if objective == "min_unit_cost":
            return ec.total_unit_cost_per_m3
        if objective == "min_lcow":
            return ec.lcow_per_m3
        peak_beta = max((n.concentration_polarization_beta for n in sr.nodes), default=1.0)
        sec_term = sr.sec_kwh_m3 / sec_ref
        cost_term = ec.total_unit_cost_per_m3 / cost_ref
        purity_term = sr.permeate_stream.tds_mg_L / max(constraints.max_permeate_tds_mg_L, 1.0)
        safety_term = max(0.0, (peak_beta - 1.0) / max(beta_limit - 1.0, 0.1))
        return (
            constraints.weight_sec * sec_term
            + constraints.weight_cost * cost_term
            + constraints.weight_purity * purity_term
            + constraints.weight_safety * safety_term
        )

    def _to_unit(p_bar: float, q_hr: float, b_bar: float) -> np.ndarray:
        vals = [
            (p_bar - p_lo) / max(p_hi - p_lo, 1e-6),
            (q_hr - q_lo) / max(q_hi - q_lo, 1e-6),
        ]
        if use_boost:
            vals.append((b_bar - b_lo) / max(b_hi - b_lo, 1e-6))
        return np.array(vals, dtype=float)

    def _from_unit(u: np.ndarray) -> Tuple[float, float, float]:
        p_bar = p_lo + float(u[0]) * (p_hi - p_lo)
        q_hr = q_lo + float(u[1]) * (q_hi - q_lo)
        b_bar = (b_lo + float(u[2]) * (b_hi - b_lo)) if use_boost else float(base_boost)
        return p_bar, q_hr, b_bar

    # Stage 1: Fast structured domain scan
    p_grid = np.linspace(p_lo, p_hi, 5)
    q_grid = np.linspace(q_lo, q_hi, 5)
    b_init = 0.5 * (b_lo + b_hi) if use_boost else float(base_boost)

    feasible_candidates: List[Tuple[float, float, float, float]] = []
    infeasible_candidates: List[Tuple[float, float, float, float]] = []

    for p_g in p_grid:
        for q_g in q_grid:
            sr_g, ec_g, sk_g = _eval(float(p_g), float(q_g), b_init)
            g = _constraints_vec(sr_g, sk_g)
            viol = float(np.sum(np.minimum(0.0, g) ** 2))
            obj = _objective_val(sr_g, ec_g)
            if sr_g.converged and np.all(g >= -1e-4):
                feasible_candidates.append((obj, float(p_g), float(q_g), b_init))
            else:
                infeasible_candidates.append((viol, float(p_g), float(q_g), b_init))

    if use_boost:
        probe_pts = [(p, q) for _, p, q, _ in (feasible_candidates[:3] if feasible_candidates else infeasible_candidates[:2])]
        for p_g, q_g in probe_pts:
            for b_g in (b_lo, b_hi):
                sr_g, ec_g, sk_g = _eval(p_g, q_g, float(b_g))
                g = _constraints_vec(sr_g, sk_g)
                viol = float(np.sum(np.minimum(0.0, g) ** 2))
                obj = _objective_val(sr_g, ec_g)
                if sr_g.converged and np.all(g >= -1e-4):
                    feasible_candidates.append((obj, p_g, q_g, float(b_g)))
                else:
                    infeasible_candidates.append((viol, p_g, q_g, float(b_g)))

    sr_b, ec_b, sk_b = _eval(baseline_setpoints.feed_pressure_bar, baseline_setpoints.feed_flow_m3_hr, base_boost)
    g_b = _constraints_vec(sr_b, sk_b)
    if sr_b.converged and np.all(g_b >= -1e-4):
        feasible_candidates.append((_objective_val(sr_b, ec_b), baseline_setpoints.feed_pressure_bar, baseline_setpoints.feed_flow_m3_hr, base_boost))
    else:
        infeasible_candidates.append((float(np.sum(np.minimum(0.0, g_b) ** 2)), baseline_setpoints.feed_pressure_bar, baseline_setpoints.feed_flow_m3_hr, base_boost))

    feasible_candidates.sort(key=lambda item: item[0])
    infeasible_candidates.sort(key=lambda item: item[0])

    if feasible_candidates:
        seeds: List[Tuple[float, float, float]] = [(p, q, b) for _, p, q, b in feasible_candidates[:2]]
    elif infeasible_candidates:
        seeds = [(infeasible_candidates[0][1], infeasible_candidates[0][2], infeasible_candidates[0][3])]
    else:
        seeds = [(0.5 * (p_lo + p_hi), 0.5 * (q_lo + q_hi), b_init)]

    # Stage 2: Normalized vector-constraint SLSQP polishing
    best_feasible: Optional[Tuple[float, float, float, float, SimulationResult, EconomicSummary, SkidConfiguration, bool, str]] = None
    best_near: Optional[Tuple[float, float, float, float, SimulationResult, EconomicSummary, SkidConfiguration, bool, str]] = None

    if infeasible_candidates:
        v_near, p_n, q_n, b_n = infeasible_candidates[0]
        sr_n, ec_n, sk_n = _eval(p_n, q_n, b_n)
        best_near = (v_near, p_n, q_n, b_n, sr_n, ec_n, sk_n, False, "Seeded nearest-infeasible point")

    obj_scale = (
        max(abs(feasible_candidates[0][0]), 1.0)
        if feasible_candidates
        else max(abs(cost_ref), 1.0)
    )
    slsqp_cons = [
        {
            "type": "ineq",
            "fun": lambda u: _constraints_vec(_eval(*_from_unit(u))[0], _eval(*_from_unit(u))[2]),
        }
    ]
    unit_bounds = [(0.0, 1.0), (0.0, 1.0)] + ([(0.0, 1.0)] if use_boost else [])

    for p_seed, q_seed, b_seed in seeds:
        if eval_counter >= constraints.max_evaluations or (time.perf_counter() - t_start) >= constraints.max_runtime_sec:
            break
        u0 = _to_unit(p_seed, q_seed, b_seed)
        res_opt = minimize(
            lambda u: _objective_val(*_eval(*_from_unit(u))[:2]) / obj_scale,
            u0,
            method="SLSQP",
            bounds=unit_bounds,
            constraints=slsqp_cons,
            options={"ftol": 1e-4, "eps": 1e-5, "maxiter": 50},
        )
        p_cand, q_cand, b_cand = _from_unit(res_opt.x)
        sr_c, ec_c, sk_c = _eval(p_cand, q_cand, b_cand)
        g_c = _constraints_vec(sr_c, sk_c)
        viol_c = float(np.sum(np.minimum(0.0, g_c) ** 2))
        obj_c = _objective_val(sr_c, ec_c)
        opt_ok = bool(res_opt.success)
        opt_msg = str(res_opt.message)

        if sr_c.converged and np.all(g_c >= -1e-3):
            if best_feasible is None or obj_c < best_feasible[0]:
                best_feasible = (obj_c, p_cand, q_cand, b_cand, sr_c, ec_c, sk_c, opt_ok, opt_msg)
            if opt_ok:
                break
        else:
            if best_near is None or viol_c < best_near[0]:
                best_near = (viol_c, p_cand, q_cand, b_cand, sr_c, ec_c, sk_c, opt_ok, opt_msg)

    if feasible_candidates:
        obj_g, p_g, q_g, b_g = feasible_candidates[0]
        sr_g, ec_g, sk_g = _eval(p_g, q_g, b_g)
        if best_feasible is None or obj_g < best_feasible[0]:
            best_feasible = (obj_g, p_g, q_g, b_g, sr_g, ec_g, sk_g, True, "Grid-seeded feasible optimum")

    if best_feasible is not None:
        _, p_opt, q_opt, b_opt, opt_res, opt_econ, opt_skid, opt_ok, opt_msg = best_feasible
    else:
        assert best_near is not None
        _, p_opt, q_opt, b_opt, opt_res, opt_econ, opt_skid, opt_ok, opt_msg = best_near

    p_opt = float(np.clip(p_opt, p_lo, p_hi))
    q_opt = float(np.clip(q_opt, q_lo, q_hi))
    b_opt = float(np.clip(b_opt, b_lo, b_hi)) if use_boost else float(base_boost)
    
    opt_setpoints = OperatingSetpoints(
        feed_pressure_bar=p_opt,
        feed_flow_m3_hr=q_opt,
        permeate_pressure_bar=baseline_setpoints.permeate_pressure_bar,
        fouling_factor=baseline_setpoints.fouling_factor,
        sub_nodes_per_element=baseline_setpoints.sub_nodes_per_element,
        salt_passage_factor=baseline_setpoints.salt_passage_factor,
        suction_pressure_bar=baseline_setpoints.suction_pressure_bar,
        concentrate_recycle_fraction=baseline_setpoints.concentrate_recycle_fraction,
    )

    active: List[str] = []
    violated: List[str] = []
    qp_opt = opt_res.permeate_stream.flow_m3_hr
    cp_opt = opt_res.permeate_stream.tds_mg_L
    conc_pv_opt = (opt_res.concentrate_stream.flow_m3_hr + opt_res.recycle_flow_m3_hr) / tail_pv_count
    peak_beta_opt = max((n.concentration_polarization_beta for n in opt_res.nodes), default=1.0)
    peak_flux_opt = max((n.water_flux_lmh for n in opt_res.nodes), default=0.0)
    carb_opt = _carbonate_val(opt_res)

    g_opt = _constraints_vec(opt_res, opt_skid)
    tol = 1e-3

    if not opt_res.converged:
        violated.append("Transport solver failed to converge (hydraulic dryout or recycle instability).")

    if g_opt[0] < -tol:
        violated.append(
            f"Minimum permeate yield {constraints.min_permeate_flow_m3_hr:.2f} m3/hr not met (max achieved {qp_opt:.2f} m3/hr)."
        )
    elif abs(qp_opt - constraints.min_permeate_flow_m3_hr) <= 0.05:
        active.append(f"Minimum Permeate Target ({constraints.min_permeate_flow_m3_hr:.2f} m3/hr)")

    if constraints.max_permeate_flow_m3_hr is not None and g_opt[-1] < -tol:
        violated.append(f"Permeate flow {qp_opt:.2f} m3/hr exceeded cap {constraints.max_permeate_flow_m3_hr:.2f} m3/hr.")

    if g_opt[1] < -tol:
        violated.append(f"Permeate TDS {cp_opt:.2f} mg/L exceeded limit {constraints.max_permeate_tds_mg_L:.2f} mg/L.")
    elif abs(cp_opt - constraints.max_permeate_tds_mg_L) <= 1.0:
        active.append(f"Maximum Permeate TDS ({constraints.max_permeate_tds_mg_L:.1f} mg/L)")

    if g_opt[2] < -tol:
        violated.append(f"Tail-Wall carbonate index ({carb_opt:+.2f}) exceeded limit ({lsi_limit:+.2f}).")
    elif abs(carb_opt - lsi_limit) <= 0.08:
        active.append(f"Tail-Wall Scaling Limit ({lsi_limit:+.2f})")

    if g_opt[3] < -tol:
        violated.append(f"Concentrate flow/tail-vessel ({conc_pv_opt:.2f} m3/hr) below guideline ({min_conc_pv:.2f} m3/hr).")
    elif abs(conc_pv_opt - min_conc_pv) <= 0.08:
        active.append(f"Minimum Concentrate/Vessel ({min_conc_pv:.2f} m3/hr)")

    if g_opt[4] < -tol:
        violated.append(f"Concentration polarization beta ({peak_beta_opt:.3f}) exceeded {beta_limit:.2f}.")
    elif abs(peak_beta_opt - beta_limit) <= 0.03:
        active.append(f"Max Polarization Beta ({beta_limit:.2f})")

    if g_opt[5] < -tol:
        violated.append(f"Peak element flux ({peak_flux_opt:.1f} LMH) exceeded {constraints.max_flux_lmh:.1f} LMH.")
    elif abs(peak_flux_opt - constraints.max_flux_lmh) <= 1.0:
        active.append(f"Max Membrane Flux ({constraints.max_flux_lmh:.1f} LMH)")

    if g_opt[6] < -tol:
        violated.append(f"Peak element dP ({opt_res.peak_element_dp_bar:.2f} bar) exceeded structural limit ({max_el_dp:.2f} bar).")

    if opt_skid.pump_curve is not None:
        q_p_duty = opt_res.mixed_feed_flow_m3_hr if opt_res.mixed_feed_flow_m3_hr > 0.0 else opt_res.feed_stream.flow_m3_hr
        pc = opt_skid.pump_curve
        if q_p_duty < pc.min_flow_m3_hr - 1e-2 or q_p_duty > pc.max_flow_m3_hr + 1e-2:
            violated.append(f"Pump flow {q_p_duty:.2f} m3/hr outside curve bounds ({pc.min_flow_m3_hr:.1f}-{pc.max_flow_m3_hr:.1f} m3/hr).")
        if opt_res.pump_differential_pressure_bar > pc.head_at_flow_bar(q_p_duty) + 0.05:
            violated.append(f"Pump differential head {opt_res.pump_differential_pressure_bar:.2f} bar exceeds pump curve head.")

    if np.any(g_opt < -tol) and len(violated) == 0:
        violated.append("Mineral saturation ceiling exceeded.")

    is_feasible = len(violated) == 0

    if abs(p_opt - p_lo) <= 0.1:
        active.append(f"Lower Pressure Bound ({p_lo:.1f} bar)")
    if abs(p_opt - p_hi) <= 0.1:
        active.append(f"Upper Pressure Bound ({p_hi:.1f} bar)")

    sec_red = (
        ((base_res.sec_kwh_m3 - opt_res.sec_kwh_m3) / base_res.sec_kwh_m3) * 100.0
        if base_res.sec_kwh_m3 > 1e-6
        else 0.0
    )
    cost_red = (
        ((base_econ.total_unit_cost_per_m3 - opt_econ.total_unit_cost_per_m3) / base_econ.total_unit_cost_per_m3)
        * 100.0
        if base_econ.total_unit_cost_per_m3 > 1e-6
        else 0.0
    )
    yield_chg = (
        ((qp_opt - base_res.permeate_stream.flow_m3_hr) / base_res.permeate_stream.flow_m3_hr) * 100.0
        if base_res.permeate_stream.flow_m3_hr > 1e-6
        else 0.0
    )
    lsi_shift = opt_res.tail_wall_lsi.lsi - base_res.tail_wall_lsi.lsi

    if is_feasible:
        boost_txt = f", Boost {b_opt:.2f} bar" if use_boost else ""
        guidance = (
            f"Feasible optimum found at {p_opt:.2f} bar and {q_opt:.2f} m3/hr{boost_txt} "
            f"(SEC {sec_red:+.1f}%, Unit Cost {cost_red:+.1f}%, Tail LSI {opt_res.tail_wall_lsi.lsi:+.2f})."
        )
    else:
        anti_hint = (
            " Enable antiscalant dosing to raise safe LSI limit to +1.50."
            if (not chem_cfg.antiscalant_enabled and opt_res.tail_wall_lsi.lsi > 0.0)
            else ""
        )
        guidance = (
            "Target operating envelope is infeasible under current constraints: "
            + "; ".join(violated)
            + anti_hint
        )

    elapsed_ms = (time.perf_counter() - t_start) * 1000.0

    return OptimizationResult(
        feasible=is_feasible,
        objective_mode=objective,
        optimal_setpoints=opt_setpoints,
        baseline_result=base_res,
        optimal_result=opt_res,
        baseline_economics=base_econ,
        optimal_economics=opt_econ,
        sec_reduction_pct=sec_red,
        unit_cost_reduction_pct=cost_red,
        yield_change_pct=yield_chg,
        lsi_shift=lsi_shift,
        active_constraints=active,
        violated_constraints=violated,
        guidance=guidance,
        evaluations_count=eval_counter,
        optimizer_success=opt_ok,
        optimizer_message=opt_msg,
        elapsed_ms=elapsed_ms,
        optimal_interstage_boost_bar=b_opt,
        optimal_skid=opt_skid,
    )


def compare_skid_configurations(
    feed_water: FeedWaterChemistry,
    candidate_skids: Dict[str, SkidConfiguration],
    baseline_setpoints: OperatingSetpoints,
    constraints: OptimizationConstraints,
    utility: UtilityTariffConfig | None = None,
    chemical: ChemicalDosingConfig | None = None,
    objective: ObjectiveMode = "min_unit_cost",
    capex: LifecycleCapexConfig | None = None,
) -> List[SkidComparisonEntry]:
    """
    Evaluate and rank multiple skid/membrane configurations under identical feed chemistry
    and target constraints. Feasible configurations rank ahead of infeasible ones.
    """
    entries: List[SkidComparisonEntry] = []
    for name, skid in candidate_skids.items():
        opt = optimize_operating_point(
            feed_water=feed_water,
            skid=skid,
            baseline_setpoints=baseline_setpoints,
            constraints=constraints,
            utility=utility,
            chemical=chemical,
            objective=objective,
            capex=capex,
        )
        entries.append(
            SkidComparisonEntry(
                skid_name=name,
                feasible=opt.feasible,
                optimal_pressure_bar=opt.optimal_setpoints.feed_pressure_bar,
                optimal_feed_flow_m3_hr=opt.optimal_setpoints.feed_flow_m3_hr,
                permeate_flow_m3_hr=opt.optimal_result.permeate_stream.flow_m3_hr,
                recovery_pct=opt.optimal_result.recovery_pct,
                permeate_tds_mg_L=opt.optimal_result.permeate_stream.tds_mg_L,
                sec_kwh_m3=opt.optimal_result.sec_kwh_m3,
                unit_cost_per_m3=opt.optimal_economics.total_unit_cost_per_m3,
                tail_wall_lsi=opt.optimal_result.tail_wall_lsi.lsi,
                guidance=opt.guidance,
                lcow_per_m3=opt.optimal_economics.lcow_per_m3,
                optimizer_success=opt.optimizer_success,
            )
        )

    def _rank_key(e: SkidComparisonEntry) -> Tuple[int, float]:
        if objective == "min_lcow":
            metric = e.lcow_per_m3
        elif objective == "min_unit_cost":
            metric = e.unit_cost_per_m3
        else:
            metric = e.sec_kwh_m3
        return (0 if e.feasible else 1, metric)

    entries.sort(key=_rank_key)
    return entries