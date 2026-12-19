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
    "engines/thermodynamics.py — Fluid Properties, Equilibrium pH, Ion Pairing & Scaling": "engines/thermodynamics.py",
    "engines/fluid_mechanics.py — Multi-Stage, Hybrid & Recycle RO Transport Solver": "engines/fluid_mechanics.py",
    "engines/optimization.py — Constrained Multi-Variable & Booster Optimizer": "engines/optimization.py",
    "engines/calibration.py — Auto-Calibration (95% CI) & ASTM D4516 Diagnostics": "engines/calibration.py",
    "engines/economics.py — Utility Tariffs, VFD, SEC Splits & LCOW": "engines/economics.py",
    "engines/sweeps.py — Parametric Sweeps & Export Serialization": "engines/sweeps.py",
    "engines/presets.py — Commercial Membranes, Multi-Stage Skids & Water Presets": "engines/presets.py",
    "adapters/telemetry.py — Hardened 4-Mode Telemetry Ingestion": "adapters/telemetry.py",
    "views/design_tokens.py — Centralized Design Token Registry": "views/design_tokens.py",
    "views/pfd_schematic.py — Dual-Viewport Multi-Stage & Recycle Vector PFD": "views/pfd_schematic.py",
    "views/dashboard_view.py — Executive Dispatch & Conservation Matrix": "views/dashboard_view.py",
    "views/optimization_view.py — Optimization & Candidate Skid Console": "views/optimization_view.py",
    "views/analytics_view.py — Process Sensitivity & Stage Breakdown Suite": "views/analytics_view.py",
    "views/diagnostics_view.py — Multi-Mineral Scaling, Auto-Calibration & CIP": "views/diagnostics_view.py",
    "views/telemetry_view.py — Telemetry & Historian Ingestion Hub": "views/telemetry_view.py",
    "views/code_vault_view.py — Equations & Code Inspector Vault": "views/code_vault_view.py",
    "main_app.py — Application Orchestrator": "main_app.py",
    "benchmarks/run_benchmarks.py — External Reference Benchmark Runner": "benchmarks/run_benchmarks.py",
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

        st.markdown("#### 1. Multi-Stage Progression, Brine Recycle & Valence-Selective Transport")
        st.latex(r"Q_{\text{mix}} = Q_{\text{makeup}} + r Q_{\text{conc,array}}, \qquad c_{\text{mix},s} = \frac{Q_{\text{makeup}} c_{\text{makeup},s} + r Q_{\text{conc,array}} c_{\text{conc},s}}{Q_{\text{mix}}}")
        st.latex(r"J_w = A(T) \cdot FF \cdot \left[ \left(P_b - P_p\right) - \left(\pi(C_m) - \pi(C_p)\right) \right]")
        st.latex(r"\beta = \exp\!\left(\frac{J_w}{k}\right), \qquad B_s = B(T) \cdot SPF \cdot m_s, \qquad \alpha_s = \frac{B_s \beta}{J_w + B_s \beta}")
        st.latex(r"c_{\text{out},s} = c_{\text{in},s} \cdot \frac{q_{\text{in}} - 0.5 \alpha_s \Delta q_p}{q_{\text{out}} + 0.5 \alpha_s \Delta q_p}, \qquad c_{m,\text{exit},s} = c_{p,s} + (c_{\text{out},s} - c_{p,s})\beta")

        st.markdown("#### 2. Spacer-Channel Hydrodynamics & Fouling-Coupled Pressure Drop")
        st.latex(r"d_h = \frac{4\varepsilon}{\frac{2}{h_{\text{sp}}} + (1-\varepsilon)\frac{4}{d_f}}, \qquad Sh = 0.20 \, Re^{0.57} Sc^{0.40}, \qquad k = \frac{Sh \cdot D_s}{d_h}")
        st.latex(r"f_{\text{sp}} = 6.23 \, Re^{-0.30} \left[1 + 1.2 (1 - FF)^{1.5}\right], \qquad \Delta P_{\text{node}} = f_{\text{sp}} \frac{\rho u_{\text{eff}}^2 \Delta L}{2 d_h}")

        st.markdown("#### 3. Carbonate Equilibrium pH, Ion Pairing & Multi-Mineral Scaling")
        st.latex(r"[\text{HCO}_3^-] + 2[\text{CO}_3^{2-}] + [\text{OH}^-] - [\text{H}^+] = Alk_{\text{stream}} \quad \text{at fixed } [\text{CO}_2(\text{aq})]_{\text{feed}}")
        st.latex(r"[\text{SO}_4^{2-}]_{\text{free}} + \sum_{\text{M} \in \{\text{Ca,Mg,Ba,Sr}\}} \frac{[\text{M}]_T K_{\text{M}} \gamma_2^2 [\text{SO}_4^{2-}]_{\text{free}}}{1 + K_{\text{M}} \gamma_2^2 [\text{SO}_4^{2-}]_{\text{free}}} = [\text{SO}_4]_T")
        st.latex(r"LSI = pH - pH_s, \qquad S\&DSI = pH - (pCa + pAlk + K_{\text{SD}}(I,T)), \qquad SI_k = \log_{10}\!\left(\frac{IAP_k}{K_{sp,k}(T)}\right)")

        st.markdown("#### 4. Centrifugal Pump Curves, SEC Boundaries & Lifecycle Cost of Water (LCOW)")
        st.latex(r"\eta_p(Q) = \eta_{\text{BEP}} \max\!\left(0.25,\, 1 - 0.55\left(\frac{Q - Q_{\text{BEP}}}{Q_{\text{BEP}}}\right)^2\right), \qquad \Delta P_{\text{pump}} = P_f - P_{\text{suction}}")
        st.latex(r"SEC_{\text{pump}} = \frac{P_{\text{elec,pump}}}{Q_p}, \qquad CRF = \frac{r(1+r)^N}{(1+r)^N - 1}, \qquad LCOW = OPEX + \frac{CAPEX \cdot CRF + C_{\text{repl}} + C_{\text{O\&M}} + C_{\text{brine}}}{Q_p \cdot H_{\text{yr}}}")

        st.markdown("#### 5. Auto-Calibration Jacobian Uncertainty & ASTM D4516 Normalization")
        st.latex(r"\operatorname{Cov}(\hat{\theta}) = s^2 (J^T J)^+, \qquad CI_{95\%} = \hat{\theta}_j \pm t_{0.975,\nu}\sqrt{\operatorname{Cov}_{jj}}")
        st.latex(r"NPF = Q_p \frac{\Delta P_{\text{net,base}}}{\Delta P_{\text{net,curr}}} \frac{TCF_{w,\text{base}}}{TCF_{w,\text{curr}}}, \qquad \Delta P_{\text{norm}} = \Delta P \left(\frac{\mu_{\text{base}}}{\mu}\right)^{0.30}\left(\frac{Q_{\text{avg,base}}}{Q_{\text{avg}}}\right)^{1.7}")

        st.markdown(
            """
            **Key Assumptions & Scope:**
            - Steady-state incompressible multi-stage brackish brine transport with optional concentrate recycle; Millero-Poisson density & Sharqawy viscosity validated over **5–45 °C**.
            - Selectivity multipliers differentiate divalent ions (**Ca²⁺, Mg²⁺, Ba²⁺, Sr²⁺, SO₄²⁻, CO₃²⁻** at `0.25×B`), monovalent ions (`1.00×B`), and neutral silica (**SiO₂** at `1.25×B`).
            - Saturation indices (`LSI`, `S&DSI`, Gypsum, Amorphous Silica, Barite, Celestite) are **thermodynamic equilibrium indicators** (distinct from precipitation nucleation kinetics); CIP actions and antiscalant ceilings require OEM manual verification.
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
