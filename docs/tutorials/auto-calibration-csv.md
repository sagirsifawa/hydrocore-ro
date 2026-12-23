# Tutorial 3: Zero-Friction Auto-Calibration & Diagnostics from Factory CSV Logs

Instead of guessing hidden membrane fouling (`FF`) or salt passage (`SPF`) coefficients, you can infer them directly from routine floor gauge sheets.

## 1. Download & Inspect the Historian Template
1. Open **Telemetry & Historian** and select **Plant Historian CSV Ingestion & Replay**.
2. Click **Download Sample CSV Template** (`sagir_plant_historian_sample.csv`).
   Notice the template includes `feed_pressure_bar`, `concentrate_pressure_bar`, `feed_flow_m3_hr`, `permeate_flow_m3_hr`, `feed_tds_mg_L`, `permeate_tds_mg_L`, and `temperature_c`.
3. Upload that CSV back into **Upload Factory Historian CSV**. HydroCore-RO automatically validates every row and derives `Obs/Derived dP = P_feed - P_conc`.

## 2. Run Multi-Point Batch Auto-Calibration
1. Switch to **Scaling, Calibration & CIP** and scroll to **Zero-Friction Plant Auto-Calibration**.
2. Select **Uploaded Plant Historian CSV** as the **Calibration Data Source**.
3. Click **Run Auto-Calibration Solver**.
4. Review the full workspace diagnostics from top to bottom:

    - **Multi-Mineral Equilibrium Table (`[1]`):** Displays `LSI`, `S&DSI`, Gypsum, Silica, Barite, and Celestite saturation levels.
    - **ASTM D4516 Health & CIP Card (`[2]`):** Reports productivity loss, salt passage shift, normalized $\Delta P$ rise, and CIP triage actions.
    - **Identifiability & 95% CI Bounds (`[3]`):** Multi-point logs spanning varying temperatures/pressures report `Identifiable` with finite **±σ and 95% confidence bounds** for `FF` and `SPF` plus measured $\Delta P$ bias.

<div class="hc-doc-figure" markdown="1">
![](../assets/05_scaling_autocal_ci.png)
<div class="hc-doc-caption"><strong>Figure 7 — Multi-Mineral Scaling, ASTM CIP &amp; 95% CI Auto-Calibration:</strong> [1] PHREEQC-aligned multi-mineral equilibrium table (LSI, S&amp;DSI, Gypsum, Silica, Barite, Celestite), [2] ASTM D4516 health &amp; CIP triage card, and [3] Auto-Calibration identifiability badge &amp; 95% confidence bounds.</div>
</div>