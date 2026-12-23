# Tutorial 2: Multi-Stage 2:1 Tapered Design with Brine Recycle & Antiscalant

When treating higher-salinity brackish water (`2,500 mg/L TDS`) at high recovery (`70–78%`), single-stage arrays risk either high tail-element pressure drop or low concentrate scouring velocity. This tutorial configures a 2:1 tapered multi-stage array with brine recycle.

## 1. Configure Water & Multi-Stage Skid
1. In **Dispatch & PFD**, load **Moderate Brackish Municipal Well (2,500 mg/L TDS)**.
2. In sidebar **2. Skid & Membrane Architecture**, choose `Industrial 2:1 Tapered Two-Stage Array (2->1 PV x 4 El | BW30-400)`.
3. In **3. Operating Setpoints & Recycle**, set `Feed Pressure = 16.5 bar`, `Makeup Feed Flow = 14.0 m3/hr`, `FF = 0.85`, and `Concentrate Recycle Fraction = 0.20`.

## 2. Inspect Multi-Stage PFD & Scaling Interlock
1. View **Dispatch & PFD**: the schematic now displays Stage 1 (`2x4`), Stage 2 (`1x4`), the `Mixed Array Feed` stream, and the bottom **Brine Recycle** loop returning to HP pump suction.
2. Open **Scaling, Calibration & CIP**: notice `Tail-Wall LSI` rises into positive supersaturation because `Ca2+` and `HCO3-` concentrate across both stages.

<div class="hc-doc-figure" markdown="1">
![](../assets/02_multistage_recycle_pfd.png)
<div class="hc-doc-caption"><strong>Figure 6 — 2:1 Tapered Multi-Stage &amp; Brine Recycle PFD:</strong> [1] Stage 1 &amp; Stage 2 vessel blocks, [2] Brine recycle return loop to pump suction, and [3] Mixed Array Feed &amp; Stage-by-Stage breakdown table.</div>
</div>

## 3. Optimize Under Antiscalant Control
1. Enable **Antiscalant Dosing Active** (`3.5 mg/L`) in sidebar **4. Utilities, Antiscalant & LCOW**.
2. Open **Optimization & Skids**, set `Min Permeate Yield Target = 9.5 m3/hr`, enable **Optimize Stage-2 Interstage Booster Pressure**, select **Minimize Lifecycle Cost (LCOW)**, and click **Run Constrained Optimization**.
3. Review the optimal `(P_feed, Q_feed, Boost)` solution, verify **SLSQP Converged**, and click **Apply Optimal Setpoints to Simulator**.