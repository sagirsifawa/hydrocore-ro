"""
Workspace 3: Process Analytics & Sensitivity Suite.
Generates a 2x2 high-DPI Matplotlib sensitivity grid and axial element profile
styled strictly from centralized design tokens, with PNG & CSV downloads.
"""

from __future__ import annotations

import io
from dataclasses import asdict
from typing import Any, Dict, List, Optional, Tuple

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

from engines.economics import ChemicalDosingConfig, LifecycleCapexConfig, UtilityTariffConfig
from engines.models import (
    FeedWaterChemistry,
    OperatingSetpoints,
    SimulationResult,
    SkidConfiguration,
    StageSummary,
)
from engines.sweeps import (
    APP_VERSION,
    extract_axial_profile,
    sweep_feed_flow,
    sweep_feed_pressure,
    sweep_recovery_frontier,
    sweep_temperature,
)
from views.design_tokens import TOKENS, apply_matplotlib_style, style_axis


@st.cache_data(show_spinner=False)
def _cached_sweeps(
    water_dict: Dict[str, Any],
    skid_dict: Dict[str, Any],
    sp_dict: Dict[str, Any],
    util_dict: Dict[str, Any],
    chem_dict: Dict[str, Any],
    capex_dict: Optional[Dict[str, Any]] = None,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any]]:
    from engines.models import MembraneSpec

    mem = MembraneSpec(**skid_dict["membrane"])
    skid_kw = dict(skid_dict)
    skid_kw["membrane"] = mem
    skid_obj = SkidConfiguration(**skid_kw)
    water_obj = FeedWaterChemistry(**water_dict)
    sp_obj = OperatingSetpoints(**sp_dict)
    util_obj = UtilityTariffConfig(**util_dict)
    chem_obj = ChemicalDosingConfig(**chem_dict)
    capex_obj = LifecycleCapexConfig(**capex_dict) if capex_dict is not None else None

    s_p = sweep_feed_pressure(
        water_obj,
        skid_obj,
        sp_obj,
        p_min_bar=max(4.0, sp_obj.feed_pressure_bar - 8.0),
        p_max_bar=min(skid_obj.membrane.max_operating_pressure_bar, sp_obj.feed_pressure_bar + 8.0),
        n_points=11,
    )
    s_t = sweep_temperature(water_obj, skid_obj, sp_obj, 10.0, 45.0, 11)
    s_q = sweep_feed_flow(
        water_obj,
        skid_obj,
        sp_obj,
        q_min_m3_hr=max(2.0, sp_obj.feed_flow_m3_hr * 0.45),
        q_max_m3_hr=max(12.0, sp_obj.feed_flow_m3_hr * 2.0),
        n_points=11,
    )
    fr = sweep_recovery_frontier(
        water_obj,
        skid_obj,
        sp_obj,
        utility=util_obj,
        chemical=chem_obj,
        capex=capex_obj,
        rec_min_pct=40.0,
        rec_max_pct=85.0,
        n_points=11,
    )
    return s_p, s_t, s_q, {
        "points": fr.points,
        "unconstrained": fr.unconstrained_min_sec_point,
        "lsi_safe": fr.lsi_safe_optimum_point,
        "lsi_limit": fr.lsi_limit,
    }


def build_sensitivity_grid_figure(
    s_p: List[Dict[str, Any]],
    s_t: List[Dict[str, Any]],
    s_q: List[Dict[str, Any]],
    frontier: Dict[str, Any],
) -> plt.Figure:
    """Build 2x2 Matplotlib process sensitivity grid using TOKENS."""
    apply_matplotlib_style()
    t = TOKENS
    fig, axes = plt.subplots(2, 2, figsize=(13.2, 8.8), dpi=180)
    fig.subplots_adjust(hspace=0.40, wspace=0.34)

    # Plot A: Hydraulic Performance vs Feed Pressure
    ax_a = axes[0, 0]
    p_vals = [r["feed_pressure_bar"] for r in s_p]
    flux_vals = [r["average_flux_lmh"] for r in s_p]
    rej_vals = [r["salt_rejection_pct"] for r in s_p]
    l1 = ax_a.plot(p_vals, flux_vals, color=t.series_cobalt, linewidth=2.2, marker="o", markersize=4, label="Flux Jw (LMH)")
    style_axis(ax_a, "A. Hydraulic Performance Curve", "Feed Pressure (bar)", "Water Flux Jw (LMH)")
    ax_a2 = ax_a.twinx()
    l2 = ax_a2.plot(p_vals, rej_vals, color=t.series_teal, linewidth=2.0, linestyle="--", label="Salt Rejection (%)")
    ax_a2.set_ylabel("Salt Rejection (%)", color=t.series_teal)
    ax_a2.tick_params(axis="y", colors=t.series_teal)
    ax_a2.spines["top"].set_visible(False)
    lines = l1 + l2
    ax_a.legend(lines, [l.get_label() for l in lines], loc="lower right")

    # Plot B: Thermal Viscosity & Arrhenius TCF
    ax_b = axes[0, 1]
    t_vals = [r["temperature_c"] for r in s_t]
    visc_vals = [r["viscosity_mpa_s"] for r in s_t]
    tcfw_vals = [r["tcf_water"] for r in s_t]
    tcfs_vals = [r["tcf_salt"] for r in s_t]
    lb1 = ax_b.plot(t_vals, visc_vals, color=t.series_slate, linewidth=2.2, label="Viscosity (mPa*s)")
    style_axis(ax_b, "B. Thermal Viscosity & Arrhenius TCF", "Feed Temperature (deg C)", "Dynamic Viscosity (mPa*s)")
    ax_b2 = ax_b.twinx()
    lb2 = ax_b2.plot(t_vals, tcfw_vals, color=t.series_cobalt, linewidth=2.0, label="TCF Water (A)")
    lb3 = ax_b2.plot(t_vals, tcfs_vals, color=t.series_amber, linewidth=2.0, linestyle="-.", label="TCF Salt (B)")
    ax_b2.set_ylabel("Normalized TCF (25 C = 1.0)", color=t.series_cobalt)
    ax_b2.spines["top"].set_visible(False)
    b_lines = lb1 + lb2 + lb3
    ax_b.legend(b_lines, [l.get_label() for l in b_lines], loc="upper center")

    # Plot C: Cross-Flow Mass Transfer & Concentration Polarization
    ax_c = axes[1, 0]
    q_vals = [r["feed_flow_m3_hr"] for r in s_q]
    beta_vals = [r["peak_beta"] for r in s_q]
    k_vals = [r["avg_mass_transfer_k_m_s"] * 1e5 for r in s_q]
    lc1 = ax_c.plot(q_vals, beta_vals, color=t.series_crimson, linewidth=2.2, marker="s", markersize=4, label="Peak Polarization Beta")
    style_axis(ax_c, "C. Cross-Flow Polarization & Mass Transfer", "Feed Flow Rate (m3/hr)", "Peak Concentration Polarization (beta)")
    ax_c2 = ax_c.twinx()
    lc2 = ax_c2.plot(q_vals, k_vals, color=t.series_indigo, linewidth=2.0, linestyle="--", label="Mass Transfer k (1e-5 m/s)")
    ax_c2.set_ylabel("Mass Transfer k (1e-5 m/s)", color=t.series_indigo)
    ax_c2.tick_params(axis="y", colors=t.series_indigo)
    ax_c2.spines["top"].set_visible(False)
    c_lines = lc1 + lc2
    ax_c.legend(c_lines, [l.get_label() for l in c_lines], loc="upper center")

    # Plot D: Recovery Optimization Frontier
    ax_d = axes[1, 1]
    pts = frontier["points"]
    rec_vals = [r["target_recovery_pct"] for r in pts]
    sec_vals = [r["sec_kwh_m3"] for r in pts]
    lsi_vals = [r["tail_wall_lsi"] for r in pts]
    ld1 = ax_d.plot(rec_vals, sec_vals, color=t.series_cobalt, linewidth=2.2, marker="o", markersize=4, label="SEC (kWh/m3)")
    style_axis(ax_d, "D. Recovery Frontier: SEC vs. Tail-Wall LSI", "System Recovery (%)", "SEC (kWh/m3)")
    ax_d2 = ax_d.twinx()
    ld2 = ax_d2.plot(rec_vals, lsi_vals, color=t.series_amber, linewidth=2.0, linestyle="--", label="Tail-Wall LSI")
    ld3 = ax_d2.axhline(frontier["lsi_limit"], color=t.series_crimson, linewidth=1.3, linestyle=":", label=f"LSI Limit ({frontier['lsi_limit']:+.2f})")
    ax_d2.set_ylabel("Tail-Wall LSI", color=t.series_amber)
    ax_d2.spines["top"].set_visible(False)

    if frontier["unconstrained"] is not None:
        u_pt = frontier["unconstrained"]
        ax_d.scatter([u_pt["target_recovery_pct"]], [u_pt["sec_kwh_m3"]], color=t.series_indigo, s=70, zorder=5, label="Unconstrained Min SEC")
    if frontier["lsi_safe"] is not None:
        s_pt = frontier["lsi_safe"]
        ax_d.scatter([s_pt["target_recovery_pct"]], [s_pt["sec_kwh_m3"]], color=t.emerald, s=85, marker="*", zorder=6, label="LSI-Safe Optimum")

    d_lines = ld1 + ld2 + [ld3]
    ax_d.legend(d_lines, [l.get_label() for l in d_lines], loc="upper left")
    fig.text(
        0.99,
        0.006,
        f"HydroCore-RO v{APP_VERSION} | github.com/sagirsifawa/hydrocore-ro",
        ha="right",
        va="bottom",
        fontsize=7.2,
        color=t.ink_muted,
        alpha=0.85,
    )
    return fig


def build_axial_profile_figure(axial_rows: List[Dict[str, Any]]) -> plt.Figure:
    """Build 2-panel axial pressure/flux and TDS/beta profile chart."""
    apply_matplotlib_style()
    t = TOKENS
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.2, 4.0), dpi=180)
    fig.subplots_adjust(wspace=0.34)

    x_pos = [r["axial_position_m"] for r in axial_rows]
    p_vals = [r["feed_pressure_bar"] for r in axial_rows]
    jw_vals = [r["water_flux_lmh"] for r in axial_rows]
    c_b = [r["bulk_tds_mg_L"] for r in axial_rows]
    c_w = [r["wall_tds_mg_L"] for r in axial_rows]
    beta_v = [r["concentration_polarization_beta"] for r in axial_rows]

    l1 = ax1.plot(x_pos, p_vals, color=t.series_cobalt, linewidth=2.2, marker="o", markersize=4, label="Channel Pressure (bar)")
    style_axis(ax1, "Axial Pressure Decay & Water Flux", "Axial Distance (m)", "Pressure (bar)")
    ax1b = ax1.twinx()
    l2 = ax1b.plot(x_pos, jw_vals, color=t.series_teal, linewidth=2.0, linestyle="--", label="Local Flux Jw (LMH)")
    ax1b.set_ylabel("Water Flux (LMH)", color=t.series_teal)
    ax1b.spines["top"].set_visible(False)
    ax1.legend(l1 + l2, [l.get_label() for l in (l1 + l2)], loc="lower left")

    l3 = ax2.plot(x_pos, c_b, color=t.series_slate, linewidth=2.0, label="Bulk TDS (mg/L)")
    l4 = ax2.plot(x_pos, c_w, color=t.series_amber, linewidth=2.2, label="Membrane Wall TDS (mg/L)")
    style_axis(ax2, "Axial Salinity Concentration & Polarization", "Axial Distance (m)", "TDS Concentration (mg/L)")
    ax2b = ax2.twinx()
    l5 = ax2b.plot(x_pos, beta_v, color=t.series_crimson, linewidth=1.8, linestyle=":", label="Polarization Beta")
    ax2b.set_ylabel("Polarization Factor (beta)", color=t.series_crimson)
    ax2b.spines["top"].set_visible(False)
    ax2.legend(l3 + l4 + l5, [l.get_label() for l in (l3 + l4 + l5)], loc="upper left")
    fig.text(
        0.99,
        0.006,
        f"HydroCore-RO v{APP_VERSION} | github.com/sagirsifawa/hydrocore-ro",
        ha="right",
        va="bottom",
        fontsize=7.2,
        color=t.ink_muted,
        alpha=0.85,
    )
    return fig


def build_stage_breakdown_figure(stage_summaries: List[StageSummary]) -> plt.Figure:
    """Build 2-panel stage-by-stage yield/recovery and flux/dP comparison chart using TOKENS."""
    apply_matplotlib_style()
    t = TOKENS
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.2, 3.8), dpi=180)
    fig.subplots_adjust(wspace=0.34)

    labels = [f"Stage {s.stage_index}\n({s.parallel_vessels}x{s.elements_per_vessel})" for s in stage_summaries]
    x = list(range(len(stage_summaries)))
    qp_vals = [s.permeate_flow_m3_hr for s in stage_summaries]
    rec_vals = [s.stage_recovery_pct for s in stage_summaries]
    flux_vals = [s.average_flux_lmh for s in stage_summaries]
    dp_vals = [s.stage_dp_bar for s in stage_summaries]

    b1 = ax1.bar(x, qp_vals, width=0.45, color=t.series_cobalt, edgecolor=t.border_strong, label="Permeate Yield (m3/hr)")
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels)
    style_axis(ax1, "Stage Permeate Yield & Recovery", "Array Stage", "Permeate Yield (m3/hr)")
    ax1b = ax1.twinx()
    l1 = ax1b.plot(x, rec_vals, color=t.series_teal, linewidth=2.2, marker="o", label="Stage Recovery (%)")
    ax1b.set_ylabel("Stage Recovery (%)", color=t.series_teal)
    ax1b.tick_params(axis="y", colors=t.series_teal)
    ax1b.spines["top"].set_visible(False)
    ax1.legend([b1] + l1, ["Permeate Yield (m3/hr)", "Stage Recovery (%)"], loc="upper right")

    b2 = ax2.bar(x, flux_vals, width=0.45, color=t.series_teal, edgecolor=t.border_strong, label="Average Flux (LMH)")
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels)
    style_axis(ax2, "Stage Average Flux & Differential Pressure", "Array Stage", "Average Flux (LMH)")
    ax2b = ax2.twinx()
    l2 = ax2b.plot(x, dp_vals, color=t.series_amber, linewidth=2.2, marker="s", label="Stage dP (bar)")
    ax2b.set_ylabel("Stage dP (bar)", color=t.series_amber)
    ax2b.tick_params(axis="y", colors=t.series_amber)
    ax2b.spines["top"].set_visible(False)
    ax2.legend([b2] + l2, ["Average Flux (LMH)", "Stage dP (bar)"], loc="upper right")
    fig.tight_layout(rect=(0.0, 0.04, 1.0, 1.0))
    fig.text(
        0.99,
        0.006,
        f"HydroCore-RO v{APP_VERSION} | github.com/sagirsifawa/hydrocore-ro",
        ha="right",
        va="bottom",
        fontsize=7.2,
        color=t.ink_muted,
        alpha=0.85,
    )
    return fig

def _fig_to_png_bytes(fig: plt.Figure) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=300, bbox_inches="tight")
    buf.seek(0)
    return buf.getvalue()


def render_analytics_view(
    sim: SimulationResult,
    feed_water: FeedWaterChemistry,
    skid: SkidConfiguration,
    setpoints: OperatingSetpoints,
    utility: UtilityTariffConfig,
    chemical: ChemicalDosingConfig,
    capex: LifecycleCapexConfig | None = None,
) -> None:
    st.subheader("Process Sensitivity & Parametric Analytics Suite")

    s_p, s_t, s_q, frontier = _cached_sweeps(
        asdict(feed_water),
        asdict(skid),
        asdict(setpoints),
        asdict(utility),
        asdict(chemical),
        asdict(capex) if capex is not None else None,
    )

    fig_grid = build_sensitivity_grid_figure(s_p, s_t, s_q, frontier)
    png_grid = _fig_to_png_bytes(fig_grid)
    st.pyplot(fig_grid, use_container_width=True)
    plt.close(fig_grid)
    u_pt = frontier.get("unconstrained")
    s_pt = frontier.get("lsi_safe")
    m1, m2, m3 = st.columns(3)
    m1.metric(
        "Unconstrained Min SEC",
        f"{u_pt['target_recovery_pct']:.1f}% Rec" if u_pt else "N/A",
        f"{u_pt['sec_kwh_m3']:.3f} kWh/m3" if u_pt else None,
    )
    m2.metric(
        "LSI-Safe Optimum",
        f"{s_pt['target_recovery_pct']:.1f}% Rec" if s_pt else "None in Range",
        f"LSI {s_pt['tail_wall_lsi']:+.2f}" if s_pt else None,
    )
    m3.metric(
        f"Safe Optimum LCOW ({utility.currency_symbol}/m3)",
        f"{s_pt['lcow_per_m3']:,.2f}" if s_pt else "N/A",
        f"Pump SEC: {s_pt['pump_sec_kwh_m3']:.2f} kWh/m3" if s_pt else None,
    )

    c_dl1, c_dl2, c_dl3 = st.columns(3)
    c_dl1.download_button(
        "Download 2x2 Grid (300 DPI PNG)",
        data=png_grid,
        file_name="hydrocore_ro_sensitivity_grid.png",
        mime="image/png",
        use_container_width=True,
    )
    c_dl2.download_button(
        "Export Recovery Frontier (CSV)",
        data=pd.DataFrame(frontier["points"]).to_csv(index=False).encode("utf-8"),
        file_name="hydrocore_ro_recovery_frontier.csv",
        mime="text/csv",
        use_container_width=True,
    )
    c_dl3.download_button(
        "Export Pressure Sweep (CSV)",
        data=pd.DataFrame(s_p).to_csv(index=False).encode("utf-8"),
        file_name="hydrocore_ro_pressure_sweep.csv",
        mime="text/csv",
        use_container_width=True,
    )

    if len(sim.stage_summaries) > 1:
        st.divider()
        st.subheader("Stage-by-Stage Array Breakdown")
        fig_stg = build_stage_breakdown_figure(sim.stage_summaries)
        png_stg = _fig_to_png_bytes(fig_stg)
        st.pyplot(fig_stg, use_container_width=True)
        plt.close(fig_stg)

        stg_tbl = pd.DataFrame(
            [
                {
                    "Stage": f"Stage {s.stage_index}",
                    "Membrane": s.membrane_model,
                    "PV x El": f"{s.parallel_vessels} x {s.elements_per_vessel}",
                    "Inlet Flow (m3/hr)": round(s.inlet_flow_m3_hr, 2),
                    "Inlet P (bar)": round(s.inlet_pressure_bar, 2),
                    "Boost (bar)": round(s.interstage_boost_bar, 2),
                    "Permeate (m3/hr)": round(s.permeate_flow_m3_hr, 2),
                    "Stage Rec (%)": round(s.stage_recovery_pct, 1),
                    "Avg Flux (LMH)": round(s.average_flux_lmh, 1),
                    "Stage dP (bar)": round(s.stage_dp_bar, 3),
                    "Perm TDS (mg/L)": round(s.permeate_tds_mg_L, 2),
                }
                for s in sim.stage_summaries
            ]
        )
        st.dataframe(stg_tbl, use_container_width=True, hide_index=True)
        st.download_button(
            "Download Stage Breakdown (300 DPI PNG)",
            data=png_stg,
            file_name="hydrocore_ro_stage_breakdown.png",
            mime="image/png",
        )

    st.divider()
    st.subheader("Axial Element-by-Element Transport Profile")
    axial_rows = extract_axial_profile(sim)
    fig_axial = build_axial_profile_figure(axial_rows)
    png_axial = _fig_to_png_bytes(fig_axial)
    st.pyplot(fig_axial, use_container_width=True)
    plt.close(fig_axial)

    with st.expander("Inspect Discretized Axial Node Table & Export"):
        ax_df = pd.DataFrame(axial_rows)
        st.dataframe(ax_df, use_container_width=True, hide_index=True)
        a1, a2 = st.columns(2)
        a1.download_button(
            "Download Axial Chart (300 DPI PNG)",
            data=png_axial,
            file_name="hydrocore_ro_axial_profile.png",
            mime="image/png",
            use_container_width=True,
        )
        a2.download_button(
            "Export Axial Nodes (CSV)",
            data=ax_df.to_csv(index=False).encode("utf-8"),
            file_name="hydrocore_ro_axial_nodes.csv",
            mime="text/csv",
            use_container_width=True,
        )
