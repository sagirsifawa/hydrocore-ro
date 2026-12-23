# Day-1 5-Minute Quickstart

You do not need any custom configuration to start using **HydroCore-RO**. The app opens ready to run on a calibrated industrial borehole baseline.

## Step 1: Read the Live Process Flow Diagram (PFD)
1. Open the **Dispatch & PFD** workspace.
2. Inspect the live SVG schematic showing **Raw Feed** $\rightarrow$ **High-Pressure Pump (`VFD ACTIVE`)** $\rightarrow$ **RO Membrane Array (`2 PV x 2 El BW30-400`)** $\rightarrow$ **Permeate** and **Concentrate**.
3. Check the **Mass & Salt Conservation Closure** banner directly below the stream table—volumetric and solute balance errors should both stay below `0.01%`.

<div class="hc-doc-figure" markdown="1">
![](../assets/01_dispatch_sagir_desktop.png)
<div class="hc-doc-caption"><strong>Figure 1 — Sagir Borehole Baseline Dispatch:</strong> [1] Quick-Start strip, [2] Live SVG PFD, and [3] Conservation closure banner.</div>
</div>

## Step 2: Switch Between Global Scenarios
1. In the **Quick Scenario Preset** bar at the top of **Dispatch & PFD**, choose **Moderate Brackish Municipal Well (2,500 mg/L TDS)** and click **Load Scenario Preset**.
2. Notice how osmotic pressure, permeate TDS, and Tail-Wall $LSI$ respond immediately.
3. Switch back to **Sagir Enterprises (Sifawa, Sokoto) Borehole Baseline** when ready.

## Step 3: Run Constrained Multi-Variable Optimization
1. Click the **Optimization & Skids** tab.
2. Select an objective such as **Minimize Specific Energy (SEC, kWh/m3)** or **Minimize Lifecycle Cost (LCOW)**.
3. Click **Run Constrained Optimization**.
4. If antiscalant dosing is off on the Sagir baseline, the optimizer flags that untreated scaling (`Tail LSI > 0.00`) blocks the target—click **Enable Antiscalant Dosing & Re-Solve** and then **Run Constrained Optimization** to find the feasible optimum.
5. Click **Apply Optimal Setpoints to Simulator** to push the optimized pressure and flow straight back to **Dispatch & PFD**.

## Step 4: Inspect Charts & Calibrate from Plant Gauges
- Open **Analytics & Sensitivity** to inspect the 2×2 sensitivity grid and axial element profile (downloadable at 300 DPI PNG).
- Open **Scaling, Calibration & CIP** to inspect multi-mineral saturation tables or infer $FF$ and $SPF$ from your own plant gauges.

