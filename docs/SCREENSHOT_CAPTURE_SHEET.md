# HydroCore-RO Synchronized Screenshot Capture Sheet

Use this sheet once deployed/live to capture crisp, matching annotated screenshots into `docs/assets/` before wiring image embeds into `docs/` (keeping `mkdocs build --strict` 100% green).

| ID | Target Output Path | Viewport | App Settings / State | Numbered Callouts (`[1]`, `[2]`, `[3]`) | Target Doc Page |
| --- | --- | --- | --- | --- | --- |
| `01` | `docs/assets/01_dispatch_sagir_desktop.png` | `1920x1080` | Default **Sagir Enterprises Borehole Baseline**, Quick-Start visible, **Dispatch & PFD** | `[1]` Quick-Start strip, `[2]` Live SVG PFD (`4.29 m3/hr`, `VFD ACTIVE`), `[3]` Conservation Closure (`<0.01%`) | `docs/index.md` & `docs/getting-started/quickstart.md` |
| `02` | `docs/assets/02_multistage_recycle_pfd.png` | `1366x768` | `2,500 mg/L` preset, `Industrial 2:1 Tapered Two-Stage`, `Recycle = 0.20`, sidebar open | `[1]` Stage 1 & Stage 2 SVG boxes, `[2]` Brine recycle return loop, `[3]` `Mixed Array Feed` & `Stage-by-Stage` table | `docs/tutorials/multistage-recycle.md` |
| `03` | `docs/assets/03_optimization_lcow.png` | `1920x1080` | **Optimization & Skids**, Antiscalant ON, `Minimize LCOW`, post-solve | `[1]` `SLSQP Converged` certification, `[2]` Baseline vs. Optimal deltas (`Pump SEC`, `LCOW`), `[3]` `Apply Optimal Setpoints` | `docs/user-guide/workspaces.md` |
| `04` | `docs/assets/04_analytics_2x2_grid.png` | `1920x1080` | **Analytics & Sensitivity**, `2,500 mg/L` 2-stage | `[1]` Hydraulic & TCF curves, `[2]` Polarization vs. cross-flow, `[3]` Recovery frontier (`Unconstrained` vs. `LSI-Safe` star) | `docs/user-guide/workspaces.md` |
| `05` | `docs/assets/05_scaling_autocal_ci.png` | `1920x1080` | **Scaling, Calibration & CIP**, Historian CSV loaded & calibrated | `[1]` Multi-mineral equilibrium table (`LSI`, `S&DSI`, Gypsum, Silica), `[2]` `95% CI` & Identifiability pill, `[3]` ASTM CIP card | `docs/tutorials/auto-calibration-csv.md` |
| `06` | `docs/assets/06_telemetry_hub.png` | `1366x768` | **Telemetry & Historian**, Open-Meteo or CSV Replay | `[1]` 4-mode selector, `[2]` Tank thermal exchange metrics / CSV preview (`Obs/Derived dP`), `[3]` Snapshot Replay button | `docs/user-guide/workspaces.md` |
| `07` | `docs/assets/07_mobile_pfd_responsive.png` | `393x852` | Default Sagir baseline, **Dispatch & PFD** | `[1]` Two-tier mobile status header, `[2]` `2x3` single-line tab grid, `[3]` Vertical mobile SVG PFD (`hc-pfd-mobile`) | `docs/getting-started/quickstart.md` |
