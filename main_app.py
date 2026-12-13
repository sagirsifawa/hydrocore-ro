"""
HydroCore-RO — Industrial Brackish Water Reverse Osmosis Process Simulation,
Telemetry & Multi-Variable Optimization Platform.
"""

from __future__ import annotations

import math
from html import escape
from typing import Any, Dict

import streamlit as st

from engines.economics import ChemicalDosingConfig, UtilityTariffConfig, evaluate_economics
from engines.fluid_mechanics import simulate_ro_skid
from engines.models import (
    FeedWaterChemistry,
    MembraneSpec,
    OperatingSetpoints,
    SkidConfiguration,
)
from engines.presets import (
    MEMBRANE_LIBRARY,
    SAGIR_BASELINE_SETPOINTS,
    SKID_LIBRARY,
    WATER_PRESETS,
)
from views.design_tokens import brand_emblem_svg, clean_html_block, get_global_css
from views.analytics_view import render_analytics_view
from views.code_vault_view import render_code_vault_view
from views.dashboard_view import render_dashboard_view
from views.diagnostics_view import render_diagnostics_view
from views.optimization_view import render_optimization_view
from views.telemetry_view import TELEMETRY_MODES, render_telemetry_view

WORKSPACES = [
    "Dispatch & PFD",
    "Optimization & Skids",
    "Analytics & Sensitivity",
    "Scaling, Calibration & CIP",
    "Telemetry & Historian",
    "Equations & Code Vault",
]

WIDGET_NUMERIC_BOUNDS: Dict[str, Tuple[float, float]] = {
    "cfg_tds": (0.0, 45000.0),
    "cfg_ph": (2.0, 12.0),
    "cfg_ca": (0.0, 5000.0),
    "cfg_alk": (0.0, 3000.0),
    "cfg_temp_c": (1.0, 60.0),
    "cfg_feed_pressure": (1.0, 41.0),
    "cfg_feed_flow": (0.5, 250.0),
    "cfg_perm_pressure": (0.0, 5.0),
    "cfg_ff": (0.10, 1.00),
    "cfg_spf": (0.50, 10.00),
}

def _init_session_defaults() -> None:
    """Initialize baseline state and apply pending cross-tab updates BEFORE widgets render."""
    default_water = WATER_PRESETS["Sagir Enterprises (Sifawa, Sokoto) Borehole Baseline"]
    defaults: Dict[str, Any] = {
        "active_workspace": WORKSPACES[0],
        "telemetry_mode": TELEMETRY_MODES[0],
        "cfg_water_preset": default_water.name,
        "cfg_tds": float(default_water.tds_mg_L),
        "cfg_ph": float(default_water.ph),
        "cfg_ca": float(default_water.calcium_hardness_mg_L_caco3),
        "cfg_alk": float(default_water.alkalinity_mg_L_caco3),
        "cfg_temp_c": float(default_water.temperature_c),
        "cfg_skid_mode": "Preset Skid",
        "cfg_skid_preset": list(SKID_LIBRARY.keys())[0],
        "cfg_custom_pv": 2,
        "cfg_custom_el": 2,
        "cfg_mem_mode": "Commercial Library",
        "cfg_mem_preset": list(MEMBRANE_LIBRARY.keys())[0],
        "cfg_mem_area": 37.2,
        "cfg_mem_a25": 3.15,
        "cfg_mem_b25": 0.22,
        "cfg_pump_eff": 0.68,
        "cfg_motor_eff": 0.90,
        "cfg_feed_pressure": float(SAGIR_BASELINE_SETPOINTS.feed_pressure_bar),
        "cfg_feed_flow": float(SAGIR_BASELINE_SETPOINTS.feed_flow_m3_hr),
        "cfg_perm_pressure": float(SAGIR_BASELINE_SETPOINTS.permeate_pressure_bar),
        "cfg_ff": float(SAGIR_BASELINE_SETPOINTS.fouling_factor),
        "cfg_spf": float(SAGIR_BASELINE_SETPOINTS.salt_passage_factor),
        "cfg_currency": "NGN",
        "cfg_hrs_day": 10.0,
        "cfg_days_mo": 26.0,
        "cfg_util_model": "prepaid_grid",
        "cfg_tariff": 225.0,
        "cfg_flat_bill": 280000.0,
        "cfg_bsfc": 0.30,
        "cfg_diesel_price": 1250.0,
        "cfg_vfd": True,
        "cfg_fixed_p": 20.0,
        "cfg_anti_on": False,
        "cfg_anti_dose": 3.5,
        "cfg_anti_cost": 4500.0,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

    pending = st.session_state.pop("_pending_updates", None)
    if isinstance(pending, dict):
        for k, v in pending.items():
            if k in WIDGET_NUMERIC_BOUNDS:
                try:
                    num_val = float(v)
                except (TypeError, ValueError):
                    continue
                if not math.isfinite(num_val):
                    continue
                lo, hi = WIDGET_NUMERIC_BOUNDS[k]
                st.session_state[k] = max(lo, min(hi, num_val))
            else:
                st.session_state[k] = v


def _queue_updates(updates: Dict[str, Any]) -> None:
    st.session_state["_pending_updates"] = updates
    st.rerun()


def _render_sidebar() -> tuple[FeedWaterChemistry, SkidConfiguration, OperatingSetpoints, UtilityTariffConfig, ChemicalDosingConfig]:
    with st.sidebar:
        st.markdown("### Plant Configuration")

        # 1. Feed Water Chemistry
        with st.expander("1. Feed Water Chemistry", expanded=True):
            tds = st.number_input("Feed TDS (mg/L)", min_value=0.0, max_value=45000.0, step=10.0, key="cfg_tds")
            ph = st.number_input("Feed pH", min_value=2.0, max_value=12.0, step=0.05, key="cfg_ph")
            ca = st.number_input("Calcium Hardness (mg/L as CaCO3)", min_value=0.0, max_value=5000.0, step=5.0, key="cfg_ca")
            alk = st.number_input("Total Alkalinity (mg/L as CaCO3)", min_value=0.0, max_value=3000.0, step=5.0, key="cfg_alk")
            temp_c = st.number_input("Feed Temperature (deg C)", min_value=1.0, max_value=60.0, step=0.5, key="cfg_temp_c")

        # 2. Skid & Membrane Architecture (Zero Lock-In)
        with st.expander("2. Skid & Membrane Architecture", expanded=False):
            skid_mode = st.radio("Skid Setup Mode", ["Preset Skid", "Custom Builder"], horizontal=True, key="cfg_skid_mode")
            if skid_mode == "Preset Skid":
                skid_key = st.selectbox("Select Skid Preset", list(SKID_LIBRARY.keys()), key="cfg_skid_preset")
                skid = SKID_LIBRARY[skid_key]
            else:
                n_pv = int(st.number_input("Parallel Pressure Vessels", min_value=1, max_value=64, step=1, key="cfg_custom_pv"))
                n_el = int(st.number_input("Series Elements per Vessel", min_value=1, max_value=8, step=1, key="cfg_custom_el"))
                mem_mode = st.radio("Membrane Source", ["Commercial Library", "Custom Spec"], horizontal=True, key="cfg_mem_mode")
                if mem_mode == "Commercial Library":
                    mem_key = st.selectbox("Membrane Element", list(MEMBRANE_LIBRARY.keys()), key="cfg_mem_preset")
                    mem = MEMBRANE_LIBRARY[mem_key]
                else:
                    area_m2 = st.number_input("Active Area / Element (m2)", min_value=1.0, max_value=100.0, step=0.5, key="cfg_mem_area")
                    a25 = st.number_input("Water Permeability A25 (LMH/bar)", min_value=0.2, max_value=15.0, step=0.1, key="cfg_mem_a25")
                    b25 = st.number_input("Salt Permeability B25 (LMH)", min_value=0.01, max_value=5.0, step=0.02, key="cfg_mem_b25")
                    mem = MembraneSpec("Custom-TFC", "Custom User Element", float(area_m2), float(a25), float(b25))
                p_eff = st.slider("Pump Hydraulic Efficiency", 0.30, 0.90, step=0.02, key="cfg_pump_eff")
                m_eff = st.slider("Motor / VFD Efficiency", 0.50, 0.98, step=0.01, key="cfg_motor_eff")
                skid = SkidConfiguration(
                    skid_name=f"Custom Skid ({n_pv} PV x {n_el} El)",
                    membrane=mem,
                    parallel_vessels=n_pv,
                    elements_per_vessel=n_el,
                    pump_name="Custom Multi-Stage Pump",
                    pump_hydraulic_efficiency=float(p_eff),
                    motor_vfd_efficiency=float(m_eff),
                    pump_nominal_flow_m3_hr=max(3.5 * n_pv, 4.0),
                )

        # 3. Operating Setpoints & Membrane State
        with st.expander("3. Operating Setpoints & Condition", expanded=True):
            p_f = st.number_input("Feed Pressure (bar)", min_value=1.0, max_value=41.0, step=0.25, key="cfg_feed_pressure")
            q_f = st.number_input("Feed Flow Rate (m3/hr)", min_value=0.5, max_value=250.0, step=0.25, key="cfg_feed_flow")
            p_p = st.number_input("Permeate Backpressure (bar)", min_value=0.0, max_value=5.0, step=0.1, key="cfg_perm_pressure")
            ff = st.slider("Fouling / Compaction Factor (FF)", 0.10, 1.00, step=0.01, key="cfg_ff")
            spf = st.slider("Salt Passage Factor (SPF)", 0.50, 10.00, step=0.05, key="cfg_spf")

        # 4. Utilities, Shift Schedule & Chemical Dosing
        with st.expander("4. Utilities, VFD & Antiscalant", expanded=False):
            curr = st.selectbox("Currency Symbol", ["NGN", "USD", "EUR", "GBP"], key="cfg_currency")
            hrs_day = st.number_input("Operating Hours / Day", min_value=1.0, max_value=24.0, step=1.0, key="cfg_hrs_day")
            days_mo = st.number_input("Operating Days / Month", min_value=1.0, max_value=31.0, step=1.0, key="cfg_days_mo")

            util_labels = {
                "prepaid_grid": "Grid Prepaid Meter (kWh)",
                "flat_fee_grid": "Grid Flat-Fee Monthly",
                "diesel_generator": "Diesel Generator",
            }
            u_model = st.selectbox("Utility Power Model", list(util_labels.keys()), format_func=lambda k: util_labels[k], key="cfg_util_model")

            if u_model == "prepaid_grid":
                st.number_input(f"Tariff ({curr}/kWh)", min_value=0.0, max_value=5000.0, step=5.0, key="cfg_tariff")
            elif u_model == "flat_fee_grid":
                st.number_input(f"Monthly Flat Bill ({curr})", min_value=0.0, max_value=50_000_000.0, step=5000.0, key="cfg_flat_bill")
            else:
                st.number_input("Diesel BSFC (L/kWh)", min_value=0.10, max_value=1.00, step=0.02, key="cfg_bsfc")
                st.number_input(f"Diesel Price ({curr}/L)", min_value=0.0, max_value=10000.0, step=25.0, key="cfg_diesel_price")

            vfd_on = st.checkbox("VFD Speed Control Active", key="cfg_vfd")
            fixed_p = st.number_input("Fixed-Speed Pump Head Ref (bar)", min_value=5.0, max_value=40.0, step=0.5, key="cfg_fixed_p")

            anti_on = st.checkbox("Antiscalant Dosing Active", key="cfg_anti_on")
            anti_dose = st.number_input("Antiscalant Dose (mg/L)", min_value=0.0, max_value=25.0, step=0.5, key="cfg_anti_dose")
            anti_cost = st.number_input(f"Antiscalant Cost ({curr}/kg)", min_value=0.0, max_value=100000.0, step=100.0, key="cfg_anti_cost")

    water = FeedWaterChemistry(
        name=str(st.session_state.get("cfg_water_preset", "Custom Feed Water")),
        tds_mg_L=float(tds),
        ph=float(ph),
        calcium_hardness_mg_L_caco3=float(ca),
        alkalinity_mg_L_caco3=float(alk),
        temperature_c=float(temp_c),
    )
    setpoints = OperatingSetpoints(
        feed_pressure_bar=float(p_f),
        feed_flow_m3_hr=float(q_f),
        permeate_pressure_bar=float(p_p),
        fouling_factor=float(ff),
        sub_nodes_per_element=4,
        salt_passage_factor=float(spf),
    )
    utility = UtilityTariffConfig(
        utility_model=u_model,
        currency_symbol=curr,
        hours_per_day=float(hrs_day),
        days_per_month=float(days_mo),
        prepaid_tariff_per_kwh=float(st.session_state.get("cfg_tariff", 225.0)),
        flat_monthly_bill=float(st.session_state.get("cfg_flat_bill", 280000.0)),
        diesel_bsfc_L_per_kwh=float(st.session_state.get("cfg_bsfc", 0.30)),
        diesel_price_per_L=float(st.session_state.get("cfg_diesel_price", 1250.0)),
        vfd_enabled=bool(vfd_on),
        fixed_speed_pump_pressure_bar=float(fixed_p),
    )
    chemical = ChemicalDosingConfig(
        antiscalant_enabled=bool(anti_on),
        dose_mg_L=float(anti_dose),
        chemical_cost_per_kg=float(anti_cost),
    )
    return water, skid, setpoints, utility, chemical

def build_header_html(
    skid_name: str,
    telemetry_mode: str,
    tail_lsi: float,
    lsi_limit: float,
) -> str:
    """Build CommonMark-safe top header HTML strip."""
    lsi_pill_cls = (
        "hc-pill-crit"
        if tail_lsi > lsi_limit
        else ("hc-pill-warn" if tail_lsi > 0.0 else "hc-pill-ok")
    )
    raw_header = f"""
    <div class="hc-header-bar">
      <div class="hc-brand-wrap">
        {brand_emblem_svg(38)}
        <div>
          <div class="hc-brand-title">HydroCore-RO</div>
          <div class="hc-brand-sub">Industrial Brackish Water Reverse Osmosis Simulation &amp; Multi-Variable Optimization</div>
        </div>
      </div>
      <div class="hc-status-strip">
        <span class="hc-pill hc-pill-accent">{escape(skid_name)}</span>
        <span class="hc-pill hc-pill-secondary">{escape(telemetry_mode.split("(")[0].strip())}</span>
        <span class="hc-pill hc-pill-lsi {lsi_pill_cls}">Tail LSI: {tail_lsi:+.2f}</span>
      </div>
    </div>
    """
    return clean_html_block(raw_header)

def main() -> None:
    st.set_page_config(
        page_title="HydroCore-RO | Industrial RO Process Simulator",
        page_icon="💧",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    _init_session_defaults()
    st.markdown(get_global_css(), unsafe_allow_html=True)

    water, skid, setpoints, utility, chemical = _render_sidebar()
    sim = simulate_ro_skid(water, skid, setpoints)
    econ = evaluate_economics(sim, skid, utility, chemical)

    # Top Header & Active Status Strip
    tel_mode = st.session_state.get("telemetry_mode", TELEMETRY_MODES[0])
    st.markdown(
        build_header_html(
            skid_name=skid.skid_name,
            telemetry_mode=tel_mode,
            tail_lsi=sim.tail_wall_lsi.lsi,
            lsi_limit=chemical.effective_lsi_limit,
        ),
        unsafe_allow_html=True,
    )

    # Clean Horizontal Workspace Navigation
    active_ws = st.radio(
        "Workspace",
        WORKSPACES,
        horizontal=True,
        label_visibility="collapsed",
        key="active_workspace",
    )

    # Callbacks using pending state queue
    def _apply_scenario(preset_name: str, w_obj: FeedWaterChemistry) -> None:
        updates: Dict[str, Any] = {
            "cfg_water_preset": preset_name,
            "cfg_tds": float(w_obj.tds_mg_L),
            "cfg_ph": float(w_obj.ph),
            "cfg_ca": float(w_obj.calcium_hardness_mg_L_caco3),
            "cfg_alk": float(w_obj.alkalinity_mg_L_caco3),
            "cfg_temp_c": float(w_obj.temperature_c),
        }
        if "Sagir" in preset_name:
            updates.update(
                {
                    "cfg_feed_pressure": float(SAGIR_BASELINE_SETPOINTS.feed_pressure_bar),
                    "cfg_feed_flow": float(SAGIR_BASELINE_SETPOINTS.feed_flow_m3_hr),
                    "cfg_ff": float(SAGIR_BASELINE_SETPOINTS.fouling_factor),
                    "cfg_spf": 1.0,
                }
            )
        _queue_updates(updates)

    def _apply_opt_setpoints(p_opt: float, q_opt: float) -> None:
        _queue_updates(
            {
                "cfg_feed_pressure": round(float(p_opt), 3),
                "cfg_feed_flow": round(float(q_opt), 3),
                "active_workspace": WORKSPACES[0],
            }
        )

    def _sync_calibrated(ff_val: float, spf_val: float) -> None:
        _queue_updates(
            {
                "cfg_ff": round(float(ff_val), 4),
                "cfg_spf": round(float(spf_val), 4),
            }
        )

    def _apply_telemetry_values(updates: Dict[str, Any], mode_name: str) -> None:
        payload = dict(updates)
        payload["telemetry_mode"] = mode_name
        _queue_updates(payload)

    def _set_telemetry_mode(mode_name: str) -> None:
        st.session_state["telemetry_mode"] = mode_name

    # Render Selected Workspace
    if active_ws == WORKSPACES[0]:
        render_dashboard_view(sim, econ, skid, utility, chemical, _apply_scenario)
    elif active_ws == WORKSPACES[1]:
        render_optimization_view(water, skid, setpoints, utility, chemical, _apply_opt_setpoints)
    elif active_ws == WORKSPACES[2]:
        render_analytics_view(sim, water, skid, setpoints, utility, chemical)
    elif active_ws == WORKSPACES[3]:
        render_diagnostics_view(sim, water, skid, setpoints, chemical, _sync_calibrated)
    elif active_ws == WORKSPACES[4]:
        render_telemetry_view(_apply_telemetry_values, _set_telemetry_mode)
    else:
        render_code_vault_view()


if __name__ == "__main__":
    main()
