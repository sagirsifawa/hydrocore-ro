"""
Coupled finite-volume RO mass and momentum transport solver for HydroCore-RO v1.0.

Models:
  - Parallel pressure vessels x series spiral-wound elements (sub-discretized axially)
  - Spacer-filled hydraulic diameter, Re, Sc, Da Costa Sherwood mass transfer (k)
  - Schock & Miquel spacer-channel Darcy frictional pressure drop
  - Bounded Brent root-finding coupling Solution-Diffusion + Film Theory concentration polarization
  - CDLF-class pump hydraulic, shaft, and electrical power + SEC
  - Strict volumetric and solute mass conservation + concentrate & wall LSI scaling checks
"""

from __future__ import annotations

import math
from typing import List

from scipy.optimize import brentq

from engines.models import (
    FeedWaterChemistry,
    NodeState,
    OperatingSetpoints,
    SimulationResult,
    SimulationWarning,
    SkidConfiguration,
    StreamSummary,
)
from engines.thermodynamics import (
    compute_dynamic_viscosity,
    compute_lsi,
    compute_osmotic_pressure_bar,
    compute_solute_diffusivity,
    compute_temperature_correction_factors,
    compute_water_density,
    estimate_concentrated_ph,
    speciate_feed_water,
)

# Unit conversion factors
LMH_TO_M_S: float = 1.0 / (3600.0 * 1000.0)  # 1 L/(m^2*hr) = 2.77778e-7 m/s
M_S_TO_LMH: float = 3600.0 * 1000.0
BAR_TO_PA: float = 1.0e5
PA_TO_BAR: float = 1.0e-5
M3_HR_TO_M3_S: float = 1.0 / 3600.0
M3_S_TO_M3_HR: float = 3600.0


def _channel_geometry(skid: SkidConfiguration) -> tuple[float, float, float]:
    """
    Derive spiral-wound feed-channel hydraulic parameters:
      - d_h: spacer-filled hydraulic diameter [m]
      - total_flow_area_m2: free cross-sectional flow area across all parallel vessels [m^2]
      - node_length_m: element physical length [m]
    """
    mem = skid.membrane
    h_sp = mem.spacer_height_m
    eps = mem.spacer_porosity
    d_f = 0.5 * h_sp  # Spacer filament diameter approximation

    # Specific surface area hydraulic diameter for spacer-filled flat channels
    d_h = (4.0 * eps) / ((2.0 / h_sp) + (1.0 - eps) * (4.0 / d_f))

    # Each feed channel sits between two active membrane sheets (2 * effective_length_m)
    active_width_per_vessel = mem.active_area_m2 / (2.0 * mem.effective_length_m)
    area_per_vessel = active_width_per_vessel * h_sp * eps
    total_flow_area_m2 = skid.parallel_vessels * area_per_vessel
    return d_h, total_flow_area_m2, mem.element_length_m


def simulate_ro_skid(
    feed_water: FeedWaterChemistry,
    skid: SkidConfiguration,
    setpoints: OperatingSetpoints,
) -> SimulationResult:
    """
    Execute steady-state coupled mass, momentum, and thermodynamic simulation
    for an industrial brackish water RO skid.
    """
    # 1. Validate inputs and gather advisory warnings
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

    # 2. Speciate feed chemistry & compute feed thermophysical properties
    t_c = feed_water.temperature_c
    c_f = feed_water.tds_mg_L
    q_f_m3_hr = setpoints.feed_flow_m3_hr
    q_f_m3_s = q_f_m3_hr * M3_HR_TO_M3_S

    feed_elec = speciate_feed_water(feed_water)
    rho_f = compute_water_density(t_c, c_f)
    mu_f = compute_dynamic_viscosity(t_c, c_f)
    pi_f_bar = compute_osmotic_pressure_bar(c_f, t_c, feed_elec, c_f)

    # 3. Temperature correction for A and B
    tcf_w, tcf_s = compute_temperature_correction_factors(t_c, c_f)
    a_actual_lmh_bar = skid.membrane.a25_lmh_bar * tcf_w
    b_actual_lmh = skid.membrane.b25_lmh * tcf_s * setpoints.salt_passage_factor
    a_actual_si = a_actual_lmh_bar * LMH_TO_M_S * PA_TO_BAR  # [m / (s * Pa)]
    b_actual_si = b_actual_lmh * LMH_TO_M_S  # [m / s]

    # 4. Axial discretization geometry
    d_h, total_flow_area_m2, el_len_m = _channel_geometry(skid)
    n_sub = setpoints.sub_nodes_per_element
    total_nodes = skid.elements_per_vessel * n_sub
    dl_m = el_len_m / n_sub
    da_m2 = skid.total_area_m2 / total_nodes

    p_perm_pa = setpoints.permeate_pressure_bar * BAR_TO_PA
    ff = setpoints.fouling_factor

    # 5. March axially from Lead Element (Node 1) to Tail Element (Node N)
    q_in = q_f_m3_s
    c_in = c_f
    p_in_pa = setpoints.feed_pressure_bar * BAR_TO_PA

    nodes: List[NodeState] = []
    total_qp_m3_s = 0.0
    total_salt_perm_g_s = 0.0  # mg/L == g/m^3 -> (m^3/s)*(g/m^3) = g/s
    total_dp_pa = 0.0
    sub_osmotic_triggered = False
    dryout_triggered = False
    solver_converged = True

    for idx in range(total_nodes):
        el_idx = (idx // n_sub) + 1
        axial_pos_m = (idx + 0.5) * dl_m

        # Evaluate local inlet osmotic threshold and hydraulics
        pi_in_bar = compute_osmotic_pressure_bar(c_in, t_c, feed_elec, c_f)
        pi_in_pa = pi_in_bar * BAR_TO_PA

        def _node_hydraulics(q_avg_m3_s: float, c_avg_mg_L: float) -> tuple[float, float, float, float, float, float]:
            rho = compute_water_density(t_c, c_avg_mg_L)
            mu = compute_dynamic_viscosity(t_c, c_avg_mg_L)
            d_s = compute_solute_diffusivity(t_c, c_avg_mg_L)
            u_eff = max(0.0, q_avg_m3_s) / total_flow_area_m2
            re = (rho * u_eff * d_h) / mu
            sc = mu / (rho * d_s)
            # Da Costa et al. (1994) spacer Sherwood correlation with laminar floor
            sh = max(3.66, 0.20 * (max(re, 1e-6) ** 0.57) * (sc ** 0.40))
            k_mt = (sh * d_s) / d_h
            # Schock & Miquel (1987) friction factor with low-Re ceiling guard
            re_f = max(re, 1.0)
            f_sp = 6.23 * (re_f ** -0.30)
            dp_pa = f_sp * (rho * (u_eff**2) * dl_m) / (2.0 * d_h)
            return re, sc, sh, k_mt, dp_pa, u_eff

        # Initial inlet hydraulic estimate to check net hydraulic driving pressure
        re_0, sc_0, sh_0, k_0, dp_0_pa, _ = _node_hydraulics(q_in, c_in)
        p_mid_0_pa = p_in_pa - 0.5 * dp_0_pa

        if (p_mid_0_pa - p_perm_pa) <= pi_in_pa or q_in <= 1e-9:
            # Sub-osmotic stall or zero flow: zero RO permeate production
            sub_osmotic_triggered = True
            jw_sol = 0.0
            dqp = 0.0
            q_out = q_in
            c_out = c_in
            c_p_node = c_in
            c_m_node = c_in
            beta_node = 1.0
            re_node, sc_node, sh_node, k_node, dp_node_pa = re_0, sc_0, sh_0, k_0, dp_0_pa
            pi_m_bar = pi_in_bar
            pi_p_bar = pi_in_bar
            ndp_bar = ((p_mid_0_pa - p_perm_pa) - pi_in_pa) * PA_TO_BAR
        else:
            def _evaluate_state(jw_m_s: float) -> dict:
                dqp_loc = min(max(0.0, jw_m_s * da_m2), 0.98 * q_in)
                q_out_loc = q_in - dqp_loc
                q_avg = 0.5 * (q_in + q_out_loc)

                # Closed-form node solute balance coupled with fluid-property updates
                c_b = c_in
                for _ in range(4):
                    re_l, sc_l, sh_l, k_l, dp_l_pa, _ = _node_hydraulics(q_avg, c_b)
                    beta_l = math.exp(min(jw_m_s / max(k_l, 1e-12), 5.0))
                    denom = jw_m_s + b_actual_si * beta_l
                    alpha_l = (b_actual_si * beta_l / denom) if denom > 0.0 else 1.0
                    num_c = q_in - 0.5 * alpha_l * dqp_loc
                    den_c = q_out_loc + 0.5 * alpha_l * dqp_loc
                    c_out_l = c_in * (num_c / den_c)
                    c_b_next = 0.5 * (c_in + c_out_l)
                    c_p_l = alpha_l * c_b_next
                    c_m_l = c_p_l + (c_b_next - c_p_l) * beta_l
                    c_b = c_b_next

                pi_m_b = compute_osmotic_pressure_bar(c_m_l, t_c, feed_elec, c_f)
                pi_p_b = compute_osmotic_pressure_bar(c_p_l, t_c, feed_elec, c_f)
                p_b_pa = p_in_pa - 0.5 * dp_l_pa
                ndp_pa = (p_b_pa - p_perm_pa) - (pi_m_b - pi_p_b) * BAR_TO_PA
                jw_calc = a_actual_si * ff * ndp_pa

                return {
                    "residual": jw_calc - jw_m_s,
                    "dqp": dqp_loc,
                    "q_out": q_out_loc,
                    "c_out": c_out_l,
                    "c_p": c_p_l,
                    "c_m": c_m_l,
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

            if j_hi <= 1e-12:
                jw_sol = 0.0
                st = _evaluate_state(0.0)
            else:
                f_lo = _evaluate_state(0.0)["residual"]
                f_hi = _evaluate_state(j_hi)["residual"]
                if f_lo <= 0.0:
                    jw_sol = 0.0
                    st = _evaluate_state(0.0)
                elif f_hi >= 0.0:
                    # Extreme low-flow hydraulic dryout limit reached before osmotic equilibrium
                    dryout_triggered = True
                    jw_sol = j_hi
                    st = _evaluate_state(jw_sol)
                else:
                    try:
                        jw_sol = brentq(
                            lambda j: _evaluate_state(j)["residual"],
                            0.0,
                            j_hi,
                            xtol=1e-12,
                            rtol=1e-10,
                            maxiter=100,
                        )
                    except RuntimeError:
                        solver_converged = False
                        jw_sol = 0.5 * j_hi
                    st = _evaluate_state(jw_sol)

            dqp = st["dqp"]
            q_out = st["q_out"]
            c_out = st["c_out"]
            c_p_node = st["c_p"]
            c_m_node = st["c_m"]
            beta_node = st["beta"]
            re_node = st["re"]
            sc_node = st["sc"]
            sh_node = st["sh"]
            k_node = st["k"]
            dp_node_pa = st["dp_pa"]
            pi_m_bar = st["pi_m_bar"]
            pi_p_bar = st["pi_p_bar"]
            ndp_bar = st["ndp_bar"]

        # Exact node conservation updates
        total_qp_m3_s += dqp
        total_salt_perm_g_s += dqp * c_p_node
        total_dp_pa += dp_node_pa

        p_out_pa = max(0.0, p_in_pa - dp_node_pa)
        c_b_node = 0.5 * (c_in + c_out)
        node_rej = (1.0 - (c_p_node / c_b_node)) * 100.0 if (c_b_node > 0.0 and dqp > 0.0) else 0.0

        nodes.append(
            NodeState(
                node_index=idx + 1,
                element_index=el_idx,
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

        # Advance state to next axial node
        q_in = q_out
        c_in = c_out
        p_in_pa = p_out_pa

    # 6. Macroscopic Stream Summaries
    q_p_m3_hr = total_qp_m3_s * M3_S_TO_M3_HR
    q_c_m3_s = q_in
    q_c_m3_hr = q_c_m3_s * M3_S_TO_M3_HR

    c_p_avg = (total_salt_perm_g_s / total_qp_m3_s) if total_qp_m3_s > 1e-12 else 0.0
    c_c_out = c_in

    recovery_pct = (q_p_m3_hr / q_f_m3_hr) * 100.0
    cf_bulk = (c_c_out / c_f) if c_f > 0.0 else (q_f_m3_hr / max(q_c_m3_hr, 1e-9))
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
        flow_m3_hr=q_f_m3_hr,
        pressure_bar=setpoints.feed_pressure_bar,
        tds_mg_L=c_f,
        temperature_c=t_c,
        density_kg_m3=rho_f,
        viscosity_pa_s=mu_f,
        osmotic_pressure_bar=pi_f_bar,
        mass_flow_kg_hr=q_f_m3_hr * rho_f,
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
        flow_m3_hr=q_c_m3_hr,
        pressure_bar=p_in_pa * PA_TO_BAR,
        tds_mg_L=c_c_out,
        temperature_c=t_c,
        density_kg_m3=rho_c,
        viscosity_pa_s=mu_c,
        osmotic_pressure_bar=pi_c_bar,
        mass_flow_kg_hr=q_c_m3_hr * rho_c,
    )

    # 7. Conservation Verification
    vol_err_pct = abs((q_p_m3_hr + q_c_m3_hr) - q_f_m3_hr) / q_f_m3_hr * 100.0
    salt_in_g_hr = q_f_m3_hr * c_f
    salt_out_g_hr = (q_p_m3_hr * c_p_avg) + (q_c_m3_hr * c_c_out)
    salt_err_pct = (
        abs(salt_out_g_hr - salt_in_g_hr) / salt_in_g_hr * 100.0
        if salt_in_g_hr > 1e-9
        else 0.0
    )

    # 8. Pump Power & Specific Energy Consumption (SEC)
    hydraulic_kw = (setpoints.feed_pressure_bar * BAR_TO_PA * q_f_m3_s) * 1e-3
    shaft_kw = hydraulic_kw / skid.pump_hydraulic_efficiency
    electrical_kw = shaft_kw / skid.motor_vfd_efficiency
    sec_kwh_m3 = (electrical_kw / q_p_m3_hr) if q_p_m3_hr > 1e-6 else 0.0

    # 9. Scaling Assessment: Feed, Concentrate Stream, and Trailing Membrane Wall
    feed_lsi = compute_lsi(
        location="Feed Bulk",
        ph_actual=feed_water.ph,
        temperature_c=t_c,
        calcium_mg_L_caco3=feed_water.calcium_hardness_mg_L_caco3,
        alkalinity_mg_L_caco3=feed_water.alkalinity_mg_L_caco3,
        tds_mg_L=c_f,
        ionic_strength_mol_L=feed_elec.ionic_strength_mol_L,
    )

    cf_conc_eff = max(1.0, cf_bulk)
    conc_ph = estimate_concentrated_ph(feed_water.ph, cf_conc_eff)
    concentrate_lsi = compute_lsi(
        location="Concentrate / Brine Outlet",
        ph_actual=conc_ph,
        temperature_c=t_c,
        calcium_mg_L_caco3=feed_water.calcium_hardness_mg_L_caco3 * cf_conc_eff,
        alkalinity_mg_L_caco3=feed_water.alkalinity_mg_L_caco3 * cf_conc_eff,
        tds_mg_L=c_c_out,
        ionic_strength_mol_L=feed_elec.ionic_strength_mol_L * cf_conc_eff,
    )

    tail_node = nodes[-1]
    cf_wall_eff = max(1.0, (tail_node.wall_tds_mg_L / c_f) if c_f > 0.0 else cf_conc_eff)
    wall_ph = estimate_concentrated_ph(feed_water.ph, cf_wall_eff)
    tail_wall_lsi = compute_lsi(
        location="Trailing-Element Membrane Surface",
        ph_actual=wall_ph,
        temperature_c=t_c,
        calcium_mg_L_caco3=feed_water.calcium_hardness_mg_L_caco3 * cf_wall_eff,
        alkalinity_mg_L_caco3=feed_water.alkalinity_mg_L_caco3 * cf_wall_eff,
        tds_mg_L=tail_node.wall_tds_mg_L,
        ionic_strength_mol_L=feed_elec.ionic_strength_mol_L * cf_wall_eff,
    )

    # 10. Operational & Hydraulic Envelope Guardrails
    if sub_osmotic_triggered:
        warnings.append(
            SimulationWarning(
                code="SUB_OSMOTIC_STALL",
                severity="WARNING",
                message=(
                    "Local hydraulic driving pressure fell at or below osmotic pressure in one or more nodes, "
                    "resulting in zero/curtailed permeate flux."
                ),
            )
        )
    if dryout_triggered:
        warnings.append(
            SimulationWarning(
                code="HYDRAULIC_DRYOUT_LIMIT",
                severity="CRITICAL",
                message="Feed flow is critically low relative to membrane area/pressure; single-node recovery capped.",
            )
        )
    conc_per_vessel = q_c_m3_hr / skid.parallel_vessels
    if conc_per_vessel < skid.min_concentrate_per_vessel_m3_hr:
        warnings.append(
            SimulationWarning(
                code="LOW_CONCENTRATE_FLOW",
                severity="WARNING",
                message=(
                    f"Concentrate flow per vessel ({conc_per_vessel:.2f} m3/hr) is below minimum guideline "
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
        total_dp_bar=total_dp_pa * PA_TO_BAR,
        tcf_water=tcf_w,
        tcf_salt=tcf_s,
        a_actual_lmh_bar=a_actual_lmh_bar,
        b_actual_lmh=b_actual_lmh,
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
        ion_speciation_mg_L=feed_elec.ions_mg_L,
    )


def q_b_hr(q_in_m3_s: float, q_out_m3_s: float) -> float:
    return 0.5 * (q_in_m3_s + q_out_m3_s) * M3_S_TO_M3_HR