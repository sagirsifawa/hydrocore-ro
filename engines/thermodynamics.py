"""
Thermodynamic, thermophysical fluid property, multi-ionic osmotic pressure,
and CaCO3 Langelier Saturation Index (LSI) engine for HydroCore-RO v1.0.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from scipy.optimize import brentq
from typing import Dict, Tuple

from engines.models import FeedWaterChemistry, MineralScalingIndicator, ScalingAssessment

# Universal Gas Constant [J / (mol * K)] == [Pa * m^3 / (mol * K)]
R_GAS_J_MOL_K: float = 8.314462618

# Standard molar masses [g / mol]
MW_CA = 40.078
MW_MG = 24.305
MW_NA = 22.9898
MW_CL = 35.453
MW_HCO3 = 61.0168
MW_CO3 = 60.0089
MW_SO4 = 96.0626
MW_CACO3 = 100.0869
MW_SIO2 = 60.0843
MW_BA = 137.327
MW_SR = 87.62
EQ_WT_CACO3 = MW_CACO3 / 2.0  # 50.04345 g/eq

# Reference pure water viscosity at 25.0 °C [Pa * s]
MU_WATER_25C: float = 2.414e-5 * (10.0 ** (247.8 / (298.15 - 140.0)))
# Reference brackish salt diffusivity at 25.0 °C [m^2 / s]
DIFFUSIVITY_REF_25C: float = 1.50e-9


@dataclass(frozen=True)
class ElectrolyteState:
    """Charge-balanced ionic speciation and thermodynamic parameters."""

    ions_mg_L: Dict[str, float]
    ions_mol_m3: Dict[str, float]
    total_ion_mol_m3: float
    ionic_strength_mol_L: float
    effective_valence_product: float


def compute_water_density(temperature_c: float, tds_mg_L: float) -> float:
    """
    Fluid density [kg/m^3] as a continuous function of temperature (0.5-95 °C)
    and TDS salinity (Millero & Poisson 1981 / Kell 1975).
    """
    t = float(temperature_c)
    s_g_kg = max(0.0, float(tds_mg_L)) * 1e-3  # mg/L ~ g/m^3 -> g/kg approx

    # Kell (1975) pure water density [kg/m^3]
    num = (
        999.83952
        + 16.945176 * t
        - 7.9870401e-3 * t**2
        - 46.170461e-6 * t**3
        + 105.56302e-9 * t**4
        - 280.54253e-12 * t**5
    )
    den = 1.0 + 16.879850e-3 * t
    rho_w = num / den

    if s_g_kg <= 0.0:
        return rho_w

    # Millero & Poisson (1981) salinity correction
    a_coeff = (
        0.824493
        - 4.0899e-3 * t
        + 7.6438e-5 * t**2
        - 8.2467e-7 * t**3
        + 5.3875e-9 * t**4
    )
    b_coeff = -5.72466e-3 + 1.0227e-4 * t - 1.6546e-6 * t**2
    c_coeff = 4.8314e-4
    return rho_w + a_coeff * s_g_kg + b_coeff * (s_g_kg**1.5) + c_coeff * (s_g_kg**2)


def compute_dynamic_viscosity(temperature_c: float, tds_mg_L: float) -> float:
    """
    Dynamic viscosity [Pa*s] as a continuous function of temperature and TDS
    (Vogel pure-water correlation + Sharqawy et al. 2010 salinity multiplier).
    """
    t = float(temperature_c)
    t_k = t + 273.15
    mu_w = 2.414e-5 * (10.0 ** (247.8 / (t_k - 140.0)))

    s_kg_kg = max(0.0, float(tds_mg_L)) * 1e-6
    if s_kg_kg <= 0.0:
        return mu_w

    a_mu = 1.541 + 1.998e-2 * t - 9.52e-5 * t**2
    b_mu = 7.974 - 7.561e-2 * t + 4.724e-4 * t**2
    return mu_w * (1.0 + a_mu * s_kg_kg + b_mu * (s_kg_kg**2))


def compute_solute_diffusivity(temperature_c: float, tds_mg_L: float) -> float:
    """
    Stokes-Einstein / Wilke-Chang brackish electrolyte diffusivity [m^2/s].
    """
    t_k = float(temperature_c) + 273.15
    mu = compute_dynamic_viscosity(temperature_c, tds_mg_L)
    return DIFFUSIVITY_REF_25C * (t_k / 298.15) * (MU_WATER_25C / mu)


def compute_temperature_correction_factors(
    temperature_c: float, tds_mg_L: float
) -> Tuple[float, float]:
    """
    Arrhenius-based Temperature Correction Factors normalized to 25 °C (298.15 K):
      - TCF_water: combines solvent viscosity ratio (mu_25 / mu_T) with polyamide matrix activation.
      - TCF_salt: combines Stokes-Einstein diffusivity ratio (D_T / D_25) with activated solute diffusion.
    Both equal 1.000 at 25 °C, pure water.
    """
    t_k = float(temperature_c) + 273.15
    mu_actual = compute_dynamic_viscosity(temperature_c, tds_mg_L)
    d_actual = compute_solute_diffusivity(temperature_c, tds_mg_L)

    inv_t_diff = (1.0 / t_k) - (1.0 / 298.15)
    e_poly_w = 650.0 if temperature_c >= 25.0 else 950.0
    e_poly_s = 1150.0

    tcf_water = (MU_WATER_25C / mu_actual) * math.exp(-e_poly_w * inv_t_diff)
    tcf_salt = (d_actual / DIFFUSIVITY_REF_25C) * math.exp(-e_poly_s * inv_t_diff)
    return tcf_water, tcf_salt


def _debye_huckel_a(temperature_c: float) -> float:
    """Temperature-dependent Debye-Huckel limiting slope A_DH [(mol/L)^-0.5]."""
    return 0.4910 + 0.00072 * float(temperature_c)


def _plummer_busenberg_pk2_pks(temperature_c: float) -> Tuple[float, float]:
    """
    Exact Plummer & Busenberg (1982) thermodynamic constants for:
      - pK2: HCO3- <-> H+ + CO3(2-)
      - pKs: CaCO3(calcite) <-> Ca(2+) + CO3(2-)
    """
    t_k = float(temperature_c) + 273.15
    log10_t = math.log10(t_k)

    log10_k2 = (
        -107.8871
        - 0.03252849 * t_k
        + 5151.79 / t_k
        + 38.92561 * log10_t
        - 563713.9 / (t_k**2)
    )
    log10_ks = (
        -171.9065
        - 0.077993 * t_k
        + 2839.319 / t_k
        + 71.595 * log10_t
    )
    return -log10_k2, -log10_ks


def speciate_feed_water(water: FeedWaterChemistry) -> ElectrolyteState:
    """
    Convert bulk water analysis (TDS, Ca hardness, Alkalinity, pH, optional major/trace ions)
    into a stoichiometrically consistent, electroneutral ionic assemblage.
    """
    tds = max(0.0, float(water.tds_mg_L))
    zero_ions = {
        "Ca2+": 0.0,
        "Mg2+": 0.0,
        "Ba2+": 0.0,
        "Sr2+": 0.0,
        "Na+": 0.0,
        "HCO3-": 0.0,
        "CO3^2-": 0.0,
        "Cl-": 0.0,
        "SO4^2-": 0.0,
        "SiO2": 0.0,
    }
    if tds == 0.0:
        return ElectrolyteState(
            ions_mg_L=dict(zero_ions),
            ions_mol_m3=dict(zero_ions),
            total_ion_mol_m3=0.0,
            ionic_strength_mol_L=0.0,
            effective_valence_product=1.0,
        )

    ca_mol_m3 = max(0.0, water.calcium_hardness_mg_L_caco3) / MW_CACO3
    ca_mg_L = ca_mol_m3 * MW_CA

    alk_eq_m3 = max(0.0, water.alkalinity_mg_L_caco3) / EQ_WT_CACO3
    pk2, _ = _plummer_busenberg_pk2_pks(water.temperature_c)
    ratio_co3_hco3 = 10.0 ** (water.ph - pk2)
    hco3_mol_m3 = alk_eq_m3 / (1.0 + 2.0 * ratio_co3_hco3)
    co3_mol_m3 = hco3_mol_m3 * ratio_co3_hco3
    hco3_mg_L = hco3_mol_m3 * MW_HCO3
    co3_mg_L = co3_mol_m3 * MW_CO3

    mg_mg_L = max(0.0, water.magnesium_mg_L) if water.magnesium_mg_L is not None else 0.0
    ba_mg_L = max(0.0, water.barium_mg_L) if water.barium_mg_L is not None else 0.0
    sr_mg_L = max(0.0, water.strontium_mg_L) if water.strontium_mg_L is not None else 0.0
    so4_mg_L = max(0.0, water.sulfate_mg_L) if water.sulfate_mg_L is not None else 0.0
    sio2_mg_L = max(0.0, water.silica_mg_L) if water.silica_mg_L is not None else 0.0

    mg_mol_m3 = mg_mg_L / MW_MG
    ba_mol_m3 = ba_mg_L / MW_BA
    sr_mol_m3 = sr_mg_L / MW_SR
    so4_mol_m3 = so4_mg_L / MW_SO4
    sio2_mol_m3 = sio2_mg_L / MW_SIO2

    fixed_mass = (
        ca_mg_L + hco3_mg_L + co3_mg_L + mg_mg_L + ba_mg_L + sr_mg_L + so4_mg_L + sio2_mg_L
    )
    if fixed_mass > tds and fixed_mass > 0.0:
        scale = tds / fixed_mass
        ca_mol_m3 *= scale
        ca_mg_L *= scale
        hco3_mol_m3 *= scale
        hco3_mg_L *= scale
        co3_mol_m3 *= scale
        co3_mg_L *= scale
        mg_mol_m3 *= scale
        mg_mg_L *= scale
        ba_mol_m3 *= scale
        ba_mg_L *= scale
        sr_mol_m3 *= scale
        sr_mg_L *= scale
        so4_mol_m3 *= scale
        so4_mg_L *= scale
        sio2_mol_m3 *= scale
        sio2_mg_L *= scale
        fixed_mass = tds

    rem_mass = max(0.0, tds - fixed_mass)
    net_charge_meq = (
        2.0 * (ca_mol_m3 + mg_mol_m3 + ba_mol_m3 + sr_mol_m3)
        - hco3_mol_m3
        - 2.0 * co3_mol_m3
        - 2.0 * so4_mol_m3
    )

    if water.sodium_mg_L is not None and water.chloride_mg_L is not None:
        na_mg_L = max(0.0, water.sodium_mg_L)
        cl_mg_L = max(0.0, water.chloride_mg_L)
        na_mol_m3 = na_mg_L / MW_NA
        cl_mol_m3 = cl_mg_L / MW_CL
    else:
        cl_mol_m3 = (rem_mass + MW_NA * net_charge_meq) / (MW_NA + MW_CL)
        na_mol_m3 = cl_mol_m3 - net_charge_meq
        if cl_mol_m3 < 0.0:
            cl_mol_m3 = 0.0
            na_mol_m3 = max(0.0, rem_mass / MW_NA)
        elif na_mol_m3 < 0.0:
            na_mol_m3 = 0.0
            cl_mol_m3 = max(0.0, rem_mass / MW_CL)
        na_mg_L = na_mol_m3 * MW_NA
        cl_mg_L = cl_mol_m3 * MW_CL

    ions_mg_L = {
        "Ca2+": ca_mg_L,
        "Mg2+": mg_mg_L,
        "Ba2+": ba_mg_L,
        "Sr2+": sr_mg_L,
        "Na+": na_mg_L,
        "HCO3-": hco3_mg_L,
        "CO3^2-": co3_mg_L,
        "Cl-": cl_mg_L,
        "SO4^2-": so4_mg_L,
        "SiO2": sio2_mg_L,
    }
    ions_mol_m3 = {
        "Ca2+": ca_mol_m3,
        "Mg2+": mg_mol_m3,
        "Ba2+": ba_mol_m3,
        "Sr2+": sr_mol_m3,
        "Na+": na_mol_m3,
        "HCO3-": hco3_mol_m3,
        "CO3^2-": co3_mol_m3,
        "Cl-": cl_mol_m3,
        "SO4^2-": so4_mol_m3,
        "SiO2": sio2_mol_m3,
    }
    valences = {
        "Ca2+": 2,
        "Mg2+": 2,
        "Ba2+": 2,
        "Sr2+": 2,
        "Na+": 1,
        "HCO3-": 1,
        "CO3^2-": 2,
        "Cl-": 1,
        "SO4^2-": 2,
        "SiO2": 0,
    }

    total_mol_m3 = sum(ions_mol_m3.values())
    ionic_strength = 0.5 * sum(
        (ions_mol_m3[k] * 1e-3) * (valences[k] ** 2) for k in ions_mol_m3
    )

    cat_eq = 2.0 * (ca_mol_m3 + mg_mol_m3 + ba_mol_m3 + sr_mol_m3) + na_mol_m3
    div_cat_frac = (2.0 * (ca_mol_m3 + mg_mol_m3 + ba_mol_m3 + sr_mol_m3)) / cat_eq if cat_eq > 0.0 else 0.0
    eff_zz = 1.0 + 0.8 * div_cat_frac

    return ElectrolyteState(
        ions_mg_L=ions_mg_L,
        ions_mol_m3=ions_mol_m3,
        total_ion_mol_m3=total_mol_m3,
        ionic_strength_mol_L=ionic_strength,
        effective_valence_product=eff_zz,
    )


def compute_osmotic_coefficient(
    ionic_strength_mol_L: float,
    temperature_c: float,
    effective_valence_product: float = 1.15,
) -> float:
    """
    Extended Debye-Huckel osmotic coefficient phi(I, T), smoothly approaching 1.0 as I -> 0.
    """
    i_str = max(0.0, float(ionic_strength_mol_L))
    if i_str < 1e-10:
        return 1.0

    sqrt_i = math.sqrt(i_str)
    a_dh = _debye_huckel_a(temperature_c)
    x = 1.30 * sqrt_i  # B_DH * a_ion ~ 1.30 (mol/L)^-0.5
    if x < 1e-4:
        sigma = 1.0 - 0.75 * x
    else:
        sigma = (3.0 / (x**3)) * ((1.0 + x) - (1.0 / (1.0 + x)) - 2.0 * math.log(1.0 + x))

    phi = 1.0 - (2.302585 / 3.0) * a_dh * effective_valence_product * sqrt_i * sigma + 0.04 * i_str
    return max(0.75, min(1.05, phi))


def compute_osmotic_pressure_bar(
    tds_mg_L: float,
    temperature_c: float,
    reference_state: ElectrolyteState,
    reference_tds_mg_L: float,
) -> float:
    """
    Modified Van 't Hoff multi-ionic osmotic pressure:
      pi = phi * (sum c_j) * R * T
    with c_j in mol/m^3, R in Pa*m^3/(mol*K), T in K, converted from Pa to bar (1e-5).
    """
    c_tds = max(0.0, float(tds_mg_L))
    if c_tds <= 0.0:
        return 0.0

    t_k = float(temperature_c) + 273.15
    if reference_tds_mg_L > 0.0 and reference_state.total_ion_mol_m3 > 0.0:
        scale = c_tds / reference_tds_mg_L
        total_ion_mol_m3 = reference_state.total_ion_mol_m3 * scale
        ionic_strength = reference_state.ionic_strength_mol_L * scale
        eff_zz = reference_state.effective_valence_product
    else:
        # Fallback pure NaCl equivalent if reference feed had 0 TDS
        total_ion_mol_m3 = 2.0 * (c_tds / (MW_NA + MW_CL))
        ionic_strength = 0.5 * total_ion_mol_m3 * 1e-3
        eff_zz = 1.0

    phi = compute_osmotic_coefficient(ionic_strength, temperature_c, eff_zz)
    pi_pa = phi * total_ion_mol_m3 * R_GAS_J_MOL_K * t_k
    return pi_pa * 1e-5


def _classify_lsi(lsi: float) -> str:
    if lsi < -0.5:
        return "Corrosive / Undersaturated"
    if lsi <= 0.0:
        return "Balanced / Non-Scaling"
    if lsi <= 0.5:
        return "Mild Scaling Tendency"
    if lsi <= 1.5:
        return "Moderate Scaling Risk (Antiscalant Recommended)"
    return "Severe Scaling Risk (Mitigation Required)"


def compute_lsi(
    location: str,
    ph_actual: float,
    temperature_c: float,
    calcium_mg_L_caco3: float,
    alkalinity_mg_L_caco3: float,
    tds_mg_L: float,
    ionic_strength_mol_L: float | None = None,
) -> ScalingAssessment:
    """
    Compute CaCO3 Langelier Saturation Index (LSI = pH_actual - pH_s) using:
      pH_s = (pK2(T) - pKs(T)) + pCa + pAlk + activity_correction(I, T)
    via Plummer & Busenberg (1982) equilibrium constants and Davies activity model.
    """
    pk2, pks = _plummer_busenberg_pk2_pks(temperature_c)
    a_dh = _debye_huckel_a(temperature_c)

    # Safe physical lower floors avoid log10(0) singularities on DI/ultra-pure water
    ca_eff = max(1e-3, float(calcium_mg_L_caco3))
    alk_eff = max(1e-3, float(alkalinity_mg_L_caco3))

    ca_mol_L = ca_eff / (MW_CACO3 * 1000.0)
    alk_eq_L = alk_eff / (EQ_WT_CACO3 * 1000.0)

    p_ca = -math.log10(ca_mol_L)
    p_alk = -math.log10(alk_eq_L)

    i_str = (
        max(0.0, float(ionic_strength_mol_L))
        if ionic_strength_mol_L is not None
        else 2.5e-5 * max(0.0, float(tds_mg_L))
    )
    i_capped = min(i_str, 0.70)  # Davies equation valid domain
    sqrt_i = math.sqrt(i_capped)
    f_i = (sqrt_i / (1.0 + sqrt_i)) - 0.30 * i_capped

    # -log10(gamma_Ca2+) + -log10(gamma_HCO3-) = (4 + 1) * A_DH * f(I)
    activity_term = 5.0 * a_dh * f_i
    ph_s = (pk2 - pks) + p_ca + p_alk + activity_term
    lsi = float(ph_actual) - ph_s

    return ScalingAssessment(
        location=location,
        ph_actual=float(ph_actual),
        ph_saturation=ph_s,
        lsi=lsi,
        margin_to_saturation=-lsi,
        ionic_strength_mol_L=i_str,
        calcium_mg_L_caco3=float(calcium_mg_L_caco3),
        alkalinity_mg_L_caco3=float(alkalinity_mg_L_caco3),
        tds_mg_L=float(tds_mg_L),
        classification=_classify_lsi(lsi),
    )


def estimate_concentrated_ph(feed_ph: float, concentration_factor: float) -> float:
    """
    Estimate concentrate / boundary-layer pH assuming dissolved CO2 freely permeates
    while HCO3- rejects and concentrates by concentration_factor (ASTM/RO practice).
    Soft-bounded near high-pH carbonate buffer limit.
    """
    cf = max(1.0, float(concentration_factor))
    ph_raw = float(feed_ph) + math.log10(cf)
    # Soft carbonate-buffer damping above pH 8.4
    if ph_raw > 8.4:
        ph_raw = 8.4 + 0.5 * (ph_raw - 8.4)
    return min(9.8, ph_raw)

def _plummer_busenberg_pk1_pkw(temperature_c: float) -> Tuple[float, float]:
    """Plummer & Busenberg (1982) pK1 and Harned & Owen pKw."""
    t_k = float(temperature_c) + 273.15
    log10_t = math.log10(t_k)
    log10_k1 = (
        -356.3094
        - 0.06091964 * t_k
        + 21834.37 / t_k
        + 126.8339 * log10_t
        - 1684915.0 / (t_k**2)
    )
    log10_kw = (
        -283.9710
        - 0.05069842 * t_k
        + 13323.00 / t_k
        + 102.24447 * log10_t
        - 1119669.0 / (t_k**2)
    )
    return -log10_k1, -log10_kw


def _davies_gammas(ionic_strength_mol_L: float, temperature_c: float) -> Tuple[float, float]:
    """Return (gamma_1, gamma_2) via Davies equation."""
    i_cap = min(max(0.0, float(ionic_strength_mol_L)), 0.70)
    a_dh = _debye_huckel_a(temperature_c)
    sqrt_i = math.sqrt(i_cap)
    f_i = (sqrt_i / (1.0 + sqrt_i)) - 0.30 * i_cap
    gamma_1 = 10.0 ** (-a_dh * f_i)
    gamma_2 = 10.0 ** (-4.0 * a_dh * f_i)
    return gamma_1, gamma_2


def compute_feed_free_co2_mol_L(
    feed_ph: float,
    alkalinity_mg_L_caco3: float,
    temperature_c: float,
    ionic_strength_mol_L: float,
) -> float:
    """Compute feed dissolved CO2(aq) [mol/L] from measured pH and total alkalinity."""
    pk1, _ = _plummer_busenberg_pk1_pkw(temperature_c)
    pk2, _ = _plummer_busenberg_pk2_pks(temperature_c)
    k1 = 10.0 ** (-pk1)
    k2 = 10.0 ** (-pk2)
    g1, g2 = _davies_gammas(ionic_strength_mol_L, temperature_c)
    a_h = 10.0 ** (-float(feed_ph))
    alk_eq_L = max(1e-8, float(alkalinity_mg_L_caco3)) / (EQ_WT_CACO3 * 1000.0)
    r2 = (k2 * g1) / (a_h * g2)
    hco3_mol_L = alk_eq_L / (1.0 + 2.0 * r2)
    co2_mol_L = hco3_mol_L * ((a_h * g1) / k1)
    return max(1e-9, co2_mol_L)


def solve_carbonate_equilibrium_ph(
    co2_aq_mol_L: float,
    alkalinity_mg_L_caco3: float,
    temperature_c: float,
    ionic_strength_mol_L: float,
    fallback_ph: float = 7.2,
) -> float:
    """
    Solve charge-balanced aqueous CO2(aq)/HCO3-/CO3(2-)/OH- equilibrium pH
    given dissolved CO2(aq) and stream carbonate alkalinity.
    """
    if co2_aq_mol_L <= 1e-12:
        return fallback_ph

    pk1, pkw = _plummer_busenberg_pk1_pkw(temperature_c)
    pk2, _ = _plummer_busenberg_pk2_pks(temperature_c)
    k1 = 10.0 ** (-pk1)
    k2 = 10.0 ** (-pk2)
    kw = 10.0 ** (-pkw)
    g1, g2 = _davies_gammas(ionic_strength_mol_L, temperature_c)
    alk_target_eq_L = max(1e-9, float(alkalinity_mg_L_caco3)) / (EQ_WT_CACO3 * 1000.0)

    def _residual(ph_val: float) -> float:
        a_h = 10.0 ** (-ph_val)
        hco3 = co2_aq_mol_L * (k1 / (a_h * g1))
        co3 = hco3 * ((k2 * g1) / (a_h * g2))
        oh = kw / (g1 * a_h)
        h_ion = a_h / g1
        return (hco3 + 2.0 * co3 + oh - h_ion) - alk_target_eq_L

    f_lo = _residual(2.0)
    f_hi = _residual(12.0)
    if f_lo <= 0.0 <= f_hi:
        return float(brentq(_residual, 2.0, 12.0, xtol=1e-5, maxiter=50))
    return fallback_ph


def compute_stiff_davis_sdsi(
    ph_actual: float,
    temperature_c: float,
    calcium_mg_L_caco3: float,
    alkalinity_mg_L_caco3: float,
    ionic_strength_mol_L: float,
) -> float:
    """ASTM D4582 Stiff & Davis Stability Index (S&DSI) for high-salinity waters."""
    ca_eff = max(1e-3, float(calcium_mg_L_caco3))
    alk_eff = max(1e-3, float(alkalinity_mg_L_caco3))
    p_ca = -math.log10(ca_eff / (MW_CACO3 * 1000.0))
    p_alk = -math.log10(alk_eff / (EQ_WT_CACO3 * 1000.0))

    i_cap = min(max(0.0, float(ionic_strength_mol_L)), 4.0)
    sqrt_i = math.sqrt(i_cap)
    k_25 = 2.02 + 1.15 * (sqrt_i / (1.0 + 1.10 * sqrt_i))
    k_sd = k_25 - 0.0155 * (float(temperature_c) - 25.0)
    ph_s_sd = p_ca + p_alk + k_sd
    return float(ph_actual) - ph_s_sd


def _solve_sulfate_ion_pairing(
    ions_mol_L: Dict[str, float],
    base_ionic_strength: float,
    temperature_c: float,
) -> Tuple[Dict[str, float], float, float]:
    """
    Solve coupled neutral ion-pairing (CaSO4^0, MgSO4^0, BaSO4^0, SrSO4^0)
    and return (free_mol_L_dict, effective_ionic_strength, gamma_2).
    Constants aligned with PHREEQC phreeqc.dat.
    """
    t_k = float(temperature_c) + 273.15
    inv_t = (1.0 / t_k) - (1.0 / 298.15)
    ln10_r = 2.302585093 * R_GAS_J_MOL_K

    k_assoc = {
        "Ca2+": 10.0 ** (2.30 - (5400.0 / ln10_r) * inv_t),
        "Mg2+": 10.0 ** (2.37 - (19000.0 / ln10_r) * inv_t),
        "Ba2+": 10.0 ** 2.70,
        "Sr2+": 10.0 ** 2.29,
    }

    so4_tot = max(0.0, ions_mol_L.get("SO4^2-", 0.0))
    if so4_tot <= 1e-12:
        _, g2 = _davies_gammas(base_ionic_strength, temperature_c)
        return dict(ions_mol_L), base_ionic_strength, g2

    i_eff = max(0.0, base_ionic_strength)
    free_ions = dict(ions_mol_L)
    g2 = 1.0

    for _ in range(4):
        _, g2 = _davies_gammas(i_eff, temperature_c)
        g2_sq = g2**2

        def _so4_bal(s_free: float) -> float:
            bound = 0.0
            for cat, k_m in k_assoc.items():
                m_tot = max(0.0, ions_mol_L.get(cat, 0.0))
                if m_tot > 0.0:
                    bound += (m_tot * k_m * g2_sq * s_free) / (1.0 + k_m * g2_sq * s_free)
            return s_free + bound - so4_tot

        s_free = float(brentq(_so4_bal, 0.0, so4_tot, xtol=1e-12, maxiter=40))
        paired_tot = 0.0
        for cat, k_m in k_assoc.items():
            m_tot = max(0.0, ions_mol_L.get(cat, 0.0))
            m_free = m_tot / (1.0 + k_m * g2_sq * s_free)
            free_ions[cat] = m_free
            paired_tot += m_tot - m_free
        free_ions["SO4^2-"] = s_free
        # Each divalent neutral ion pair removes 0.5*(4+4) = 4*c_pair from ionic strength
        i_eff = max(0.0, base_ionic_strength - 4.0 * paired_tot)

    _, g2 = _davies_gammas(i_eff, temperature_c)
    return free_ions, i_eff, g2


def compute_multi_mineral_scaling(
    location: str,
    ph_actual: float,
    temperature_c: float,
    ions_mg_L: Dict[str, float],
    tds_mg_L: float,
) -> MineralScalingIndicator:
    """
    Evaluate thermodynamic scaling indices with pure-Python neutral ion pairing
    for Calcite (LSI & S&DSI), Gypsum, Amorphous Silica, Barite, and Celestite.
    """
    t_k = float(temperature_c) + 273.15
    log10_t = math.log10(t_k)

    mol_masses = {
        "Ca2+": MW_CA,
        "Mg2+": MW_MG,
        "Ba2+": MW_BA,
        "Sr2+": MW_SR,
        "Na+": MW_NA,
        "HCO3-": MW_HCO3,
        "CO3^2-": MW_CO3,
        "Cl-": MW_CL,
        "SO4^2-": MW_SO4,
        "SiO2": MW_SIO2,
    }
    valences = {
        "Ca2+": 2,
        "Mg2+": 2,
        "Ba2+": 2,
        "Sr2+": 2,
        "Na+": 1,
        "HCO3-": 1,
        "CO3^2-": 2,
        "Cl-": 1,
        "SO4^2-": 2,
        "SiO2": 0,
    }

    ions_mol_L = {
        k: max(0.0, ions_mg_L.get(k, 0.0)) / (mw * 1000.0)
        for k, mw in mol_masses.items()
    }
    base_i = 0.5 * sum(ions_mol_L[k] * (valences[k] ** 2) for k in ions_mol_L)

    free_mol_L, i_eff, g2 = _solve_sulfate_ion_pairing(ions_mol_L, base_i, temperature_c)
    g1, _ = _davies_gammas(i_eff, temperature_c)

    ca_caco3 = ions_mol_L["Ca2+"] * MW_CACO3 * 1000.0
    alk_caco3 = (ions_mol_L["HCO3-"] + 2.0 * ions_mol_L["CO3^2-"]) * EQ_WT_CACO3 * 1000.0

    lsi_res = compute_lsi(
        location=location,
        ph_actual=ph_actual,
        temperature_c=temperature_c,
        calcium_mg_L_caco3=ca_caco3,
        alkalinity_mg_L_caco3=alk_caco3,
        tds_mg_L=tds_mg_L,
        ionic_strength_mol_L=i_eff,
    )
    sdsi = compute_stiff_davis_sdsi(ph_actual, temperature_c, ca_caco3, alk_caco3, i_eff)
    pref_idx = "S&DSI" if (tds_mg_L > 10000.0 or i_eff > 0.20) else "LSI"

    # Activity of water approximation for Gypsum hydrate
    sum_molality = sum(ions_mol_L.values())
    a_w = max(0.85, 1.0 - 0.017 * sum_molality)
    a_so4 = g2 * free_mol_L.get("SO4^2-", 0.0)

    # 1. Gypsum (CaSO4*2H2O): PHREEQC phreeqc.dat analytical log Ksp
    ca_free = free_mol_L.get("Ca2+", 0.0)
    if ca_free > 0.0 and a_so4 > 0.0:
        log_k_gyp = 68.2401 - (3221.51 / t_k) - 25.0627 * log10_t
        iap_gyp = (g2 * ca_free) * a_so4 * (a_w**2)
        gyp_si = math.log10(iap_gyp) - log_k_gyp
        gyp_pct = min(1.0e5, 100.0 * (10.0**gyp_si))
    else:
        gyp_si = None
        gyp_pct = 0.0

    # 2. Amorphous Silica (SiO2(a)): PHREEQC log Ksp + high-pH silicic acid ionization
    sio2_mol_L = ions_mol_L.get("SiO2", 0.0)
    if sio2_mol_L > 0.0:
        log_k_sio2 = -0.26 - (731.0 / t_k)
        pka_si = 9.83 - 0.014 * (float(temperature_c) - 25.0)
        h4sio4 = sio2_mol_L / (1.0 + (10.0 ** (float(ph_actual) - pka_si)) / g1)
        sio2_si = math.log10(max(1e-12, h4sio4)) - log_k_sio2
        sio2_pct = min(1.0e5, 100.0 * (10.0**sio2_si))
    else:
        sio2_si = None
        sio2_pct = 0.0

    # 3. Barite (BaSO4): PHREEQC phreeqc.dat analytical log Ksp
    ba_free = free_mol_L.get("Ba2+", 0.0)
    if ba_free > 0.0 and a_so4 > 0.0:
        log_k_bar = 136.035 - (7680.41 / t_k) - 48.595 * log10_t
        iap_bar = (g2 * ba_free) * a_so4
        bar_si = math.log10(iap_bar) - log_k_bar
        bar_pct = min(1.0e6, 100.0 * (10.0**bar_si))
    else:
        bar_si = None
        bar_pct = 0.0

    # 4. Celestite (SrSO4): PHREEQC log_k = -6.63, delta_h = -1.037 kcal/mol
    sr_free = free_mol_L.get("Sr2+", 0.0)
    if sr_free > 0.0 and a_so4 > 0.0:
        inv_t = (1.0 / t_k) - (1.0 / 298.15)
        log_k_cel = -6.63 - (-4338.8 / (2.302585093 * R_GAS_J_MOL_K)) * inv_t
        iap_cel = (g2 * sr_free) * a_so4
        cel_si = math.log10(iap_cel) - log_k_cel
        cel_pct = min(1.0e5, 100.0 * (10.0**cel_si))
    else:
        cel_si = None
        cel_pct = 0.0

    return MineralScalingIndicator(
        location=location,
        ionic_strength_eff_mol_L=i_eff,
        ph_equilibrium=float(ph_actual),
        calcite_lsi=lsi_res.lsi,
        calcite_sdsi=sdsi,
        preferred_carbonate_index=pref_idx,
        gypsum_si=gyp_si,
        gypsum_pct_saturation=gyp_pct,
        amorphous_silica_si=sio2_si,
        amorphous_silica_pct_saturation=sio2_pct,
        barite_si=bar_si,
        barite_pct_saturation=bar_pct,
        celestite_si=cel_si,
        celestite_pct_saturation=cel_pct,
    )