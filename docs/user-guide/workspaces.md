# Six Application Workspaces

## 1. Dispatch & PFD
- **Dual-Viewport Vector PFD:** Automatically switches between horizontal wide-screen SVG and vertical smartphone SVG, rendering multi-stage trains, interstage boosters, and brine recycle loops.
- **KPI Grid:** Net Driving Pressure, Permeate Yield, Salt Rejection, **Pump-Only SEC** (with **Plant Total SEC**), and **Unit OPEX** (with **LCOW**).
- **Stream Matrix & Stage Table:** Shows `Makeup Feed | [Mixed Array Feed] | Permeate | Concentrate`, `< 0.01%` conservation closure, stage-by-stage breakdown on multi-stage skids, alerts logroom, and flat CSV / provenance-tagged JSON downloads.

## 2. Optimization & Skids
- **Objectives:** `Minimize SEC`, `Minimize Unit OPEX`, `Minimize LCOW`, or `Balanced Multi-Objective`.
- **Variables & Constraints:** Optimizes Feed Pressure, Feed Flow, and optionally Stage-2 Interstage Boost under yield, TDS, carbonate scaling (`LSI` / `S&DSI`), optional multi-mineral `% sat` caps, concentrate/vessel, polarization $\beta$, flux, `max_element_dp_bar`, and `PumpCurveSpec` bounds.
- **Candidate Skid Ranking:** Compares all library skids (plus your custom skid) under identical constraints and reports `SLSQP` convergence certification and runtime.

## 3. Analytics & Sensitivity
- **2×2 High-DPI Sensitivity Grid:** Feed Pressure curve, Thermal Viscosity & Arrhenius $TCF$, Cross-Flow Mass Transfer & $\beta$, and Recovery Frontier (`Unconstrained Min SEC` vs. `LSI-Safe Optimum` and `LCOW`).
- **Stage Breakdown & Axial Profile:** Visualizes stage-by-stage flux/recovery and node-by-node axial pressure decay and boundary-layer salinity, with 300 DPI PNG and CSV exports.

## 4. Scaling Safety, Calibration & CIP
- **Multi-Mineral Equilibrium Table:** Reports equilibrium pH, `LSI`, `S&DSI`, Gypsum, Amorphous Silica, Barite, and Celestite `% saturation` across feed, concentrate, and trailing-wall exit face.
- **ASTM D4516 Diagnostics:** Compares against a yield-matched clean commissioning baseline (`FF=1.0, SPF=1.0`), accepts an optional **Measured Vessel dP Override**, and prescribes Acid CIP, Alkaline CIP, or O-ring/integrity checks.
- **Auto-Calibration:** Infers `(FF, SPF)` from manual snapshot tables (with optional `P_c` / `observed_dp_bar`) or Historian CSV uploads, displaying SVD 95% confidence bounds (`±σ`), identifiability status, and 1-click simulator sync.

## 5. Telemetry & Historian Hub
- **Mode 1 — Engineering Design & Stress-Test:** Deterministic manual/preset simulation.
- **Mode 2 — Open-Meteo + Tank Thermal Exchange:** Fetches free live hourly ambient weather for any site latitude/longitude and computes borehole-buffered tank feed temperature with offline fallback and manual RTD override.
- **Mode 3 — Plant Historian CSV Ingestion & Replay:** Sample template download, flexible column mapping, malformed-row isolation, automatic `dP = P_f - P_c` derivation, timestamp replay, and batch calibration handoff.
- **Mode 4 — IIoT HTTP/JSON REST Endpoint:** Dot-path field mapping, optional Bearer / custom auth headers, SSRF DNS/private-IP blocking, IP pinning, no-redirect policy, and 1 MiB payload cap.

## 6. Equations & Code Vault
- **Mathematical & Thermodynamic Models:** Clean MathJax/LaTeX formulations and assumptions.
- **Live Source Code Inspector Vault:** Browse and download every engine, adapter, benchmark, and UI module directly inside the app.