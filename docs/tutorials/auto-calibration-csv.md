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
4. Inspect:
   - **Identifiability Badge:** Multi-point logs spanning varying temperatures/pressures report `Identifiable` with finite **±σ and 95% confidence bounds** for `FF` and `SPF`.
   - **Measured dP Bias:** Compares `P_feed - P_conc` against the model's predicted spacer $\Delta P$.
5. Click **Sync Calibrated FF & SPF to Simulator** to lock the calibrated plant state into the live model.