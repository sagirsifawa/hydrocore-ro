"""
Workspace 4: Scaling Safety Interlocks, Zero-Friction Auto-Calibration,
and ASTM D4516 Membrane Health & CIP Maintenance Diagnostics.
"""

from __future__ import annotations

import math
from html import escape
from typing import List

import matplotlib.pyplot as plt
from scipy.optimize import brentq
import pandas as pd
import streamlit as st

from engines.calibration import (
    AutoCalibrationResult,
    PlantMeasurementRecord,
    auto_calibrate_plant,
    run_membrane_diagnostics,
)
from engines.economics import ChemicalDosingConfig
from engines.fluid_mechanics import simulate_ro_skid
from engines.models import FeedWaterChemistry, OperatingSetpoints, SimulationResult, SkidConfiguration
from views.design_tokens import TOKENS, apply_matplotlib_style, clean_html_block, style_axis


def build_lsi_spectrum_figure(sim: SimulationResult, lsi_limit: float) -> plt.Figure:
    """Visualize Feed, Concentrate, and Trailing-Wall LSI against safety ceilings."""
    apply_matplotlib_style()
    t = TOKENS
    fig, ax = plt.subplots(figsize=(9.5, 3.0), dpi=170)

    labels = ["Feed Bulk", "Concentrate Outlet", "Trailing Membrane Wall"]
    vals = [sim.feed_lsi.lsi, sim.concentrate_lsi.lsi, sim.tail_wall_lsi.lsi]
    colors = [
        t.crimson if v > lsi_limit + 0.01 else (t.amber if v > 0.0 else t.emerald)
        for v in vals
    ]
    bars = ax.barh(labels, vals, color=colors, height=0.52, edgecolor=t.border_strong)
    ax.axvline(0.0, color=t.ink_secondary, linewidth=1.3, linestyle="--", label="Untreated Limit (0.00)")
    ax.axvline(1.5, color=t.series_crimson, linewidth=1.3, linestyle=":", label="Antiscalant Ceiling (+1.50)")
    if abs(lsi_limit - 0.0) > 0.05 and abs(lsi_limit - 1.5) > 0.05:
        ax.axvline(lsi_limit, color=t.series_cobalt, linewidth=1.4, label=f"Active Limit ({lsi_limit:+.2f})")

    for bar, v in zip(bars, vals):
        offset = 0.05 if v >= 0 else -0.05
        ha = "left" if v >= 0 else "right"
        ax.text(v + offset, bar.get_y() + bar.get_height() / 2.0, f"{v:+.2f}", va="center", ha=ha, fontsize=9, fontweight="bold", color=t.ink_primary)

    x_min = min(-1.5, min(vals) - 0.45)
    x_max = max(2.0, max(vals) + 0.45)
    ax.set_xlim(x_min, x_max)
    style_axis(ax, "CaCO3 Langelier Saturation Index (LSI) Spectrum", "LSI (pH_actual - pH_s)", "")
    ax.legend(loc="lower right")
    fig.tight_layout()
    return fig

def _solve_yield_matched_clean_baseline(
    sim: SimulationResult,
    feed_water: FeedWaterChemistry,
    skid: SkidConfiguration,
    setpoints: OperatingSetpoints,
) -> tuple[OperatingSetpoints, SimulationResult]:
    """
    Solve clean commissioning reference (FF=1.0, SPF=1.0) at the operating pressure
    producing equivalent permeate flow, eliminating artificial recovery inflation.
    """
    target_qp = sim.permeate_stream.flow_m3_hr
    if target_qp <= 1e-4:
        clean_sp = OperatingSetpoints(
            feed_pressure_bar=setpoints.feed_pressure_bar,
            feed_flow_m3_hr=setpoints.feed_flow_m3_hr,
            permeate_pressure_bar=setpoints.permeate_pressure_bar,
            fouling_factor=1.0,
            sub_nodes_per_element=setpoints.sub_nodes_per_element,
            salt_passage_factor=1.0,
        )
        return clean_sp, simulate_ro_skid(feed_water, skid, clean_sp)

    p_lo = max(0.5, sim.feed_stream.osmotic_pressure_bar + setpoints.permeate_pressure_bar + 0.05)
    p_hi = min(skid.membrane.max_operating_pressure_bar, max(setpoints.feed_pressure_bar + 2.0, 35.0))

    def _qp_diff(p_bar: float) -> float:
        sp_try = OperatingSetpoints(
            feed_pressure_bar=float(p_bar),
            feed_flow_m3_hr=setpoints.feed_flow_m3_hr,
            permeate_pressure_bar=setpoints.permeate_pressure_bar,
            fouling_factor=1.0,
            sub_nodes_per_element=setpoints.sub_nodes_per_element,
            salt_passage_factor=1.0,
        )
        return simulate_ro_skid(feed_water, skid, sp_try).permeate_stream.flow_m3_hr - target_qp

    f_lo = _qp_diff(p_lo)
    f_hi = _qp_diff(p_hi)
    if f_lo <= 0.0 <= f_hi:
        p_clean = float(brentq(_qp_diff, p_lo, p_hi, xtol=1e-4, maxiter=50))
    elif f_lo > 0.0:
        p_clean = p_lo
    else:
        p_clean = setpoints.feed_pressure_bar

    clean_sp = OperatingSetpoints(
        feed_pressure_bar=p_clean,
        feed_flow_m3_hr=setpoints.feed_flow_m3_hr,
        permeate_pressure_bar=setpoints.permeate_pressure_bar,
        fouling_factor=1.0,
        sub_nodes_per_element=setpoints.sub_nodes_per_element,
        salt_passage_factor=1.0,
    )
    return clean_sp, simulate_ro_skid(feed_water, skid, clean_sp)


def _diag_card(label: str, value: str, sub: str, pill_cls: str = "") -> str:
    t = TOKENS
    val_html = (
        f'<span class="hc-pill {pill_cls}" style="font-size:0.86rem;white-space:normal;line-height:1.35;">{escape(value)}</span>'
        if pill_cls
        else f'<div class="hc-kpi-value" style="font-size:1.25rem;">{escape(value)}</div>'
    )
    return (
        f'<div class="hc-card">'
        f'<div class="hc-kpi-label">{escape(label)}</div>'
        f'<div style="margin:4px 0 6px 0;">{val_html}</div>'
        f'<div class="hc-kpi-sub" style="color:{t.ink_secondary};">{escape(sub)}</div>'
        f"</div>"
    )

def render_diagnostics_view(
    sim: SimulationResult,
    feed_water: FeedWaterChemistry,
    skid: SkidConfiguration,
    setpoints: OperatingSetpoints,
    chemical: ChemicalDosingConfig,
    on_sync_calibrated: callable,
) -> None:
    lsi_lim = chemical.effective_lsi_limit

    # Critical Scaling & Hydraulic Safety Interlock Banner
    low_conc = any(w.code == "LOW_CONCENTRATE_FLOW" for w in sim.warnings)
    dryout = any(w.code == "HYDRAULIC_DRYOUT_LIMIT" for w in sim.warnings)
    if sim.tail_wall_lsi.lsi > lsi_lim or dryout:
        st.markdown(
            f'<div class="hc-banner hc-banner-crit"><strong>CRITICAL SCALING / HYDRAULIC SAFETY INTERLOCK:</strong> '
            f'Trailing membrane LSI is <b>{sim.tail_wall_lsi.lsi:+.2f}</b> (ceiling <b>{lsi_lim:+.2f}</b>). '
            f'Immediate remedies: reduce system recovery by increasing concentrate reject flow, enable/increase antiscalant dosing, or schedule an Acid CIP.</div>',
            unsafe_allow_html=True,
        )
    elif low_conc or sim.tail_wall_lsi.lsi > 0.0:
        st.markdown(
            f'<div class="hc-banner hc-banner-warn"><strong>SCALING / POLARIZATION WATCH:</strong> '
            f'Tail-Wall LSI = <b>{sim.tail_wall_lsi.lsi:+.2f}</b> ({escape(sim.tail_wall_lsi.classification)}). Monitor brine velocity and antiscalant residual.</div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f'<div class="hc-banner hc-banner-ok"><strong>THERMODYNAMIC SCALING SAFE:</strong> '
            f'Tail-Wall LSI = <b>{sim.tail_wall_lsi.lsi:+.2f}</b> is safely within ceiling <b>{lsi_lim:+.2f}</b>.</div>',
            unsafe_allow_html=True,
        )

    # LSI Spectrum Plot & Details
    fig_lsi = build_lsi_spectrum_figure(sim, lsi_lim)
    st.pyplot(fig_lsi, use_container_width=True)
    plt.close(fig_lsi)

    lsi_df = pd.DataFrame(
        [
            {
                "Location": s.location,
                "pH Actual": round(s.ph_actual, 2),
                "pH Saturation (pHs)": round(s.ph_saturation, 2),
                "LSI": round(s.lsi, 2),
                "Margin to Saturation": round(s.margin_to_saturation, 2),
                "Ca (mg/L CaCO3)": round(s.calcium_mg_L_caco3, 1),
                "Alk (mg/L CaCO3)": round(s.alkalinity_mg_L_caco3, 1),
                "Classification": s.classification,
            }
            for s in (sim.feed_lsi, sim.concentrate_lsi, sim.tail_wall_lsi)
        ]
    )
    st.dataframe(lsi_df, use_container_width=True, hide_index=True)

    # ASTM D4516 Membrane Health & CIP Diagnostics
    st.divider()
    st.subheader("ASTM D4516 Membrane Health & CIP Diagnostics")
    clean_sp, clean_res = _solve_yield_matched_clean_baseline(sim, feed_water, skid, setpoints)
    diag = run_membrane_diagnostics(sim, clean_res, setpoints, clean_sp)

    status_pill = (
        "hc-pill-crit"
        if diag.health_status == "Urgent Integrity Check"
        else (
            "hc-pill-warn"
            if diag.health_status in ("CIP Recommended", "Watch")
            else "hc-pill-ok"
        )
    )
    diag_cards = [
        _diag_card(
            "Diagnostic Status",
            diag.health_status,
            f"Clean Ref: {clean_sp.feed_pressure_bar:.2f} bar",
            pill_cls=status_pill,
        ),
        _diag_card(
            "Norm. Productivity Loss",
            f"{diag.normalized_productivity_loss_pct:.1f}%",
            "ASTM D4516 NPF decline",
        ),
        _diag_card(
            "Norm. Salt Passage Shift",
            f"{diag.normalized_salt_passage_shift_pct:+.1f}%",
            "Log-mean NSP shift",
        ),
        _diag_card(
            "Norm. dP Rise",
            f"{diag.normalized_dp_rise_pct:+.1f}%",
            "Flow/viscosity normalized",
        ),
    ]
    st.markdown(
        clean_html_block(f'<div class="hc-grid-host"><div class="hc-diag-grid">{"".join(diag_cards)}</div></div>'),
        unsafe_allow_html=True,
    )

    for mech, act in zip(diag.likely_mechanisms, diag.recommended_actions):
        st.info(f"**{mech}:** {act}")
    if len(diag.recommended_actions) > len(diag.likely_mechanisms):
        for extra in diag.recommended_actions[len(diag.likely_mechanisms):]:
            st.info(extra)

    # Zero-Friction Auto-Calibration Workspace
    st.divider()
    st.subheader("Zero-Friction Plant Auto-Calibration (Infer FF & SPF)")
    st.caption(
        "Enter one or more floor gauge snapshots (or load uploaded Historian CSV rows) to infer effective "
        "Fouling Factor (FF) and Salt Passage Factor (SPF)."
    )

    hist_rows = st.session_state.get("historian_rows", [])
    src_options = ["Manual Snapshot Table"] + (["Uploaded Plant Historian CSV"] if hist_rows else [])
    cal_src = st.radio("Calibration Data Source", src_options, horizontal=True, key="cal_src_radio")

    records: List[PlantMeasurementRecord] = []
    if cal_src == "Uploaded Plant Historian CSV" and hist_rows:
        st.success(f"Using {len(hist_rows)} validated rows from uploaded Plant Historian CSV.")
        records = [r.to_measurement_record() for r in hist_rows]
    else:
        default_df = pd.DataFrame(
            [
                {
                    "feed_pressure_bar": float(setpoints.feed_pressure_bar),
                    "feed_flow_m3_hr": float(setpoints.feed_flow_m3_hr),
                    "permeate_flow_m3_hr": round(sim.permeate_stream.flow_m3_hr, 2),
                    "feed_tds_mg_L": float(feed_water.tds_mg_L),
                    "permeate_tds_mg_L": round(sim.permeate_stream.tds_mg_L, 2),
                    "temperature_c": float(feed_water.temperature_c),
                }
            ]
        )
        edited_df = st.data_editor(default_df, num_rows="dynamic", use_container_width=True, key="cal_editor")
        for _, row in edited_df.iterrows():
            try:
                p_f_val = float(row["feed_pressure_bar"])
                q_f_val = float(row["feed_flow_m3_hr"])
                q_p_val = float(row["permeate_flow_m3_hr"])
                c_f_val = float(row["feed_tds_mg_L"])
                c_p_val = float(row["permeate_tds_mg_L"])
                t_c_val = float(row["temperature_c"])
                if not all(math.isfinite(v) for v in (p_f_val, q_f_val, q_p_val, c_f_val, c_p_val, t_c_val)):
                    continue
                records.append(
                    PlantMeasurementRecord(
                        feed_pressure_bar=p_f_val,
                        feed_flow_m3_hr=q_f_val,
                        permeate_flow_m3_hr=q_p_val,
                        feed_tds_mg_L=c_f_val,
                        permeate_tds_mg_L=c_p_val,
                        temperature_c=t_c_val,
                        permeate_pressure_bar=setpoints.permeate_pressure_bar,
                        ph=feed_water.ph,
                        calcium_hardness_mg_L_caco3=feed_water.calcium_hardness_mg_L_caco3,
                        alkalinity_mg_L_caco3=feed_water.alkalinity_mg_L_caco3,
                    )
                )
            except (ValueError, TypeError, KeyError):
                continue

    if st.button("Run Auto-Calibration Solver", type="primary", key="cal_run_btn"):
        if not records:
            st.error("Please provide at least one valid measurement row.")
        else:
            try:
                with st.spinner("Fitting FF and SPF via bounded nonlinear least-squares..."):
                    cal_res = auto_calibrate_plant(records, skid, setpoints.sub_nodes_per_element)
                st.session_state["last_cal_result"] = (records, cal_res)
            except ValueError as exc:
                st.error(f"Calibration input validation failed: {exc}")

    if "last_cal_result" in st.session_state:
        cal_recs, cal_res = st.session_state["last_cal_result"]
        assert isinstance(cal_res, AutoCalibrationResult)
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Fitted Fouling Factor (FF)", f"{cal_res.fitted_fouling_factor:.4f}")
        c2.metric("Fitted Salt Passage (SPF)", f"{cal_res.fitted_salt_passage_factor:.4f}")
        c3.metric("Yield Fit Error (MAPE)", f"{cal_res.qp_mape_pct:.2f}%", f"RMSE {cal_res.qp_rmse_m3_hr:.3f} m3/hr")
        c4.metric("Permeate TDS Error (MAPE)", f"{cal_res.cp_mape_pct:.2f}%", f"RMSE {cal_res.cp_rmse_mg_L:.2f} mg/L")

        for w in cal_res.warnings:
            st.warning(w)

        parity_df = pd.DataFrame(
            [
                {
                    "Point": i + 1,
                    "Obs Qp (m3/hr)": round(r.permeate_flow_m3_hr, 3),
                    "Pred Qp (m3/hr)": round(pred.permeate_stream.flow_m3_hr, 3),
                    "Obs Cp (mg/L)": round(r.permeate_tds_mg_L, 2),
                    "Pred Cp (mg/L)": round(pred.permeate_stream.tds_mg_L, 2),
                }
                for i, (r, pred) in enumerate(zip(cal_recs, cal_res.predicted_results))
            ]
        )
        st.dataframe(parity_df, use_container_width=True, hide_index=True)

        if st.button("Sync Calibrated FF & SPF to Simulator", key="cal_sync_btn"):
            on_sync_calibrated(cal_res.fitted_fouling_factor, cal_res.fitted_salt_passage_factor)
