"""
Workspace 1: Executive Dispatch, Dynamic Vector PFD, KPI Cards,
HYSYS-Style Stream Matrix, Conservation Closure, and System Alerts.
"""

from __future__ import annotations

import json
from html import escape
from typing import Dict

import numpy as np
import pandas as pd
import streamlit as st

from engines.economics import ChemicalDosingConfig, EconomicSummary, UtilityTariffConfig
from engines.models import SimulationResult, SkidConfiguration
from engines.presets import WATER_PRESETS
from engines.sweeps import (
    build_export_provenance,
    serialize_economic_summary,
    serialize_simulation_summary,
)
from engines.thermodynamics import (
    compute_dynamic_viscosity,
    compute_osmotic_pressure_bar,
    compute_water_density,
    speciate_feed_water,
)
from views.design_tokens import TOKENS, clean_html_block
from views.pfd_schematic import render_pfd_svg


def _kpi_card(label: str, value: str, sub: str) -> str:
    t = TOKENS
    return (
        f'<div class="hc-card">'
        f'<div class="hc-kpi-label">{escape(label)}</div>'
        f'<div class="hc-kpi-value">{escape(value)}</div>'
        f'<div class="hc-kpi-sub" style="color:{t.ink_secondary};">{escape(sub)}</div>'
        f"</div>"
    )


def render_dashboard_view(
    sim: SimulationResult,
    econ: EconomicSummary,
    skid: SkidConfiguration,
    utility: UtilityTariffConfig,
    chemical: ChemicalDosingConfig,
    on_apply_scenario: callable,
) -> None:
    t = TOKENS

    # Zero-Truncation Quick Scenario Preset Switcher
    preset_names = list(WATER_PRESETS.keys())
    active_preset = st.session_state.get("cfg_water_preset", preset_names[0])
    preset_idx = preset_names.index(active_preset) if active_preset in preset_names else 0
    ps_col1, ps_col2 = st.columns([3.0, 1.2])
    chosen_preset = ps_col1.selectbox(
        "Quick Scenario Preset",
        preset_names,
        index=preset_idx,
        key="dash_preset_select",
        label_visibility="collapsed",
    )
    if ps_col2.button("Load Scenario Preset", key="dash_preset_load_btn", use_container_width=True):
        on_apply_scenario(chosen_preset, WATER_PRESETS[chosen_preset])

    # Dynamic SVG PFD (synchronized with active pump mode)
    st.markdown(render_pfd_svg(sim, skid, utility, chemical, econ=econ), unsafe_allow_html=True)

    # Key Performance Metric Cards
    avg_ndp = float(np.mean([n.net_driving_pressure_bar for n in sim.nodes])) if sim.nodes else 0.0
    active_pump_kw = econ.vfd_pump_power_kw if utility.vfd_enabled else econ.fixed_speed_pump_power_kw
    active_pump_sec = (
        active_pump_kw / sim.permeate_stream.flow_m3_hr
        if sim.permeate_stream.flow_m3_hr > 1e-6
        else 0.0
    )
    pump_sec = econ.pump_sec_kwh_m3 if econ.pump_sec_kwh_m3 > 0.0 else active_pump_sec
    plant_sec = econ.total_plant_sec_kwh_m3 if econ.total_plant_sec_kwh_m3 > 0.0 else active_pump_sec
    sec_sub = (
        f"Plant Total: {plant_sec:.2f} kWh/m3 | {econ.active_total_power_kw:.2f} kW"
        if utility.vfd_enabled
        else f"Plant Total: {plant_sec:.2f} kWh/m3 (+{econ.throttled_waste_kw:.2f} kW valve loss)"
    )
    kpi_cards = [
        _kpi_card("Net Driving Pressure", f"{avg_ndp:.2f} bar", f"Element dP: {sim.total_dp_bar:.2f} bar"),
        _kpi_card(
            "Permeate Yield",
            f"{sim.permeate_stream.flow_m3_hr:.2f} m3/hr",
            f"{econ.daily_permeate_m3:.1f} m3/day ({sim.recovery_pct:.1f}% rec)",
        ),
        _kpi_card(
            "Salt Rejection",
            f"{sim.overall_salt_rejection_pct:.2f}%",
            f"Permeate TDS: {sim.permeate_stream.tds_mg_L:.2f} mg/L",
        ),
        _kpi_card("Pump-Only SEC", f"{pump_sec:.2f} kWh/m3", sec_sub),
        _kpi_card(
            "Unit Water Cost (OPEX)",
            f"{econ.currency_symbol} {econ.total_unit_cost_per_m3:,.2f}/m3",
            f"LCOW: {econ.currency_symbol} {econ.lcow_per_m3:,.2f}/m3 | Mo: {econ.currency_symbol} {econ.monthly_energy_cost + econ.monthly_chemical_cost:,.0f}",
        ),
    ]
    st.markdown(
        clean_html_block(f'<div class="hc-grid-host"><div class="hc-kpi-grid">{"".join(kpi_cards)}</div></div>'),
        unsafe_allow_html=True,
    )

    # HYSYS-Style Stream Summary & Mass Balance Closure
    st.subheader("Process Stream Summary & Conservation Matrix")
    streams = [sim.feed_stream, sim.permeate_stream, sim.concentrate_stream]
    stream_dict = {
        "Property": [
            "Volumetric Flow (m3/hr)",
            "Pressure (bar)",
            "Total Dissolved Solids (mg/L)",
            "Temperature (deg C)",
            "Fluid Density (kg/m3)",
            "Dynamic Viscosity (mPa*s)",
            "Osmotic Pressure (bar)",
            "Mass Flow Rate (kg/hr)",
        ],
        "Makeup Feed": [
            round(streams[0].flow_m3_hr, 3),
            round(streams[0].pressure_bar, 2),
            round(streams[0].tds_mg_L, 2),
            round(streams[0].temperature_c, 2),
            round(streams[0].density_kg_m3, 2),
            round(streams[0].viscosity_pa_s * 1e3, 4),
            round(streams[0].osmotic_pressure_bar, 3),
            round(streams[0].mass_flow_kg_hr, 1),
        ],
    }
    if sim.recycle_flow_m3_hr > 1e-6:
        t_mix = streams[0].temperature_c
        c_mix = sim.mixed_feed_tds_mg_L
        q_mix = sim.mixed_feed_flow_m3_hr
        rho_mix = compute_water_density(t_mix, c_mix)
        mu_mix = compute_dynamic_viscosity(t_mix, c_mix)
        feed_elec = speciate_feed_water(
            type("_W", (), {
                "tds_mg_L": streams[0].tds_mg_L,
                "ph": sim.feed_lsi.ph_actual,
                "calcium_hardness_mg_L_caco3": sim.feed_lsi.calcium_mg_L_caco3,
                "alkalinity_mg_L_caco3": sim.feed_lsi.alkalinity_mg_L_caco3,
                "temperature_c": t_mix,
                "magnesium_mg_L": sim.ion_speciation_mg_L.get("Mg2+"),
                "barium_mg_L": sim.ion_speciation_mg_L.get("Ba2+"),
                "strontium_mg_L": sim.ion_speciation_mg_L.get("Sr2+"),
                "sulfate_mg_L": sim.ion_speciation_mg_L.get("SO4^2-"),
                "silica_mg_L": sim.ion_speciation_mg_L.get("SiO2"),
                "sodium_mg_L": None,
                "chloride_mg_L": None,
            })()
        )
        pi_mix = compute_osmotic_pressure_bar(c_mix, t_mix, feed_elec, streams[0].tds_mg_L)
        stream_dict["Mixed Array Feed"] = [
            round(q_mix, 3),
            round(streams[0].pressure_bar, 2),
            round(c_mix, 2),
            round(t_mix, 2),
            round(rho_mix, 2),
            round(mu_mix * 1e3, 4),
            round(pi_mix, 3),
            round(q_mix * rho_mix, 1),
        ]

    stream_dict["Permeate"] = [
        round(streams[1].flow_m3_hr, 3),
        round(streams[1].pressure_bar, 2),
        round(streams[1].tds_mg_L, 2),
        round(streams[1].temperature_c, 2),
        round(streams[1].density_kg_m3, 2),
        round(streams[1].viscosity_pa_s * 1e3, 4),
        round(streams[1].osmotic_pressure_bar, 3),
        round(streams[1].mass_flow_kg_hr, 1),
    ]
    stream_dict["Concentrate"] = [
        round(streams[2].flow_m3_hr, 3),
        round(streams[2].pressure_bar, 2),
        round(streams[2].tds_mg_L, 2),
        round(streams[2].temperature_c, 2),
        round(streams[2].density_kg_m3, 2),
        round(streams[2].viscosity_pa_s * 1e3, 4),
        round(streams[2].osmotic_pressure_bar, 3),
        round(streams[2].mass_flow_kg_hr, 1),
    ]
    st.dataframe(pd.DataFrame(stream_dict), use_container_width=True, hide_index=True)

    if len(sim.stage_summaries) > 1:
        st.subheader("Stage-by-Stage Array Performance")
        stg_df = pd.DataFrame(
            [
                {
                    "Stage": f"Stage {s.stage_index}",
                    "Staging (PV x El)": f"{s.parallel_vessels} x {s.elements_per_vessel}",
                    "Membrane": s.membrane_model,
                    "Inlet Flow (m3/hr)": round(s.inlet_flow_m3_hr, 2),
                    "Inlet P (bar)": round(s.inlet_pressure_bar, 2),
                    "Boost (bar)": round(s.interstage_boost_bar, 2),
                    "Permeate (m3/hr)": round(s.permeate_flow_m3_hr, 2),
                    "Stage Rec (%)": round(s.stage_recovery_pct, 1),
                    "Stage dP (bar)": round(s.stage_dp_bar, 3),
                    "Peak El dP (bar)": round(s.peak_element_dp_bar, 3),
                    "Avg Flux (LMH)": round(s.average_flux_lmh, 1),
                    "Perm TDS (mg/L)": round(s.permeate_tds_mg_L, 2),
                }
                for s in sim.stage_summaries
            ]
        )
        st.dataframe(stg_df, use_container_width=True, hide_index=True)

    st.markdown('<div class="hc-conservation-anchor"></div>', unsafe_allow_html=True)
    col_bal, col_csv, col_json = st.columns([3.2, 0.9, 0.9])
    with col_bal:
        bal_ok = sim.mass_balance_error_pct < 0.01 and sim.salt_balance_error_pct < 0.01
        cls = "hc-banner-ok" if bal_ok else "hc-banner-warn"
        st.markdown(
            f'<div class="hc-banner hc-banner-inline {cls}"><strong>Mass &amp; Salt Conservation Closure:</strong> '
            f'<span>Volumetric Error = <code>{sim.mass_balance_error_pct:.5f}%</code></span> | '
            f'<span>Solute Error = <code>{sim.salt_balance_error_pct:.5f}%</code></span> | '
            f'<span>Converged = <code>{sim.converged}</code></span></div>',
            unsafe_allow_html=True,
        )
    flat_export: Dict[str, object] = {
        **serialize_simulation_summary(sim),
        **serialize_economic_summary(econ),
    }
    csv_bytes = pd.DataFrame([flat_export]).to_csv(index=False).encode("utf-8")
    json_payload = {
        "provenance": build_export_provenance(),
        **flat_export,
    }
    json_bytes = json.dumps(json_payload, indent=2).encode("utf-8")
    with col_csv:
        st.download_button(
            "Export CSV",
            data=csv_bytes,
            file_name="hydrocore_ro_simulation.csv",
            mime="text/csv",
            use_container_width=True,
        )
    with col_json:
        st.download_button(
            "Export JSON",
            data=json_bytes,
            file_name="hydrocore_ro_simulation.json",
            mime="application/json",
            use_container_width=True,
        )

    # Live System Alerts Logroom
    eff_lsi_lim = chemical.effective_lsi_limit
    display_alerts = []
    has_scaling_alert = False
    for w in sim.warnings:
        if w.code == "CACO3_SCALING_RISK":
            has_scaling_alert = True
            if sim.tail_wall_lsi.lsi > eff_lsi_lim:
                display_alerts.append(
                    (
                        "CRITICAL",
                        w.code,
                        f"Trailing membrane surface LSI = {sim.tail_wall_lsi.lsi:+.2f} exceeds active ceiling ({eff_lsi_lim:+.2f}).",
                    )
                )
            elif chemical.antiscalant_enabled:
                display_alerts.append(
                    (
                        "INFO",
                        w.code,
                        f"Trailing membrane surface LSI = {sim.tail_wall_lsi.lsi:+.2f} is mitigated by active antiscalant dosing ({chemical.dose_mg_L:.1f} mg/L; ceiling {eff_lsi_lim:+.2f}).",
                    )
                )
            else:
                display_alerts.append((w.severity, w.code, w.message))
        else:
            display_alerts.append((w.severity, w.code, w.message))

    if not has_scaling_alert and sim.tail_wall_lsi.lsi > eff_lsi_lim:
        display_alerts.append(
            (
                "WARNING",
                "CACO3_SCALING_RISK",
                f"Trailing membrane surface LSI = {sim.tail_wall_lsi.lsi:+.2f} exceeds untreated ceiling ({eff_lsi_lim:+.2f}).",
            )
        )

    with st.expander("Live System Alerts & Engineering Logroom", expanded=bool(display_alerts)):
        if not display_alerts:
            st.markdown(
                '<div class="hc-banner hc-banner-ok">All hydraulic, thermodynamic, and pressure checks are within normal operating limits.</div>',
                unsafe_allow_html=True,
            )
        else:
            for sev, code, msg in display_alerts:
                b_cls = (
                    "hc-banner-crit"
                    if sev == "CRITICAL"
                    else ("hc-banner-warn" if sev == "WARNING" else "hc-banner-info")
                )
                st.markdown(
                    f'<div class="hc-banner {b_cls}"><strong>[{escape(sev)} | {escape(code)}]</strong> {escape(msg)}</div>',
                    unsafe_allow_html=True,
                )
