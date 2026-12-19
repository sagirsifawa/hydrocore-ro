# Governing Equations & Physical Boundaries

## 1. Multi-Stage & Brine Recycle Mass Balance
For concentrate recycle fraction $r \in [0, 0.85]$ returned to high-pressure pump suction:

$$Q_{\text{mix}} = Q_{\text{makeup}} + r\, Q_{\text{conc,array}}, \qquad c_{\text{mix},s} = \frac{Q_{\text{makeup}} c_{\text{makeup},s} + r\, Q_{\text{conc,array}} c_{\text{conc},s}}{Q_{\text{mix}}}$$

## 2. Coupled Solution-Diffusion & Film-Theory Transport
At each discretized finite-volume axial slice across $N_{\text{pv}} \times N_{\text{el}}$ elements:

$$J_w = A(T)\cdot FF \cdot \left[(P_b - P_p) - (\pi(C_m) - \pi(C_p))\right]$$

$$\beta = \exp\!\left(\frac{J_w}{k}\right), \qquad B_s = B(T)\cdot SPF \cdot m_s, \qquad \alpha_s = \frac{B_s \beta}{J_w + B_s \beta}$$

Exact closed-form node solute balance guarantees $< 0.01\%$ conservation error at any recovery:

$$c_{\text{out},s} = c_{\text{in},s}\cdot\frac{q_{\text{in}} - 0.5\alpha_s \Delta q_p}{q_{\text{out}} + 0.5\alpha_s \Delta q_p}$$

Selectivity multipliers $m_s$ distinguish divalent ions ($0.25$, e.g. $\text{Ca}^{2+}, \text{Mg}^{2+}, \text{Ba}^{2+}, \text{Sr}^{2+}, \text{SO}_4^{2-}$), monovalent ions ($1.00$), and neutral silica ($1.25$).

## 3. Spacer Hydrodynamics & Fouling-Coupled Pressure Drop
Using Da Costa et al. (1994) spacer mass transfer and Schock & Miquel (1987) friction with fouling coupling:

$$d_h = \frac{4\varepsilon}{\frac{2}{h_{\text{sp}}} + (1-\varepsilon)\frac{4}{d_f}}, \qquad Sh = 0.20\,Re^{0.57}Sc^{0.40}, \qquad k = \frac{Sh\,D_s}{d_h}$$

$$f_{\text{sp}} = 6.23\,Re^{-0.30}\left[1 + 1.2(1 - FF)^{1.5}\right], \qquad \Delta P_{\text{node}} = f_{\text{sp}}\frac{\rho u_{\text{eff}}^2 \Delta L}{2d_h}$$

## 4. Carbonate Equilibrium, Ion Pairing & Multi-Mineral Scaling
- **Carbonate pH:** Solves charge-balanced $\text{CO}_2(\text{aq})/\text{HCO}_3^-/\text{CO}_3^{2-}/\text{OH}^-$ equilibrium at fixed feed $[\text{CO}_2(\text{aq})]$ using Plummer & Busenberg (1982) constants.
- **Neutral Sulfate Ion Pairing:** Solves coupled $\text{CaSO}_4^0, \text{MgSO}_4^0, \text{BaSO}_4^0, \text{SrSO}_4^0$ equilibria with Davies activity coefficients before evaluating Calcite $LSI$, Stiff & Davis (`S&DSI`), Gypsum, Amorphous Silica, Barite, and Celestite saturation indices.

## 5. Pump Power, SEC Boundaries & LCOW

$$\eta_p(Q) = \eta_{\text{BEP}}\max\!\left(0.25,\;1 - 0.55\left(\frac{Q - Q_{\text{BEP}}}{Q_{\text{BEP}}}\right)^2\right), \qquad \Delta P_{\text{pump}} = P_f - P_{\text{suction}}$$

$$CRF = \frac{r(1+r)^N}{(1+r)^N - 1}, \qquad LCOW = OPEX + \frac{CAPEX\cdot CRF + C_{\text{repl}} + C_{\text{O\&M}} + C_{\text{brine}}}{Q_p\cdot H_{\text{yr}}}$$

!!! warning "Physical Boundaries"
    Fluid correlations (Millero-Poisson density & Sharqawy viscosity) are validated over $5\text{--}45\,^\circ\text{C}$. All mineral saturation indices represent **thermodynamic equilibrium potential** rather than precipitation nucleation kinetics.