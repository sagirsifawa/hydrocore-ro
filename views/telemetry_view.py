"""
Workspace 5: Cloud-Safe Unified Telemetry & Historian Ingestion Hub.
Configures all 4 ingestion modes and synchronizes telemetry into simulator state.
"""

from __future__ import annotations

from typing import Dict

import pandas as pd
import streamlit as st

from adapters.telemetry import (
    DEFAULT_CSV_COLUMN_MAP,
    DEFAULT_REST_FIELD_MAP,
    HistorianRow,
    fetch_open_meteo_thermal_state,
    fetch_rest_telemetry,
    generate_sample_historian_csv,
    parse_historian_csv,
)

TELEMETRY_MODES = [
    "Engineering Design & Stress-Test",
    "Live Site-Climate + Tank Thermal Exchange (Open-Meteo)",
    "Plant Historian CSV Ingestion & Replay",
    "Live IIoT HTTP/JSON REST Endpoint",
]


def render_telemetry_view(
    on_apply_telemetry_values: callable,
    on_set_mode: callable,
) -> None:
    st.subheader("Unified Telemetry & Data Ingestion Hub")
    active_mode = st.session_state.get("telemetry_mode", TELEMETRY_MODES[0])
    idx_mode = TELEMETRY_MODES.index(active_mode) if active_mode in TELEMETRY_MODES else 0

    selected_mode = st.radio(
        "Active Ingestion Pipeline Mode",
        TELEMETRY_MODES,
        index=idx_mode,
        key="tel_mode_radio",
    )
    if selected_mode != active_mode:
        on_set_mode(selected_mode)

    st.divider()

    # Mode 1
    if selected_mode == TELEMETRY_MODES[0]:
        st.info(
            "**Engineering Design & Stress-Test Mode active.** All feed water, skid, and operating setpoints "
            "are controlled deterministically from the left configuration sidebar or 1-click presets."
        )

    # Mode 2: Open-Meteo
    elif selected_mode == TELEMETRY_MODES[1]:
        st.markdown("### Live Site-Climate + Holding-Tank Thermal Exchange (Open-Meteo)")
        c1, c2, c3, c4 = st.columns(4)
        lat = c1.number_input("Site Latitude", min_value=-90.0, max_value=90.0, value=float(st.session_state.get("tel_lat", 12.88)), format="%.4f", key="tel_lat_in")
        lon = c2.number_input("Site Longitude", min_value=-180.0, max_value=180.0, value=float(st.session_state.get("tel_lon", 5.02)), format="%.4f", key="tel_lon_in")
        bh_base = c3.number_input("Borehole Baseline Temp (deg C)", min_value=5.0, max_value=45.0, value=26.5, step=0.5, key="tel_bh_base")
        tau_res = c4.number_input("Tank Residence Time (hr)", min_value=0.0, max_value=72.0, value=4.0, step=0.5, key="tel_tau_res")

        c5, c6 = st.columns(2)
        tau_exch = c5.number_input("Tank Thermal Time Constant (hr)", min_value=1.0, max_value=72.0, value=12.0, step=1.0, key="tel_tau_exch")
        use_manual_ovr = c6.checkbox("Override with Manual RTD/Thermometer Reading", value=False, key="tel_man_ovr_chk")
        manual_val = (
            st.number_input("Manual Thermometer Feed Temp (deg C)", min_value=1.0, max_value=60.0, value=28.0, step=0.5, key="tel_man_temp")
            if use_manual_ovr
            else None
        )

        if st.button("Fetch Live Open-Meteo & Sync Feed Temperature", type="primary", key="tel_meteo_btn"):
            st.session_state["tel_lat"] = lat
            st.session_state["tel_lon"] = lon
            with st.spinner("Polling Open-Meteo forecast API..."):
                est = fetch_open_meteo_thermal_state(
                    latitude=lat,
                    longitude=lon,
                    borehole_baseline_c=bh_base,
                    tank_residence_hr=tau_res,
                    thermal_time_constant_hr=tau_exch,
                    manual_override_temp_c=manual_val,
                )
            st.session_state["last_meteo_est"] = est
            on_apply_telemetry_values({"cfg_temp_c": round(est.effective_feed_temp_c, 2)}, selected_mode)

        if "last_meteo_est" in st.session_state:
            est = st.session_state["last_meteo_est"]
            if est.offline_fallback:
                st.warning(est.status_message)
            else:
                st.success(f"{est.status_message} (Observed at {est.observed_at_iso})")
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Live Ambient Air", f"{est.ambient_temp_c:.1f} deg C")
            m2.metric("24h Diurnal Mean", f"{est.diurnal_mean_temp_c:.1f} deg C")
            m3.metric("Estimated Tank Feed", f"{est.estimated_feed_temp_c:.2f} deg C", f"alpha={est.exchange_fraction:.2f}")
            m4.metric("Active Simulator Temp", f"{est.effective_feed_temp_c:.2f} deg C")

    # Mode 3: Historian CSV
    elif selected_mode == TELEMETRY_MODES[2]:
        st.markdown("### Plant Historian CSV Ingestion & Replay")
        d1, d2 = st.columns([1, 2])
        d1.download_button(
            "Download Sample CSV Template",
            data=generate_sample_historian_csv().encode("utf-8"),
            file_name="sagir_plant_historian_sample.csv",
            mime="text/csv",
            use_container_width=True,
        )
        uploaded = d2.file_uploader("Upload Factory Historian CSV", type=["csv"], key="tel_csv_upload")

        if uploaded is not None:
            raw_text = uploaded.getvalue().decode("utf-8", errors="replace")
            pre = parse_historian_csv(raw_text)
            cols = pre.detected_columns
            if cols:
                with st.expander("Column Mapping (Auto-Detected by Default)", expanded=bool(pre.warnings and not pre.rows)):
                    cmap: Dict[str, str] = {}
                    m_cols = st.columns(3)
                    for i, (target, default_col) in enumerate(DEFAULT_CSV_COLUMN_MAP.items()):
                        choices = ["(none)"] + cols
                        def_idx = choices.index(default_col) if default_col in choices else 0
                        picked = m_cols[i % 3].selectbox(target, choices, index=def_idx, key=f"csv_map_{target}")
                        if picked != "(none)":
                            cmap[target] = picked
                parsed = parse_historian_csv(raw_text, cmap)
            else:
                parsed = pre

            for w in parsed.warnings:
                st.warning(w)
            if parsed.row_errors:
                with st.expander(f"Skipped Malformed Rows ({len(parsed.row_errors)})"):
                    for err in parsed.row_errors:
                        st.text(err)

            if parsed.rows:
                st.session_state["historian_rows"] = parsed.rows
                st.success(f"Loaded {len(parsed.rows)} validated historian snapshots.")

        hist_rows = st.session_state.get("historian_rows", [])
        if hist_rows:
            hist_df = pd.DataFrame(
                [
                    {
                        "Timestamp": r.timestamp,
                        "P_feed (bar)": r.feed_pressure_bar,
                        "P_conc (bar)": round(r.concentrate_pressure_bar, 2) if r.concentrate_pressure_bar is not None else None,
                        "Obs/Derived dP (bar)": round(r.observed_dp_bar, 3) if r.observed_dp_bar is not None else None,
                        "Q_feed (m3/hr)": r.feed_flow_m3_hr,
                        "Q_perm (m3/hr)": r.permeate_flow_m3_hr,
                        "Feed TDS (mg/L)": r.feed_tds_mg_L,
                        "Perm TDS (mg/L)": r.permeate_tds_mg_L,
                        "Temp (deg C)": r.temperature_c,
                    }
                    for r in hist_rows
                ]
            )
            st.dataframe(hist_df, use_container_width=True, hide_index=True)

            labels = [f"#{i + 1} | {r.timestamp} (Qp={r.permeate_flow_m3_hr:.2f}, T={r.temperature_c:.1f} C)" for i, r in enumerate(hist_rows)]
            picked_idx = st.selectbox("Historical Snapshot Replay Selector", range(len(hist_rows)), format_func=lambda i: labels[i], key="tel_hist_idx")
            chosen: HistorianRow = hist_rows[picked_idx]

            if st.button("Replay Selected Snapshot in Simulator", type="primary", key="tel_replay_btn"):
                on_apply_telemetry_values(
                    {
                        "cfg_feed_pressure": chosen.feed_pressure_bar,
                        "cfg_feed_flow": chosen.feed_flow_m3_hr,
                        "cfg_tds": chosen.feed_tds_mg_L,
                        "cfg_temp_c": chosen.temperature_c,
                        "cfg_ph": chosen.ph,
                        "cfg_ca": chosen.calcium_hardness_mg_L_caco3,
                        "cfg_alk": chosen.alkalinity_mg_L_caco3,
                        "diag_obs_dp_override": round(float(chosen.observed_dp_bar), 3) if chosen.observed_dp_bar is not None else 0.0,
                    },
                    selected_mode,
                )

    # Mode 4: HTTP/JSON REST
    else:
        st.markdown("### Live IIoT HTTP/JSON REST Gateway")
        url_in = st.text_input("HTTP/HTTPS JSON Endpoint URL", value="https://example.com/api/ro-telemetry", key="tel_rest_url")
        timeout_in = st.number_input("Request Timeout (seconds)", min_value=1.0, max_value=20.0, value=5.0, step=0.5, key="tel_rest_to")

        with st.expander("Optional Authentication & Custom HTTP Headers"):
            a1, a2, a3 = st.columns(3)
            bearer_tok = a1.text_input("Bearer Token (optional)", value="", type="password", key="tel_rest_bearer")
            hdr_name = a2.text_input("Custom Header Name (optional)", value="", key="tel_rest_hdr_name")
            hdr_val = a3.text_input("Custom Header Value", value="", type="password", key="tel_rest_hdr_val")

        with st.expander("JSON Field / Dot-Path Mapping"):
            fmap: Dict[str, str] = {}
            r_cols = st.columns(2)
            for i, (k, d_path) in enumerate(DEFAULT_REST_FIELD_MAP.items()):
                fmap[k] = r_cols[i % 2].text_input(f"JSON path for {k}", value=d_path, key=f"rest_map_{k}")

        if st.button("Poll IIoT Endpoint & Sync Telemetry", type="primary", key="tel_rest_btn"):
            extra_hdrs = {hdr_name.strip(): hdr_val} if hdr_name.strip() and hdr_val else None
            with st.spinner("Polling remote IIoT REST endpoint..."):
                res = fetch_rest_telemetry(
                    url_in,
                    fmap,
                    timeout_in,
                    bearer_token=bearer_tok or None,
                    extra_headers=extra_hdrs,
                )
            st.session_state["last_rest_res"] = res
            if res.success and res.mapped_values:
                key_map = {
                    "feed_pressure_bar": "cfg_feed_pressure",
                    "feed_flow_m3_hr": "cfg_feed_flow",
                    "feed_tds_mg_L": "cfg_tds",
                    "temperature_c": "cfg_temp_c",
                    "ph": "cfg_ph",
                    "calcium_hardness_mg_L_caco3": "cfg_ca",
                    "alkalinity_mg_L_caco3": "cfg_alk",
                    "observed_dp_bar": "diag_obs_dp_override",
                }
                updates = {key_map[k]: v for k, v in res.mapped_values.items() if k in key_map}
                if updates:
                    on_apply_telemetry_values(updates, selected_mode)

        if "last_rest_res" in st.session_state:
            rr = st.session_state["last_rest_res"]
            if rr.success:
                st.success(f"Fetched at {rr.fetched_at_iso}: {rr.mapped_values}")
                if rr.error_message:
                    st.info(rr.error_message)
            else:
                st.error(rr.error_message)
            if rr.raw_payload_preview:
                st.code(rr.raw_payload_preview, language="json")
