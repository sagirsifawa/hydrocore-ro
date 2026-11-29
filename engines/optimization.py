"""
Constrained multi-variable RO process optimization and candidate skid advisory
ranking engine for HydroCore-RO v1.0.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Literal, Optional, Tuple

import numpy as np
from scipy.optimize import minimize

from engines.economics import (
    ChemicalDosingConfig,
    EconomicSummary,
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
from engines.thermodynamics import compute_osmotic_pressure_bar, speciate_feed_water

ObjectiveMode = Literal["min_sec", "min_unit_cost", "balanced_multi"]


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


def optimize_operating_point(
    feed_water: FeedWaterChemistry,
    skid: SkidConfiguration,
    baseline_setpoints: OperatingSetpoints,
    constraints: OptimizationConstraints,
    utility: UtilityTariffConfig | None = None,
    chemical: ChemicalDosingConfig | None = None,
    objective: ObjectiveMode = "min_sec",
) -> OptimizationResult:
    """
    Simultaneously optimize feed pressure and feed flow rate using multi-start
    coarse grid seeding followed by normalized bounded SLSQP polishing.
    """
    feed_water.validate()
    skid.validate()
    baseline_setpoints.validate()
    constraints.validate()

    util_cfg = utility or UtilityTariffConfig()
    chem_cfg = chemical or ChemicalDosingConfig()
    util_cfg.validate()
    chem_cfg.validate()

    lsi_limit = constraints.max_lsi if constraints.max_lsi is not None else chem_cfg.effective_lsi_limit
    min_conc_pv = (
        constraints.min_concentrate_per_vessel_m3_hr
        if constraints.min_concentrate_per_vessel_m3_hr is not None
        else skid.min_concentrate_per_vessel_m3_hr
    )
    beta_limit = constraints.max_beta if constraints.max_beta is not None else skid.max_beta_limit

    base_res = simulate_ro_skid(feed_water, skid, baseline_setpoints)
    base_econ = evaluate_economics(base_res, skid, util_cfg, chem_cfg)

    p_lo, p_hi, q_lo, q_hi = _resolve_bounds(feed_water, skid, baseline_setpoints, constraints)

    cache: Dict[Tuple[float, float], Tuple[SimulationResult, EconomicSummary]] = {}
    eval_counter = 0

    def _eval(p_bar: float, q_hr: float) -> Tuple[SimulationResult, EconomicSummary]:
        nonlocal eval_counter
        p_c = float(np.clip(p_bar, p_lo, p_hi))
        q_c = float(np.clip(q_hr, q_lo, q_hi))
        key = (round(p_c, 6), round(q_c, 6))
        if key not in cache:
            sp = OperatingSetpoints(
                feed_pressure_bar=p_c,
                feed_flow_m3_hr=q_c,
                permeate_pressure_bar=baseline_setpoints.permeate_pressure_bar,
                fouling_factor=baseline_setpoints.fouling_factor,
                sub_nodes_per_element=baseline_setpoints.sub_nodes_per_element,
                salt_passage_factor=baseline_setpoints.salt_passage_factor,
            )
            sr = simulate_ro_skid(feed_water, skid, sp)
            ec = evaluate_economics(sr, skid, util_cfg, chem_cfg)
            cache[key] = (sr, ec)
            eval_counter += 1
        return cache[key]

    def _constraints_vec(sr: SimulationResult) -> np.ndarray:
        """All entries >= 0 indicate strict feasibility, scaled to O(1)."""
        qp = sr.permeate_stream.flow_m3_hr
        cp = sr.permeate_stream.tds_mg_L if qp > 1e-6 else 1e6
        conc_pv = sr.concentrate_stream.flow_m3_hr / skid.parallel_vessels
        peak_beta = max((n.concentration_polarization_beta for n in sr.nodes), default=1.0)
        peak_flux = max((n.water_flux_lmh for n in sr.nodes), default=0.0)

        g_list = [
            (qp - constraints.min_permeate_flow_m3_hr) / max(constraints.min_permeate_flow_m3_hr, 1.0),
            (constraints.max_permeate_tds_mg_L - cp) / max(constraints.max_permeate_tds_mg_L, 10.0),
            (lsi_limit - sr.tail_wall_lsi.lsi),
            (conc_pv - min_conc_pv) / max(min_conc_pv, 0.5),
            (beta_limit - peak_beta) / max(beta_limit - 1.0, 0.1),
            (constraints.max_flux_lmh - peak_flux) / constraints.max_flux_lmh,
        ]
        if constraints.max_permeate_flow_m3_hr is not None:
            g_list.append(
                (constraints.max_permeate_flow_m3_hr - qp)
                / max(constraints.max_permeate_flow_m3_hr, 1.0)
            )
        return np.array(g_list, dtype=float)

    sec_ref = max(base_res.sec_kwh_m3, 1.0)
    cost_ref = max(base_econ.total_unit_cost_per_m3, 1.0)

    def _objective_val(sr: SimulationResult, ec: EconomicSummary) -> float:
        if sr.permeate_stream.flow_m3_hr <= 1e-6:
            return 1.0e6
        if objective == "min_sec":
            return sr.sec_kwh_m3
        if objective == "min_unit_cost":
            return ec.total_unit_cost_per_m3
        # balanced_multi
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

    def _to_unit(p_bar: float, q_hr: float) -> np.ndarray:
        return np.array(
            [
                (p_bar - p_lo) / max(p_hi - p_lo, 1e-6),
                (q_hr - q_lo) / max(q_hi - q_lo, 1e-6),
            ],
            dtype=float,
        )

    def _from_unit(u: np.ndarray) -> Tuple[float, float]:
        p_bar = p_lo + float(np.clip(u[0], 0.0, 1.0)) * (p_hi - p_lo)
        q_hr = q_lo + float(np.clip(u[1], 0.0, 1.0)) * (q_hi - q_lo)
        return p_bar, q_hr

    # Stage 1: Coarse 7x7 domain scan for multi-start seeding
    p_grid = np.linspace(p_lo, p_hi, 7)
    q_grid = np.linspace(q_lo, q_hi, 7)
    feasible_candidates: List[Tuple[float, float, float]] = []
    infeasible_candidates: List[Tuple[float, float, float]] = []

    for p_g in p_grid:
        for q_g in q_grid:
            sr_g, ec_g = _eval(float(p_g), float(q_g))
            g = _constraints_vec(sr_g)
            viol = float(np.sum(np.minimum(0.0, g) ** 2))
            obj = _objective_val(sr_g, ec_g)
            if np.all(g >= -1e-4):
                feasible_candidates.append((obj, float(p_g), float(q_g)))
            else:
                infeasible_candidates.append((viol, float(p_g), float(q_g)))

    # Include baseline point as an additional seed if inside bounds
    sr_b, ec_b = _eval(baseline_setpoints.feed_pressure_bar, baseline_setpoints.feed_flow_m3_hr)
    g_b = _constraints_vec(sr_b)
    if np.all(g_b >= -1e-4):
        feasible_candidates.append((_objective_val(sr_b, ec_b), baseline_setpoints.feed_pressure_bar, baseline_setpoints.feed_flow_m3_hr))

    feasible_candidates.sort(key=lambda item: item[0])
    infeasible_candidates.sort(key=lambda item: item[0])

    seeds: List[Tuple[float, float]] = [(p, q) for _, p, q in feasible_candidates[:2]]
    if infeasible_candidates:
        seeds.append((infeasible_candidates[0][1], infeasible_candidates[0][2]))
    if not seeds:
        seeds = [(0.5 * (p_lo + p_hi), 0.5 * (q_lo + q_hi))]

    # Stage 2: Normalized SLSQP polishing from top multi-start seeds
    best_feasible: Optional[Tuple[float, float, float, SimulationResult, EconomicSummary]] = None
    best_near: Optional[Tuple[float, float, float, SimulationResult, EconomicSummary]] = None

    slsqp_cons = [
        {"type": "ineq", "fun": lambda u, idx=i: _constraints_vec(_eval(*_from_unit(u))[0])[idx]}
        for i in range(len(_constraints_vec(base_res)))
    ]

    for p_seed, q_seed in seeds:
        u0 = _to_unit(p_seed, q_seed)
        res_opt = minimize(
            lambda u: _objective_val(*_eval(*_from_unit(u))),
            u0,
            method="SLSQP",
            bounds=[(0.0, 1.0), (0.0, 1.0)],
            constraints=slsqp_cons,
            options={"ftol": 1e-6, "eps": 1e-4, "maxiter": 60},
        )
        p_cand, q_cand = _from_unit(res_opt.x)
        sr_c, ec_c = _eval(p_cand, q_cand)
        g_c = _constraints_vec(sr_c)
        viol_c = float(np.sum(np.minimum(0.0, g_c) ** 2))
        obj_c = _objective_val(sr_c, ec_c)

        if np.all(g_c >= -1e-3):
            if best_feasible is None or obj_c < best_feasible[0]:
                best_feasible = (obj_c, p_cand, q_cand, sr_c, ec_c)
        else:
            if best_near is None or viol_c < best_near[0]:
                best_near = (viol_c, p_cand, q_cand, sr_c, ec_c)

    # Check Stage 1 feasible seeds in case SLSQP exited slightly out-of-bounds
    if feasible_candidates:
        obj_g, p_g, q_g = feasible_candidates[0]
        sr_g, ec_g = _eval(p_g, q_g)
        if best_feasible is None or obj_g < best_feasible[0]:
            best_feasible = (obj_g, p_g, q_g, sr_g, ec_g)

    if best_feasible is not None:
        is_feasible = True
        _, p_opt, q_opt, opt_res, opt_econ = best_feasible
    else:
        is_feasible = False
        assert best_near is not None
        _, p_opt, q_opt, opt_res, opt_econ = best_near

    opt_setpoints = OperatingSetpoints(
        feed_pressure_bar=p_opt,
        feed_flow_m3_hr=q_opt,
        permeate_pressure_bar=baseline_setpoints.permeate_pressure_bar,
        fouling_factor=baseline_setpoints.fouling_factor,
        sub_nodes_per_element=baseline_setpoints.sub_nodes_per_element,
        salt_passage_factor=baseline_setpoints.salt_passage_factor,
    )

    # Active & violated constraint diagnostics
    active: List[str] = []
    violated: List[str] = []
    qp_opt = opt_res.permeate_stream.flow_m3_hr
    cp_opt = opt_res.permeate_stream.tds_mg_L
    conc_pv_opt = opt_res.concentrate_stream.flow_m3_hr / skid.parallel_vessels
    peak_beta_opt = max((n.concentration_polarization_beta for n in opt_res.nodes), default=1.0)
    peak_flux_opt = max((n.water_flux_lmh for n in opt_res.nodes), default=0.0)

    g_opt = _constraints_vec(opt_res)
    tol = 1e-3

    if g_opt[0] < -tol:
        violated.append(
            f"Minimum permeate yield {constraints.min_permeate_flow_m3_hr:.2f} m3/hr not met (max achieved {qp_opt:.2f} m3/hr)."
        )
    elif abs(qp_opt - constraints.min_permeate_flow_m3_hr) <= 0.05:
        active.append(f"Minimum Permeate Target ({constraints.min_permeate_flow_m3_hr:.2f} m3/hr)")

    if constraints.max_permeate_flow_m3_hr is not None and g_opt[6] < -tol:
        violated.append(f"Permeate flow {qp_opt:.2f} m3/hr exceeded cap {constraints.max_permeate_flow_m3_hr:.2f} m3/hr.")

    if g_opt[1] < -tol:
        violated.append(f"Permeate TDS {cp_opt:.2f} mg/L exceeded limit {constraints.max_permeate_tds_mg_L:.2f} mg/L.")
    elif abs(cp_opt - constraints.max_permeate_tds_mg_L) <= 1.0:
        active.append(f"Maximum Permeate TDS ({constraints.max_permeate_tds_mg_L:.1f} mg/L)")

    if g_opt[2] < -tol:
        violated.append(
            f"Tail-Wall LSI ({opt_res.tail_wall_lsi.lsi:+.2f}) exceeded limit ({lsi_limit:+.2f})."
        )
    elif abs(opt_res.tail_wall_lsi.lsi - lsi_limit) <= 0.08:
        active.append(f"Tail-Wall LSI Limit ({lsi_limit:+.2f})")

    if g_opt[3] < -tol:
        violated.append(
            f"Concentrate flow/vessel ({conc_pv_opt:.2f} m3/hr) below guideline ({min_conc_pv:.2f} m3/hr)."
        )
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

    is_feasible = len(violated) == 0

    if abs(p_opt - p_lo) <= 0.1:
        active.append(f"Lower Pressure Bound ({p_lo:.1f} bar)")
    if abs(p_opt - p_hi) <= 0.1:
        active.append(f"Upper Pressure Bound ({p_hi:.1f} bar)")

    # Deltas vs baseline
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
        guidance = (
            f"Feasible optimum found at {p_opt:.2f} bar and {q_opt:.2f} m3/hr "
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
    )


def compare_skid_configurations(
    feed_water: FeedWaterChemistry,
    candidate_skids: Dict[str, SkidConfiguration],
    baseline_setpoints: OperatingSetpoints,
    constraints: OptimizationConstraints,
    utility: UtilityTariffConfig | None = None,
    chemical: ChemicalDosingConfig | None = None,
    objective: ObjectiveMode = "min_unit_cost",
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
            )
        )

    entries.sort(
        key=lambda e: (
            0 if e.feasible else 1,
            e.unit_cost_per_m3 if objective == "min_unit_cost" else e.sec_kwh_m3,
        )
    )
    return entries