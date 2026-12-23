"""
HydroCore-RO — Industrial Brackish Water Reverse Osmosis Process Simulation,
Telemetry & Multi-Variable Optimization Platform.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from pathlib import Path
from html import escape
from typing import Any, Dict, Optional, Tuple

import streamlit as st

from engines.economics import (
    ChemicalDosingConfig,
    LifecycleCapexConfig,
    UtilityTariffConfig,
    evaluate_economics,
)
from engines.fluid_mechanics import simulate_ro_skid
from engines.models import (
    FeedWaterChemistry,
    MembraneSpec,
    OperatingSetpoints,
    SkidConfiguration,
    PumpCurveSpec,
    StageSpec,
)
from engines.sweeps import APP_VERSION, PROJECT_METADATA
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

def _copyright_years() -> str:
    yr = datetime.now(timezone.utc).year
    return f"2026-{yr}" if yr > 2026 else "2026"


APP_HELP_URL = PROJECT_METADATA["docs_url"]
APP_REPO_URL = PROJECT_METADATA["repository"]
APP_BUG_URL = f"{APP_REPO_URL}/issues"
APP_DISCUSSIONS_URL = f"{APP_REPO_URL}/discussions"
APP_LIVE_URL = PROJECT_METADATA["live_app_url"]
APP_DOI = PROJECT_METADATA["doi"]
APP_DOI_URL = PROJECT_METADATA["doi_url"]
_FAVICON_PATH = Path(__file__).resolve().parent / "docs" / "assets" / "favicon-48.png"
APP_ABOUT_MD = (
    f"**HydroCore-RO v{APP_VERSION}** — Open-Source Industrial Brackish Water Reverse Osmosis "
    f"Process Simulation, Telemetry & Multi-Variable Optimization Platform.\n\n"
    f"- **Author:** {PROJECT_METADATA['author']} ([ORCID {PROJECT_METADATA['orcid']}]({PROJECT_METADATA['orcid_url']}))\n"
    f"- **Origin:** {PROJECT_METADATA['affiliation']} (B.Eng. Chemical Engineering final-year research project)\n"
    f"- **License:** {PROJECT_METADATA['license']} License (Copyright (c) {_copyright_years()} {PROJECT_METADATA['author']})\n"
    f"- **Repository:** {APP_REPO_URL}\n"
    f"- **Live App:** {APP_LIVE_URL}\n"
    f"- **DOI:** [{APP_DOI}]({APP_DOI_URL})\n\n"
    "Strictly non-monetary open engineering software. Thermodynamic scaling indices and CIP diagnostics "
    "are engineering screening indicators; always confirm chemical limits against membrane OEM manuals."
)

WIDGET_NUMERIC_BOUNDS: Dict[str, Tuple[float, float]] = {
    "cfg_tds": (0.0, 45000.0),
    "cfg_ph": (2.0, 12.0),
    "cfg_ca": (0.0, 5000.0),
    "cfg_alk": (0.0, 3000.0),
    "cfg_temp_c": (1.0, 60.0),
    "cfg_mg": (0.0, 5000.0),
    "cfg_so4": (0.0, 10000.0),
    "cfg_sio2": (0.0, 500.0),
    "cfg_ba": (0.0, 100.0),
    "cfg_sr": (0.0, 500.0),
    "cfg_feed_pressure": (1.0, 41.0),
    "cfg_feed_flow": (0.5, 250.0),
    "cfg_perm_pressure": (0.0, 5.0),
    "cfg_suction_pressure": (0.0, 10.0),
    "cfg_recycle_frac": (0.0, 0.85),
    "cfg_ff": (0.10, 1.00),
    "cfg_spf": (0.50, 10.00),
    "cfg_anti_dose": (0.0, 25.0),
    "cfg_treated_lsi_lim": (0.0, 2.5),
    "cfg_mem_area": (1.0, 100.0),
    "cfg_mem_a25": (0.2, 15.0),
    "cfg_mem_b25": (0.01, 5.0),
    "cfg_pump_eff": (0.30, 0.90),
    "cfg_motor_eff": (0.50, 0.98),
    "cfg_bep_flow": (1.0, 250.0),
    "cfg_bep_head": (2.0, 40.0),
    "cfg_bep_eff": (0.35, 0.90),
    "cfg_shutoff_head": (2.0, 50.0),
    "cfg_pump_min_q": (0.2, 250.0),
    "cfg_pump_max_q": (0.5, 300.0),
    "cfg_stg1_area": (1.0, 100.0),
    "cfg_stg1_a25": (0.2, 15.0),
    "cfg_stg1_b25": (0.01, 5.0),
    "cfg_stg2_area": (1.0, 100.0),
    "cfg_stg2_a25": (0.2, 15.0),
    "cfg_stg2_b25": (0.01, 5.0),
    "cfg_stg3_area": (1.0, 100.0),
    "cfg_stg3_a25": (0.2, 15.0),
    "cfg_stg3_b25": (0.01, 5.0),
    "diag_obs_dp_override": (0.0, 15.0),
    "cfg_stg1_pv": (1, 64),
    "cfg_stg1_el": (1, 8),
    "cfg_stg2_pv": (1, 64),
    "cfg_stg2_el": (1, 8),
    "cfg_stg2_boost": (0.0, 15.0),
    "cfg_stg3_pv": (1, 64),
    "cfg_stg3_el": (1, 8),
    "cfg_stg3_boost": (0.0, 15.0),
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
        "cfg_mg": 0.0,
        "cfg_so4": 0.0,
        "cfg_sio2": 0.0,
        "cfg_ba": 0.0,
        "cfg_sr": 0.0,
        "cfg_adv_ions_on": False,
        "cfg_show_capex_opts": False,
        "cfg_show_quickstart": True,
        "diag_obs_dp_override": 0.0,
        "cfg_suction_pressure": 0.0,
        "cfg_recycle_frac": 0.0,
        "cfg_custom_stages": 1,
        "cfg_stg1_pv": 2,
        "cfg_stg1_el": 2,
        "cfg_stg1_mem_mode": "Inherit Base",
        "cfg_stg1_mem_preset": list(MEMBRANE_LIBRARY.keys())[0],
        "cfg_stg1_area": 37.2,
        "cfg_stg1_a25": 3.15,
        "cfg_stg1_b25": 0.22,
        "cfg_stg2_pv": 1,
        "cfg_stg2_el": 4,
        "cfg_stg2_boost": 0.0,
        "cfg_stg2_mem_mode": "Inherit Base",
        "cfg_stg2_mem_preset": list(MEMBRANE_LIBRARY.keys())[0],
        "cfg_stg2_area": 37.2,
        "cfg_stg2_a25": 3.15,
        "cfg_stg2_b25": 0.22,
        "cfg_stg3_pv": 1,
        "cfg_stg3_el": 3,
        "cfg_stg3_boost": 0.0,
        "cfg_stg3_mem_mode": "Inherit Base",
        "cfg_stg3_mem_preset": list(MEMBRANE_LIBRARY.keys())[0],
        "cfg_stg3_area": 37.2,
        "cfg_stg3_a25": 3.15,
        "cfg_stg3_b25": 0.22,
        "cfg_use_pump_curve": False,
        "cfg_bep_flow": 7.5,
        "cfg_bep_head": 16.5,
        "cfg_bep_eff": 0.68,
        "cfg_shutoff_head": 22.0,
        "cfg_pump_min_q": 3.0,
        "cfg_pump_max_q": 12.5,
        "cfg_treated_lsi_lim": 1.50,
        "cfg_capex_custom": False,
        "cfg_capex_val": 17_325_000.0,
        "cfg_plant_life": 15.0,
        "cfg_disc_rate_pct": 8.0,
        "cfg_mem_cost": 480_000.0,
        "cfg_repl_yr": 4.0,
        "cfg_om_pct": 3.5,
        "cfg_brine_cost": 0.0,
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
                clamped = max(lo, min(hi, num_val))
                st.session_state[k] = int(round(clamped)) if isinstance(lo, int) and isinstance(hi, int) else clamped
            else:
                st.session_state[k] = v


def _queue_updates(updates: Dict[str, Any]) -> None:
    st.session_state["_pending_updates"] = updates
    st.rerun()


def _build_stage_membrane(idx: int, base_mem: MembraneSpec) -> Optional[MembraneSpec]:
    m_mode = st.radio(
        f"Stage {idx} Membrane",
        ["Inherit Base", "Commercial Library", "Custom Spec"],
        horizontal=True,
        key=f"cfg_stg{idx}_mem_mode",
    )
    if m_mode == "Inherit Base":
        return None
    if m_mode == "Commercial Library":
        m_key = st.selectbox(f"Stage {idx} Element", list(MEMBRANE_LIBRARY.keys()), key=f"cfg_stg{idx}_mem_preset")
        return MEMBRANE_LIBRARY[m_key]
    a_m2 = st.number_input(f"Stage {idx} Area (m2)", 1.0, 100.0, step=0.5, key=f"cfg_stg{idx}_area")
    a25 = st.number_input(f"Stage {idx} A25 (LMH/bar)", 0.2, 15.0, step=0.1, key=f"cfg_stg{idx}_a25")
    b25 = st.number_input(f"Stage {idx} B25 (LMH)", 0.01, 5.0, step=0.02, key=f"cfg_stg{idx}_b25")
    return MembraneSpec(f"Custom-S{idx}", f"Custom Stage {idx} Element", float(a_m2), float(a25), float(b25))


def _render_sidebar() -> tuple[FeedWaterChemistry, SkidConfiguration, OperatingSetpoints, UtilityTariffConfig, ChemicalDosingConfig, LifecycleCapexConfig]:
    with st.sidebar:
        st.markdown("### Plant Configuration")

        # 1. Feed Water Chemistry + Optional Trace Ions
        with st.expander("1. Feed Water Chemistry", expanded=True):
            tds = st.number_input("Feed TDS (mg/L)", min_value=0.0, max_value=45000.0, step=10.0, key="cfg_tds")
            ph = st.number_input("Feed pH", min_value=2.0, max_value=12.0, step=0.05, key="cfg_ph")
            ca = st.number_input("Calcium Hardness (mg/L as CaCO3)", min_value=0.0, max_value=5000.0, step=5.0, key="cfg_ca")
            alk = st.number_input("Total Alkalinity (mg/L as CaCO3)", min_value=0.0, max_value=3000.0, step=5.0, key="cfg_alk")
            temp_c = st.number_input("Feed Temperature (deg C)", min_value=1.0, max_value=60.0, step=0.5, key="cfg_temp_c")
            if st.checkbox("Advanced Water Ions (Optional)", key="cfg_adv_ions_on"):
                st.number_input("Magnesium Mg2+ (mg/L, 0=omit)", min_value=0.0, max_value=5000.0, step=5.0, key="cfg_mg")
                st.number_input("Sulfate SO4^2- (mg/L, 0=omit)", min_value=0.0, max_value=10000.0, step=10.0, key="cfg_so4")
                st.number_input("Silica SiO2 (mg/L, 0=omit)", min_value=0.0, max_value=500.0, step=5.0, key="cfg_sio2")
                st.number_input("Barium Ba2+ (mg/L, 0=omit)", min_value=0.0, max_value=100.0, step=0.05, key="cfg_ba")
                st.number_input("Strontium Sr2+ (mg/L, 0=omit)", min_value=0.0, max_value=500.0, step=1.0, key="cfg_sr")

        # 2. Multi-Stage, Hybrid & Pump-Curve Skid Architecture
        with st.expander("2. Skid & Membrane Architecture", expanded=False):
            skid_mode = st.radio("Skid Setup Mode", ["Preset Skid", "Custom Builder"], horizontal=True, key="cfg_skid_mode")
            if skid_mode == "Preset Skid":
                skid_key = st.selectbox("Select Skid Preset", list(SKID_LIBRARY.keys()), key="cfg_skid_preset")
                skid = SKID_LIBRARY[skid_key]
            else:
                mem_mode = st.radio("Base Membrane Source", ["Commercial Library", "Custom Spec"], horizontal=True, key="cfg_mem_mode")
                if mem_mode == "Commercial Library":
                    mem_key = st.selectbox("Base Membrane Element", list(MEMBRANE_LIBRARY.keys()), key="cfg_mem_preset")
                    base_mem = MEMBRANE_LIBRARY[mem_key]
                else:
                    area_m2 = st.number_input("Active Area / Element (m2)", min_value=1.0, max_value=100.0, step=0.5, key="cfg_mem_area")
                    a25 = st.number_input("Water Permeability A25 (LMH/bar)", min_value=0.2, max_value=15.0, step=0.1, key="cfg_mem_a25")
                    b25 = st.number_input("Salt Permeability B25 (LMH)", min_value=0.01, max_value=5.0, step=0.02, key="cfg_mem_b25")
                    base_mem = MembraneSpec("Custom-TFC", "Custom User Element", float(area_m2), float(a25), float(b25))

                n_stages = int(st.selectbox("Array Stages (1-3)", [1, 2, 3], key="cfg_custom_stages"))
                stage_specs = []
                for idx in range(1, n_stages + 1):
                    st.markdown(f"**Stage {idx}**")
                    s_pv = int(st.number_input(f"Stage {idx} Parallel Vessels", 1, 64, step=1, key=f"cfg_stg{idx}_pv"))
                    s_el = int(st.number_input(f"Stage {idx} Elements/Vessel", 1, 8, step=1, key=f"cfg_stg{idx}_el"))
                    s_boost = (
                        float(st.number_input(f"Stage {idx} Interstage Boost (bar)", 0.0, 15.0, step=0.25, key=f"cfg_stg{idx}_boost"))
                        if idx > 1
                        else 0.0
                    )
                    s_mem = _build_stage_membrane(idx, base_mem)
                    stage_specs.append(StageSpec(s_pv, s_el, s_mem, s_boost))

                p_eff = st.slider("Pump Hydraulic Efficiency", 0.30, 0.90, step=0.02, key="cfg_pump_eff")
                m_eff = st.slider("Motor / VFD Efficiency", 0.50, 0.98, step=0.01, key="cfg_motor_eff")

                pump_curve = None
                if st.checkbox("Enable Centrifugal Pump Curve Envelope", key="cfg_use_pump_curve"):
                    bep_q = st.number_input("BEP Flow (m3/hr)", min_value=1.0, max_value=250.0, step=0.5, key="cfg_bep_flow")
                    bep_h = st.number_input("BEP Head (bar)", min_value=2.0, max_value=40.0, step=0.5, key="cfg_bep_head")
                    bep_e = st.slider("BEP Hydraulic Efficiency", 0.35, 0.90, step=0.02, key="cfg_bep_eff")
                    shut_h = st.number_input("Shutoff Head (bar)", min_value=2.0, max_value=50.0, step=0.5, key="cfg_shutoff_head")
                    q_min_p = st.number_input("Min Allowable Pump Flow (m3/hr)", min_value=0.2, max_value=250.0, step=0.5, key="cfg_pump_min_q")
                    q_max_p = st.number_input("Max Allowable Pump Flow (m3/hr)", min_value=0.5, max_value=300.0, step=0.5, key="cfg_pump_max_q")
                    safe_bep_q = float(bep_q)
                    safe_bep_h = float(bep_h)
                    safe_min_q = max(0.1, min(float(q_min_p), safe_bep_q - 0.1))
                    safe_max_q = max(float(q_max_p), safe_bep_q + 0.5, safe_min_q + 0.5)
                    pump_curve = PumpCurveSpec(
                        design_flow_m3_hr=safe_bep_q,
                        design_head_bar=safe_bep_h,
                        bep_hydraulic_efficiency=float(bep_e),
                        shutoff_head_bar=max(float(shut_h), safe_bep_h),
                        min_flow_m3_hr=safe_min_q,
                        max_flow_m3_hr=safe_max_q,
                    )

                stage_lbl = "->".join(f"{s.parallel_vessels}" for s in stage_specs)
                skid = SkidConfiguration(
                    skid_name=f"Custom {n_stages}-Stage ({stage_lbl} PV)",
                    membrane=base_mem,
                    parallel_vessels=stage_specs[0].parallel_vessels,
                    elements_per_vessel=stage_specs[0].elements_per_vessel,
                    pump_name="Custom Multi-Stage Pump",
                    pump_hydraulic_efficiency=float(p_eff),
                    motor_vfd_efficiency=float(m_eff),
                    pump_nominal_flow_m3_hr=max(3.5 * stage_specs[0].parallel_vessels, 4.0),
                    stages=tuple(stage_specs),
                    pump_curve=pump_curve,
                )

        # 3. Operating Setpoints, Suction Head & Brine Recycle
        with st.expander("3. Operating Setpoints & Recycle", expanded=True):
            p_f = st.number_input("Feed Pressure (bar)", min_value=1.0, max_value=41.0, step=0.25, key="cfg_feed_pressure")
            q_f = st.number_input("Makeup Feed Flow (m3/hr)", min_value=0.5, max_value=250.0, step=0.25, key="cfg_feed_flow")
            p_suc = st.number_input("Pump Suction Pressure (bar)", min_value=0.0, max_value=10.0, step=0.2, key="cfg_suction_pressure")
            rec_frac = st.slider("Concentrate Recycle Fraction", 0.0, 0.85, step=0.05, key="cfg_recycle_frac")
            p_p = st.number_input("Permeate Backpressure (bar)", min_value=0.0, max_value=5.0, step=0.1, key="cfg_perm_pressure")
            ff = st.slider("Fouling / Compaction Factor (FF)", 0.10, 1.00, step=0.01, key="cfg_ff")
            spf = st.slider("Salt Passage Factor (SPF)", 0.50, 10.00, step=0.05, key="cfg_spf")

        # 4. Utilities, Antiscalant Transparency & Lifecycle CAPEX (LCOW)
        with st.expander("4. Utilities, Antiscalant & LCOW", expanded=False):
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
            anti_dose = st.number_input(
                "Antiscalant Dose (mg/L)",
                min_value=0.0,
                max_value=25.0,
                step=0.5,
                key="cfg_anti_dose",
            )
            if anti_on and float(anti_dose) <= 0.0:
                st.caption("Active antiscalant dose floored to 0.1 mg/L minimum.")
            anti_cost = st.number_input(f"Antiscalant Cost ({curr}/kg)", min_value=0.0, max_value=100000.0, step=100.0, key="cfg_anti_cost")
            treated_lsi_lim = st.number_input(
                "OEM/User Treated LSI Ceiling",
                min_value=0.0,
                max_value=2.5,
                step=0.1,
                key="cfg_treated_lsi_lim",
                help="User/OEM-verified antiscalant screening limit (not a dose-independent guarantee).",
            )

            if st.checkbox("Configure Lifecycle CAPEX & LCOW", key="cfg_show_capex_opts"):
                use_cust_capex = st.checkbox("Specify Custom Installed CAPEX", key="cfg_capex_custom")
                if use_cust_capex:
                    st.number_input(f"Installed CAPEX ({curr})", min_value=0.0, max_value=1e10, step=500_000.0, key="cfg_capex_val")
                st.number_input("Plant Lifetime (years)", min_value=1.0, max_value=40.0, step=1.0, key="cfg_plant_life")
                st.number_input("Real Discount Rate (%)", min_value=0.0, max_value=35.0, step=0.5, key="cfg_disc_rate_pct")
                st.number_input(f"Membrane Element Cost ({curr})", min_value=0.0, max_value=50_000_000.0, step=25_000.0, key="cfg_mem_cost")
                st.number_input("Replacement Interval (years)", min_value=0.5, max_value=15.0, step=0.5, key="cfg_repl_yr")
                st.number_input("Annual O&M (% of CAPEX)", min_value=0.0, max_value=25.0, step=0.5, key="cfg_om_pct")
                st.number_input(f"Brine Disposal ({curr}/m3)", min_value=0.0, max_value=10000.0, step=5.0, key="cfg_brine_cost")

        if not st.session_state.get("cfg_show_quickstart", True):
            if st.button("Show Quick-Start & Docs", key="qs_restore_btn", use_container_width=True):
                st.session_state["cfg_show_quickstart"] = True
                st.rerun()

    adv_ions_on = bool(st.session_state.get("cfg_adv_ions_on", False))
    mg = float(st.session_state.get("cfg_mg", 0.0)) if adv_ions_on else 0.0
    so4 = float(st.session_state.get("cfg_so4", 0.0)) if adv_ions_on else 0.0
    sio2 = float(st.session_state.get("cfg_sio2", 0.0)) if adv_ions_on else 0.0
    ba = float(st.session_state.get("cfg_ba", 0.0)) if adv_ions_on else 0.0
    sr = float(st.session_state.get("cfg_sr", 0.0)) if adv_ions_on else 0.0
    
    water = FeedWaterChemistry(
        name=str(st.session_state.get("cfg_water_preset", "Custom Feed Water")),
        tds_mg_L=float(tds),
        ph=float(ph),
        calcium_hardness_mg_L_caco3=float(ca),
        alkalinity_mg_L_caco3=float(alk),
        temperature_c=float(temp_c),
        magnesium_mg_L=float(mg) if mg > 0.0 else None,
        sulfate_mg_L=float(so4) if so4 > 0.0 else None,
        silica_mg_L=float(sio2) if sio2 > 0.0 else None,
        barium_mg_L=float(ba) if ba > 0.0 else None,
        strontium_mg_L=float(sr) if sr > 0.0 else None,
    )
    setpoints = OperatingSetpoints(
        feed_pressure_bar=float(p_f),
        feed_flow_m3_hr=float(q_f),
        permeate_pressure_bar=float(p_p),
        fouling_factor=float(ff),
        sub_nodes_per_element=4,
        salt_passage_factor=float(spf),
        suction_pressure_bar=float(p_suc),
        concentrate_recycle_fraction=float(rec_frac),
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
    safe_dose = max(0.1, float(anti_dose)) if anti_on else float(anti_dose)
    chemical = ChemicalDosingConfig(
        antiscalant_enabled=bool(anti_on),
        dose_mg_L=safe_dose,
        chemical_cost_per_kg=float(anti_cost),
        lsi_limit_treated=float(treated_lsi_lim),
    )
    
    use_cust_capex = bool(st.session_state.get("cfg_capex_custom", False))
    cust_capex = float(st.session_state.get("cfg_capex_val", 17_325_000.0)) if use_cust_capex else None
    life_yr = float(st.session_state.get("cfg_plant_life", 15.0))
    disc_pct = float(st.session_state.get("cfg_disc_rate_pct", 8.0))
    mem_cost = float(st.session_state.get("cfg_mem_cost", 480_000.0))
    repl_yr = float(st.session_state.get("cfg_repl_yr", 4.0))
    om_pct = float(st.session_state.get("cfg_om_pct", 3.5))
    brine_cost = float(st.session_state.get("cfg_brine_cost", 0.0))
    
    capex = LifecycleCapexConfig(
        installed_capex=float(cust_capex) if cust_capex is not None else None,
        plant_lifetime_years=float(life_yr),
        real_discount_rate=float(disc_pct) / 100.0,
        membrane_element_unit_cost=float(mem_cost),
        membrane_replacement_interval_years=float(repl_yr),
        annual_om_pct_of_capex=float(om_pct) / 100.0,
        brine_disposal_cost_per_m3=float(brine_cost),
    )
    return water, skid, setpoints, utility, chemical, capex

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

def build_quickstart_html() -> str:
    """Build CommonMark-safe dismissible Day-1 Quick-Start & non-monetary links strip."""
    raw_qs = f"""
    <div class="hc-quickstart-bar">
      <div class="hc-qs-text"><strong>Day-1 Quick-Start:</strong> Load a scenario preset below, explore multi-stage optimization, or calibrate directly from plant logs.</div>
      <div class="hc-qs-links">
        <a class="hc-qs-link" href="{APP_HELP_URL}" target="_blank" rel="noopener noreferrer">Quick-Start &amp; Docs &#8599;</a>
        <a class="hc-qs-link" href="{APP_REPO_URL}" target="_blank" rel="noopener noreferrer">GitHub Repo &#8599;</a>
        <a class="hc-qs-link" href="{APP_BUG_URL}" target="_blank" rel="noopener noreferrer">Feedback &amp; Ideas &#8599;</a>
      </div>
    </div>
    """
    return clean_html_block(raw_qs)

def build_footer_html() -> str:
    """Build CommonMark-safe, understated engineering attribution footer."""
    raw_footer = f"""
    <div class="hc-footer">
      <strong>HydroCore-RO v{escape(APP_VERSION)}</strong> &middot; {escape(PROJECT_METADATA['license'])} License (&copy; {_copyright_years()}) &middot;
      Engineered by <strong>{escape(PROJECT_METADATA['author'])}</strong>
      (<a href="{PROJECT_METADATA['orcid_url']}" target="_blank" rel="noopener noreferrer">ORCID {escape(PROJECT_METADATA['orcid'])}</a>) &middot;
      {escape(PROJECT_METADATA['affiliation'])} &middot;
      <a href="{APP_HELP_URL}" target="_blank" rel="noopener noreferrer">Docs &#8599;</a> &middot;
      <a href="{APP_REPO_URL}" target="_blank" rel="noopener noreferrer">GitHub &#8599;</a> &middot;
      <a href="{APP_DOI_URL}" target="_blank" rel="noopener noreferrer">DOI {escape(APP_DOI)} &#8599;</a> &middot;
      <a href="{APP_DISCUSSIONS_URL}" target="_blank" rel="noopener noreferrer">Feedback &#8599;</a>
    </div>
    """
    return clean_html_block(raw_footer)

def main() -> None:
    st.set_page_config(
        page_title="HydroCore-RO | Industrial RO Process Simulator",
        page_icon=str(_FAVICON_PATH) if _FAVICON_PATH.exists() else "💧",
        layout="wide",
        initial_sidebar_state="expanded",
        menu_items={
            "Get Help": APP_HELP_URL,
            "Report a bug": APP_BUG_URL,
            "About": APP_ABOUT_MD,
        },
    )

    _init_session_defaults()
    st.markdown(get_global_css(), unsafe_allow_html=True)

    water, skid, setpoints, utility, chemical, capex = _render_sidebar()
    sim = simulate_ro_skid(water, skid, setpoints)
    econ = evaluate_economics(sim, skid, utility, chemical, capex=capex)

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

    if st.session_state.get("cfg_show_quickstart", True):
        st.markdown('<div class="hc-qs-anchor"></div>', unsafe_allow_html=True)
        qs_c1, qs_c2 = st.columns([5.2, 0.9])
        qs_c1.markdown(build_quickstart_html(), unsafe_allow_html=True)
        if qs_c2.button("Dismiss", key="qs_dismiss_btn", use_container_width=True):
            _queue_updates({"cfg_show_quickstart": False})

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
            "cfg_mg": float(w_obj.magnesium_mg_L or 0.0),
            "cfg_so4": float(w_obj.sulfate_mg_L or 0.0),
            "cfg_sio2": float(w_obj.silica_mg_L or 0.0),
            "cfg_ba": float(w_obj.barium_mg_L or 0.0),
            "cfg_sr": float(w_obj.strontium_mg_L or 0.0),
        }
        if "Sagir" in preset_name:
            updates.update(
                {
                    "cfg_feed_pressure": float(SAGIR_BASELINE_SETPOINTS.feed_pressure_bar),
                    "cfg_feed_flow": float(SAGIR_BASELINE_SETPOINTS.feed_flow_m3_hr),
                    "cfg_ff": float(SAGIR_BASELINE_SETPOINTS.fouling_factor),
                    "cfg_spf": 1.0,
                    "cfg_suction_pressure": 0.0,
                    "cfg_recycle_frac": 0.0,
                }
            )
        _queue_updates(updates)

    def _match_membrane_preset(mem: MembraneSpec) -> Optional[str]:
        for m_key, m_val in MEMBRANE_LIBRARY.items():
            if mem == m_val:
                return m_key
        return None

    def _apply_opt_setpoints(
        p_opt: float,
        q_opt: float,
        boost_opt: Optional[float] = None,
        opt_skid: Optional[SkidConfiguration] = None,
    ) -> None:
        updates: Dict[str, Any] = {
            "cfg_feed_pressure": round(float(p_opt), 3),
            "cfg_feed_flow": round(float(q_opt), 3),
            "active_workspace": WORKSPACES[0],
        }
        if opt_skid is not None and len(opt_skid.stages) > 1 and boost_opt is not None:
            curr_boost = skid.stages[1].interstage_boost_bar if len(skid.stages) > 1 else 0.0
            if abs(float(boost_opt) - curr_boost) > 1e-3:
                updates.update(
                    {
                        "cfg_skid_mode": "Custom Builder",
                        "cfg_custom_stages": len(opt_skid.stages),
                        "cfg_pump_eff": float(opt_skid.pump_hydraulic_efficiency),
                        "cfg_motor_eff": float(opt_skid.motor_vfd_efficiency),
                    }
                )
                base_match = _match_membrane_preset(opt_skid.membrane)
                if base_match is not None:
                    updates["cfg_mem_mode"] = "Commercial Library"
                    updates["cfg_mem_preset"] = base_match
                else:
                    updates["cfg_mem_mode"] = "Custom Spec"
                    updates["cfg_mem_area"] = float(opt_skid.membrane.active_area_m2)
                    updates["cfg_mem_a25"] = float(opt_skid.membrane.a25_lmh_bar)
                    updates["cfg_mem_b25"] = float(opt_skid.membrane.b25_lmh)

                for idx, stg in enumerate(opt_skid.stages, start=1):
                    updates[f"cfg_stg{idx}_pv"] = int(stg.parallel_vessels)
                    updates[f"cfg_stg{idx}_el"] = int(stg.elements_per_vessel)
                    if idx > 1:
                        updates[f"cfg_stg{idx}_boost"] = round(float(stg.interstage_boost_bar), 3)
                    if stg.membrane is None:
                        updates[f"cfg_stg{idx}_mem_mode"] = "Inherit Base"
                    else:
                        stg_match = _match_membrane_preset(stg.membrane)
                        if stg_match is not None:
                            updates[f"cfg_stg{idx}_mem_mode"] = "Commercial Library"
                            updates[f"cfg_stg{idx}_mem_preset"] = stg_match
                        else:
                            updates[f"cfg_stg{idx}_mem_mode"] = "Custom Spec"
                            updates[f"cfg_stg{idx}_area"] = float(stg.membrane.active_area_m2)
                            updates[f"cfg_stg{idx}_a25"] = float(stg.membrane.a25_lmh_bar)
                            updates[f"cfg_stg{idx}_b25"] = float(stg.membrane.b25_lmh)

                if opt_skid.pump_curve is not None:
                    pc = opt_skid.pump_curve
                    updates.update(
                        {
                            "cfg_use_pump_curve": True,
                            "cfg_bep_flow": float(pc.design_flow_m3_hr),
                            "cfg_bep_head": float(pc.design_head_bar),
                            "cfg_bep_eff": float(pc.bep_hydraulic_efficiency),
                            "cfg_shutoff_head": float(pc.shutoff_head_bar),
                            "cfg_pump_min_q": float(pc.min_flow_m3_hr),
                            "cfg_pump_max_q": float(pc.max_flow_m3_hr),
                        }
                    )
                else:
                    updates["cfg_use_pump_curve"] = False
        _queue_updates(updates)

    def _enable_antiscalant() -> None:
        _queue_updates({"cfg_anti_on": True})
    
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
        render_optimization_view(
            water,
            skid,
            setpoints,
            utility,
            chemical,
            _apply_opt_setpoints,
            capex=capex,
            on_enable_antiscalant=_enable_antiscalant,
        )
    elif active_ws == WORKSPACES[2]:
        render_analytics_view(sim, water, skid, setpoints, utility, chemical, capex=capex)
    elif active_ws == WORKSPACES[3]:
        render_diagnostics_view(sim, water, skid, setpoints, chemical, _sync_calibrated)
    elif active_ws == WORKSPACES[4]:
        render_telemetry_view(_apply_telemetry_values, _set_telemetry_mode)
    else:
        render_code_vault_view()

    st.markdown(build_footer_html(), unsafe_allow_html=True)


if __name__ == "__main__":
    main()
