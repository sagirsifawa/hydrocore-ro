# HydroCore-RO Synchronized Screenshot Capture Sheet

Use this sheet once deployed/live to capture crisp, matching annotated screenshots into `docs/assets/` before wiring image embeds into `docs/` (keeping `mkdocs build --strict` 100% green).

| Fig | Target Output Path | Viewport | App Settings / State | Numbered Callouts (`[1]`, `[2]`, `[3]`) | Target Doc Page |
| :-: | --- | --- | --- | --- | --- |
| `1` | `docs/assets/01_dispatch_sagir_desktop.png` | Desktop | Default **Sagir Enterprises Borehole Baseline**, Quick-Start visible, **Dispatch & PFD** | `[1]` Quick-Start strip, `[2]` Live SVG PFD (`4.29 m3/hr`, `VFD ACTIVE`), `[3]` Conservation Closure (`<0.01%`) | `docs/index.md` & `docs/getting-started/quickstart.md` |
| `2` | `docs/assets/07_mobile_pfd_responsive.png` | Smartphone (`<= 600px`, PFD card crop) | Default Sagir baseline, **Dispatch & PFD** | `[1]` Feed & dosing, `[2]` VFD pump & RO array, `[3]` Permeate & Concentrate (`Tail LSI`) | `docs/user-guide/workspaces.md` |
| `3` | `docs/assets/03_optimization_lcow.png` | Desktop | **Optimization & Skids**, Antiscalant ON, `Minimize LCOW`, post-solve | `[1]` `SLSQP Converged` certification, `[2]` Baseline vs. Optimal deltas (`Pump SEC`, `LCOW`), `[3]` `Apply Optimal Setpoints` | `docs/user-guide/workspaces.md` |
| `4` | `docs/assets/04_analytics_2x2_grid.png` | Desktop | **Analytics & Sensitivity**, `2,500 mg/L` 2-stage | `[1]` Hydraulic & TCF curves, `[2]` Polarization vs. cross-flow, `[3]` Recovery frontier & LSI-safe LCOW summary | `docs/user-guide/workspaces.md` |
| `5` | `docs/assets/06_telemetry_hub.png` | Laptop/Desktop | **Telemetry & Historian**, CSV Replay preview | `[1]` 4-mode selector (CSV active), `[2]` CSV preview (`P_conc`, `Obs/Derived dP`), `[3]` Snapshot Replay button | `docs/user-guide/workspaces.md` |
| `6` | `docs/assets/02_multistage_recycle_pfd.png` | Laptop/Desktop | `2,500 mg/L` preset, `Industrial 2:1 Tapered Two-Stage`, `Recycle = 0.20` | `[1]` Stage 1 & Stage 2 SVG boxes, `[2]` Brine recycle return loop, `[3]` `Mixed Array Feed` & `Stage-by-Stage` table | `docs/tutorials/multistage-recycle.md` |
| `7` | `docs/assets/05_scaling_autocal_ci.png` | Desktop | **Scaling, Calibration & CIP**, Historian CSV loaded & calibrated | `[1]` Multi-mineral equilibrium table (`LSI`, `S&DSI`, Gypsum, Silica), `[2]` ASTM CIP card, `[3]` `95% CI` & Identifiability pill | `docs/tutorials/auto-calibration-csv.md` |
