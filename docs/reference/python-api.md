# Headless Python Engine API

All process physics, thermodynamics, economics, calibration, and optimization routines inside `engines/` are strictly decoupled from Streamlit and can be imported directly in Python scripts or Jupyter notebooks.

```python
from engines import (
    SAGIR_BASELINE_SETPOINTS,
    SKID_LIBRARY,
    WATER_PRESETS,
    ChemicalDosingConfig,
    LifecycleCapexConfig,
    OptimizationConstraints,
    UtilityTariffConfig,
    auto_calibrate_plant,
    evaluate_economics,
    optimize_operating_point,
    simulate_ro_skid,
)

water = WATER_PRESETS["Sagir Enterprises (Sifawa, Sokoto) Borehole Baseline"]
skid = SKID_LIBRARY["Sagir Enterprises Calibrated Skid (2 PV x 2 El | CDLF 8-16)"]

# 1. Steady-state coupled simulation
sim = simulate_ro_skid(water, skid, SAGIR_BASELINE_SETPOINTS)
print(f"Yield: {sim.permeate_stream.flow_m3_hr:.2f} m3/hr | SEC: {sim.sec_kwh_m3:.2f} kWh/m3")

# 2. Shift & LCOW economic evaluation
econ = evaluate_economics(
    sim,
    skid,
    UtilityTariffConfig(utility_model="prepaid_grid", vfd_enabled=True),
    ChemicalDosingConfig(antiscalant_enabled=True, dose_mg_L=3.5),
    capex=LifecycleCapexConfig(),
)
print(f"OPEX: {econ.total_unit_cost_per_m3:.2f}/m3 | LCOW: {econ.lcow_per_m3:.2f}/m3")

# 3. Constrained optimization
opt = optimize_operating_point(
    water,
    skid,
    SAGIR_BASELINE_SETPOINTS,
    OptimizationConstraints(min_permeate_flow_m3_hr=4.2, max_permeate_tds_mg_L=25.0),
    chemical=ChemicalDosingConfig(antiscalant_enabled=True),
    objective="min_lcow",
)
print(opt.guidance)
```
