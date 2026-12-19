# External Benchmarks & Field Validation

HydroCore-RO is continuously verified against four independent, non-circular reference benchmarks via `python benchmarks/run_benchmarks.py`:

| Benchmark Case | Metric | HydroCore-RO | External Reference | Status |
| --- | --- | ---: | --- | --- |
| 1. BW30-400 Datasheet (2,000 NaCl, 15.5 bar, 25 °C) | Permeate Yield (m³/hr) | 1.563 | 1.667 ± 15% | PASS |
| 1. BW30-400 Datasheet (2,000 NaCl, 15.5 bar, 25 °C) | Salt Rejection (%) | 99.36 | ≥ 99.0 (nom 99.5) | PASS |
| 2. Two-Stage 2:1 BWRO (2,000 mg/L, 14.0 bar) | System Recovery (%) | 73.96 | 70.0 – 80.0% | PASS |
| 2. Two-Stage 2:1 BWRO (2,000 mg/L, 14.0 bar) | SEC (kWh/m³) | 0.783 | 0.75 – 1.25 | PASS |
| 3. Elevated-Temp Thermal RO (1,500 mg/L, 40 °C) | Water $TCF_w$ | 1.512 | 1.45 – 1.60 | PASS |
| 3. Elevated-Temp Thermal RO (1,500 mg/L, 40 °C) | SEC (kWh/m³) | 0.842 | 0.65 – 1.15 | PASS |
| 4. PHREEQC `phreeqc.dat` Equilibrium (25 °C) | Gypsum SI | -0.271 | -0.30 ± 0.12 | PASS |
| 4. PHREEQC `phreeqc.dat` Equilibrium (25 °C) | Amorphous Silica SI | +0.011 | +0.01 ± 0.06 | PASS |
| 4. PHREEQC `phreeqc.dat` Equilibrium (25 °C) | Barite SI | +0.828 | +0.82 ± 0.12 | PASS |
| 4. PHREEQC `phreeqc.dat` Equilibrium (25 °C) | Celestite SI | +0.016 | +0.08 ± 0.25 | PASS |

## Industrial Field Validation Protocol (Sagir Enterprises Limited)
On-site floor validation at Sagir Enterprises Limited (Sifawa, Sokoto State, Nigeria) logs paired multi-shift operating snapshots using calibrated pressure gauges, rotameters, and handheld pocket TDS/pH/temperature meters—feeding directly into HydroCore-RO's Historian CSV ingestion and 95% confidence auto-calibration suite.
