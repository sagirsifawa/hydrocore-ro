"""
Responsive dynamic SVG Process Flow Diagram (PFD) schematic for HydroCore-RO.
All colors originate from views.design_tokens.TOKENS.
"""

from __future__ import annotations

from html import escape

from engines.economics import ChemicalDosingConfig, EconomicSummary, UtilityTariffConfig
from engines.models import SimulationResult, SkidConfiguration
from views.design_tokens import TOKENS, clean_html_block, semantic_lsi_tone


def render_pfd_svg(
    sim: SimulationResult,
    skid: SkidConfiguration,
    utility: UtilityTariffConfig,
    chemical: ChemicalDosingConfig,
    econ: EconomicSummary | None = None,
) -> str:
    """Build a scalable, live-annotated SVG Process Flow Diagram."""
    t = TOKENS
    lsi_lim = chemical.effective_lsi_limit
    if econ is not None:
        active_pump_kw = econ.vfd_pump_power_kw if utility.vfd_enabled else econ.fixed_speed_pump_power_kw
    elif utility.vfd_enabled:
        active_pump_kw = sim.electrical_power_kw
    else:
        p_fixed_bar = max(sim.feed_stream.pressure_bar, utility.fixed_speed_pump_pressure_bar)
        q_f_s = sim.feed_stream.flow_m3_hr / 3600.0
        active_pump_kw = ((p_fixed_bar * 1.0e5 * q_f_s) * 1.0e-3) / (
            skid.pump_hydraulic_efficiency * skid.motor_vfd_efficiency
        )
    active_pump_sec = (
        active_pump_kw / sim.permeate_stream.flow_m3_hr
        if sim.permeate_stream.flow_m3_hr > 1e-6
        else 0.0
    )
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

        <!-- Feed Tank / Source -->
        <rect x="20" y="108" width="136" height="96" rx="10" fill="{t.bg_elevated}" stroke="{t.border_strong}" stroke-width="1.6"/>
        <text x="88" y="131" text-anchor="middle" font-size="12" font-weight="700" fill="{t.ink_primary}">RAW FEED</text>
        <text x="88" y="152" text-anchor="middle" font-size="11.5" font-weight="600" fill="{t.accent_primary}">{sim.feed_stream.flow_m3_hr:.2f} m3/hr</text>
        <text x="88" y="170" text-anchor="middle" font-size="11" fill="{t.ink_secondary}">TDS: {sim.feed_stream.tds_mg_L:.0f} mg/L</text>
        <text x="88" y="187" text-anchor="middle" font-size="10.5" fill="{t.ink_muted}">T={sim.feed_stream.temperature_c:.1f} C | pH {sim.feed_lsi.ph_actual:.2f}</text>

        <!-- Pipe: Feed to Pump -->
        <line x1="156" y1="156" x2="246" y2="156" stroke="{t.accent_primary}" stroke-width="3" marker-end="url(#arrBlue)"/>

        <!-- Antiscalant Dosing Injection -->
        <rect x="160" y="34" width="144" height="44" rx="8" fill="{t.bg_subtle}" stroke="{chem_stroke}" stroke-width="1.3"/>
        <text x="232" y="53" text-anchor="middle" font-size="10.5" font-weight="700" fill="{t.ink_primary}">CHEMICAL DOSING</text>
        <text x="232" y="69" text-anchor="middle" font-size="10" fill="{chem_stroke}">{escape(chem_txt)}</text>
        <line x1="214" y1="78" x2="214" y2="150" stroke="{chem_stroke}" stroke-width="1.6" stroke-dasharray="4 3"/>

        <!-- High-Pressure Pump -->
        <circle cx="292" cy="156" r="38" fill="{t.accent_soft}" stroke="{t.accent_primary}" stroke-width="2"/>
        <polygon points="280,140 314,156 280,172" fill="{t.accent_primary}"/>
        <rect x="242" y="202" width="100" height="22" rx="6" fill="{pump_badge_bg}" stroke="{pump_badge_fg}" stroke-width="1"/>
        <text x="292" y="217" text-anchor="middle" font-size="9.5" font-weight="700" fill="{pump_badge_fg}">{pump_mode_txt}</text>
        <text x="292" y="241" text-anchor="middle" font-size="11" font-weight="600" fill="{t.ink_primary}">{sim.feed_stream.pressure_bar:.2f} bar | {active_pump_kw:.2f} kW</text>
        <text x="292" y="257" text-anchor="middle" font-size="10" fill="{t.ink_muted}">SEC: {active_pump_sec:.2f} kWh/m3</text>

        <!-- Pipe: Pump to RO Array -->
        <line x1="330" y1="156" x2="430" y2="156" stroke="{t.accent_primary}" stroke-width="3" marker-end="url(#arrBlue)"/>
        <text x="380" y="146" text-anchor="middle" font-size="10.5" font-weight="600" fill="{t.ink_secondary}">Pi_f={sim.feed_stream.osmotic_pressure_bar:.2f} bar</text>

        <!-- RO Pressure Vessel Array -->
        <rect x="436" y="96" width="234" height="120" rx="14" fill="{t.bg_surface}" stroke="{t.accent_primary}" stroke-width="2.2"/>
        <line x1="436" y1="126" x2="670" y2="186" stroke="{t.border_strong}" stroke-width="1.6" stroke-dasharray="6 4"/>
        <text x="553" y="122" text-anchor="middle" font-size="12" font-weight="700" fill="{t.ink_primary}">RO MEMBRANE ARRAY</text>
        <text x="553" y="142" text-anchor="middle" font-size="11" font-weight="600" fill="{t.accent_primary}">{mem_label}</text>
        <text x="553" y="160" text-anchor="middle" font-size="10.5" fill="{t.ink_secondary}">{area_label}</text>
        <text x="553" y="178" text-anchor="middle" font-size="10.5" fill="{t.ink_secondary}">Flux={sim.average_flux_lmh:.1f} LMH | dP={sim.total_dp_bar:.2f} bar</text>
        <text x="553" y="198" text-anchor="middle" font-size="10.5" font-weight="600" fill="{t.teal_accent}">Recovery: {sim.recovery_pct:.1f}% | Rej: {sim.overall_salt_rejection_pct:.2f}%</text>

        <!-- Permeate Product Line (Top Right) -->
        <path d="M 670 124 L 760 124 L 760 78 L 792 78" fill="none" stroke="{t.teal_accent}" stroke-width="3" marker-end="url(#arrTeal)"/>
        <rect x="798" y="30" width="164" height="96" rx="10" fill="{t.teal_soft}" stroke="{t.teal_accent}" stroke-width="1.6"/>
        <text x="880" y="53" text-anchor="middle" font-size="12" font-weight="700" fill="{t.teal_accent}">PERMEATE PRODUCT</text>
        <text x="880" y="74" text-anchor="middle" font-size="12" font-weight="700" fill="{t.ink_primary}">{sim.permeate_stream.flow_m3_hr:.2f} m3/hr</text>
        <text x="880" y="93" text-anchor="middle" font-size="11" fill="{t.ink_secondary}">TDS: {sim.permeate_stream.tds_mg_L:.2f} mg/L</text>
        <text x="880" y="110" text-anchor="middle" font-size="10" fill="{t.ink_muted}">Pp={sim.permeate_stream.pressure_bar:.2f} bar | TCFw={sim.tcf_water:.2f}</text>

        <!-- Concentrate / Brine Line (Bottom Right) -->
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
