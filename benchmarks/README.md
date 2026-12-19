# HydroCore-RO External Reference Benchmarks

`benchmarks/run_benchmarks.py` evaluates **HydroCore-RO** against four independent, non-circular external reference cases spanning manufacturer element ratings, multi-stage BWRO process literature, elevated-temperature membrane normalization, and `PHREEQC` (`phreeqc.dat`) multi-mineral equilibrium geochemistry:

1. **FilmTec BW30-400 Datasheet Rating Point:** 2,000 mg/L NaCl, 15.5 bar (225 psi), 25 °C, 15% recovery (`40 m³/day` nominal yield ±15%, `99.5%` salt rejection).
2. **Two-Stage 2:1 Tapered BWRO Case:** 2,000 mg/L brackish water at ~75% recovery vs. 1D Solution-Diffusion / WaterTAP-class non-ERD process expectations.
3. **Elevated-Temperature Thermal-RO Case:** 1,500 mg/L brackish water at 40 °C (~60% recovery) vs. Arrhenius temperature correction factor (`TCF_w`) and `SEC` operating envelopes.
4. **PHREEQC `phreeqc.dat` Aqueous Parity:** Ca-SO4-SiO2-Ba-Sr-HCO3 brine comparing Gypsum, Amorphous Silica, Barite, and Celestite saturation indices with neutral sulfate ion pairing.

Run directly from the repository root:

```bash
python benchmarks/run_benchmarks.py
```