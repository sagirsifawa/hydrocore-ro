"""
Responsive dynamic SVG Process Flow Diagram (PFD) schematic for HydroCore-RO.
All colors originate from views.design_tokens.TOKENS.
"""

from __future__ import annotations

from html import escape

from engines.economics import ChemicalDosingConfig, EconomicSummary, UtilityTariffConfig
from engines.models import SimulationResult, SkidConfiguration
from views.design_tokens import TOKENS, clean_html_block, semantic_lsi_tone


def _render_single_stage_no_recycle_svg(
    sim: SimulationResult,
    skid: SkidConfiguration,
    utility: UtilityTariffConfig,
    chemical: ChemicalDosingConfig,
    active_pump_kw: float,
    active_pump_sec: float,
) -> str:
    t = TOKENS
    lsi_lim = chemical.effective_lsi_limit
    lsi_fg, lsi_bg, lsi_bd = semantic_lsi_tone(sim.tail_wall_lsi.lsi, lsi_lim)

    pump_mode_txt = "VFD ACTIVE" if utility.vfd_enabled else "VALVE THROTTLED"
    pump_badge_bg = t.emerald_bg if utility.vfd_enabled else t.amber_bg
    pump_badge_fg = t.emerald if utility.vfd_enabled else t.amber

    chem_txt = (
        f"Antiscalant: {chemical.dose_mg_L:.1f} mg/L"
        if chemical.antiscalant_enabled
        else "Antiscalant: OFF"
    )
    chem_stroke = t.teal_accent if chemical.antiscalant_enabled else t.ink_muted

    mem_label = escape(f"{skid.parallel_vessels} PV x {skid.elements_per_vessel} El ({skid.membrane.model_name})")
    area_label = f"{skid.total_area_m2:.1f} m2 Active Area"

    raw_html = f"""
    <div style="background:{t.bg_surface};border:1px solid {t.border_hairline};border-radius:{t.radius_lg};padding:10px 12px;margin-bottom:12px;">
      <svg class="hc-pfd-desktop" viewBox="0 0 980 315" width="100%" xmlns="http://www.w3.org/2000/svg" font-family="Inter, Segoe UI, Arial, sans-serif">
        <defs>
          <marker id="arrBlue" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="{t.accent_primary}"/>
          </marker>
          <marker id="arrTeal" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="{t.teal_accent}"/>
          </marker>
          <marker id="arrAmber" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="{lsi_fg}"/>
          </marker>
        </defs>

        <rect x="20" y="108" width="136" height="96" rx="10" fill="{t.bg_elevated}" stroke="{t.border_strong}" stroke-width="1.6"/>
        <text x="88" y="131" text-anchor="middle" font-size="12" font-weight="700" fill="{t.ink_primary}">RAW FEED</text>
        <text x="88" y="152" text-anchor="middle" font-size="11.5" font-weight="600" fill="{t.accent_primary}">{sim.feed_stream.flow_m3_hr:.2f} m3/hr</text>
        <text x="88" y="170" text-anchor="middle" font-size="11" fill="{t.ink_secondary}">TDS: {sim.feed_stream.tds_mg_L:.0f} mg/L</text>
        <text x="88" y="187" text-anchor="middle" font-size="10.5" fill="{t.ink_muted}">T={sim.feed_stream.temperature_c:.1f} C | pH {sim.feed_lsi.ph_actual:.2f}</text>

        <line x1="156" y1="156" x2="246" y2="156" stroke="{t.accent_primary}" stroke-width="3" marker-end="url(#arrBlue)"/>

        <rect x="160" y="34" width="144" height="44" rx="8" fill="{t.bg_subtle}" stroke="{chem_stroke}" stroke-width="1.3"/>
        <text x="232" y="53" text-anchor="middle" font-size="10.5" font-weight="700" fill="{t.ink_primary}">CHEMICAL DOSING</text>
        <text x="232" y="69" text-anchor="middle" font-size="10" fill="{chem_stroke}">{escape(chem_txt)}</text>
        <line x1="214" y1="78" x2="214" y2="150" stroke="{chem_stroke}" stroke-width="1.6" stroke-dasharray="4 3"/>

        <circle cx="292" cy="156" r="38" fill="{t.accent_soft}" stroke="{t.accent_primary}" stroke-width="2"/>
        <polygon points="280,140 314,156 280,172" fill="{t.accent_primary}"/>
        <rect x="242" y="202" width="100" height="22" rx="6" fill="{pump_badge_bg}" stroke="{pump_badge_fg}" stroke-width="1"/>
        <text x="292" y="217" text-anchor="middle" font-size="9.5" font-weight="700" fill="{pump_badge_fg}">{pump_mode_txt}</text>
        <text x="292" y="241" text-anchor="middle" font-size="11" font-weight="600" fill="{t.ink_primary}">{sim.feed_stream.pressure_bar:.2f} bar | {active_pump_kw:.2f} kW</text>
        <text x="292" y="257" text-anchor="middle" font-size="10" fill="{t.ink_muted}">SEC: {active_pump_sec:.2f} kWh/m3</text>

        <line x1="330" y1="156" x2="430" y2="156" stroke="{t.accent_primary}" stroke-width="3" marker-end="url(#arrBlue)"/>
        <text x="380" y="146" text-anchor="middle" font-size="10.5" font-weight="600" fill="{t.ink_secondary}">Pi_f={sim.feed_stream.osmotic_pressure_bar:.2f} bar</text>

        <rect x="436" y="96" width="234" height="120" rx="14" fill="{t.bg_surface}" stroke="{t.accent_primary}" stroke-width="2.2"/>
        <line x1="436" y1="126" x2="670" y2="186" stroke="{t.border_strong}" stroke-width="1.6" stroke-dasharray="6 4"/>
        <text x="553" y="122" text-anchor="middle" font-size="12" font-weight="700" fill="{t.ink_primary}">RO MEMBRANE ARRAY</text>
        <text x="553" y="142" text-anchor="middle" font-size="11" font-weight="600" fill="{t.accent_primary}">{mem_label}</text>
        <text x="553" y="160" text-anchor="middle" font-size="10.5" fill="{t.ink_secondary}">{area_label}</text>
        <text x="553" y="178" text-anchor="middle" font-size="10.5" fill="{t.ink_secondary}">Flux={sim.average_flux_lmh:.1f} LMH | dP={sim.total_dp_bar:.2f} bar</text>
        <text x="553" y="198" text-anchor="middle" font-size="10.5" font-weight="600" fill="{t.teal_accent}">Recovery: {sim.recovery_pct:.1f}% | Rej: {sim.overall_salt_rejection_pct:.2f}%</text>

        <path d="M 670 124 L 760 124 L 760 78 L 792 78" fill="none" stroke="{t.teal_accent}" stroke-width="3" marker-end="url(#arrTeal)"/>
        <rect x="798" y="30" width="164" height="96" rx="10" fill="{t.teal_soft}" stroke="{t.teal_accent}" stroke-width="1.6"/>
        <text x="880" y="53" text-anchor="middle" font-size="12" font-weight="700" fill="{t.teal_accent}">PERMEATE PRODUCT</text>
        <text x="880" y="74" text-anchor="middle" font-size="12" font-weight="700" fill="{t.ink_primary}">{sim.permeate_stream.flow_m3_hr:.2f} m3/hr</text>
        <text x="880" y="93" text-anchor="middle" font-size="11" fill="{t.ink_secondary}">TDS: {sim.permeate_stream.tds_mg_L:.2f} mg/L</text>
        <text x="880" y="110" text-anchor="middle" font-size="10" fill="{t.ink_muted}">Pp={sim.permeate_stream.pressure_bar:.2f} bar | TCFw={sim.tcf_water:.2f}</text>

        <path d="M 670 188 L 760 188 L 760 226 L 792 226" fill="none" stroke="{lsi_fg}" stroke-width="3" marker-end="url(#arrAmber)"/>
        <rect x="798" y="176" width="164" height="106" rx="10" fill="{lsi_bg}" stroke="{lsi_bd}" stroke-width="1.6"/>
        <text x="880" y="198" text-anchor="middle" font-size="12" font-weight="700" fill="{lsi_fg}">CONCENTRATE BRINE</text>
        <text x="880" y="218" text-anchor="middle" font-size="11.5" font-weight="700" fill="{t.ink_primary}">{sim.concentrate_stream.flow_m3_hr:.2f} m3/hr</text>
        <text x="880" y="236" text-anchor="middle" font-size="11" fill="{t.ink_secondary}">TDS: {sim.concentrate_stream.tds_mg_L:.0f} mg/L</text>
        <text x="880" y="254" text-anchor="middle" font-size="10.5" font-weight="700" fill="{lsi_fg}">Tail LSI: {sim.tail_wall_lsi.lsi:+.2f} (Lim {lsi_lim:+.2f})</text>
        <text x="880" y="271" text-anchor="middle" font-size="10" fill="{t.ink_muted}">Pc={sim.concentrate_stream.pressure_bar:.2f} bar | CF={sim.concentration_factor:.2f}x</text>
      </svg>

      <svg class="hc-pfd-mobile" viewBox="0 0 380 556" width="100%" xmlns="http://www.w3.org/2000/svg" font-family="Inter, Segoe UI, Arial, sans-serif">
        <defs>
          <marker id="mArrBlue" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="{t.accent_primary}"/>
          </marker>
          <marker id="mArrTeal" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="{t.teal_accent}"/>
          </marker>
          <marker id="mArrLsi" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="{lsi_fg}"/>
          </marker>
        </defs>
        <rect x="20" y="10" width="340" height="78" rx="10" fill="{t.bg_elevated}" stroke="{t.border_strong}" stroke-width="1.6"/>
        <text x="190" y="30" text-anchor="middle" font-size="12.5" font-weight="700" fill="{t.ink_primary}">RAW FEED ({sim.feed_stream.flow_m3_hr:.2f} m3/hr)</text>
        <text x="190" y="51" text-anchor="middle" font-size="11.5" fill="{t.ink_secondary}">TDS: {sim.feed_stream.tds_mg_L:.0f} mg/L | Pi_f: {sim.feed_stream.osmotic_pressure_bar:.2f} bar</text>
        <text x="190" y="71" text-anchor="middle" font-size="11" fill="{t.ink_muted}">T = {sim.feed_stream.temperature_c:.1f} C | pH {sim.feed_lsi.ph_actual:.2f}</text>
        <line x1="150" y1="88" x2="150" y2="140" stroke="{t.accent_primary}" stroke-width="2.6" marker-end="url(#mArrBlue)"/>
        <rect x="192" y="96" width="168" height="36" rx="8" fill="{t.bg_subtle}" stroke="{chem_stroke}" stroke-width="1.2"/>
        <text x="276" y="118" text-anchor="middle" font-size="10.5" font-weight="600" fill="{chem_stroke}">{escape(chem_txt)}</text>
        <line x1="150" y1="114" x2="192" y2="114" stroke="{chem_stroke}" stroke-width="1.5" stroke-dasharray="4 3"/>
        <circle cx="150" cy="174" r="30" fill="{t.accent_soft}" stroke="{t.accent_primary}" stroke-width="2"/>
        <polygon points="140,160 168,174 140,188" fill="{t.accent_primary}"/>
        <rect x="192" y="148" width="168" height="22" rx="6" fill="{pump_badge_bg}" stroke="{pump_badge_fg}" stroke-width="1"/>
        <text x="276" y="163" text-anchor="middle" font-size="10" font-weight="700" fill="{pump_badge_fg}">{pump_mode_txt}</text>
        <text x="276" y="187" text-anchor="middle" font-size="11.5" font-weight="600" fill="{t.ink_primary}">{sim.feed_stream.pressure_bar:.2f} bar | {active_pump_kw:.2f} kW</text>
        <text x="276" y="204" text-anchor="middle" font-size="11" fill="{t.ink_muted}">SEC: {active_pump_sec:.2f} kWh/m3</text>
        <line x1="150" y1="204" x2="150" y2="244" stroke="{t.accent_primary}" stroke-width="2.6" marker-end="url(#mArrBlue)"/>
        <rect x="20" y="248" width="340" height="106" rx="12" fill="{t.bg_surface}" stroke="{t.accent_primary}" stroke-width="2"/>
        <text x="190" y="270" text-anchor="middle" font-size="12.5" font-weight="700" fill="{t.ink_primary}">RO MEMBRANE ARRAY</text>
        <text x="190" y="291" text-anchor="middle" font-size="11.5" font-weight="600" fill="{t.accent_primary}">{mem_label}</text>
        <text x="190" y="311" text-anchor="middle" font-size="11" fill="{t.ink_secondary}">{area_label} | Flux: {sim.average_flux_lmh:.1f} LMH | dP: {sim.total_dp_bar:.2f} bar</text>
        <text x="190" y="333" text-anchor="middle" font-size="11.5" font-weight="600" fill="{t.teal_accent}">Recovery: {sim.recovery_pct:.1f}% | Rejection: {sim.overall_salt_rejection_pct:.2f}%</text>
        <path d="M 120 354 L 120 376 L 97 376 L 97 398" fill="none" stroke="{t.teal_accent}" stroke-width="2.6" marker-end="url(#mArrTeal)"/>
        <path d="M 260 354 L 260 376 L 283 376 L 283 398" fill="none" stroke="{lsi_fg}" stroke-width="2.6" marker-end="url(#mArrLsi)"/>
        <rect x="12" y="404" width="170" height="136" rx="10" fill="{t.teal_soft}" stroke="{t.teal_accent}" stroke-width="1.6"/>
        <text x="97" y="427" text-anchor="middle" font-size="12" font-weight="700" fill="{t.teal_accent}">PERMEATE</text>
        <text x="97" y="451" text-anchor="middle" font-size="13.5" font-weight="700" fill="{t.ink_primary}">{sim.permeate_stream.flow_m3_hr:.2f} m3/hr</text>
        <text x="97" y="474" text-anchor="middle" font-size="11.5" fill="{t.ink_secondary}">TDS: {sim.permeate_stream.tds_mg_L:.2f} mg/L</text>
        <text x="97" y="495" text-anchor="middle" font-size="11" fill="{t.ink_muted}">Pp: {sim.permeate_stream.pressure_bar:.2f} bar</text>
        <text x="97" y="515" text-anchor="middle" font-size="11" fill="{t.ink_muted}">TCFw: {sim.tcf_water:.2f}</text>
        <rect x="198" y="404" width="170" height="136" rx="10" fill="{lsi_bg}" stroke="{lsi_bd}" stroke-width="1.6"/>
        <text x="283" y="427" text-anchor="middle" font-size="12" font-weight="700" fill="{lsi_fg}">CONCENTRATE</text>
        <text x="283" y="451" text-anchor="middle" font-size="13.5" font-weight="700" fill="{t.ink_primary}">{sim.concentrate_stream.flow_m3_hr:.2f} m3/hr</text>
        <text x="283" y="474" text-anchor="middle" font-size="11.5" fill="{t.ink_secondary}">TDS: {sim.concentrate_stream.tds_mg_L:.0f} mg/L</text>
        <text x="283" y="495" text-anchor="middle" font-size="11.5" font-weight="700" fill="{lsi_fg}">Tail LSI: {sim.tail_wall_lsi.lsi:+.2f}</text>
        <text x="283" y="515" text-anchor="middle" font-size="10.5" fill="{t.ink_muted}">Lim {lsi_lim:+.2f} | CF {sim.concentration_factor:.2f}x</text>
      </svg>
    </div>
    """
    return clean_html_block(raw_html)


def render_pfd_svg(
    sim: SimulationResult,
    skid: SkidConfiguration,
    utility: UtilityTariffConfig,
    chemical: ChemicalDosingConfig,
    econ: EconomicSummary | None = None,
) -> str:
    """Build a scalable, live-annotated SVG PFD supporting multi-stage arrays and brine recycle."""
    t = TOKENS
    lsi_lim = chemical.effective_lsi_limit
    lsi_fg, lsi_bg, lsi_bd = semantic_lsi_tone(sim.tail_wall_lsi.lsi, lsi_lim)

    if econ is not None:
        active_pump_kw = econ.vfd_pump_power_kw if utility.vfd_enabled else econ.fixed_speed_pump_power_kw
    elif utility.vfd_enabled:
        active_pump_kw = sim.electrical_power_kw
    else:
        p_fixed_bar = max(sim.feed_stream.pressure_bar, utility.fixed_speed_pump_pressure_bar)
        q_f_s = (sim.mixed_feed_flow_m3_hr if sim.mixed_feed_flow_m3_hr > 0.0 else sim.feed_stream.flow_m3_hr) / 3600.0
        active_pump_kw = ((p_fixed_bar * 1.0e5 * q_f_s) * 1.0e-3) / (
            skid.pump_hydraulic_efficiency * skid.motor_vfd_efficiency
        )
    active_pump_sec = (
        active_pump_kw / sim.permeate_stream.flow_m3_hr
        if sim.permeate_stream.flow_m3_hr > 1e-6
        else 0.0
    )

    stages = sim.stage_summaries
    has_recycle = sim.recycle_flow_m3_hr > 1e-6
    is_multistage = len(stages) > 1

    if not is_multistage and not has_recycle:
        return _render_single_stage_no_recycle_svg(
            sim, skid, utility, chemical, active_pump_kw, active_pump_sec
        )

    pump_mode_txt = "VFD ACTIVE" if utility.vfd_enabled else "VALVE THROTTLED"
    pump_badge_bg = t.emerald_bg if utility.vfd_enabled else t.amber_bg
    pump_badge_fg = t.emerald if utility.vfd_enabled else t.amber
    chem_txt = (
        f"Antiscalant: {chemical.dose_mg_L:.1f} mg/L"
        if chemical.antiscalant_enabled
        else "Antiscalant: OFF"
    )
    chem_stroke = t.teal_accent if chemical.antiscalant_enabled else t.ink_muted

    # Desktop dynamic geometry across N stages + optional recycle loop
    n_stg = max(1, len(stages))
    stg_w = 186
    stg_gap = 64
    x_stg0 = 426
    desktop_stages_svg = []
    for idx, stg in enumerate(stages):
        x_s = x_stg0 + idx * (stg_w + stg_gap)
        if idx > 0:
            x_prev_end = x_s - stg_gap
            desktop_stages_svg.append(
                f'<line x1="{x_prev_end}" y1="154" x2="{x_s - 6}" y2="154" stroke="{t.accent_primary}" stroke-width="2.6" marker-end="url(#arrBlue)"/>'
            )
            if stg.interstage_boost_bar > 0.0:
                cx_b = (x_prev_end + x_s) // 2
                desktop_stages_svg.append(
                    f'<circle cx="{cx_b}" cy="154" r="14" fill="{t.accent_soft}" stroke="{t.accent_primary}" stroke-width="1.6"/>'
                    f'<text x="{cx_b}" y="158" text-anchor="middle" font-size="8.5" font-weight="700" fill="{t.accent_primary}">+{stg.interstage_boost_bar:.1f}</text>'
                    f'<text x="{cx_b}" y="132" text-anchor="middle" font-size="8.5" font-weight="600" fill="{t.ink_secondary}">BOOST (bar)</text>'
                )
        desktop_stages_svg.append(
            f'<rect x="{x_s}" y="94" width="{stg_w}" height="120" rx="12" fill="{t.bg_surface}" stroke="{t.accent_primary}" stroke-width="2"/>'
            f'<text x="{x_s + stg_w // 2}" y="116" text-anchor="middle" font-size="11.5" font-weight="700" fill="{t.ink_primary}">STAGE {stg.stage_index} ({stg.parallel_vessels}x{stg.elements_per_vessel})</text>'
            f'<text x="{x_s + stg_w // 2}" y="135" text-anchor="middle" font-size="10.5" font-weight="600" fill="{t.accent_primary}">{escape(stg.membrane_model)}</text>'
            f'<text x="{x_s + stg_w // 2}" y="153" text-anchor="middle" font-size="10" fill="{t.ink_secondary}">Pin {stg.inlet_pressure_bar:.1f} -&gt; Pc {stg.concentrate_pressure_bar:.1f} bar</text>'
            f'<text x="{x_s + stg_w // 2}" y="171" text-anchor="middle" font-size="10" fill="{t.ink_secondary}">Qp: {stg.permeate_flow_m3_hr:.2f} m3/hr</text>'
            f'<text x="{x_s + stg_w // 2}" y="189" text-anchor="middle" font-size="10" font-weight="600" fill="{t.teal_accent}">Rec {stg.stage_recovery_pct:.1f}% | {stg.average_flux_lmh:.1f} LMH</text>'
            f'<text x="{x_s + stg_w // 2}" y="205" text-anchor="middle" font-size="9.5" fill="{t.ink_muted}">Perm TDS: {stg.permeate_tds_mg_L:.1f} mg/L</text>'
        )
        # Permeate manifold tap per stage
        x_p_tap = x_s + stg_w // 2
        desktop_stages_svg.append(
            f'<line x1="{x_p_tap}" y1="94" x2="{x_p_tap}" y2="62" stroke="{t.teal_accent}" stroke-width="2" stroke-dasharray="3 2"/>'
        )

    x_last_end = x_stg0 + (n_stg - 1) * (stg_w + stg_gap) + stg_w
    x_right_box = x_last_end + 66
    vb_w = x_right_box + 186
    vb_h = 358 if has_recycle else 315

    # Permeate header bus across all stages into PERMEATE PRODUCT card
    x_first_tap = x_stg0 + stg_w // 2
    perm_bus_svg = (
        f'<line x1="{x_first_tap}" y1="62" x2="{x_right_box - 6}" y2="62" stroke="{t.teal_accent}" stroke-width="2.6" marker-end="url(#arrTeal)"/>'
    )

    # Recycle return line from concentrate outlet tee to suction tee
    recycle_desktop_svg = ""
    mix_desktop_svg = ""
    if has_recycle:
        x_tee_c = x_last_end + 32
        x_tee_f = 196
        recycle_desktop_svg = (
            f'<circle cx="{x_tee_c}" cy="226" r="4" fill="{lsi_fg}"/>'
            f'<path d="M {x_tee_c} 226 L {x_tee_c} 316 L {x_tee_f} 316 L {x_tee_f} 168" fill="none" stroke="{t.series_indigo}" stroke-width="2.2" stroke-dasharray="6 4" marker-end="url(#arrIndigo)"/>'
            f'<rect x="{(x_tee_f + x_tee_c) // 2 - 145}" y="302" width="290" height="24" rx="6" fill="{t.bg_surface}" stroke="{t.series_indigo}" stroke-width="1.2"/>'
            f'<text x="{(x_tee_f + x_tee_c) // 2}" y="318" text-anchor="middle" font-size="10" font-weight="700" fill="{t.series_indigo}">BRINE RECYCLE: {sim.recycle_flow_m3_hr:.2f} m3/hr -&gt; Mix {sim.mixed_feed_flow_m3_hr:.2f} m3/hr</text>'
        )
        mix_desktop_svg = (
            f'<circle cx="{x_tee_f}" cy="154" r="9" fill="{t.accent_soft}" stroke="{t.series_indigo}" stroke-width="1.6"/>'
            f'<text x="{x_tee_f}" y="135" text-anchor="middle" font-size="9.5" font-weight="700" fill="{t.series_indigo}">Mix: {sim.mixed_feed_tds_mg_L:.0f} mg/L</text>'
        )

    # Mobile dynamic vertical layout
    mob_parts = [
        f'<rect x="20" y="10" width="340" height="74" rx="10" fill="{t.bg_elevated}" stroke="{t.border_strong}" stroke-width="1.6"/>',
        f'<text x="190" y="30" text-anchor="middle" font-size="12" font-weight="700" fill="{t.ink_primary}">MAKEUP FEED ({sim.feed_stream.flow_m3_hr:.2f} m3/hr)</text>',
        f'<text x="190" y="50" text-anchor="middle" font-size="11" fill="{t.ink_secondary}">TDS: {sim.feed_stream.tds_mg_L:.0f} mg/L | T = {sim.feed_stream.temperature_c:.1f} C</text>',
        f'<text x="190" y="69" text-anchor="middle" font-size="10.5" fill="{t.ink_muted}">pH {sim.feed_lsi.ph_actual:.2f} | Pi_f: {sim.feed_stream.osmotic_pressure_bar:.2f} bar</text>',
    ]
    y_cur = 84
    if has_recycle:
        mob_parts.extend(
            [
                f'<line x1="190" y1="{y_cur}" x2="190" y2="{y_cur + 16}" stroke="{t.accent_primary}" stroke-width="2.4"/>',
                f'<rect x="30" y="{y_cur + 16}" width="320" height="36" rx="8" fill="{t.bg_subtle}" stroke="{t.series_indigo}" stroke-width="1.3"/>',
                f'<text x="190" y="{y_cur + 38}" text-anchor="middle" font-size="10.5" font-weight="700" fill="{t.series_indigo}">+ Recycle {sim.recycle_flow_m3_hr:.2f} m3/hr = Mix {sim.mixed_feed_flow_m3_hr:.2f} m3/hr ({sim.mixed_feed_tds_mg_L:.0f} mg/L)</text>',
            ]
        )
        y_cur += 52

    mob_parts.extend(
        [
            f'<path d="M 190 {y_cur} L 190 {y_cur + 12} L 150 {y_cur + 12} L 150 {y_cur + 46}" fill="none" stroke="{t.accent_primary}" stroke-width="2.5" marker-end="url(#mArrBlue)"/>',
            f'<rect x="194" y="{y_cur + 16}" width="166" height="30" rx="8" fill="{t.bg_subtle}" stroke="{chem_stroke}" stroke-width="1.2"/>',
            f'<text x="277" y="{y_cur + 35}" text-anchor="middle" font-size="10" font-weight="600" fill="{chem_stroke}">{escape(chem_txt)}</text>',
            f'<line x1="150" y1="{y_cur + 31}" x2="194" y2="{y_cur + 31}" stroke="{chem_stroke}" stroke-width="1.5" stroke-dasharray="4 3"/>',
            f'<circle cx="150" cy="{y_cur + 80}" r="28" fill="{t.accent_soft}" stroke="{t.accent_primary}" stroke-width="2"/>',
            f'<polygon points="141,{y_cur + 67} 167,{y_cur + 80} 141,{y_cur + 93}" fill="{t.accent_primary}"/>',
            f'<rect x="194" y="{y_cur + 54}" width="166" height="22" rx="6" fill="{pump_badge_bg}" stroke="{pump_badge_fg}" stroke-width="1"/>',
            f'<text x="277" y="{y_cur + 69}" text-anchor="middle" font-size="9.5" font-weight="700" fill="{pump_badge_fg}">{pump_mode_txt}</text>',
            f'<text x="277" y="{y_cur + 92}" text-anchor="middle" font-size="11" font-weight="600" fill="{t.ink_primary}">{sim.feed_stream.pressure_bar:.2f} bar | {active_pump_kw:.2f} kW</text>',
            f'<text x="277" y="{y_cur + 108}" text-anchor="middle" font-size="10.5" fill="{t.ink_muted}">SEC: {active_pump_sec:.2f} kWh/m3</text>',
            f'<path d="M 150 {y_cur + 108} L 150 {y_cur + 122} L 190 {y_cur + 122} L 190 {y_cur + 128}" fill="none" stroke="{t.accent_primary}" stroke-width="2.5"/>',
        ]
    )
    y_cur += 128

    for idx, stg in enumerate(stages):
        if idx > 0 and stg.interstage_boost_bar > 0.0:
            mob_parts.extend(
                [
                    f'<line x1="190" y1="{y_cur}" x2="190" y2="{y_cur + 14}" stroke="{t.accent_primary}" stroke-width="2.4"/>',
                    f'<rect x="95" y="{y_cur + 14}" width="190" height="24" rx="6" fill="{t.accent_soft}" stroke="{t.accent_primary}" stroke-width="1.2"/>',
                    f'<text x="190" y="{y_cur + 30}" text-anchor="middle" font-size="10" font-weight="700" fill="{t.accent_primary}">Interstage Boost: +{stg.interstage_boost_bar:.2f} bar</text>',
                ]
            )
            y_cur += 38
        mob_parts.append(
            f'<line x1="190" y1="{y_cur}" x2="190" y2="{y_cur + 20}" stroke="{t.accent_primary}" stroke-width="2.4" marker-end="url(#mArrBlue)"/>'
        )
        y_cur += 24
        mob_parts.extend(
            [
                f'<rect x="20" y="{y_cur}" width="340" height="90" rx="11" fill="{t.bg_surface}" stroke="{t.accent_primary}" stroke-width="1.8"/>',
                f'<text x="190" y="{y_cur + 20}" text-anchor="middle" font-size="11.5" font-weight="700" fill="{t.ink_primary}">STAGE {stg.stage_index}: {stg.parallel_vessels} PV x {stg.elements_per_vessel} El ({escape(stg.membrane_model)})</text>',
                f'<text x="190" y="{y_cur + 41}" text-anchor="middle" font-size="10.5" fill="{t.ink_secondary}">P: {stg.inlet_pressure_bar:.1f} -&gt; {stg.concentrate_pressure_bar:.1f} bar | Flux: {stg.average_flux_lmh:.1f} LMH</text>',
                f'<text x="190" y="{y_cur + 61}" text-anchor="middle" font-size="10.5" font-weight="600" fill="{t.teal_accent}">Qp: {stg.permeate_flow_m3_hr:.2f} m3/hr | Rec: {stg.stage_recovery_pct:.1f}%</text>',
                f'<text x="190" y="{y_cur + 80}" text-anchor="middle" font-size="10" fill="{t.ink_muted}">Perm TDS: {stg.permeate_tds_mg_L:.1f} mg/L | dP: {stg.stage_dp_bar:.2f} bar</text>',
            ]
        )
        y_cur += 90

    mob_parts.extend(
        [
            f'<path d="M 120 {y_cur} L 120 {y_cur + 18} L 97 {y_cur + 18} L 97 {y_cur + 38}" fill="none" stroke="{t.teal_accent}" stroke-width="2.5" marker-end="url(#mArrTeal)"/>',
            f'<path d="M 260 {y_cur} L 260 {y_cur + 18} L 283 {y_cur + 18} L 283 {y_cur + 38}" fill="none" stroke="{lsi_fg}" stroke-width="2.5" marker-end="url(#mArrLsi)"/>',
        ]
    )
    y_out = y_cur + 44
    mob_parts.extend(
        [
            f'<rect x="12" y="{y_out}" width="170" height="128" rx="10" fill="{t.teal_soft}" stroke="{t.teal_accent}" stroke-width="1.6"/>',
            f'<text x="97" y="{y_out + 22}" text-anchor="middle" font-size="11.5" font-weight="700" fill="{t.teal_accent}">PERMEATE</text>',
            f'<text x="97" y="{y_out + 46}" text-anchor="middle" font-size="13" font-weight="700" fill="{t.ink_primary}">{sim.permeate_stream.flow_m3_hr:.2f} m3/hr</text>',
            f'<text x="97" y="{y_out + 68}" text-anchor="middle" font-size="11" fill="{t.ink_secondary}">TDS: {sim.permeate_stream.tds_mg_L:.2f} mg/L</text>',
            f'<text x="97" y="{y_out + 88}" text-anchor="middle" font-size="10.5" fill="{t.ink_muted}">Rec: {sim.recovery_pct:.1f}%</text>',
            f'<text x="97" y="{y_out + 108}" text-anchor="middle" font-size="10.5" fill="{t.ink_muted}">Rej: {sim.overall_salt_rejection_pct:.2f}%</text>',
            f'<rect x="198" y="{y_out}" width="170" height="128" rx="10" fill="{lsi_bg}" stroke="{lsi_bd}" stroke-width="1.6"/>',
            f'<text x="283" y="{y_out + 22}" text-anchor="middle" font-size="11.5" font-weight="700" fill="{lsi_fg}">NET CONCENTRATE</text>',
            f'<text x="283" y="{y_out + 46}" text-anchor="middle" font-size="13" font-weight="700" fill="{t.ink_primary}">{sim.concentrate_stream.flow_m3_hr:.2f} m3/hr</text>',
            f'<text x="283" y="{y_out + 68}" text-anchor="middle" font-size="11" fill="{t.ink_secondary}">TDS: {sim.concentrate_stream.tds_mg_L:.0f} mg/L</text>',
            f'<text x="283" y="{y_out + 88}" text-anchor="middle" font-size="11" font-weight="700" fill="{lsi_fg}">Tail LSI: {sim.tail_wall_lsi.lsi:+.2f}</text>',
            f'<text x="283" y="{y_out + 108}" text-anchor="middle" font-size="10.5" fill="{t.ink_muted}">Lim {lsi_lim:+.2f} | CF {sim.concentration_factor:.2f}x</text>',
        ]
    )
    mob_h = y_out + 144

    raw_html = f"""
    <div style="background:{t.bg_surface};border:1px solid {t.border_hairline};border-radius:{t.radius_lg};padding:10px 12px;margin-bottom:12px;">
      <svg class="hc-pfd-desktop" viewBox="0 0 {vb_w} {vb_h}" width="100%" xmlns="http://www.w3.org/2000/svg" font-family="Inter, Segoe UI, Arial, sans-serif">
        <defs>
          <marker id="arrBlue" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="{t.accent_primary}"/>
          </marker>
          <marker id="arrTeal" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="{t.teal_accent}"/>
          </marker>
          <marker id="arrAmber" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="{lsi_fg}"/>
          </marker>
          <marker id="arrIndigo" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="{t.series_indigo}"/>
          </marker>
        </defs>

        <rect x="16" y="106" width="128" height="96" rx="10" fill="{t.bg_elevated}" stroke="{t.border_strong}" stroke-width="1.6"/>
        <text x="80" y="129" text-anchor="middle" font-size="11.5" font-weight="700" fill="{t.ink_primary}">MAKEUP FEED</text>
        <text x="80" y="150" text-anchor="middle" font-size="11.5" font-weight="600" fill="{t.accent_primary}">{sim.feed_stream.flow_m3_hr:.2f} m3/hr</text>
        <text x="80" y="168" text-anchor="middle" font-size="10.5" fill="{t.ink_secondary}">TDS: {sim.feed_stream.tds_mg_L:.0f} mg/L</text>
        <text x="80" y="185" text-anchor="middle" font-size="10" fill="{t.ink_muted}">T={sim.feed_stream.temperature_c:.1f} C | pH {sim.feed_lsi.ph_actual:.2f}</text>

        <line x1="144" y1="154" x2="274" y2="154" stroke="{t.accent_primary}" stroke-width="2.8" marker-end="url(#arrBlue)"/>
        {mix_desktop_svg}

        <rect x="218" y="24" width="144" height="42" rx="8" fill="{t.bg_subtle}" stroke="{chem_stroke}" stroke-width="1.3"/>
        <text x="290" y="42" text-anchor="middle" font-size="10" font-weight="700" fill="{t.ink_primary}">CHEMICAL DOSING</text>
        <text x="290" y="57" text-anchor="middle" font-size="9.5" fill="{chem_stroke}">{escape(chem_txt)}</text>
        <line x1="258" y1="66" x2="258" y2="148" stroke="{chem_stroke}" stroke-width="1.5" stroke-dasharray="4 3"/>

        <circle cx="316" cy="154" r="36" fill="{t.accent_soft}" stroke="{t.accent_primary}" stroke-width="2"/>
        <polygon points="304,139 336,154 304,169" fill="{t.accent_primary}"/>
        <rect x="266" y="198" width="100" height="22" rx="6" fill="{pump_badge_bg}" stroke="{pump_badge_fg}" stroke-width="1"/>
        <text x="316" y="213" text-anchor="middle" font-size="9.5" font-weight="700" fill="{pump_badge_fg}">{pump_mode_txt}</text>
        <text x="316" y="236" text-anchor="middle" font-size="10.5" font-weight="600" fill="{t.ink_primary}">{sim.feed_stream.pressure_bar:.2f} bar | {active_pump_kw:.2f} kW</text>
        <text x="316" y="252" text-anchor="middle" font-size="9.5" fill="{t.ink_muted}">SEC: {active_pump_sec:.2f} kWh/m3</text>

        <line x1="352" y1="154" x2="{x_stg0 - 6}" y2="154" stroke="{t.accent_primary}" stroke-width="2.8" marker-end="url(#arrBlue)"/>

        {"".join(desktop_stages_svg)}
        {perm_bus_svg}

        <rect x="{x_right_box}" y="20" width="168" height="98" rx="10" fill="{t.teal_soft}" stroke="{t.teal_accent}" stroke-width="1.6"/>
        <text x="{x_right_box + 84}" y="42" text-anchor="middle" font-size="11.5" font-weight="700" fill="{t.teal_accent}">PERMEATE PRODUCT</text>
        <text x="{x_right_box + 84}" y="63" text-anchor="middle" font-size="12" font-weight="700" fill="{t.ink_primary}">{sim.permeate_stream.flow_m3_hr:.2f} m3/hr</text>
        <text x="{x_right_box + 84}" y="82" text-anchor="middle" font-size="10.5" fill="{t.ink_secondary}">TDS: {sim.permeate_stream.tds_mg_L:.2f} mg/L</text>
        <text x="{x_right_box + 84}" y="100" text-anchor="middle" font-size="10" fill="{t.ink_muted}">Rec {sim.recovery_pct:.1f}% | Rej {sim.overall_salt_rejection_pct:.2f}%</text>

        <path d="M {x_last_end} 188 L {x_last_end + 32} 188 L {x_last_end + 32} 226 L {x_right_box - 6} 226" fill="none" stroke="{lsi_fg}" stroke-width="2.8" marker-end="url(#arrAmber)"/>
        {recycle_desktop_svg}

        <rect x="{x_right_box}" y="176" width="168" height="106" rx="10" fill="{lsi_bg}" stroke="{lsi_bd}" stroke-width="1.6"/>
        <text x="{x_right_box + 84}" y="198" text-anchor="middle" font-size="11.5" font-weight="700" fill="{lsi_fg}">NET CONCENTRATE</text>
        <text x="{x_right_box + 84}" y="218" text-anchor="middle" font-size="11.5" font-weight="700" fill="{t.ink_primary}">{sim.concentrate_stream.flow_m3_hr:.2f} m3/hr</text>
        <text x="{x_right_box + 84}" y="236" text-anchor="middle" font-size="10.5" fill="{t.ink_secondary}">TDS: {sim.concentrate_stream.tds_mg_L:.0f} mg/L</text>
        <text x="{x_right_box + 84}" y="254" text-anchor="middle" font-size="10.5" font-weight="700" fill="{lsi_fg}">Tail LSI: {sim.tail_wall_lsi.lsi:+.2f} (Lim {lsi_lim:+.2f})</text>
        <text x="{x_right_box + 84}" y="271" text-anchor="middle" font-size="9.5" fill="{t.ink_muted}">Pc={sim.concentrate_stream.pressure_bar:.2f} bar | CF={sim.concentration_factor:.2f}x</text>
      </svg>

      <svg class="hc-pfd-mobile" viewBox="0 0 380 {mob_h}" width="100%" xmlns="http://www.w3.org/2000/svg" font-family="Inter, Segoe UI, Arial, sans-serif">
        <defs>
          <marker id="mArrBlue" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="{t.accent_primary}"/>
          </marker>
          <marker id="mArrTeal" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="{t.teal_accent}"/>
          </marker>
          <marker id="mArrLsi" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="{lsi_fg}"/>
          </marker>
        </defs>
        {"".join(mob_parts)}
      </svg>
    </div>
    """
    return clean_html_block(raw_html)
