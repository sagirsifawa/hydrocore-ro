# Changelog

All notable changes to **HydroCore-RO** are documented in this file following [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and [Semantic Versioning](https://semver.org/).

## [1.0.0] - 2026-12-18

### Added
- **Coupled Multi-Stage & Recycle Transport Core:** Discretized finite-volume Solution-Diffusion + Film-Theory solver supporting single-stage, tapered multi-stage, hybrid membrane arrays, interstage booster pumps, brine-to-pump-suction recycle loops, and centrifugal pump BEP curve envelopes.
- **Thermodynamics & Multi-Mineral Scaling:** Millero-Poisson density, Sharqawy viscosity, Arrhenius + viscosity-coupled $TCF_w/TCF_s$, modified Van 't Hoff multi-ionic osmotic pressure, charge-balanced aqueous carbonate equilibrium pH, neutral sulfate ion pairing, $LSI$, Stiff & Davis (`S&DSI`), Gypsum, Amorphous Silica, Barite, and Celestite saturation indicators.
- **Constrained Multi-Variable Optimization:** Multi-start grid + normalized `SLSQP` optimizer for Feed Pressure, Feed Flow, and Stage-2 Interstage Boost across `min_sec`, `min_unit_cost` (OPEX), `min_lcow`, and `balanced_multi` objectives, plus Candidate Skid ranking.
- **Auto-Calibration & ASTM D4516 Diagnostics:** Bounded nonlinear least-squares inference of `(FF, SPF)` with SVD Jacobian 95% confidence bounds, identifiability warnings, gauge $\Delta P$ bias tracking, and CIP triage guidance.
- **Utilities & Lifecycle Economics:** Shift-adjusted Prepaid Grid, Flat-Fee Grid, and Diesel Generator power models, VFD vs. valve-throttling waste savings, antiscalant cost/ceiling trade-off, and full CRF-based `LCOW`.
- **Cloud-Safe Telemetry & Interactive UI:** Four-mode ingestion (`Engineering Design`, `Open-Meteo + Tank Thermal Exchange`, `Plant Historian CSV Replay`, and SSRF-hardened `IIoT HTTP/JSON REST`), centralized design tokens, dual-viewport desktop/mobile SVG PFDs, high-DPI Matplotlib sensitivity grids, and interactive `AppTest` + external benchmark suites.