"""
Thermodynamic, thermophysical fluid property, multi-ionic osmotic pressure,
and CaCO3 Langelier Saturation Index (LSI) engine for HydroCore-RO v1.0.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, Tuple

from engines.models import FeedWaterChemistry, ScalingAssessment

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
    Convert bulk water analysis (TDS, Ca hardness, Alkalinity, pH, optional major ions)
    into a stoichiometrically consistent, electroneutral ionic assemblage.
    """
    tds = max(0.0, float(water.tds_mg_L))
    if tds == 0.0:
        return ElectrolyteState(
            ions_mg_L={"Ca2+": 0.0, "Mg2+": 0.0, "Na+": 0.0, "HCO3-": 0.0, "CO3^2-": 0.0, "Cl-": 0.0, "SO4^2-": 0.0},
            ions_mol_m3={"Ca2+": 0.0, "Mg2+": 0.0, "Na+": 0.0, "HCO3-": 0.0, "CO3^2-": 0.0, "Cl-": 0.0, "SO4^2-": 0.0},
            total_ion_mol_m3=0.0,
            ionic_strength_mol_L=0.0,
            effective_valence_product=1.0,
        )

    # 1. Calcium [mol/m^3 == mmol/L] from Ca hardness [mg/L as CaCO3]
    ca_mol_m3 = max(0.0, water.calcium_hardness_mg_L_caco3) / MW_CACO3
    ca_mg_L = ca_mol_m3 * MW_CA

    # 2. Carbonate alkalinity speciation [eq/m^3 == meq/L]
    alk_eq_m3 = max(0.0, water.alkalinity_mg_L_caco3) / EQ_WT_CACO3
    pk2, _ = _plummer_busenberg_pk2_pks(water.temperature_c)
    ratio_co3_hco3 = 10.0 ** (water.ph - pk2)
    hco3_mol_m3 = alk_eq_m3 / (1.0 + 2.0 * ratio_co3_hco3)
    co3_mol_m3 = hco3_mol_m3 * ratio_co3_hco3
    hco3_mg_L = hco3_mol_m3 * MW_HCO3
    co3_mg_L = co3_mol_m3 * MW_CO3

    # 3. Optional divalent background ions
    mg_mg_L = max(0.0, water.magnesium_mg_L) if water.magnesium_mg_L is not None else 0.0
    so4_mg_L = max(0.0, water.sulfate_mg_L) if water.sulfate_mg_L is not None else 0.0
    mg_mol_m3 = mg_mg_L / MW_MG
    so4_mol_m3 = so4_mg_L / MW_SO4

    # Ensure specified hardness/alkalinity fit inside TDS mass budget without negative remainder
    fixed_mass = ca_mg_L + hco3_mg_L + co3_mg_L + mg_mg_L + so4_mg_L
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
        so4_mol_m3 *= scale
        so4_mg_L *= scale
        fixed_mass = tds

    # 4. Balance remaining TDS mass & electroneutrality using Na+ and Cl-
    rem_mass = max(0.0, tds - fixed_mass)
    net_charge_meq = 2.0 * ca_mol_m3 + 2.0 * mg_mol_m3 - hco3_mol_m3 - 2.0 * co3_mol_m3 - 2.0 * so4_mol_m3

    if water.sodium_mg_L is not None and water.chloride_mg_L is not None:
        na_mg_L = max(0.0, water.sodium_mg_L)
        cl_mg_L = max(0.0, water.chloride_mg_L)
        na_mol_m3 = na_mg_L / MW_NA
        cl_mol_m3 = cl_mg_L / MW_CL
    else:
        # Solve: na_mol_m3 - cl_mol_m3 = -net_charge_meq
        #        MW_NA * na_mol_m3 + MW_CL * cl_mol_m3 = rem_mass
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
        "Na+": na_mg_L,
        "HCO3-": hco3_mg_L,
        "CO3^2-": co3_mg_L,
        "Cl-": cl_mg_L,
        "SO4^2-": so4_mg_L,
    }
    ions_mol_m3 = {
        "Ca2+": ca_mol_m3,
        "Mg2+": mg_mol_m3,
        "Na+": na_mol_m3,
        "HCO3-": hco3_mol_m3,
        "CO3^2-": co3_mol_m3,
        "Cl-": cl_mol_m3,
        "SO4^2-": so4_mol_m3,
    }
    valences = {
        "Ca2+": 2,
        "Mg2+": 2,
        "Na+": 1,
        "HCO3-": 1,
        "CO3^2-": 2,
        "Cl-": 1,
        "SO4^2-": 2,
    }

    total_mol_m3 = sum(ions_mol_m3.values())
    # Ionic strength I [mol/L] = 0.5 * sum(c_i [mol/L] * z_i^2)
    ionic_strength = 0.5 * sum((ions_mol_m3[k] * 1e-3) * (valences[k] ** 2) for k in ions_mol_m3)

    # Effective |z_+ * z_-| weighted by divalent charge fraction for osmotic coefficient
    cat_eq = 2.0 * ca_mol_m3 + 2.0 * mg_mol_m3 + na_mol_m3
    div_cat_frac = (2.0 * ca_mol_m3 + 2.0 * mg_mol_m3) / cat_eq if cat_eq > 0.0 else 0.0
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