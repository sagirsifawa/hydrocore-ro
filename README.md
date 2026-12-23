# HydroCore-RO

[![Python 3.11](https://img.shields.io/badge/Python-3.11-0E5A8A.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-047857.svg)](LICENSE)
[![CI](https://github.com/sagirsifawa/hydrocore-ro/actions/workflows/ci.yml/badge.svg)](https://github.com/sagirsifawa/hydrocore-ro/actions/workflows/ci.yml)
[![Docs](https://img.shields.io/badge/Docs-GitHub%20Pages-0F766E.svg)](https://sagirsifawa.github.io/hydrocore-ro/)
[![Live App](https://img.shields.io/badge/Streamlit-Live%20App-0E5A8A.svg)](https://hydrocore-ro.streamlit.app)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25430261.svg)](https://doi.org/10.5281/zenodo.25430261)
[![ORCID](https://img.shields.io/badge/ORCID-0009--0001--8515--6092-A6CE39.svg)](https://orcid.org/0009-0001-8515-6092)

**HydroCore-RO** is an open-source industrial Brackish Water Reverse Osmosis (BWRO) process simulation, thermodynamic scaling, auto-calibration, and constrained multi-variable optimization platform built in Python and Streamlit.

## Why HydroCore-RO Stands Out
- **Zero-Friction Startup:** Launches immediately with a calibrated industrial borehole baseline (385 mg/L TDS, 16.5 bar, 4.29 m³/hr yield, >98.5% rejection, 1.31 kWh/m³ SEC) alongside global brackish presets and full custom 1–3 stage builder flexibility.
- **Rigorous Coupled Transport:** Axial finite-volume Solution-Diffusion + Film-Theory solver with Da Costa spacer mass transfer ($Sh$), Schock & Miquel fouling-coupled $\Delta P$, valence-selective multi-ion passage, brine-to-pump-suction recycle, and centrifugal pump BEP curve envelopes.
- **Pure-Python Multi-Mineral Geochemistry:** Charge-balanced aqueous carbonate equilibrium pH, neutral sulfate ion pairing ($\text{CaSO}_4^0, \text{MgSO}_4^0$), Calcite $LSI$ & Stiff-Davis (`S&DSI`), plus Gypsum, Amorphous Silica, Barite, and Celestite saturation indicators validated against `PHREEQC`.
- **Constrained Multi-Variable Optimization & LCOW:** Simultaneously optimizes Feed Pressure, Feed Flow, and Stage-2 Interstage Boost across `SEC`, `OPEX`, `LCOW`, and `Balanced` objectives under strict yield, salinity, hydraulic, pump-curve, and scaling bounds.
- **Floor Auto-Calibration & ASTM D4516 Diagnostics:** Infers effective Fouling Factor ($FF$) and Salt Passage Factor ($SPF$) with 95% SVD confidence intervals, identifiability checks, and Acid/Alkaline CIP vs. integrity screening.
- **Cloud-Safe 4-Mode Telemetry:** Supports Engineering Design, Open-Meteo ambient + tank thermal exchange, Plant Historian CSV replay, and SSRF-hardened IIoT HTTP/JSON REST polling.

## Quick Installation & Verification

```bash
git clone https://github.com/sagirsifawa/hydrocore-ro.git
cd hydrocore-ro
python -m venv venv
# Windows: venv\Scripts\activate  |  Linux/macOS: source venv/bin/activate
python -m pip install -r requirements.txt
python -m pip install pytest
python -m pip install --no-deps -e .
```

Run the full automated verification suite and independent external benchmarks:

```bash
python -m pytest -v
python benchmarks/run_benchmarks.py
```

Launch the interactive workspace locally at `http://localhost:8501`:

```bash
python -m streamlit run main_app.py
```

Full user guides, tutorials, governing equations, and API reference are hosted at **[sagirsifawa.github.io/hydrocore-ro](https://sagirsifawa.github.io/hydrocore-ro/)**.
Try the live hosted simulator immediately without local setup at **[hydrocore-ro.streamlit.app](https://hydrocore-ro.streamlit.app)**.

## External Reference Benchmarks
HydroCore-RO is continuously benchmarked against four independent external reference points in [`benchmarks/run_benchmarks.py`](benchmarks/run_benchmarks.py):
1. **BW30-400 Single-Element Datasheet Rating Point** (2,000 mg/L NaCl, 15.5 bar, 25 °C, 15% recovery)
2. **Two-Stage 2:1 Tapered High-Recovery BWRO Envelope** (~2,000 mg/L brackish, ~75% recovery, WaterTAP/1D Solution-Diffusion reference class)
3. **Elevated-Temperature Thermal-RO Envelope** (1,500 mg/L, 40 °C, ~60% recovery)
4. **PHREEQC `phreeqc.dat` Multi-Mineral Aqueous Parity** (Gypsum, Amorphous Silica, Barite, Celestite, and High-Salinity `S&DSI`)

## Origin, Author & License
- **Author:** Sagir Mansur Sifawa ([ORCID](https://orcid.org/0009-0001-8515-6092) · [LinkedIn](https://www.linkedin.com/in/sagir-mansur-sifawa/) · `sagir.sifawamansur@gmail.com`)
- **Academic Origin:** Originated as a B.Eng. Chemical Engineering final-year research project in the **Department of Chemical Engineering, Nile University of Nigeria, Abuja**, anchored on industrial BWRO plant modeling at Sagir Enterprises Limited (Sifawa, Sokoto State, Nigeria).
- **License:** Released under the [MIT License](LICENSE).

## Citation
Please cite HydroCore-RO using [`CITATION.cff`](CITATION.cff) or:

```bibtex
@software{sifawa2026hydrocorero,
  author       = {Sifawa, Sagir Mansur},
  title        = {HydroCore-RO: Process Simulation and Multi-Variable Optimization of an Industrial Brackish Water Reverse Osmosis System},
  year         = {2026},
  version      = {1.0.0},
  doi          = {10.5281/zenodo.25430261},
  url          = {https://github.com/sagirsifawa/hydrocore-ro}
}
```
