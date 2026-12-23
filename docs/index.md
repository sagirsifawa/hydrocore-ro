# HydroCore-RO

**HydroCore-RO** (`v1.0.0`) is an open-source process simulation, thermodynamic scaling, auto-calibration, and constrained multi-variable optimization platform for industrial **Brackish Water Reverse Osmosis (BWRO)** systems.

<div class="hc-cta-row" markdown="1">

[Launch Live App](https://hydrocore-ro.streamlit.app){ .md-button .md-button--primary }
[Day-1 5-Minute Quickstart](getting-started/quickstart.md){ .md-button }
[GitHub Repository](https://github.com/sagirsifawa/hydrocore-ro){ .md-button }

</div>

## What HydroCore-RO Solves in 30 Seconds

Plant operators and chemical engineering researchers often face two opposite extremes: rigid spreadsheet estimators that ignore concentration polarization and scaling, or commercial desktop simulators locked behind costly licenses.

**HydroCore-RO** bridges that gap in Python and Streamlit:

1. **Instant Startup:** Boots directly into a calibrated industrial borehole baseline (**Sagir Enterprises, Sifawa, Sokoto** — 385 mg/L TDS, 16.5 bar, 4.29 m³/hr permeate, 98.59% rejection, 1.31 kWh/m³ SEC).
2. **Rigorous Transport & Geochemistry:** Solves finite-volume Solution-Diffusion + Film Theory across **1–3 stages**, hybrid membranes, interstage boosters, and brine recycle loops—coupled with aqueous carbonate pH, sulfate ion pairing, $LSI$, Stiff & Davis (`S&DSI`), Gypsum, Silica, Barite, and Celestite indicators.
3. **Actionable Decisions:** Simultaneously optimizes pressure, flow, and booster head under hard yield, salinity, pump-curve, and scaling constraints; quantifies VFD vs. valve-throttling savings and full `LCOW`; and infers Fouling (`FF`) and Salt Passage (`SPF`) from floor logs with 95% confidence bounds.

<div class="hc-doc-figure" markdown="1">
![](assets/01_dispatch_sagir_desktop.png)
<div class="hc-doc-caption"><strong>Figure 1 — Executive Dispatch &amp; Live PFD:</strong> [1] Dismissible Day-1 Quick-Start strip, [2] Live dual-viewport SVG PFD (4.29 m³/hr, VFD ACTIVE), and [3] Exact &lt;0.01% mass &amp; salt conservation closure.</div>
</div>

## Platform Architecture

```text
+-------------------------------------------------------------------+
|  main_app.py + views/  (Streamlit UI, Design Tokens, SVG PFD)     |
+---------------------------------+---------------------------------+
                                  |
        +-------------------------+-------------------------+
        v                                                   v
+-------------------------------+       +---------------------------+
|  engines/ (Pure Python Core)  |       |  adapters/telemetry.py    |
|  - models & presets           |       |  - Engineering Design     |
|  - thermodynamics & scaling   |       |  - Open-Meteo + Tank      |
|  - fluid_mechanics (multi-stg)|       |  - Historian CSV Replay   |
|  - optimization & calibration |       |  - SSRF-Hardened REST     |
|  - economics (VFD & LCOW)     |       +---------------------------+
+-------------------------------+
```

!!! info "Engineering Screening Scope"
    All thermodynamic saturation indices and CIP prescriptions are engineering screening indicators. Always confirm chemical cleaning protocols, pH/temperature limits, and antiscalant ceilings against membrane manufacturer manuals.
