"""
Typed, validated engineering data contracts for HydroCore-RO v1.0.
Strictly decoupled from UI rendering so Phases 2 and 3 integrate cleanly.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


def _require_finite(name: str, value: float) -> float:
    val = float(value)
    if not math.isfinite(val):
        raise ValueError(f"{name} must be a finite number (got {value}).")
    return val


@dataclass(frozen=True)
class FeedWaterChemistry:
    """Raw feed water quality and temperature specification."""

    name: str
    tds_mg_L: float
    ph: float
    calcium_hardness_mg_L_caco3: float
    alkalinity_mg_L_caco3: float
    temperature_c: float
    magnesium_mg_L: Optional[float] = None
    sodium_mg_L: Optional[float] = None
    chloride_mg_L: Optional[float] = None
    sulfate_mg_L: Optional[float] = None
    silica_mg_L: Optional[float] = None
    barium_mg_L: Optional[float] = None
    strontium_mg_L: Optional[float] = None

    def validate(self) -> List[str]:
        """Validate physical bounds; raises ValueError on impossible inputs and returns advisory warnings."""
        warnings: List[str] = []
        for fname, val in (
            ("tds_mg_L", self.tds_mg_L),
            ("ph", self.ph),
            ("calcium_hardness_mg_L_caco3", self.calcium_hardness_mg_L_caco3),
            ("alkalinity_mg_L_caco3", self.alkalinity_mg_L_caco3),
            ("temperature_c", self.temperature_c),
        ):
            _require_finite(fname, val)
        if self.tds_mg_L < 0.0:
            raise ValueError(f"TDS must be >= 0 mg/L (got {self.tds_mg_L}).")
        if not (0.0 <= self.ph <= 14.0):
            raise ValueError(f"pH must be between 0 and 14 (got {self.ph}).")
        if self.calcium_hardness_mg_L_caco3 < 0.0:
            raise ValueError("Calcium hardness cannot be negative.")
        if self.alkalinity_mg_L_caco3 < 0.0:
            raise ValueError("Total alkalinity cannot be negative.")
        if not (0.5 <= self.temperature_c <= 95.0):
            raise ValueError(
                f"Feed temperature {self.temperature_c} °C is outside liquid phase limits (0.5–95.0 °C)."
            )
        if not (5.0 <= self.temperature_c <= 45.0):
            warnings.append(
                f"Feed temperature {self.temperature_c:.1f} °C is outside the calibrated 5–45 °C RO membrane envelope."
            )
        for ion_name, val in (
            ("magnesium_mg_L", self.magnesium_mg_L),
            ("sodium_mg_L", self.sodium_mg_L),
            ("chloride_mg_L", self.chloride_mg_L),
            ("sulfate_mg_L", self.sulfate_mg_L),
            ("silica_mg_L", self.silica_mg_L),
            ("barium_mg_L", self.barium_mg_L),
            ("strontium_mg_L", self.strontium_mg_L),
        ):
            if val is not None:
                _require_finite(ion_name, val)
            if val is not None and val < 0.0:
                raise ValueError(f"{ion_name} cannot be negative (got {val}).")
        return warnings


@dataclass(frozen=True)
class MembraneSpec:
    """Spiral-wound RO membrane element physical and transport parameters at 25 °C."""

    model_name: str
    manufacturer_class: str
    active_area_m2: float
    a25_lmh_bar: float
    b25_lmh: float
    element_length_m: float = 1.016
    effective_length_m: float = 0.900
    spacer_height_m: float = 0.000864  # 34 mil standard brackish feed spacer
    spacer_porosity: float = 0.85
    max_operating_pressure_bar: float = 41.0
    max_element_dp_bar: float = 1.0

    def validate(self) -> None:
        for fname, val in (
            ("active_area_m2", self.active_area_m2),
            ("a25_lmh_bar", self.a25_lmh_bar),
            ("b25_lmh", self.b25_lmh),
            ("element_length_m", self.element_length_m),
            ("effective_length_m", self.effective_length_m),
            ("spacer_height_m", self.spacer_height_m),
            ("spacer_porosity", self.spacer_porosity),
            ("max_operating_pressure_bar", self.max_operating_pressure_bar),
            ("max_element_dp_bar", self.max_element_dp_bar),
        ):
            _require_finite(fname, val)
        if self.active_area_m2 <= 0.0:
            raise ValueError("Membrane active_area_m2 must be positive.")
        if self.a25_lmh_bar <= 0.0 or self.b25_lmh < 0.0:
            raise ValueError("Permeability coefficients A25 (>0) and B25 (>=0) are invalid.")
        if self.element_length_m <= 0.0 or self.effective_length_m <= 0.0:
            raise ValueError("Element lengths must be positive.")
        if not (0.0 < self.spacer_porosity < 1.0) or self.spacer_height_m <= 0.0:
            raise ValueError("Invalid feed spacer geometry.")


@dataclass(frozen=True)
class StageSpec:
    """Single RO array stage supporting hybrid membranes and interstage boosting."""

    parallel_vessels: int
    elements_per_vessel: int
    membrane: Optional[MembraneSpec] = None
    interstage_boost_bar: float = 0.0

    def __post_init__(self) -> None:
        if isinstance(self.membrane, dict):
            object.__setattr__(self, "membrane", MembraneSpec(**self.membrane))

    def validate(self, default_membrane: MembraneSpec) -> None:
        _require_finite("interstage_boost_bar", self.interstage_boost_bar)
        if self.parallel_vessels < 1 or self.elements_per_vessel < 1:
            raise ValueError("Stage must have >= 1 parallel vessel and >= 1 element per vessel.")
        if self.interstage_boost_bar < 0.0:
            raise ValueError("interstage_boost_bar cannot be negative.")
        (self.membrane or default_membrane).validate()


@dataclass(frozen=True)
class PumpCurveSpec:
    """Centrifugal pump BEP efficiency and head-flow operating envelope."""

    design_flow_m3_hr: float
    design_head_bar: float
    bep_hydraulic_efficiency: float
    shutoff_head_bar: float
    min_flow_m3_hr: float
    max_flow_m3_hr: float

    def validate(self) -> None:
        for fname, val in (
            ("design_flow_m3_hr", self.design_flow_m3_hr),
            ("design_head_bar", self.design_head_bar),
            ("bep_hydraulic_efficiency", self.bep_hydraulic_efficiency),
            ("shutoff_head_bar", self.shutoff_head_bar),
            ("min_flow_m3_hr", self.min_flow_m3_hr),
            ("max_flow_m3_hr", self.max_flow_m3_hr),
        ):
            _require_finite(fname, val)
        if self.design_flow_m3_hr <= 0.0 or self.design_head_bar <= 0.0:
            raise ValueError("Pump BEP flow and head must be positive.")
        if not (0.0 < self.bep_hydraulic_efficiency <= 1.0):
            raise ValueError("bep_hydraulic_efficiency must be in (0, 1].")
        if self.shutoff_head_bar < self.design_head_bar:
            raise ValueError("shutoff_head_bar must be >= design_head_bar.")
        if self.min_flow_m3_hr < 0.0 or self.max_flow_m3_hr <= self.min_flow_m3_hr:
            raise ValueError("Invalid pump curve flow envelope.")

    def efficiency_at_flow(self, flow_m3_hr: float) -> float:
        q_rel = (float(flow_m3_hr) - self.design_flow_m3_hr) / self.design_flow_m3_hr
        return self.bep_hydraulic_efficiency * max(0.25, 1.0 - 0.55 * (q_rel**2))

    def head_at_flow_bar(self, flow_m3_hr: float) -> float:
        c_h = (self.shutoff_head_bar - self.design_head_bar) / (self.design_flow_m3_hr**2)
        return max(0.0, self.shutoff_head_bar - c_h * (max(0.0, float(flow_m3_hr)) ** 2))

@dataclass(frozen=True)
class SkidConfiguration:
    """Pressure vessel staging, membrane element selection, and high-pressure pump train."""

    skid_name: str
    membrane: MembraneSpec
    parallel_vessels: int
    elements_per_vessel: int
    pump_name: str
    pump_hydraulic_efficiency: float = 0.68
    motor_vfd_efficiency: float = 0.90
    pump_nominal_flow_m3_hr: float = 8.0
    pump_min_pressure_bar: float = 12.0
    pump_max_pressure_bar: float = 22.0
    min_concentrate_per_vessel_m3_hr: float = 1.6
    max_beta_limit: float = 1.25
    stages: Tuple[StageSpec, ...] = ()
    pump_curve: Optional[PumpCurveSpec] = None

    def __post_init__(self) -> None:
        if isinstance(self.membrane, dict):
            object.__setattr__(self, "membrane", MembraneSpec(**self.membrane))
        if isinstance(self.pump_curve, dict):
            object.__setattr__(self, "pump_curve", PumpCurveSpec(**self.pump_curve))
        if not self.stages:
            object.__setattr__(
                self,
                "stages",
                (StageSpec(self.parallel_vessels, self.elements_per_vessel, None, 0.0),),
            )
        else:
            coerced = tuple(
                StageSpec(**s) if isinstance(s, dict) else s for s in self.stages
            )
            object.__setattr__(self, "stages", coerced)

    def validate(self) -> None:
        self.membrane.validate()
        for fname, val in (
            ("pump_hydraulic_efficiency", self.pump_hydraulic_efficiency),
            ("motor_vfd_efficiency", self.motor_vfd_efficiency),
            ("pump_nominal_flow_m3_hr", self.pump_nominal_flow_m3_hr),
            ("pump_min_pressure_bar", self.pump_min_pressure_bar),
            ("pump_max_pressure_bar", self.pump_max_pressure_bar),
            ("min_concentrate_per_vessel_m3_hr", self.min_concentrate_per_vessel_m3_hr),
            ("max_beta_limit", self.max_beta_limit),
        ):
            _require_finite(fname, val)
        if self.parallel_vessels < 1 or self.elements_per_vessel < 1:
            raise ValueError("Skid must have at least 1 parallel vessel and 1 series element.")
        if not (0.0 < self.pump_hydraulic_efficiency <= 1.0):
            raise ValueError("pump_hydraulic_efficiency must be in (0, 1].")
        if not (0.0 < self.motor_vfd_efficiency <= 1.0):
            raise ValueError("motor_vfd_efficiency must be in (0, 1].")
        for stg in self.stages:
            stg.validate(self.membrane)
        if self.pump_curve is not None:
            self.pump_curve.validate()

    @property
    def total_elements(self) -> int:
        return sum(s.parallel_vessels * s.elements_per_vessel for s in self.stages)

    @property
    def total_area_m2(self) -> float:
        return sum(
            s.parallel_vessels * s.elements_per_vessel * (s.membrane or self.membrane).active_area_m2
            for s in self.stages
        )


@dataclass(frozen=True)
class OperatingSetpoints:
    """Plant operating setpoints and membrane condition factor."""

    feed_pressure_bar: float
    feed_flow_m3_hr: float
    permeate_pressure_bar: float = 0.5
    fouling_factor: float = 0.85
    sub_nodes_per_element: int = 4
    salt_passage_factor: float = 1.0
    suction_pressure_bar: float = 0.0
    concentrate_recycle_fraction: float = 0.0

    def validate(self) -> None:
        for fname, val in (
            ("feed_pressure_bar", self.feed_pressure_bar),
            ("feed_flow_m3_hr", self.feed_flow_m3_hr),
            ("permeate_pressure_bar", self.permeate_pressure_bar),
            ("fouling_factor", self.fouling_factor),
            ("salt_passage_factor", self.salt_passage_factor),
            ("suction_pressure_bar", self.suction_pressure_bar),
            ("concentrate_recycle_fraction", self.concentrate_recycle_fraction),
        ):
            _require_finite(fname, val)
        if self.feed_pressure_bar < 0.0 or self.permeate_pressure_bar < 0.0:
            raise ValueError("Pressures cannot be negative (gauge/bar basis).")
        if self.feed_flow_m3_hr <= 0.0:
            raise ValueError("feed_flow_m3_hr must be strictly positive.")
        if not (0.0 < self.fouling_factor <= 1.0):
            raise ValueError("fouling_factor must be within (0, 1.0].")
        if self.sub_nodes_per_element < 1:
            raise ValueError("sub_nodes_per_element must be >= 1.")
        if not (0.1 <= self.salt_passage_factor <= 20.0):
            raise ValueError("salt_passage_factor must be within [0.1, 20.0].")
        if self.suction_pressure_bar < 0.0:
            raise ValueError("suction_pressure_bar cannot be negative.")
        if not (0.0 <= self.concentrate_recycle_fraction <= 0.85):
            raise ValueError("concentrate_recycle_fraction must be within [0.0, 0.85].")


@dataclass(frozen=True)
class SimulationWarning:
    """Structured non-fatal engineering/hydraulic warning."""

    code: str
    severity: str  # "INFO", "WARNING", "CRITICAL"
    message: str


@dataclass(frozen=True)
class NodeState:
    """Axial finite-volume state along the pressure vessel series train."""

    node_index: int
    element_index: int
    axial_position_m: float
    feed_pressure_bar: float
    dp_node_bar: float
    bulk_flow_m3_hr: float
    bulk_tds_mg_L: float
    wall_tds_mg_L: float
    permeate_tds_mg_L: float
    water_flux_lmh: float
    permeate_flow_m3_hr: float
    mass_transfer_coeff_m_s: float
    concentration_polarization_beta: float
    reynolds_number: float
    schmidt_number: float
    sherwood_number: float
    osmotic_wall_bar: float
    osmotic_permeate_bar: float
    net_driving_pressure_bar: float
    salt_rejection_pct: float


@dataclass(frozen=True)
class StreamSummary:
    """Macroscopic stream properties (Feed, Permeate, or Concentrate)."""

    name: str
    flow_m3_hr: float
    pressure_bar: float
    tds_mg_L: float
    temperature_c: float
    density_kg_m3: float
    viscosity_pa_s: float
    osmotic_pressure_bar: float
    mass_flow_kg_hr: float


@dataclass(frozen=True)
class ScalingAssessment:
    """Thermodynamic CaCO3 Langelier Saturation Index (LSI) assessment."""

    location: str
    ph_actual: float
    ph_saturation: float
    lsi: float
    margin_to_saturation: float
    ionic_strength_mol_L: float
    calcium_mg_L_caco3: float
    alkalinity_mg_L_caco3: float
    tds_mg_L: float
    classification: str

@dataclass(frozen=True)
class StageSummary:
    """Stage-level hydraulic and separation summary for single- or multi-stage arrays."""

    stage_index: int
    parallel_vessels: int
    elements_per_vessel: int
    membrane_model: str
    inlet_flow_m3_hr: float
    inlet_pressure_bar: float
    interstage_boost_bar: float
    permeate_flow_m3_hr: float
    concentrate_flow_m3_hr: float
    concentrate_pressure_bar: float
    stage_recovery_pct: float
    stage_dp_bar: float
    peak_element_dp_bar: float
    average_flux_lmh: float
    permeate_tds_mg_L: float


@dataclass(frozen=True)
class MineralScalingIndicator:
    """Thermodynamic mineral scaling indicators (distinct from precipitation kinetics)."""

    location: str
    ionic_strength_eff_mol_L: float
    ph_equilibrium: float
    calcite_lsi: float
    calcite_sdsi: float
    preferred_carbonate_index: str
    gypsum_si: Optional[float]
    gypsum_pct_saturation: float
    amorphous_silica_si: Optional[float]
    amorphous_silica_pct_saturation: float
    barite_si: Optional[float]
    barite_pct_saturation: float
    celestite_si: Optional[float]
    celestite_pct_saturation: float
    note: str = "Thermodynamic equilibrium saturation indicator (does not model nucleation kinetics)."

@dataclass(frozen=True)
class SimulationResult:
    """Complete, self-consistent Phase 1 RO process simulation output."""

    converged: bool
    feed_stream: StreamSummary
    permeate_stream: StreamSummary
    concentrate_stream: StreamSummary
    recovery_pct: float
    concentration_factor: float
    overall_salt_rejection_pct: float
    average_flux_lmh: float
    total_dp_bar: float
    tcf_water: float
    tcf_salt: float
    a_actual_lmh_bar: float
    b_actual_lmh: float
    hydraulic_power_kw: float
    shaft_power_kw: float
    electrical_power_kw: float
    sec_kwh_m3: float
    mass_balance_error_pct: float
    salt_balance_error_pct: float
    feed_lsi: ScalingAssessment
    concentrate_lsi: ScalingAssessment
    tail_wall_lsi: ScalingAssessment
    nodes: List[NodeState] = field(default_factory=list)
    warnings: List[SimulationWarning] = field(default_factory=list)
    ion_speciation_mg_L: Dict[str, float] = field(default_factory=dict)
    stage_summaries: List[StageSummary] = field(default_factory=list)
    recycle_flow_m3_hr: float = 0.0
    mixed_feed_flow_m3_hr: float = 0.0
    mixed_feed_tds_mg_L: float = 0.0
    array_pass_recovery_pct: float = 0.0
    peak_element_dp_bar: float = 0.0
    pump_differential_pressure_bar: float = 0.0
    pump_curve_efficiency: float = 0.0
    feed_mineral_scaling: Optional[MineralScalingIndicator] = None
    concentrate_mineral_scaling: Optional[MineralScalingIndicator] = None
    tail_wall_mineral_scaling: Optional[MineralScalingIndicator] = None
    ion_concentrations_feed_mg_L: Dict[str, float] = field(default_factory=dict)
    ion_concentrations_permeate_mg_L: Dict[str, float] = field(default_factory=dict)
    ion_concentrations_concentrate_mg_L: Dict[str, float] = field(default_factory=dict)