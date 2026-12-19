"""
Workspace 2: Constrained Multi-Variable Optimization & Candidate Skid Advisory.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from html import escape

import pandas as pd
import streamlit as st

from engines.economics import ChemicalDosingConfig, LifecycleCapexConfig, UtilityTariffConfig
from engines.models import FeedWaterChemistry, OperatingSetpoints, SkidConfiguration
from engines.optimization import (
    OptimizationConstraints,
    OptimizationResult,
    compare_skid_configurations,
    optimize_operating_point,
)
from engines.presets import SKID_LIBRARY
from engines.sweeps import build_export_provenance, serialize_optimization_summary


def render_optimization_view(
    feed_water: FeedWaterChemistry,
    skid: SkidConfiguration,
    setpoints: OperatingSetpoints,
    utility: UtilityTariffConfig,
    chemical: ChemicalDosingConfig,
    on_apply_setpoints: callable,
    capex: LifecycleCapexConfig | None = None,
    on_enable_antiscalant: callable | None = None,
) -> None:
    st.subheader("Constrained Multi-Variable Process Optimizer")
    st.caption(
        "Simultaneously optimizes Feed Pressure and Feed Flow Rate subject to yield, permeate TDS, "
        "concentrate velocity, polarization, flux, and CaCO3 LSI constraints."
    )

    obj_labels = {
        "Minimize Specific Energy (SEC, kWh/m3)": "min_sec",
        "Minimize Unit OPEX Water Cost": "min_unit_cost",
        "Minimize Lifecycle Cost (LCOW)": "min_lcow",
        "Balanced Multi-Objective (Energy + Cost + Purity + Safety)": "balanced_multi",
    }

    c1, c2, c3 = st.columns(3)
    with c1:
        obj_choice = st.selectbox("Optimization Objective", list(obj_labels.keys()), key="opt_obj_select")
        min_qp = st.number_input(
            "Min Permeate Yield Target (m3/hr)",
            min_value=0.2,
            max_value=200.0,
            value=round(max(0.5, min(setpoints.feed_flow_m3_hr * 0.55, 4.2)), 2),
            step=0.1,
            key="opt_min_qp",
        )
        max_cp = st.number_input(
            "Max Permeate TDS Ceiling (mg/L)",
            min_value=1.0,
            max_value=2000.0,
            value=25.0 if feed_water.tds_mg_L < 1000.0 else 100.0,
            step=5.0,
            key="opt_max_cp",
        )
    with c2:
        p_min_b = st.number_input("Min Feed Pressure Bound (bar)", min_value=2.0, max_value=38.0, value=8.0, step=0.5, key="opt_pmin")
        p_max_b = st.number_input(
            "Max Feed Pressure Bound (bar)",
            min_value=4.0,
            max_value=41.0,
            value=float(min(41.0, max(skid.pump_max_pressure_bar, setpoints.feed_pressure_bar + 2.0))),
            step=0.5,
            key="opt_pmax",
        )
        max_flux = st.number_input("Max Element Flux Limit (LMH)", min_value=10.0, max_value=60.0, value=45.0, step=1.0, key="opt_flux")
    with c3:
        lsi_override = st.checkbox("Override Antiscalant LSI Ceiling", value=False, key="opt_lsi_ovr")
        max_lsi = (
            st.number_input("Custom Max Tail-Wall LSI", min_value=-2.0, max_value=2.5, value=float(chemical.effective_lsi_limit), step=0.1, key="opt_lsi_val")
            if lsi_override
            else chemical.effective_lsi_limit
        )
        min_conc_pv = st.number_input(
            "Min Concentrate Flow / Vessel (m3/hr)",
            min_value=0.3,
            max_value=10.0,
            value=float(skid.min_concentrate_per_vessel_m3_hr),
            step=0.1,
            key="opt_conc_pv",
        )
        st.info(f"Active LSI Safety Ceiling: **{max_lsi:+.2f}** ({'Antiscalant ON' if chemical.antiscalant_enabled else 'Untreated'})")

    if obj_labels[obj_choice] == "balanced_multi":
        w1, w2, w3, w4 = st.columns(4)
        w_sec = w1.slider("Weight: SEC", 0.0, 1.0, 0.40, 0.05, key="opt_w_sec")
        w_cost = w2.slider("Weight: Unit Cost", 0.0, 1.0, 0.30, 0.05, key="opt_w_cost")
        w_pur = w3.slider("Weight: Purity", 0.0, 1.0, 0.15, 0.05, key="opt_w_pur")
        w_saf = w4.slider("Weight: Safety", 0.0, 1.0, 0.15, 0.05, key="opt_w_saf")
    else:
        w_sec, w_cost, w_pur, w_saf = 0.40, 0.30, 0.15, 0.15
    
    if len(skid.stages) > 1:
        b_c1, b_c2, b_c3 = st.columns(3)
        opt_boost_on = b_c1.checkbox(
            "Optimize Stage-2 Interstage Booster Pressure",
            value=False,
            key="opt_boost_on",
        )
        opt_boost_min = b_c2.number_input("Min Boost (bar)", 0.0, 12.0, 0.0, 0.5, disabled=not opt_boost_on, key="opt_boost_min")
        opt_boost_max = b_c3.number_input("Max Boost (bar)", 0.5, 15.0, 6.0, 0.5, disabled=not opt_boost_on, key="opt_boost_max")
    else:
        opt_boost_on, opt_boost_min, opt_boost_max = False, 0.0, 6.0

    with st.expander("Advanced Multi-Mineral Scaling Caps (Optional)", expanded=False):
        m_c1, m_c2, m_c3, m_c4 = st.columns(4)
        cap_gyp = m_c1.number_input("Max Gypsum % Sat (0 = off)", 0.0, 500.0, 0.0, 10.0, key="opt_cap_gyp")
        cap_sio2 = m_c2.number_input("Max Silica % Sat (0 = off)", 0.0, 500.0, 0.0, 10.0, key="opt_cap_sio2")
        cap_bar = m_c3.number_input("Max Barite % Sat (0 = off)", 0.0, 2000.0, 0.0, 25.0, key="opt_cap_bar")
        cap_cel = m_c4.number_input("Max Celestite % Sat (0 = off)", 0.0, 500.0, 0.0, 10.0, key="opt_cap_cel")

    constraints = OptimizationConstraints(
        min_permeate_flow_m3_hr=float(min_qp),
        max_permeate_tds_mg_L=float(max_cp),
        max_lsi=float(max_lsi),
        min_concentrate_per_vessel_m3_hr=float(min_conc_pv),
        max_flux_lmh=float(max_flux),
        min_pressure_bar=float(p_min_b),
        max_pressure_bar=float(max(p_max_b, p_min_b + 0.5)),
        weight_sec=float(w_sec),
        weight_cost=float(w_cost),
        weight_purity=float(w_pur),
        weight_safety=float(w_saf),
        optimize_interstage_boost=bool(opt_boost_on),
        min_interstage_boost_bar=float(opt_boost_min),
        max_interstage_boost_bar=float(max(opt_boost_max, opt_boost_min + 0.5)),
        max_gypsum_pct_saturation=float(cap_gyp) if cap_gyp > 0.0 else None,
        max_silica_pct_saturation=float(cap_sio2) if cap_sio2 > 0.0 else None,
        max_barite_pct_saturation=float(cap_bar) if cap_bar > 0.0 else None,
        max_celestite_pct_saturation=float(cap_cel) if cap_cel > 0.0 else None,
    )

    opt_fingerprint = json.dumps(
        {
            "water": asdict(feed_water),
            "skid": asdict(skid),
            "setpoints": asdict(setpoints),
            "utility": asdict(utility),
            "chemical": asdict(chemical),
            "capex": asdict(capex) if capex is not None else None,
            "constraints": asdict(constraints),
            "objective": obj_labels[obj_choice],
        },
        sort_keys=True,
    )

    run_btn = st.button("Run Constrained Optimization", type="primary", key="opt_run_btn")
    if run_btn or "last_opt_result" not in st.session_state:
        with st.spinner("Solving constrained multi-variable optimization..."):
            st.session_state["last_opt_result"] = optimize_operating_point(
                feed_water=feed_water,
                skid=skid,
                baseline_setpoints=setpoints,
                constraints=constraints,
                utility=utility,
                chemical=chemical,
                objective=obj_labels[obj_choice],
                capex=capex,
            )
            st.session_state["last_opt_fingerprint"] = opt_fingerprint

    is_stale = st.session_state.get("last_opt_fingerprint") != opt_fingerprint
    if is_stale:
        st.markdown(
            '<div class="hc-banner hc-banner-warn"><strong>Inputs or constraints changed:</strong> Previous optimization results are hidden to prevent stale decisions. Click <b>Run Constrained Optimization</b> to solve for the active configuration.</div>',
            unsafe_allow_html=True,
        )
        return

    opt: OptimizationResult = st.session_state["last_opt_result"]

    if opt.feasible:
        st.markdown(
            f'<div class="hc-banner hc-banner-ok"><strong>Feasible Optimum Converged ({opt.evaluations_count} solver evaluations):</strong> {escape(opt.guidance)}</div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f'<div class="hc-banner hc-banner-crit"><strong>Infeasible Target Envelope:</strong> {escape(opt.guidance)}</div>',
            unsafe_allow_html=True,
        )
        if (
            not chemical.antiscalant_enabled
            and opt.optimal_result.tail_wall_lsi.lsi > 0.0
            and on_enable_antiscalant is not None
        ):
            if st.button("Enable Antiscalant Dosing & Re-Solve", key="opt_enable_anti_btn"):
                on_enable_antiscalant()

    cert_txt = "SLSQP Converged" if opt.optimizer_success else f"Solver Notice: {opt.optimizer_message}"
    boost_str = f" | Stage-2 Boost: {opt.optimal_interstage_boost_bar:.2f} bar" if len(skid.stages) > 1 else ""
    st.caption(f"**Solver Certification:** {cert_txt} | Runtime: {opt.elapsed_ms:.0f} ms{boost_str}")

    # Baseline vs Optimal Deltas (neutral for setpoints, inverse green-on-reduction for SEC & Cost)
    sec_delta = 0.0 if abs(opt.sec_reduction_pct) < 0.05 else -opt.sec_reduction_pct
    cost_delta = 0.0 if abs(opt.unit_cost_reduction_pct) < 0.05 else -opt.unit_cost_reduction_pct

    d1, d2, d3, d4 = st.columns(4)
    d1.metric(
        "Optimal Feed Pressure",
        f"{opt.optimal_setpoints.feed_pressure_bar:.2f} bar",
        f"{opt.optimal_setpoints.feed_pressure_bar - opt.baseline_result.feed_stream.pressure_bar:+.2f} bar",
        delta_color="off",
    )
    d2.metric(
        "Optimal Feed Flow",
        f"{opt.optimal_setpoints.feed_flow_m3_hr:.2f} m3/hr",
        f"{opt.optimal_setpoints.feed_flow_m3_hr - opt.baseline_result.feed_stream.flow_m3_hr:+.2f} m3/hr",
        delta_color="off",
    )
    d3.metric(
        "Specific Energy (SEC)",
        f"{opt.optimal_result.sec_kwh_m3:.3f} kWh/m3",
        f"{sec_delta:+.1f}%",
        delta_color="inverse",
    )
    d4.metric(
        "Unit Water Cost",
        f"{opt.optimal_economics.currency_symbol} {opt.optimal_economics.total_unit_cost_per_m3:,.2f}/m3",
        f"{cost_delta:+.1f}%",
        delta_color="inverse",
    )

    comp_df = pd.DataFrame(
        {
            "Metric": [
                "Feed Pressure (bar)",
                "Feed Flow (m3/hr)",
                "Stage-2 Interstage Boost (bar)",
                "Permeate Yield (m3/hr)",
                "System Recovery (%)",
                "Permeate TDS (mg/L)",
                "Pump-Only SEC (kWh/m3)",
                "Total Plant SEC (kWh/m3)",
                f"Unit OPEX Cost ({opt.optimal_economics.currency_symbol}/m3)",
                f"Lifecycle Cost LCOW ({opt.optimal_economics.currency_symbol}/m3)",
                "Tail-Wall LSI",
                "Annual VFD Energy Savings (kWh/yr)",
                f"Annual VFD Cost Savings ({opt.optimal_economics.currency_symbol}/yr)",
            ],
            "Current Baseline": [
                round(opt.baseline_result.feed_stream.pressure_bar, 2),
                round(opt.baseline_result.feed_stream.flow_m3_hr, 2),
                round(skid.stages[1].interstage_boost_bar if len(skid.stages) > 1 else 0.0, 2),
                round(opt.baseline_result.permeate_stream.flow_m3_hr, 3),
                round(opt.baseline_result.recovery_pct, 1),
                round(opt.baseline_result.permeate_stream.tds_mg_L, 2),
                round(opt.baseline_economics.pump_sec_kwh_m3, 3),
                round(opt.baseline_economics.total_plant_sec_kwh_m3, 3),
                round(opt.baseline_economics.total_unit_cost_per_m3, 2),
                round(opt.baseline_economics.lcow_per_m3, 2),
                round(opt.baseline_result.tail_wall_lsi.lsi, 2),
                round(opt.baseline_economics.annual_vfd_kwh_savings, 0),
                round(opt.baseline_economics.annual_vfd_cost_savings, 0),
            ],
            "Optimized Operating Point": [
                round(opt.optimal_setpoints.feed_pressure_bar, 2),
                round(opt.optimal_setpoints.feed_flow_m3_hr, 2),
                round(opt.optimal_interstage_boost_bar, 2),
                round(opt.optimal_result.permeate_stream.flow_m3_hr, 3),
                round(opt.optimal_result.recovery_pct, 1),
                round(opt.optimal_result.permeate_stream.tds_mg_L, 2),
                round(opt.optimal_economics.pump_sec_kwh_m3, 3),
                round(opt.optimal_economics.total_plant_sec_kwh_m3, 3),
                round(opt.optimal_economics.total_unit_cost_per_m3, 2),
                round(opt.optimal_economics.lcow_per_m3, 2),
                round(opt.optimal_result.tail_wall_lsi.lsi, 2),
                round(opt.optimal_economics.annual_vfd_kwh_savings, 0),
                round(opt.optimal_economics.annual_vfd_cost_savings, 0),
            ],
        }
    )
    st.dataframe(comp_df, use_container_width=True, hide_index=True)

    b1, b2, b3 = st.columns([1.4, 1, 1])
    with b1:
        if st.button("Apply Optimal Setpoints to Simulator", disabled=not opt.feasible, use_container_width=True, key="opt_apply_btn"):
            on_apply_setpoints(
                opt.optimal_setpoints.feed_pressure_bar,
                opt.optimal_setpoints.feed_flow_m3_hr,
                opt.optimal_interstage_boost_bar if opt_boost_on else None,
                opt.optimal_skid if opt_boost_on else None,
            )
    with b2:
        opt_flat = serialize_optimization_summary(opt)
        st.download_button(
            "Export Report (CSV)",
            data=pd.DataFrame([opt_flat]).to_csv(index=False).encode("utf-8"),
            file_name="hydrocore_ro_optimization.csv",
            mime="text/csv",
            use_container_width=True,
        )
    with b3:
        st.download_button(
            "Export Report (JSON)",
            data=json.dumps({"provenance": build_export_provenance(), **opt_flat}, indent=2).encode("utf-8"),
            file_name="hydrocore_ro_optimization.json",
            mime="application/json",
            use_container_width=True,
        )

    if opt.active_constraints:
        st.caption("**Active / Binding Constraints:** " + " | ".join(opt.active_constraints))

    # Candidate Skid Comparison Advisory
    st.divider()
    st.subheader("Candidate Skid & Membrane Configuration Ranking")
    if st.button("Compare Candidate Skids Under Current Targets", key="opt_skid_cmp_btn"):
        candidates = dict(SKID_LIBRARY)
        if skid not in SKID_LIBRARY.values():
            candidates[f"Current Active Skid ({skid.skid_name})"] = skid
        with st.spinner("Evaluating candidate skid architectures..."):
            st.session_state["last_skid_ranking"] = compare_skid_configurations(
                feed_water=feed_water,
                candidate_skids=candidates,
                baseline_setpoints=setpoints,
                constraints=constraints,
                utility=utility,
                chemical=chemical,
                objective=obj_labels[obj_choice],
                capex=capex,
            )
            st.session_state["last_skid_rank_fp"] = opt_fingerprint

    if (
        "last_skid_ranking" in st.session_state
        and st.session_state.get("last_skid_rank_fp") == opt_fingerprint
    ):
        ranked = st.session_state["last_skid_ranking"]
        rank_df = pd.DataFrame(
            [
                {
                    "Skid Configuration": r.skid_name,
                    "Feasible": "YES" if r.feasible else "NO",
                    "Opt. Pressure (bar)": round(r.optimal_pressure_bar, 2),
                    "Opt. Feed Flow (m3/hr)": round(r.optimal_feed_flow_m3_hr, 2),
                    "Yield (m3/hr)": round(r.permeate_flow_m3_hr, 2),
                    "Recovery (%)": round(r.recovery_pct, 1),
                    "Permeate TDS (mg/L)": round(r.permeate_tds_mg_L, 2),
                    "SEC (kWh/m3)": round(r.sec_kwh_m3, 3),
                    f"Unit Cost ({utility.currency_symbol}/m3)": round(r.unit_cost_per_m3, 2),
                    "Tail LSI": round(r.tail_wall_lsi, 2),
                    f"LCOW ({utility.currency_symbol}/m3)": round(r.lcow_per_m3, 2),
                    "Solver": "OK" if r.optimizer_success else "Notice",
                }
                for r in ranked
            ]
        )
        st.dataframe(rank_df, use_container_width=True, hide_index=True)
