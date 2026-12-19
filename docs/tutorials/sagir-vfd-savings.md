# Tutorial 1: Sagir Borehole Baseline & Quantifying VFD Energy Savings

This walkthrough evaluates the **Sagir Enterprises (Sifawa, Sokoto)** borehole RO plant and quantifies the electricity and cost saved by Variable Frequency Drive (VFD) speed control compared to throttling a fixed-speed pump.

## 1. Load the Baseline
1. In **Dispatch & PFD**, confirm **Sagir Enterprises (Sifawa, Sokoto) Borehole Baseline** is loaded (or select it and click **Load Scenario Preset**).
2. Confirm sidebar **2. Skid & Membrane Architecture** is set to **Preset Skid** $\rightarrow$ `Sagir Enterprises Calibrated Skid (2 PV x 2 El | CDLF 8-16)` (`FF = 0.54`, `16.50 bar`, `7.50 m3/hr`).
3. Verify baseline output:
   - Permeate Yield: **`4.29 m³/hr`** (`42.9 m³/day` on a 10 hr/day shift)
   - Salt Rejection: **`98.59%`** (`5.42 mg/L` permeate TDS)
   - Pump-Only SEC: **`1.31 kWh/m³`**

## 2. Compare VFD vs. Valve-Throttled Operation
1. Open sidebar **4. Utilities, Antiscalant & LCOW**.
2. Set `Fixed-Speed Pump Head Ref` to `20.0 bar` (representing a full-speed multi-stage centrifugal pump discharging against a manual valve when the membranes only need `16.5 bar`).
3. Uncheck **VFD Speed Control Active** and inspect **Dispatch & PFD**:
   - The PFD pump badge switches to **`VALVE THROTTLED`**.
   - Active pump load jumps from `5.62 kW` to **`6.81 kW`** (`+1.19 kW` wasted across the valve, raising Pump SEC from `1.31` to **`1.59 kWh/m³`**).
4. Re-check **VFD Speed Control Active** and open **Optimization & Skids** to read the projected **Annual VFD Energy Savings (`> 3,700 kWh/yr`)** and annual tariff savings under your Prepaid Grid or Diesel Generator tariff.