"""
Industrial utilities economics, shift scheduling, VFD vs. valve-throttling
quantification, and antiscalant chemical dosing trade-off engine.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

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

    def validate(self) -> None:
        if self.dose_mg_L < 0.0 or self.chemical_cost_per_kg < 0.0:
            raise ValueError("Chemical dose and cost cannot be negative.")
        if self.lsi_limit_treated < self.lsi_limit_untreated:
            raise ValueError("Treated LSI limit cannot be below untreated LSI limit.")

    @property
    def effective_lsi_limit(self) -> float:
        return self.lsi_limit_treated if self.antiscalant_enabled else self.lsi_limit_untreated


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


def evaluate_economics(
    sim_result: SimulationResult,
    skid: SkidConfiguration,
    utility: UtilityTariffConfig,
    chemical: ChemicalDosingConfig,
) -> EconomicSummary:
    """
    Compute shift-adjusted energy, chemical, VFD vs. valve-throttling waste,
    and unit water production cost [currency/m^3] from a converged SimulationResult.
    """
    utility.validate()
    chemical.validate()

    q_f_m3_s = sim_result.feed_stream.flow_m3_hr / 3600.0
    q_p_m3_hr = sim_result.permeate_stream.flow_m3_hr
    p_feed_bar = sim_result.feed_stream.pressure_bar

    # 1. VFD vs. fixed-speed valve-throttled pump electrical power
    vfd_pump_kw = sim_result.electrical_power_kw
    p_fixed_bar = max(p_feed_bar, utility.fixed_speed_pump_pressure_bar)
    throttled_dp_bar = max(0.0, p_fixed_bar - p_feed_bar)
    fixed_hyd_kw = (p_fixed_bar * 1.0e5 * q_f_m3_s) * 1.0e-3
    fixed_pump_kw = fixed_hyd_kw / (skid.pump_hydraulic_efficiency * skid.motor_vfd_efficiency)
    throttled_waste_kw = max(0.0, fixed_pump_kw - vfd_pump_kw)

    active_pump_kw = vfd_pump_kw if utility.vfd_enabled else fixed_pump_kw
    active_total_kw = active_pump_kw + utility.auxiliary_power_kw

    monthly_hrs = utility.monthly_operating_hours
    annual_hrs = utility.annual_operating_hours
    daily_perm_m3 = q_p_m3_hr * utility.hours_per_day
    monthly_perm_m3 = q_p_m3_hr * monthly_hrs

    # 2. Utility model evaluation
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
    else:  # diesel_generator
        diesel_burn_L_hr = active_total_kw * utility.diesel_bsfc_L_per_kwh
        daily_diesel_L = diesel_burn_L_hr * utility.hours_per_day
        eff_kwh_cost = utility.diesel_bsfc_L_per_kwh * utility.diesel_price_per_L
        hourly_energy_cost = diesel_burn_L_hr * utility.diesel_price_per_L
        monthly_energy_cost = hourly_energy_cost * monthly_hrs

    # 3. Antiscalant chemical dosing (dosed on feed stream, allocated to permeate yield)
    if chemical.antiscalant_enabled and chemical.dose_mg_L > 0.0:
        chem_kg_hr = sim_result.feed_stream.flow_m3_hr * chemical.dose_mg_L * 1.0e-3
        hourly_chem_cost = chem_kg_hr * chemical.chemical_cost_per_kg
    else:
        chem_kg_hr = 0.0
        hourly_chem_cost = 0.0
    monthly_chem_cost = hourly_chem_cost * monthly_hrs

    # 4. Unit water cost [currency / m^3 permeate]
    if q_p_m3_hr > 1e-6:
        energy_per_m3 = hourly_energy_cost / q_p_m3_hr
        chem_per_m3 = hourly_chem_cost / q_p_m3_hr
    else:
        energy_per_m3 = 0.0
        chem_per_m3 = 0.0
    total_per_m3 = energy_per_m3 + chem_per_m3

    # 5. Annual VFD savings relative to fixed-speed throttling
    annual_vfd_kwh_savings = throttled_waste_kw * annual_hrs
    if utility.utility_model == "flat_fee_grid":
        annual_vfd_cost_savings = 0.0
    else:
        annual_vfd_cost_savings = annual_vfd_kwh_savings * eff_kwh_cost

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
    )