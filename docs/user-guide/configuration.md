# Plant Configuration & Skid Architecture

The left sidebar organizes every physical, equipment, and economic parameter into four logical groups—with progressive disclosure keeping day-to-day operation clean.

## 1. Feed Water Chemistry
- **Standard Pocket-Meter Inputs:** `Feed TDS (mg/L)`, `Feed pH`, `Calcium Hardness (mg/L as CaCO3)`, `Total Alkalinity (mg/L as CaCO3)`, and `Feed Temperature (deg C)`.
- **Advanced Water Ions (Optional):** Check **Advanced Water Ions (Optional)** to enter `Mg2+`, `SO4^2-`, `SiO2`, `Ba2+`, and `Sr2+` (`0.0` omits the ion cleanly). Remaining TDS and electroneutrality close automatically via $\text{Na}^+ / \text{Cl}^-$.

## 2. Skid & Membrane Architecture
Choose **Preset Skid** (`Sagir 2x2`, `Single-Stage 2x4`, `2:1 Tapered Two-Stage`, `Hybrid XLE-440 + BW30-400`, or `Low-Energy 3x3 XLE-440`) or switch to **Custom Builder**:
- **1 to 3 Stages:** Set independent `Parallel Vessels` and `Elements/Vessel` per stage.
- **Hybrid Membranes:** Each stage can inherit the base membrane, select from the Commercial Library (`BW30-400`, `XLE-440`, `BW30HR-440i`), or specify custom `(Area, A25, B25)`.
- **Interstage Boosters:** For Stages 2 and 3, specify `Interstage Boost (bar)` to overcome osmotic buildup in tail stages.
- **Centrifugal Pump Curve Envelope:** Optionally enable a parabolic BEP curve (`BEP Flow`, `BEP Head`, `BEP Efficiency`, `Shutoff Head`, `Min/Max Flow`) to model flow-dependent $\eta_p(Q)$ and curve-envelope warnings.

## 3. Operating Setpoints & Recycle
- **Feed Pressure (bar)**, **Makeup Feed Flow (m3/hr)**, and **Permeate Backpressure (bar)**.
- **Pump Suction Pressure (bar):** Sets true differential pump head $\Delta P_{\text{pump}} = P_f - P_{\text{suction}}$.
- **Concentrate Recycle Fraction (`0.00–0.85`):** Routes a fraction of array brine back to HP pump suction to sustain cross-flow velocity at high overall recovery.
- **Fouling Factor (`FF`)** and **Salt Passage Factor (`SPF`):** Scale water permeability ($A$) and solute permeability ($B$), with `FF < 1.0` also coupling realistically to spacer frictional $\Delta P$ rise.

## 4. Utilities, Antiscalant & LCOW
- **Shift Schedule & Currency:** Configurable `Hours/Day`, `Days/Month`, and currency (`NGN`, `USD`, `EUR`, `GBP`).
- **Three Utility Tariffs:** `Grid Prepaid Meter`, `Grid Flat-Fee Monthly`, or `Diesel Generator` (`BSFC` in L/kWh and fuel price/L).
- **VFD vs. Fixed-Speed Valve Throttling:** Unchecking **VFD Speed Control Active** quantifies pressure wasted across a manual throttling valve relative to `Fixed-Speed Pump Head Ref (bar)`.
- **Antiscalant Dosing & Screening Ceiling:** Requires `dose_mg_L > 0` when active and exposes the editable **OEM/User Treated LSI Ceiling** (screening limit, not a dose-independent guarantee).
- **Lifecycle CAPEX & LCOW:** Check **Configure Lifecycle CAPEX & LCOW** to customize CAPEX (or auto-estimate by capacity), plant lifetime, real discount rate, membrane replacement cost/interval, annual O&M %, and brine disposal cost/m³.
