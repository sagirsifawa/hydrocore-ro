"""
Coupled finite-volume multi-stage & recycle RO mass, momentum, and multi-ion
transport solver for HydroCore-RO.
"""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

from scipy.optimize import brentq

from engines.models import (
    FeedWaterChemistry,
    MembraneSpec,
    NodeState,
    OperatingSetpoints,
    SimulationResult,
    SimulationWarning,
    SkidConfiguration,
    StageSpec,
    StageSummary,
    StreamSummary,
)
from engines.thermodynamics import (
    DIFFUSIVITY_REF_25C,
    MU_WATER_25C,
    EQ_WT_CACO3,
    MW_CACO3,
    MW_CA,
    MW_CO3,
    MW_HCO3,
    compute_dynamic_viscosity,
    compute_feed_free_co2_mol_L,
    compute_lsi,
    compute_multi_mineral_scaling,
    compute_osmotic_pressure_bar,
    compute_solute_diffusivity,
    compute_temperature_correction_factors,
    compute_water_density,
    solve_carbonate_equilibrium_ph,
    speciate_feed_water,
)

LMH_TO_M_S: float = 1.0 / (3600.0 * 1000.0)
M_S_TO_LMH: float = 3600.0 * 1000.0
BAR_TO_PA: float = 1.0e5
PA_TO_BAR: float = 1.0e-5
M3_HR_TO_M3_S: float = 1.0 / 3600.0
M3_S_TO_M3_HR: float = 3600.0

# Valence-selective TFC solute transport multipliers (monovalent = 1.00 baseline)
SPECIES_SELECTIVITY: Dict[str, float] = {
    "Ca2+": 0.25,
    "Mg2+": 0.25,
    "Ba2+": 0.25,
    "Sr2+": 0.25,
    "Na+": 1.00,
    "HCO3-": 1.00,
    "CO3^2-": 0.25,
    "Cl-": 1.00,
    "SO4^2-": 0.25,
    "SiO2": 1.25,
}


def _channel_geometry(mem: MembraneSpec, parallel_vessels: int) -> Tuple[float, float, float]:
    """Derive spiral-wound feed-channel hydraulic diameter, flow area, and element length."""
    h_sp = mem.spacer_height_m
    eps = mem.spacer_porosity
    d_f = 0.5 * h_sp
    d_h = (4.0 * eps) / ((2.0 / h_sp) + (1.0 - eps) * (4.0 / d_f))
    active_width_per_vessel = mem.active_area_m2 / (2.0 * mem.effective_length_m)
    area_per_vessel = active_width_per_vessel * h_sp * eps
    total_flow_area_m2 = parallel_vessels * area_per_vessel
    return d_h, total_flow_area_m2, mem.element_length_m


def _run_array_pass(
    q_mix_m3_s: float,
    c_mix_ions: Dict[str, float],
    feed_water: FeedWaterChemistry,
    skid: SkidConfiguration,
    setpoints: OperatingSetpoints,
    feed_elec,
) -> dict:
    """Execute one axial forward pass across all stages and elements of the RO array."""
    t_c = feed_water.temperature_c
    c_f = feed_water.tds_mg_L
    c_mix_total = sum(c_mix_ions.values())

    tcf_w, tcf_s = compute_temperature_correction_factors(t_c, c_mix_total)
    t_k = t_c + 273.15
    rho_w_t = compute_water_density(t_c, 0.0)
    mu_w_t = compute_dynamic_viscosity(t_c, 0.0)
    a_rho_t = 0.824493 - 4.0899e-3 * t_c + 7.6438e-5 * t_c**2 - 8.2467e-7 * t_c**3 + 5.3875e-9 * t_c**4
    b_rho_t = -5.72466e-3 + 1.0227e-4 * t_c - 1.6546e-6 * t_c**2
    a_mu_t = 1.541 + 1.998e-2 * t_c - 9.52e-5 * t_c**2
    b_mu_t = 7.974 - 7.561e-2 * t_c + 4.724e-4 * t_c**2
    n_sub = setpoints.sub_nodes_per_element
    p_perm_pa = setpoints.permeate_pressure_bar * BAR_TO_PA
    ff = setpoints.fouling_factor
    fouling_dp_mult = 1.0 + 1.2 * ((1.0 - ff) ** 1.5)

    q_in = q_mix_m3_s
    c_ions_in = dict(c_mix_ions)
    p_in_pa = setpoints.feed_pressure_bar * BAR_TO_PA

    nodes: List[NodeState] = []
    stage_summaries: List[StageSummary] = []
    total_qp_m3_s = 0.0
    total_perm_ions_g_s: Dict[str, float] = {k: 0.0 for k in c_mix_ions}
    total_dp_pa = 0.0
    boost_hyd_kw = 0.0
    peak_element_dp_bar = 0.0

    sub_osmotic_triggered = False
    dryout_triggered = False
    element_dp_exceeded = False
    solver_converged = True

    global_node_idx = 0
    global_el_idx = 0
    axial_cursor_m = 0.0
    tail_wall_ions: Dict[str, float] = dict(c_mix_ions)

    for stg_idx, stage in enumerate(skid.stages, start=1):
        mem: MembraneSpec = stage.membrane or skid.membrane
        d_h, total_flow_area_m2, el_len_m = _channel_geometry(mem, stage.parallel_vessels)
        dl_m = el_len_m / n_sub
        da_m2 = (stage.parallel_vessels * mem.active_area_m2) / n_sub

        a_actual_si = (mem.a25_lmh_bar * tcf_w) * LMH_TO_M_S * PA_TO_BAR
        b_base_si = (mem.b25_lmh * tcf_s * setpoints.salt_passage_factor) * LMH_TO_M_S

        if stg_idx > 1 and stage.interstage_boost_bar > 0.0:
            boost_pa = stage.interstage_boost_bar * BAR_TO_PA
            p_in_pa += boost_pa
            boost_hyd_kw += (boost_pa * q_in) * 1.0e-3

        stg_in_flow_hr = q_in * M3_S_TO_M3_HR
        stg_in_p_bar = p_in_pa * PA_TO_BAR
        stg_qp_s = 0.0
        stg_perm_salt_g_s = 0.0
        stg_dp_pa = 0.0
        stg_peak_el_dp_bar = 0.0

        for el_local in range(stage.elements_per_vessel):
            global_el_idx += 1
            el_dp_pa = 0.0

            for _ in range(n_sub):
                global_node_idx += 1
                axial_pos_m = axial_cursor_m + 0.5 * dl_m
                axial_cursor_m += dl_m

                c_in_total = sum(c_ions_in.values())
                pi_in_bar = compute_osmotic_pressure_bar(c_in_total, t_c, feed_elec, c_f)

                def _node_hydraulics(q_avg_m3_s: float, c_avg_mg_L: float) -> Tuple[float, float, float, float, float]:
                    s_g_kg = max(0.0, c_avg_mg_L) * 1.0e-3
                    s_kg_kg = s_g_kg * 1.0e-3
                    rho = rho_w_t + a_rho_t * s_g_kg + b_rho_t * (s_g_kg**1.5) + 4.8314e-4 * (s_g_kg**2) if s_g_kg > 0.0 else rho_w_t
                    mu = mu_w_t * (1.0 + a_mu_t * s_kg_kg + b_mu_t * (s_kg_kg**2)) if s_kg_kg > 0.0 else mu_w_t
                    d_s = DIFFUSIVITY_REF_25C * (t_k / 298.15) * (MU_WATER_25C / mu)
                    u_eff = max(0.0, q_avg_m3_s) / total_flow_area_m2
                    re = (rho * u_eff * d_h) / mu
                    sc = mu / (rho * d_s)
                    sh = max(3.66, 0.20 * (max(re, 1e-6) ** 0.57) * (sc**0.40))
                    k_mt = (sh * d_s) / d_h
                    f_sp = 6.23 * (max(re, 1.0) ** -0.30) * fouling_dp_mult
                    dp_pa = f_sp * (rho * (u_eff**2) * dl_m) / (2.0 * d_h)
                    return re, sc, sh, k_mt, dp_pa

                active_ions = [
                    (sp_name, c_sp_in, b_base_si * SPECIES_SELECTIVITY.get(sp_name, 1.0))
                    for sp_name, c_sp_in in c_ions_in.items()
                    if c_sp_in > 0.0
                ]

                def _evaluate_state(jw_m_s: float) -> dict:
                    dqp_loc = min(max(0.0, jw_m_s * da_m2), 0.98 * q_in)
                    q_out_loc = q_in - dqp_loc
                    q_avg = 0.5 * (q_in + q_out_loc)

                    c_b_tot = c_in_total
                    c_ions_out: Dict[str, float] = {k: 0.0 for k in c_ions_in}
                    c_ions_p: Dict[str, float] = {k: 0.0 for k in c_ions_in}
                    c_ions_m: Dict[str, float] = {k: 0.0 for k in c_ions_in}

                    for _ in range(2):
                        re_l, sc_l, sh_l, k_l, dp_l_pa = _node_hydraulics(q_avg, c_b_tot)
                        beta_l = math.exp(min(jw_m_s / max(k_l, 1e-12), 5.0))
                        c_b_next_tot = 0.0
                        for sp_name, c_sp_in, b_sp in active_ions:
                            denom = jw_m_s + b_sp * beta_l
                            alpha_sp = (b_sp * beta_l / denom) if denom > 0.0 else 1.0
                            num_c = q_in - 0.5 * alpha_sp * dqp_loc
                            den_c = q_out_loc + 0.5 * alpha_sp * dqp_loc
                            c_sp_out = c_sp_in * (num_c / den_c)
                            c_sp_b = 0.5 * (c_sp_in + c_sp_out)
                            c_sp_p = alpha_sp * c_sp_b
                            c_sp_m = c_sp_p + (c_sp_b - c_sp_p) * beta_l
                            c_ions_out[sp_name] = c_sp_out
                            c_ions_p[sp_name] = c_sp_p
                            c_ions_m[sp_name] = c_sp_m
                            c_b_next_tot += c_sp_b
                        c_b_tot = c_b_next_tot

                    c_p_tot = sum(c_ions_p.values())
                    c_m_tot = sum(c_ions_m.values())
                    c_ions_m_exit = {
                        sp_name: c_ions_p[sp_name] + (c_ions_out[sp_name] - c_ions_p[sp_name]) * beta_l
                        for sp_name in c_ions_in
                    }
                    pi_m_b = compute_osmotic_pressure_bar(c_m_tot, t_c, feed_elec, c_f)
                    pi_p_b = compute_osmotic_pressure_bar(c_p_tot, t_c, feed_elec, c_f)
                    p_b_pa = p_in_pa - 0.5 * dp_l_pa
                    ndp_pa = (p_b_pa - p_perm_pa) - (pi_m_b - pi_p_b) * BAR_TO_PA
                    jw_calc = a_actual_si * ff * ndp_pa

                    return {
                        "residual": jw_calc - jw_m_s,
                        "dqp": dqp_loc,
                        "q_out": q_out_loc,
                        "c_ions_out": c_ions_out,
                        "c_ions_p": c_ions_p,
                        "c_ions_m": c_ions_m,
                        "c_ions_m_exit": c_ions_m_exit,
                        "c_b_tot": c_b_tot,
                        "c_p_tot": c_p_tot,
                        "c_m_tot": c_m_tot,
                        "beta": beta_l,
                        "re": re_l,
                        "sc": sc_l,
                        "sh": sh_l,
                        "k": k_l,
                        "dp_pa": dp_l_pa,
                        "pi_m_bar": pi_m_b,
                        "pi_p_bar": pi_p_b,
                        "ndp_bar": ndp_pa * PA_TO_BAR,
                    }

                j_hi_hyd = a_actual_si * ff * max(0.0, (p_in_pa - p_perm_pa)) * 1.05
                j_hi_mass = (0.98 * q_in) / da_m2
                j_hi = min(j_hi_hyd, j_hi_mass)
                j_floor = min(0.25 * j_hi, max(2.0 * b_base_si, 1.0e-7)) if j_hi > 1e-12 else 0.0

                if q_in <= 1e-9 or j_hi <= 1e-12 or (p_in_pa - p_perm_pa) <= 0.0:
                    sub_osmotic_triggered = True
                    st_stall = _evaluate_state(0.0)
                    jw_sol = 0.0
                    dqp = 0.0
                    q_out = q_in
                    c_ions_out = dict(c_ions_in)
                    c_ions_m = dict(c_ions_in)
                    c_p_node = c_in_total
                    c_m_node = c_in_total
                    beta_node = 1.0
                    re_node, sc_node, sh_node, k_node, dp_node_pa = (
                        st_stall["re"],
                        st_stall["sc"],
                        st_stall["sh"],
                        st_stall["k"],
                        st_stall["dp_pa"],
                    )
                    pi_m_bar = pi_in_bar
                    pi_p_bar = pi_in_bar
                    ndp_bar = ((p_in_pa - 0.5 * dp_node_pa - p_perm_pa) * PA_TO_BAR) - pi_in_bar
                else:
                    st_floor = _evaluate_state(j_floor)
                    if st_floor["residual"] <= 0.0:
                        # Net trans-membrane driving pressure <= 0 even at diffusive floor
                        sub_osmotic_triggered = True
                        jw_sol = 0.0
                        dqp = 0.0
                        q_out = q_in
                        c_ions_out = dict(c_ions_in)
                        c_ions_m = dict(c_ions_in)
                        c_p_node = c_in_total
                        c_m_node = c_in_total
                        beta_node = 1.0
                        re_node, sc_node, sh_node, k_node, dp_node_pa = (
                            st_floor["re"],
                            st_floor["sc"],
                            st_floor["sh"],
                            st_floor["k"],
                            st_floor["dp_pa"],
                        )
                        pi_m_bar = st_floor["pi_m_bar"]
                        pi_p_bar = st_floor["pi_p_bar"]
                        ndp_bar = st_floor["ndp_bar"]
                    else:
                        f_hi = _evaluate_state(j_hi)["residual"]
                        if f_hi >= 0.0:
                            dryout_triggered = True
                            solver_converged = False
                            jw_sol = j_hi
                            st = _evaluate_state(jw_sol)
                        else:
                            try:
                                jw_sol = brentq(
                                    lambda j: _evaluate_state(j)["residual"],
                                    j_floor,
                                    j_hi,
                                    xtol=1e-10,
                                    rtol=1e-9,
                                    maxiter=100,
                                )
                            except RuntimeError:
                                solver_converged = False
                                jw_sol = 0.5 * (j_floor + j_hi)
                            st = _evaluate_state(jw_sol)

                        dqp = st["dqp"]
                        q_out = st["q_out"]
                        c_ions_out = st["c_ions_out"]
                        c_ions_m = st["c_ions_m_exit"]
                        c_p_node = st["c_p_tot"]
                        c_m_node = st["c_m_tot"]
                        beta_node = st["beta"]
                        re_node = st["re"]
                        sc_node = st["sc"]
                        sh_node = st["sh"]
                        k_node = st["k"]
                        dp_node_pa = st["dp_pa"]
                        pi_m_bar = st["pi_m_bar"]
                        pi_p_bar = st["pi_p_bar"]
                        ndp_bar = st["ndp_bar"]

                        for sp_name, c_sp_p in st["c_ions_p"].items():
                            total_perm_ions_g_s[sp_name] += dqp * c_sp_p

                total_qp_m3_s += dqp
                stg_qp_s += dqp
                stg_perm_salt_g_s += dqp * c_p_node
                total_dp_pa += dp_node_pa
                stg_dp_pa += dp_node_pa
                el_dp_pa += dp_node_pa

                p_out_pa = max(0.0, p_in_pa - dp_node_pa)
                c_b_node = 0.5 * (c_in_total + sum(c_ions_out.values()))
                node_rej = (1.0 - (c_p_node / c_b_node)) * 100.0 if (c_b_node > 0.0 and dqp > 0.0) else 0.0

                nodes.append(
                    NodeState(
                        node_index=global_node_idx,
                        element_index=global_el_idx,
                        axial_position_m=axial_pos_m,
                        feed_pressure_bar=p_in_pa * PA_TO_BAR,
                        dp_node_bar=dp_node_pa * PA_TO_BAR,
                        bulk_flow_m3_hr=q_b_hr(q_in, q_out),
                        bulk_tds_mg_L=c_b_node,
                        wall_tds_mg_L=c_m_node,
                        permeate_tds_mg_L=c_p_node,
                        water_flux_lmh=jw_sol * M_S_TO_LMH,
                        permeate_flow_m3_hr=dqp * M3_S_TO_M3_HR,
                        mass_transfer_coeff_m_s=k_node,
                        concentration_polarization_beta=beta_node,
                        reynolds_number=re_node,
                        schmidt_number=sc_node,
                        sherwood_number=sh_node,
                        osmotic_wall_bar=pi_m_bar,
                        osmotic_permeate_bar=pi_p_bar,
                        net_driving_pressure_bar=ndp_bar,
                        salt_rejection_pct=max(0.0, min(100.0, node_rej)),
                    )
                )

                tail_wall_ions = c_ions_m
                q_in = q_out
                c_ions_in = c_ions_out
                p_in_pa = p_out_pa

            el_dp_bar = el_dp_pa * PA_TO_BAR
            stg_peak_el_dp_bar = max(stg_peak_el_dp_bar, el_dp_bar)
            peak_element_dp_bar = max(peak_element_dp_bar, el_dp_bar)
            if el_dp_bar > mem.max_element_dp_bar:
                element_dp_exceeded = True

        stg_qp_hr = stg_qp_s * M3_S_TO_M3_HR
        stg_qc_hr = q_in * M3_S_TO_M3_HR
        stg_area = stage.parallel_vessels * stage.elements_per_vessel * mem.active_area_m2
        stage_summaries.append(
            StageSummary(
                stage_index=stg_idx,
                parallel_vessels=stage.parallel_vessels,
                elements_per_vessel=stage.elements_per_vessel,
                membrane_model=mem.model_name,
                inlet_flow_m3_hr=stg_in_flow_hr,
                inlet_pressure_bar=stg_in_p_bar,
                interstage_boost_bar=stage.interstage_boost_bar,
                permeate_flow_m3_hr=stg_qp_hr,
                concentrate_flow_m3_hr=stg_qc_hr,
                concentrate_pressure_bar=p_in_pa * PA_TO_BAR,
                stage_recovery_pct=(stg_qp_hr / stg_in_flow_hr * 100.0) if stg_in_flow_hr > 1e-9 else 0.0,
                stage_dp_bar=stg_dp_pa * PA_TO_BAR,
                peak_element_dp_bar=stg_peak_el_dp_bar,
                average_flux_lmh=(stg_qp_hr * 1000.0) / stg_area,
                permeate_tds_mg_L=(stg_perm_salt_g_s / stg_qp_s) if stg_qp_s > 1e-12 else 0.0,
            )
        )

    c_perm_ions = {
        k: (total_perm_ions_g_s[k] / total_qp_m3_s) if total_qp_m3_s > 1e-12 else 0.0
        for k in c_mix_ions
    }

    return {
        "nodes": nodes,
        "stage_summaries": stage_summaries,
        "total_qp_m3_s": total_qp_m3_s,
        "q_conc_m3_s": q_in,
        "c_conc_ions": c_ions_in,
        "c_perm_ions": c_perm_ions,
        "tail_wall_ions": tail_wall_ions,
        "p_conc_pa": p_in_pa,
        "total_dp_pa": total_dp_pa,
        "peak_element_dp_bar": peak_element_dp_bar,
        "boost_hyd_kw": boost_hyd_kw,
        "tcf_w": tcf_w,
        "tcf_s": tcf_s,
        "sub_osmotic_triggered": sub_osmotic_triggered,
        "dryout_triggered": dryout_triggered,
        "element_dp_exceeded": element_dp_exceeded,
        "solver_converged": solver_converged,
    }


def simulate_ro_skid(
    feed_water: FeedWaterChemistry,
    skid: SkidConfiguration,
    setpoints: OperatingSetpoints,
) -> SimulationResult:
    """
    Execute steady-state coupled mass, momentum, multi-ion, and thermodynamic
    simulation across single- or multi-stage RO arrays with optional brine recycle.
    """
    input_warn_msgs = feed_water.validate()
    skid.validate()
    setpoints.validate()

    warnings: List[SimulationWarning] = [
        SimulationWarning(code="INPUT_ENVELOPE", severity="WARNING", message=msg)
        for msg in input_warn_msgs
    ]

    if setpoints.feed_pressure_bar > skid.membrane.max_operating_pressure_bar:
        warnings.append(
            SimulationWarning(
                code="MAX_PRESSURE_EXCEEDED",
                severity="CRITICAL",
                message=(
                    f"Feed pressure {setpoints.feed_pressure_bar:.1f} bar exceeds membrane limit "
                    f"{skid.membrane.max_operating_pressure_bar:.1f} bar."
                ),
            )
        )

    if not (skid.pump_min_pressure_bar <= setpoints.feed_pressure_bar <= skid.pump_max_pressure_bar):
        warnings.append(
            SimulationWarning(
                code="PUMP_PRESSURE_ENVELOPE",
                severity="INFO",
                message=(
                    f"Feed pressure {setpoints.feed_pressure_bar:.1f} bar is outside nominal "
                    f"{skid.pump_name} envelope ({skid.pump_min_pressure_bar:.1f}-"
                    f"{skid.pump_max_pressure_bar:.1f} bar)."
                ),
            )
        )

    t_c = feed_water.temperature_c
    c_f = feed_water.tds_mg_L
    q_makeup_hr = setpoints.feed_flow_m3_hr
    q_makeup_s = q_makeup_hr * M3_HR_TO_M3_S

    feed_elec = speciate_feed_water(feed_water)
    feed_ions = dict(feed_elec.ions_mg_L)
    rho_f = compute_water_density(t_c, c_f)
    mu_f = compute_dynamic_viscosity(t_c, c_f)
    pi_f_bar = compute_osmotic_pressure_bar(c_f, t_c, feed_elec, c_f)

    # Outer fixed-point recycle loop (single exact pass when recycle == 0)
    r_frac = setpoints.concentrate_recycle_fraction
    q_rec_s = 0.0
    c_rec_ions = dict(feed_ions)
    recycle_converged = True
    pass_res: dict = {}

    max_rec_iters = 1 if r_frac <= 1e-12 else 45
    for it in range(max_rec_iters):
        q_mix_s = q_makeup_s + q_rec_s
        c_mix_ions = {
            k: ((q_makeup_s * feed_ions[k]) + (q_rec_s * c_rec_ions[k])) / q_mix_s
            for k in feed_ions
        }
        pass_res = _run_array_pass(q_mix_s, c_mix_ions, feed_water, skid, setpoints, feed_elec)

        if r_frac <= 1e-12:
            break

        q_rec_target = r_frac * pass_res["q_conc_m3_s"]
        c_rec_target = pass_res["c_conc_ions"]
        err_q = abs(q_rec_target - q_rec_s) / max(q_makeup_s, 1e-9)
        err_c = max(
            abs(c_rec_target[k] - c_rec_ions[k]) / max(c_rec_target[k], 1.0)
            for k in c_rec_ions
        )
        if it > 0 and err_q < 1e-6 and err_c < 1e-6:
            q_rec_s = q_rec_target
            c_rec_ions = c_rec_target
            q_mix_s = q_makeup_s + q_rec_s
            c_mix_ions = {
                k: ((q_makeup_s * feed_ions[k]) + (q_rec_s * c_rec_ions[k])) / q_mix_s
                for k in feed_ions
            }
            pass_res = _run_array_pass(q_mix_s, c_mix_ions, feed_water, skid, setpoints, feed_elec)
            break

        omega = 0.85 if r_frac <= 0.55 else 0.65
        q_rec_s = (1.0 - omega) * q_rec_s + omega * q_rec_target
        c_rec_ions = {
            k: (1.0 - omega) * c_rec_ions[k] + omega * c_rec_target[k]
            for k in feed_ions
        }
    else:
        recycle_converged = False

    nodes: List[NodeState] = pass_res["nodes"]
    stage_summaries: List[StageSummary] = pass_res["stage_summaries"]
    solver_converged = bool(pass_res["solver_converged"] and recycle_converged)

    q_p_m3_hr = pass_res["total_qp_m3_s"] * M3_S_TO_M3_HR
    q_conc_array_hr = pass_res["q_conc_m3_s"] * M3_S_TO_M3_HR
    q_rec_hr = r_frac * q_conc_array_hr
    q_c_net_hr = (1.0 - r_frac) * q_conc_array_hr
    q_mix_hr = q_makeup_hr + q_rec_hr
    q_mix_s = q_mix_hr * M3_HR_TO_M3_S

    c_perm_ions = pass_res["c_perm_ions"]
    c_conc_ions = pass_res["c_conc_ions"]
    c_p_avg = sum(c_perm_ions.values())
    c_c_out = sum(c_conc_ions.values())
    c_mix_tds = (
        ((q_makeup_hr * c_f) + (q_rec_hr * c_c_out)) / q_mix_hr
        if q_mix_hr > 1e-9
        else c_f
    )

    recovery_pct = (q_p_m3_hr / q_makeup_hr) * 100.0
    array_pass_rec_pct = (q_p_m3_hr / q_mix_hr) * 100.0 if q_mix_hr > 1e-9 else 0.0
    cf_bulk = (c_c_out / c_f) if c_f > 0.0 else (q_makeup_hr / max(q_c_net_hr, 1e-9))
    overall_rej_pct = ((1.0 - (c_p_avg / c_f)) * 100.0) if (c_f > 0.0 and q_p_m3_hr > 0.0) else 0.0
    avg_flux_lmh = (q_p_m3_hr * 1000.0) / skid.total_area_m2

    rho_p = compute_water_density(t_c, c_p_avg)
    mu_p = compute_dynamic_viscosity(t_c, c_p_avg)
    pi_p_bar = compute_osmotic_pressure_bar(c_p_avg, t_c, feed_elec, c_f)

    rho_c = compute_water_density(t_c, c_c_out)
    mu_c = compute_dynamic_viscosity(t_c, c_c_out)
    pi_c_bar = compute_osmotic_pressure_bar(c_c_out, t_c, feed_elec, c_f)

    feed_stream = StreamSummary(
        name="Feed",
        flow_m3_hr=q_makeup_hr,
        pressure_bar=setpoints.feed_pressure_bar,
        tds_mg_L=c_f,
        temperature_c=t_c,
        density_kg_m3=rho_f,
        viscosity_pa_s=mu_f,
        osmotic_pressure_bar=pi_f_bar,
        mass_flow_kg_hr=q_makeup_hr * rho_f,
    )
    permeate_stream = StreamSummary(
        name="Permeate",
        flow_m3_hr=q_p_m3_hr,
        pressure_bar=setpoints.permeate_pressure_bar,
        tds_mg_L=c_p_avg,
        temperature_c=t_c,
        density_kg_m3=rho_p,
        viscosity_pa_s=mu_p,
        osmotic_pressure_bar=pi_p_bar,
        mass_flow_kg_hr=q_p_m3_hr * rho_p,
    )
    concentrate_stream = StreamSummary(
        name="Concentrate",
        flow_m3_hr=q_c_net_hr,
        pressure_bar=pass_res["p_conc_pa"] * PA_TO_BAR,
        tds_mg_L=c_c_out,
        temperature_c=t_c,
        density_kg_m3=rho_c,
        viscosity_pa_s=mu_c,
        osmotic_pressure_bar=pi_c_bar,
        mass_flow_kg_hr=q_c_net_hr * rho_c,
    )

    vol_err_pct = abs((q_p_m3_hr + q_c_net_hr) - q_makeup_hr) / q_makeup_hr * 100.0
    salt_in_g_hr = q_makeup_hr * c_f
    salt_out_g_hr = (q_p_m3_hr * c_p_avg) + (q_c_net_hr * c_c_out)
    salt_err_pct = (
        abs(salt_out_g_hr - salt_in_g_hr) / salt_in_g_hr * 100.0
        if salt_in_g_hr > 1e-9
        else 0.0
    )

    # Pump differential power & optional curve envelope
    dp_pump_bar = max(0.0, setpoints.feed_pressure_bar - setpoints.suction_pressure_bar)
    if skid.pump_curve is not None:
        eta_p = skid.pump_curve.efficiency_at_flow(q_mix_hr)
        if not (skid.pump_curve.min_flow_m3_hr <= q_mix_hr <= skid.pump_curve.max_flow_m3_hr):
            warnings.append(
                SimulationWarning(
                    code="PUMP_FLOW_ENVELOPE",
                    severity="WARNING",
                    message=(
                        f"Pump duty flow {q_mix_hr:.2f} m3/hr is outside {skid.pump_name} curve bounds "
                        f"({skid.pump_curve.min_flow_m3_hr:.1f}-{skid.pump_curve.max_flow_m3_hr:.1f} m3/hr)."
                    ),
                )
            )
        if dp_pump_bar > skid.pump_curve.shutoff_head_bar:
            warnings.append(
                SimulationWarning(
                    code="PUMP_HEAD_ENVELOPE",
                    severity="WARNING",
                    message=(
                        f"Required pump head {dp_pump_bar:.2f} bar exceeds {skid.pump_name} shutoff head "
                        f"({skid.pump_curve.shutoff_head_bar:.1f} bar)."
                    ),
                )
            )
    else:
        eta_p = skid.pump_hydraulic_efficiency

    hydraulic_kw = ((dp_pump_bar * BAR_TO_PA * q_mix_s) * 1e-3) + pass_res["boost_hyd_kw"]
    shaft_kw = hydraulic_kw / eta_p
    electrical_kw = shaft_kw / skid.motor_vfd_efficiency
    sec_kwh_m3 = (electrical_kw / q_p_m3_hr) if q_p_m3_hr > 1e-6 else 0.0

    # Rigorous aqueous carbonate equilibrium pH + multi-mineral scaling indicators
    co2_feed_mol_L = compute_feed_free_co2_mol_L(
        feed_water.ph,
        feed_water.alkalinity_mg_L_caco3,
        t_c,
        feed_elec.ionic_strength_mol_L,
    )

    feed_lsi = compute_lsi(
        location="Feed Bulk",
        ph_actual=feed_water.ph,
        temperature_c=t_c,
        calcium_mg_L_caco3=feed_water.calcium_hardness_mg_L_caco3,
        alkalinity_mg_L_caco3=feed_water.alkalinity_mg_L_caco3,
        tds_mg_L=c_f,
        ionic_strength_mol_L=feed_elec.ionic_strength_mol_L,
    )
    feed_mineral = compute_multi_mineral_scaling(
        "Feed Bulk", feed_water.ph, t_c, feed_ions, c_f
    )

    conc_ca_caco3 = (c_conc_ions.get("Ca2+", 0.0) / MW_CA) * MW_CACO3
    conc_alk_caco3 = (
        (c_conc_ions.get("HCO3-", 0.0) / MW_HCO3)
        + 2.0 * (c_conc_ions.get("CO3^2-", 0.0) / MW_CO3)
    ) * EQ_WT_CACO3
    conc_ph = solve_carbonate_equilibrium_ph(
        co2_feed_mol_L,
        conc_alk_caco3,
        t_c,
        2.5e-5 * c_c_out,
        fallback_ph=feed_water.ph,
    )
    concentrate_mineral = compute_multi_mineral_scaling(
        "Concentrate / Brine Outlet", conc_ph, t_c, c_conc_ions, c_c_out
    )
    concentrate_lsi = compute_lsi(
        location="Concentrate / Brine Outlet",
        ph_actual=conc_ph,
        temperature_c=t_c,
        calcium_mg_L_caco3=conc_ca_caco3,
        alkalinity_mg_L_caco3=conc_alk_caco3,
        tds_mg_L=c_c_out,
        ionic_strength_mol_L=concentrate_mineral.ionic_strength_eff_mol_L,
    )

    tail_node = nodes[-1]
    tail_wall_ions = pass_res["tail_wall_ions"]
    wall_tds_exit = sum(tail_wall_ions.values())
    wall_ca_caco3 = (tail_wall_ions.get("Ca2+", 0.0) / MW_CA) * MW_CACO3
    wall_alk_caco3 = (
        (tail_wall_ions.get("HCO3-", 0.0) / MW_HCO3)
        + 2.0 * (tail_wall_ions.get("CO3^2-", 0.0) / MW_CO3)
    ) * EQ_WT_CACO3
    wall_ph = solve_carbonate_equilibrium_ph(
        co2_feed_mol_L,
        wall_alk_caco3,
        t_c,
        2.5e-5 * wall_tds_exit,
        fallback_ph=conc_ph,
    )
    tail_wall_mineral = compute_multi_mineral_scaling(
        "Trailing-Element Membrane Surface",
        wall_ph,
        t_c,
        tail_wall_ions,
        wall_tds_exit,
    )
    tail_wall_lsi = compute_lsi(
        location="Trailing-Element Membrane Surface",
        ph_actual=wall_ph,
        temperature_c=t_c,
        calcium_mg_L_caco3=wall_ca_caco3,
        alkalinity_mg_L_caco3=wall_alk_caco3,
        tds_mg_L=wall_tds_exit,
        ionic_strength_mol_L=tail_wall_mineral.ionic_strength_eff_mol_L,
    )

    if pass_res["sub_osmotic_triggered"]:
        warnings.append(
            SimulationWarning(
                code="SUB_OSMOTIC_STALL",
                severity="WARNING",
                message=(
                    "Local hydraulic driving pressure fell at or below net osmotic pressure in one or more nodes, "
                    "resulting in zero/curtailed permeate flux."
                ),
            )
        )
    if pass_res["dryout_triggered"]:
        warnings.append(
            SimulationWarning(
                code="HYDRAULIC_DRYOUT_LIMIT",
                severity="CRITICAL",
                message="Feed flow is critically low relative to membrane area/pressure; single-node recovery capped (unconverged).",
            )
        )
    if not recycle_converged:
        warnings.append(
            SimulationWarning(
                code="RECYCLE_NON_CONVERGENCE",
                severity="CRITICAL",
                message="Concentrate recycle outer loop did not reach tolerance within maximum iterations.",
            )
        )
    if pass_res["element_dp_exceeded"]:
        warnings.append(
            SimulationWarning(
                code="ELEMENT_DP_EXCEEDED",
                severity="CRITICAL",
                message=(
                    f"Peak single-element differential pressure ({pass_res['peak_element_dp_bar']:.2f} bar) "
                    f"exceeds element structural limit."
                ),
            )
        )

    tail_stage = skid.stages[-1]
    conc_per_vessel = q_conc_array_hr / tail_stage.parallel_vessels
    if conc_per_vessel < skid.min_concentrate_per_vessel_m3_hr:
        warnings.append(
            SimulationWarning(
                code="LOW_CONCENTRATE_FLOW",
                severity="WARNING",
                message=(
                    f"Concentrate flow per tail vessel ({conc_per_vessel:.2f} m3/hr) is below minimum guideline "
                    f"({skid.min_concentrate_per_vessel_m3_hr:.2f} m3/hr); polarization/fouling risk elevated."
                ),
            )
        )

    max_beta = max((n.concentration_polarization_beta for n in nodes), default=1.0)
    if max_beta > skid.max_beta_limit:
        warnings.append(
            SimulationWarning(
                code="HIGH_CONCENTRATION_POLARIZATION",
                severity="WARNING",
                message=(
                    f"Peak concentration polarization beta={max_beta:.3f} exceeds design limit "
                    f"({skid.max_beta_limit:.2f})."
                ),
            )
        )
    if tail_wall_lsi.lsi > 0.5:
        warnings.append(
            SimulationWarning(
                code="CACO3_SCALING_RISK",
                severity="WARNING",
                message=(
                    f"Trailing membrane surface LSI = {tail_wall_lsi.lsi:+.2f} "
                    f"({tail_wall_lsi.classification})."
                ),
            )
        )

    return SimulationResult(
        converged=solver_converged,
        feed_stream=feed_stream,
        permeate_stream=permeate_stream,
        concentrate_stream=concentrate_stream,
        recovery_pct=recovery_pct,
        concentration_factor=cf_bulk,
        overall_salt_rejection_pct=overall_rej_pct,
        average_flux_lmh=avg_flux_lmh,
        total_dp_bar=pass_res["total_dp_pa"] * PA_TO_BAR,
        tcf_water=pass_res["tcf_w"],
        tcf_salt=pass_res["tcf_s"],
        a_actual_lmh_bar=skid.membrane.a25_lmh_bar * pass_res["tcf_w"],
        b_actual_lmh=skid.membrane.b25_lmh * pass_res["tcf_s"] * setpoints.salt_passage_factor,
        hydraulic_power_kw=hydraulic_kw,
        shaft_power_kw=shaft_kw,
        electrical_power_kw=electrical_kw,
        sec_kwh_m3=sec_kwh_m3,
        mass_balance_error_pct=vol_err_pct,
        salt_balance_error_pct=salt_err_pct,
        feed_lsi=feed_lsi,
        concentrate_lsi=concentrate_lsi,
        tail_wall_lsi=tail_wall_lsi,
        nodes=nodes,
        warnings=warnings,
        ion_speciation_mg_L=feed_ions,
        stage_summaries=stage_summaries,
        recycle_flow_m3_hr=q_rec_hr,
        mixed_feed_flow_m3_hr=q_mix_hr,
        mixed_feed_tds_mg_L=c_mix_tds,
        array_pass_recovery_pct=array_pass_rec_pct,
        peak_element_dp_bar=pass_res["peak_element_dp_bar"],
        pump_differential_pressure_bar=dp_pump_bar,
        pump_curve_efficiency=eta_p,
        feed_mineral_scaling=feed_mineral,
        concentrate_mineral_scaling=concentrate_mineral,
        tail_wall_mineral_scaling=tail_wall_mineral,
        ion_concentrations_feed_mg_L=feed_ions,
        ion_concentrations_permeate_mg_L=c_perm_ions,
        ion_concentrations_concentrate_mg_L=c_conc_ions,
    )


def q_b_hr(q_in_m3_s: float, q_out_m3_s: float) -> float:
    return 0.5 * (q_in_m3_s + q_out_m3_s) * M3_S_TO_M3_HR