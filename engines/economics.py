"""
Industrial utilities economics, shift scheduling, VFD vs. valve-throttling
quantification, and antiscalant chemical dosing trade-off engine.
"""

from __future__ import annotations

import math

from dataclasses import dataclass
from typing import Literal, Optional, Tuple

from engines.models import SimulationResult, SkidConfiguration

UtilityModelType = Literal["prepaid_grid", "flat_fee_grid", "diesel_generator"]


@dataclass(frozen=True)
class UtilityTariffConfig:
    """Shift schedule, currency, power tariff model, and VFD pump baseline."""

    utility_model: UtilityModelType = "prepaid_grid"
    currency_symbol: str = "NGN"
    hours_per_day: float = 10.0
    days_per_month: float = 26.0
    # Model 1: Prepaid meter (e.g., KAEDCO token)
    prepaid_tariff_per_kwh: float = 225.0
    # Model 2: Flat-fee monthly grid billing
    flat_monthly_bill: float = 280000.0
    # Model 3: Diesel generator
    diesel_bsfc_L_per_kwh: float = 0.30
    diesel_price_per_L: float = 1250.0
    # Pump control mode & auxiliary load
    vfd_enabled: bool = True
    fixed_speed_pump_pressure_bar: float = 20.0
    auxiliary_power_kw: float = 0.25

    def validate(self) -> None:
        if self.utility_model not in ("prepaid_grid", "flat_fee_grid", "diesel_generator"):
            raise ValueError(f"Unsupported utility_model: {self.utility_model}")
        if not (0.0 < self.hours_per_day <= 24.0):
            raise ValueError("hours_per_day must be within (0, 24].")
        if not (0.0 < self.days_per_month <= 31.0):
            raise ValueError("days_per_month must be within (0, 31].")
        if self.prepaid_tariff_per_kwh < 0.0 or self.flat_monthly_bill < 0.0:
            raise ValueError("Utility tariffs cannot be negative.")
        if self.diesel_bsfc_L_per_kwh <= 0.0 or self.diesel_price_per_L < 0.0:
            raise ValueError("Diesel BSFC must be > 0 and price >= 0.")
        if self.fixed_speed_pump_pressure_bar < 0.0 or self.auxiliary_power_kw < 0.0:
            raise ValueError("Pump reference pressure and auxiliary load cannot be negative.")

    @property
    def monthly_operating_hours(self) -> float:
        return self.hours_per_day * self.days_per_month

    @property
    def annual_operating_hours(self) -> float:
        return self.monthly_operating_hours * 12.0


@dataclass(frozen=True)
class ChemicalDosingConfig:
    """Antiscalant chemical dosing and thermodynamic LSI ceiling parameters."""

    antiscalant_enabled: bool = False
    dose_mg_L: float = 3.5
    chemical_cost_per_kg: float = 4500.0
    lsi_limit_untreated: float = 0.0
    lsi_limit_treated: float = 1.50
    screening_limit_note: str = "User/OEM-verified antiscalant screening limit (not a dose-independent guarantee)."

    def validate(self) -> None:
        if not math.isfinite(self.dose_mg_L) or not math.isfinite(self.chemical_cost_per_kg):
            raise ValueError("Chemical dose and cost must be finite numbers.")
        if self.dose_mg_L < 0.0 or self.chemical_cost_per_kg < 0.0:
            raise ValueError("Chemical dose and cost cannot be negative.")
        if self.antiscalant_enabled and self.dose_mg_L <= 0.0:
            raise ValueError("dose_mg_L must be > 0 when antiscalant dosing is active.")
        if self.lsi_limit_treated < self.lsi_limit_untreated:
            raise ValueError("Treated LSI limit cannot be below untreated LSI limit.")

    @property
    def effective_lsi_limit(self) -> float:
        return self.lsi_limit_treated if self.antiscalant_enabled else self.lsi_limit_untreated


@dataclass(frozen=True)
class LifecycleCapexConfig:
    """Optional installed CAPEX, replacement, O&M, and brine disposal parameters for LCOW."""

    installed_capex: Optional[float] = None
    capex_per_m3_day_capacity: float = 420000.0
    plant_lifetime_years: float = 15.0
    real_discount_rate: float = 0.08
    membrane_element_unit_cost: float = 480000.0
    membrane_replacement_interval_years: float = 4.0
    annual_om_pct_of_capex: float = 0.035
    brine_disposal_cost_per_m3: float = 0.0

    def validate(self) -> None:
        for fname, val in (
            ("capex_per_m3_day_capacity", self.capex_per_m3_day_capacity),
            ("plant_lifetime_years", self.plant_lifetime_years),
            ("real_discount_rate", self.real_discount_rate),
            ("membrane_element_unit_cost", self.membrane_element_unit_cost),
            ("membrane_replacement_interval_years", self.membrane_replacement_interval_years),
            ("annual_om_pct_of_capex", self.annual_om_pct_of_capex),
            ("brine_disposal_cost_per_m3", self.brine_disposal_cost_per_m3),
        ):
            if not math.isfinite(float(val)):
                raise ValueError(f"{fname} must be finite.")
        if self.installed_capex is not None:
            if not math.isfinite(float(self.installed_capex)) or self.installed_capex < 0.0:
                raise ValueError("installed_capex must be finite and >= 0.")
        if self.plant_lifetime_years <= 0.0 or self.membrane_replacement_interval_years <= 0.0:
            raise ValueError("Plant lifetime and membrane replacement interval must be > 0.")
        if self.real_discount_rate < 0.0 or self.annual_om_pct_of_capex < 0.0 or self.brine_disposal_cost_per_m3 < 0.0:
            raise ValueError("Discount rate, O&M percentage, and brine disposal cost cannot be negative.")

    def capital_recovery_factor(self) -> float:
        n = float(self.plant_lifetime_years)
        r = float(self.real_discount_rate)
        if r <= 1e-12:
            return 1.0 / n
        factor = (1.0 + r) ** n
        return (r * factor) / (factor - 1.0)

@dataclass(frozen=True)
class EconomicSummary:
    """Complete operational energy, chemical, VFD savings, and unit water cost metrics."""

    utility_model: str
    currency_symbol: str
    vfd_enabled: bool
    antiscalant_enabled: bool
    effective_lsi_limit: float
    monthly_operating_hours: float
    daily_permeate_m3: float
    monthly_permeate_m3: float
    vfd_pump_power_kw: float
    fixed_speed_pump_power_kw: float
    active_total_power_kw: float
    throttled_dp_bar: float
    throttled_waste_kw: float
    effective_cost_per_kwh: float
    diesel_burn_L_per_hr: float
    daily_diesel_L: float
    hourly_energy_cost: float
    monthly_energy_cost: float
    chemical_consumption_kg_hr: float
    hourly_chemical_cost: float
    monthly_chemical_cost: float
    energy_cost_per_m3: float
    chemical_cost_per_m3: float
    total_unit_cost_per_m3: float
    annual_vfd_kwh_savings: float
    annual_vfd_cost_savings: float
    pump_sec_kwh_m3: float = 0.0
    total_plant_sec_kwh_m3: float = 0.0
    resolved_capex: float = 0.0
    capital_recovery_factor: float = 0.0
    capex_cost_per_m3: float = 0.0
    replacement_cost_per_m3: float = 0.0
    om_cost_per_m3: float = 0.0
    brine_disposal_cost_per_m3_permeate: float = 0.0
    lcow_per_m3: float = 0.0
    scaling_limit_note: str = ""


def evaluate_economics(
    sim_result: SimulationResult,
    skid: SkidConfiguration,
    utility: UtilityTariffConfig,
    chemical: ChemicalDosingConfig,
    capex: Optional[LifecycleCapexConfig] = None,
) -> EconomicSummary:
    """
    Compute shift-adjusted energy, chemical, VFD vs. valve-throttling waste,
    SEC boundary splits (pump-only vs. total-plant), and full LCOW [currency/m^3].
    """
    utility.validate()
    chemical.validate()
    capex_cfg = capex or LifecycleCapexConfig()
    capex_cfg.validate()

    q_pump_hr = (
        sim_result.mixed_feed_flow_m3_hr
        if sim_result.mixed_feed_flow_m3_hr > 0.0
        else sim_result.feed_stream.flow_m3_hr
    )
    q_pump_s = q_pump_hr / 3600.0
    q_p_m3_hr = sim_result.permeate_stream.flow_m3_hr
    p_feed_bar = sim_result.feed_stream.pressure_bar

    vfd_pump_kw = sim_result.electrical_power_kw
    dp_pump_vfd_bar = (
        sim_result.pump_differential_pressure_bar
        if sim_result.pump_differential_pressure_bar > 0.0
        else p_feed_bar
    )
    suction_bar = max(0.0, p_feed_bar - dp_pump_vfd_bar)
    eta_p = (
        sim_result.pump_curve_efficiency
        if sim_result.pump_curve_efficiency > 0.0
        else skid.pump_hydraulic_efficiency
    )
    hp_vfd_kw = ((dp_pump_vfd_bar * 1.0e5 * q_pump_s) * 1.0e-3) / (eta_p * skid.motor_vfd_efficiency)
    boost_elec_kw = max(0.0, vfd_pump_kw - hp_vfd_kw)

    p_fixed_bar = max(p_feed_bar, utility.fixed_speed_pump_pressure_bar)
    throttled_dp_bar = max(0.0, p_fixed_bar - p_feed_bar)
    fixed_dp_bar = max(0.0, p_fixed_bar - suction_bar)
    fixed_hyd_kw = (fixed_dp_bar * 1.0e5 * q_pump_s) * 1.0e-3
    fixed_pump_kw = (fixed_hyd_kw / (eta_p * skid.motor_vfd_efficiency)) + boost_elec_kw
    throttled_waste_kw = max(0.0, fixed_pump_kw - vfd_pump_kw)

    active_pump_kw = vfd_pump_kw if utility.vfd_enabled else fixed_pump_kw
    active_total_kw = active_pump_kw + utility.auxiliary_power_kw

    monthly_hrs = utility.monthly_operating_hours
    annual_hrs = utility.annual_operating_hours
    daily_perm_m3 = q_p_m3_hr * utility.hours_per_day
    monthly_perm_m3 = q_p_m3_hr * monthly_hrs
    annual_perm_m3 = q_p_m3_hr * annual_hrs

    diesel_burn_L_hr = 0.0
    daily_diesel_L = 0.0

    if utility.utility_model == "prepaid_grid":
        eff_kwh_cost = utility.prepaid_tariff_per_kwh
        hourly_energy_cost = active_total_kw * eff_kwh_cost
        monthly_energy_cost = hourly_energy_cost * monthly_hrs
    elif utility.utility_model == "flat_fee_grid":
        monthly_energy_cost = utility.flat_monthly_bill
        hourly_energy_cost = monthly_energy_cost / monthly_hrs
        monthly_kwh = active_total_kw * monthly_hrs
        eff_kwh_cost = (monthly_energy_cost / monthly_kwh) if monthly_kwh > 1e-9 else 0.0
    else:
        diesel_burn_L_hr = active_total_kw * utility.diesel_bsfc_L_per_kwh
        daily_diesel_L = diesel_burn_L_hr * utility.hours_per_day
        eff_kwh_cost = utility.diesel_bsfc_L_per_kwh * utility.diesel_price_per_L
        hourly_energy_cost = diesel_burn_L_hr * utility.diesel_price_per_L
        monthly_energy_cost = hourly_energy_cost * monthly_hrs

    if chemical.antiscalant_enabled and chemical.dose_mg_L > 0.0:
        chem_kg_hr = sim_result.feed_stream.flow_m3_hr * chemical.dose_mg_L * 1.0e-3
        hourly_chem_cost = chem_kg_hr * chemical.chemical_cost_per_kg
    else:
        chem_kg_hr = 0.0
        hourly_chem_cost = 0.0
    monthly_chem_cost = hourly_chem_cost * monthly_hrs

    if q_p_m3_hr > 1e-6:
        energy_per_m3 = hourly_energy_cost / q_p_m3_hr
        chem_per_m3 = hourly_chem_cost / q_p_m3_hr
        pump_sec = active_pump_kw / q_p_m3_hr
        total_plant_sec = active_total_kw / q_p_m3_hr
    else:
        energy_per_m3 = 0.0
        chem_per_m3 = 0.0
        pump_sec = 0.0
        total_plant_sec = 0.0
    total_per_m3 = energy_per_m3 + chem_per_m3

    # Lifecycle CAPEX, Membrane Replacement, Routine O&M, and Brine Disposal
    nominal_daily_cap = max(1.0, skid.pump_nominal_flow_m3_hr * 0.55 * utility.hours_per_day)
    resolved_capex = (
        float(capex_cfg.installed_capex)
        if capex_cfg.installed_capex is not None
        else nominal_daily_cap * capex_cfg.capex_per_m3_day_capacity
    )
    crf = capex_cfg.capital_recovery_factor()
    annual_capex = resolved_capex * crf
    annual_repl = (skid.total_elements * capex_cfg.membrane_element_unit_cost) / capex_cfg.membrane_replacement_interval_years
    annual_om = resolved_capex * capex_cfg.annual_om_pct_of_capex
    annual_brine_cost = (sim_result.concentrate_stream.flow_m3_hr * annual_hrs) * capex_cfg.brine_disposal_cost_per_m3

    if annual_perm_m3 > 1e-6:
        capex_per_m3 = annual_capex / annual_perm_m3
        repl_per_m3 = annual_repl / annual_perm_m3
        om_per_m3 = annual_om / annual_perm_m3
        brine_per_m3 = annual_brine_cost / annual_perm_m3
        lcow_per_m3 = total_per_m3 + brine_per_m3 + capex_per_m3 + repl_per_m3 + om_per_m3
    else:
        capex_per_m3 = 0.0
        repl_per_m3 = 0.0
        om_per_m3 = 0.0
        brine_per_m3 = 0.0
        lcow_per_m3 = 0.0

    annual_vfd_kwh_savings = throttled_waste_kw * annual_hrs
    annual_vfd_cost_savings = 0.0 if utility.utility_model == "flat_fee_grid" else annual_vfd_kwh_savings * eff_kwh_cost

    return EconomicSummary(
        utility_model=utility.utility_model,
        currency_symbol=utility.currency_symbol,
        vfd_enabled=utility.vfd_enabled,
        antiscalant_enabled=chemical.antiscalant_enabled,
        effective_lsi_limit=chemical.effective_lsi_limit,
        monthly_operating_hours=monthly_hrs,
        daily_permeate_m3=daily_perm_m3,
        monthly_permeate_m3=monthly_perm_m3,
        vfd_pump_power_kw=vfd_pump_kw,
        fixed_speed_pump_power_kw=fixed_pump_kw,
        active_total_power_kw=active_total_kw,
        throttled_dp_bar=throttled_dp_bar,
        throttled_waste_kw=throttled_waste_kw,
        effective_cost_per_kwh=eff_kwh_cost,
        diesel_burn_L_per_hr=diesel_burn_L_hr,
        daily_diesel_L=daily_diesel_L,
        hourly_energy_cost=hourly_energy_cost,
        monthly_energy_cost=monthly_energy_cost,
        chemical_consumption_kg_hr=chem_kg_hr,
        hourly_chemical_cost=hourly_chem_cost,
        monthly_chemical_cost=monthly_chem_cost,
        energy_cost_per_m3=energy_per_m3,
        chemical_cost_per_m3=chem_per_m3,
        total_unit_cost_per_m3=total_per_m3,
        annual_vfd_kwh_savings=annual_vfd_kwh_savings,
        annual_vfd_cost_savings=annual_vfd_cost_savings,
        pump_sec_kwh_m3=pump_sec,
        total_plant_sec_kwh_m3=total_plant_sec,
        resolved_capex=resolved_capex,
        capital_recovery_factor=crf,
        capex_cost_per_m3=capex_per_m3,
        replacement_cost_per_m3=repl_per_m3,
        om_cost_per_m3=om_per_m3,
        brine_disposal_cost_per_m3_permeate=brine_per_m3,
        lcow_per_m3=lcow_per_m3,
        scaling_limit_note=chemical.screening_limit_note,
    )