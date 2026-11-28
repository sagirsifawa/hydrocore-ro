"""Public API exports for HydroCore-RO v1.0 physics and process simulation engines."""

from engines.fluid_mechanics import simulate_ro_skid
from engines.models import (
    FeedWaterChemistry,
    MembraneSpec,
    NodeState,
    OperatingSetpoints,
    ScalingAssessment,
    SimulationResult,
    SimulationWarning,
    SkidConfiguration,
    StreamSummary,
)
from engines.presets import (
    CLEAN_START_SETPOINTS,
    MEMBRANE_LIBRARY,
    SAGIR_BASELINE_SETPOINTS,
    SKID_LIBRARY,
    WATER_PRESETS,
)
from engines.thermodynamics import (
    compute_dynamic_viscosity,
    compute_lsi,
    compute_osmotic_pressure_bar,
    compute_solute_diffusivity,
    compute_temperature_correction_factors,
    compute_water_density,
    speciate_feed_water,
)

__all__ = [
    "FeedWaterChemistry",
    "MembraneSpec",
    "SkidConfiguration",
    "OperatingSetpoints",
    "NodeState",
    "StreamSummary",
    "ScalingAssessment",
    "SimulationWarning",
    "SimulationResult",
    "MEMBRANE_LIBRARY",
    "SKID_LIBRARY",
    "WATER_PRESETS",
    "SAGIR_BASELINE_SETPOINTS",
    "CLEAN_START_SETPOINTS",
    "compute_water_density",
    "compute_dynamic_viscosity",
    "compute_solute_diffusivity",
    "compute_temperature_correction_factors",
    "speciate_feed_water",
    "compute_osmotic_pressure_bar",
    "compute_lsi",
    "simulate_ro_skid",
]