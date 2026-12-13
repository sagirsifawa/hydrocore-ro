"""
Workspace 6: Dual-Layer Engineering Transparency
Sub-tab 1: Governing Mathematical & Thermodynamic Equations (LaTeX + Nomenclature)
Sub-tab 2: Live Source Code Inspector Vault for Academic Verification
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent.parent

INSPECTABLE_MODULES: Dict[str, str] = {
    "engines/models.py — Engineering Data Contracts": "engines/models.py",
    "engines/thermodynamics.py — Fluid Properties, TCF, Van 't Hoff & LSI": "engines/thermodynamics.py",
    "engines/fluid_mechanics.py — Coupled Finite-Volume RO Transport Solver": "engines/fluid_mechanics.py",
    "engines/optimization.py — Constrained Multi-Variable Optimizer": "engines/optimization.py",
    "engines/calibration.py — Auto-Calibration & ASTM D4516 Diagnostics": "engines/calibration.py",
    "engines/economics.py — Utility Tariffs, VFD & Antiscalant Economics": "engines/economics.py",
    "engines/sweeps.py — Parametric Sweeps & Export Serialization": "engines/sweeps.py",
    "engines/presets.py — Commercial Membranes & Water Presets": "engines/presets.py",
    "adapters/telemetry.py — Cloud-Safe 4-Mode Telemetry Ingestion": "adapters/telemetry.py",
    "views/design_tokens.py — Centralized Design Token Registry": "views/design_tokens.py",
    "main_app.py — Application Orchestrator": "main_app.py",
}


def render_code_vault_view() -> None:
    tab_math, tab_code = st.tabs(
        ["Mathematical & Thermodynamic Models", "Live Source Code Inspector Vault"]
    )

    with tab_math:
        st.subheader("Governing Chemical Engineering Transport & Thermodynamic Equations")
        st.markdown(
            "HydroCore-RO solves a discretized axial finite-volume boundary-value formulation across "
            "$N_{\\text{pv}} \\times N_{\\text{el}}$ spiral-wound elements."
        )

        st.markdown("#### 1. Coupled Solution-Diffusion & Film-Theory Concentration Polarization")
        st.latex(r"J_w = A(T) \cdot FF \cdot \left[ \left(P_b - P_p\right) - \left(\pi(C_m) - \pi(C_p)\right) \right]")
        st.latex(r"\beta = \exp\!\left(\frac{J_w}{k}\right), \qquad C_m = C_p + (C_b - C_p)\beta")
        st.latex(r"J_s = J_w C_p = B(T) \cdot SPF \cdot (C_m - C_p) \implies C_p = \frac{B_{\text{eff}} \beta}{J_w + B_{\text{eff}}\beta} C_b")
        st.latex(r"c_{\text{out}} = c_{\text{in}} \cdot \frac{q_{\text{in}} - 0.5 \alpha \Delta q_p}{q_{\text{out}} + 0.5 \alpha \Delta q_p}, \qquad \alpha = \frac{B_{\text{eff}}\beta}{J_w + B_{\text{eff}}\beta}")

        st.markdown("#### 2. Spacer-Channel Hydrodynamics & Mass Transfer (Da Costa 1994 / Schock & Miquel 1987)")
        st.latex(r"d_h = \frac{4\varepsilon}{\frac{2}{h_{\text{sp}}} + (1-\varepsilon)\frac{4}{d_f}}, \qquad Sh = 0.20 \, Re^{0.57} Sc^{0.40}, \qquad k = \frac{Sh \cdot D_s}{d_h}")
        st.latex(r"f_{\text{sp}} = 6.23 \, Re^{-0.30}, \qquad \Delta P_{\text{node}} = f_{\text{sp}} \frac{\rho u_{\text{eff}}^2 \Delta L}{2 d_h}")

        st.markdown("#### 3. Thermophysical Properties, Arrhenius TCF & Modified Van 't Hoff Osmotic Pressure")
        st.latex(r"TCF_w(T) = \frac{\mu_{w,25}}{\mu(T,S)} \exp\!\left[-E_{\text{poly},w}\left(\frac{1}{T_K}-\frac{1}{298.15}\right)\right]")
        st.latex(r"\pi = \phi(I,T) \left(\sum_j c_j\right) R T \cdot 10^{-5} \quad [\text{bar}]")

        st.markdown("#### 4. CaCO3 Langelier Saturation Index (Plummer & Busenberg 1982 + Davies)")
        st.latex(r"LSI = pH_{\text{actual}} - pH_s, \qquad pH_s = (pK_2(T) - pK_s(T)) + pCa + pAlk + 5 A_{\text{DH}}(T)\left(\frac{\sqrt{I}}{1+\sqrt{I}} - 0.30 I\right)")

        st.markdown("#### 5. Specific Energy Consumption & ASTM D4516 Normalization")
        st.latex(r"P_{\text{elec}} = \frac{P_f Q_f}{\eta_{\text{pump}} \eta_{\text{motor/VFD}}}, \qquad SEC = \frac{P_{\text{elec}}}{Q_p} \quad \left[\frac{\text{kWh}}{\text{m}^3}\right]")
        st.latex(r"NPF = Q_p \cdot \frac{\Delta P_{\text{net,base}}}{\Delta P_{\text{net,curr}}} \cdot \frac{TCF_{w,\text{base}}}{TCF_{w,\text{curr}}}")

        st.markdown(
            """
            **Key Assumptions & Scope:**
            - Steady-state incompressible brackish brine flow across rectangular spacer-filled channels; Millero-Poisson density & Sharqawy viscosity correlations validated over **5–45 °C**.
            - Electroneutral bulk speciation closes charge balance using **Ca²⁺**, **HCO₃⁻ / CO₃²⁻**, and **Na⁺ / Cl⁻** (plus optional **Mg²⁺** and **SO₄²⁻**).
            - Scaling risk evaluated strictly at feed bulk, concentrate outlet, and trailing-element membrane surface boundary layer.
            """
        )

    with tab_code:
        st.subheader("Live Source Code Inspector Vault")
        selected_label = st.selectbox("Select Platform Module", list(INSPECTABLE_MODULES.keys()), key="vault_mod_select")
        rel_path = INSPECTABLE_MODULES[selected_label]
        full_path = PROJECT_ROOT / rel_path
        if full_path.exists():
            source_text = full_path.read_text(encoding="utf-8")
            line_count = len(source_text.splitlines())
            c1, c2 = st.columns([3, 1])
            c1.caption(f"Module path: `{rel_path}` ({line_count} lines)")
            c2.download_button(
                "Download .py",
                data=source_text.encode("utf-8"),
                file_name=Path(rel_path).name,
                mime="text/x-python",
                use_container_width=True,
            )
            st.code(source_text, language="python", line_numbers=True)
        else:
            st.error(f"Module not found at {rel_path}")
