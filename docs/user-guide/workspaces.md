# Six Application Workspaces

## 1. Dispatch & PFD
- **Dual-Viewport Vector PFD:** Automatically switches between horizontal wide-screen SVG and vertical smartphone SVG, rendering multi-stage trains, interstage boosters, and brine recycle loops.
- **KPI Grid:** Net Driving Pressure, Permeate Yield, Salt Rejection, **Pump-Only SEC** (with **Plant Total SEC**), and **Unit OPEX** (with **LCOW**).
- **Stream Matrix & Stage Table:** Shows `Makeup Feed | [Mixed Array Feed] | Permeate | Concentrate`, `< 0.01%` conservation closure, stage-by-stage breakdown on multi-stage skids, alerts logroom, and flat CSV / provenance-tagged JSON downloads.

<div class="hc-doc-figure hc-doc-figure--mobile" markdown="1">
![](../assets/07_mobile_pfd_responsive.png)
<div class="hc-doc-caption"><strong>Figure 2 — Vertical Smartphone SVG PFD:</strong> [1] Feed &amp; chemical dosing inlet, [2] VFD pump &amp; RO membrane array, and [3] Side-by-side permeate and concentrate brine streams.</div>
</div>

## 2. Optimization & Skids
- **Objectives:** `Minimize SEC`, `Minimize Unit OPEX`, `Minimize LCOW`, or `Balanced Multi-Objective`.
- **Variables & Constraints:** Optimizes Feed Pressure, Feed Flow, and optionally Stage-2 Interstage Boost under yield, TDS, carbonate scaling (`LSI` / `S&DSI`), optional multi-mineral `% sat` caps, concentrate/vessel, polarization $\beta$, flux, `max_element_dp_bar`, and `PumpCurveSpec` bounds.
- **Candidate Skid Ranking:** Compares all library skids (plus your custom skid) under identical constraints and reports `SLSQP` convergence certification and runtime.

<div class="hc-doc-figure" markdown="1">
![](../assets/03_optimization_lcow.png)
<div class="hc-doc-caption"><strong>Figure 3 — Constrained Optimization &amp; LCOW Console:</strong> [1] SLSQP convergence certification, [2] Baseline vs. Optimal deltas (Pump SEC &amp; LCOW), and [3] 1-click Apply Optimal Setpoints.</div>
</div>

## 3. Analytics & Sensitivity
- **2×2 High-DPI Sensitivity Grid:** Feed Pressure curve, Thermal Viscosity & Arrhenius $TCF$, Cross-Flow Mass Transfer & $\beta$, and Recovery Frontier (`Unconstrained Min SEC` vs. `LSI-Safe Optimum` and `LCOW`).
- **Stage Breakdown & Axial Profile:** Visualizes stage-by-stage flux/recovery and node-by-node axial pressure decay and boundary-layer salinity, with 300 DPI PNG and CSV exports.

<div class="hc-doc-figure" markdown="1">
![](../assets/04_analytics_2x2_grid.png)
<div class="hc-doc-caption"><strong>Figure 4 — 2×2 High-DPI Sensitivity Grid:</strong> [1] Hydraulic performance &amp; Arrhenius TCF curves, [2] Cross-flow polarization &amp; mass transfer, and [3] Recovery frontier &amp; LSI-safe LCOW summary.</div>
</div>

## 4. Scaling Safety, Calibration & CIP
- **Multi-Mineral Equilibrium Table:** Reports equilibrium pH, `LSI`, `S&DSI`, Gypsum, Amorphous Silica, Barite, and Celestite `% saturation` across feed, concentrate, and trailing-wall exit face.
- **ASTM D4516 Diagnostics:** Compares against a yield-matched clean commissioning baseline (`FF=1.0, SPF=1.0`), accepts an optional **Measured Vessel dP Override**, and prescribes Acid CIP, Alkaline CIP, or O-ring/integrity checks.
- **Auto-Calibration:** Infers `(FF, SPF)` from manual snapshot tables (with optional `P_c` / `observed_dp_bar`) or Historian CSV uploads, displaying SVD 95% confidence bounds (`±σ`), identifiability status, and 1-click simulator sync.

## 5. Telemetry & Historian Hub
- **Mode 1 — Engineering Design & Stress-Test:** Deterministic manual/preset simulation.
- **Mode 2 — Open-Meteo + Tank Thermal Exchange:** Fetches free live hourly ambient weather for any site latitude/longitude and computes borehole-buffered tank feed temperature with offline fallback and manual RTD override.
- **Mode 3 — Plant Historian CSV Ingestion & Replay:** Sample template download, flexible column mapping, malformed-row isolation, automatic `dP = P_f - P_c` derivation, timestamp replay, and batch calibration handoff.
- **Mode 4 — IIoT HTTP/JSON REST Endpoint:** Dot-path field mapping, optional Bearer / custom auth headers, SSRF DNS/private-IP blocking, IP pinning, no-redirect policy, and 1 MiB payload cap.

<div class="hc-doc-figure" markdown="1">
![](../assets/06_telemetry_hub.png)
<div class="hc-doc-caption"><strong>Figure 5 — Unified Telemetry &amp; Historian Hub:</strong> [1] 4-mode selector (CSV active), [2] CSV preview (<code>P_conc</code>, <code>Obs/Derived dP</code>), and [3] Snapshot Replay button.</div>
</div>

## 6. Equations & Code Vault
- **Mathematical & Thermodynamic Models:** Clean MathJax/LaTeX formulations and assumptions.
- **Live Source Code Inspector Vault:** Browse and download every engine, adapter, benchmark, and UI module directly inside the app.