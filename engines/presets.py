"""
Commercial spiral-wound RO membrane library, skid baselines,
and global/Nigerian brackish water chemistry presets.
"""

from __future__ import annotations

from typing import Dict

from engines.models import (
    FeedWaterChemistry,
    MembraneSpec,
    OperatingSetpoints,
    PumpCurveSpec,
    SkidConfiguration,
    StageSpec,
)

# ---------------------------------------------------------------------------
# 1. Commercial 8040 Spiral-Wound TFC Polyamide Membrane Library
# ---------------------------------------------------------------------------
MEMBRANE_LIBRARY: Dict[str, MembraneSpec] = {
    "BW30-400 (High-Rejection Brackish 8040)": MembraneSpec(
        model_name="BW30-400",
        manufacturer_class="High-Rejection TFC Polyamide (8040)",
        active_area_m2=37.2,
        a25_lmh_bar=3.15,
        b25_lmh=0.22,
        element_length_m=1.016,
        effective_length_m=0.900,
        spacer_height_m=0.000864,  # 34 mil
        spacer_porosity=0.85,
        max_operating_pressure_bar=41.0,
        max_element_dp_bar=1.0,
    ),
    "XLE-440 (Extra-Low Energy Brackish 8040)": MembraneSpec(
        model_name="XLE-440",
        manufacturer_class="Extra-Low Energy TFC Polyamide (8040)",
        active_area_m2=40.9,
        a25_lmh_bar=4.85,
        b25_lmh=0.42,
        element_length_m=1.016,
        effective_length_m=0.900,
        spacer_height_m=0.000711,  # 28 mil
        spacer_porosity=0.84,
        max_operating_pressure_bar=41.0,
        max_element_dp_bar=1.0,
    ),
    "BW30HR-440i (High-Productivity Brackish 8040)": MembraneSpec(
        model_name="BW30HR-440i",
        manufacturer_class="High-Rejection High-Area TFC Polyamide (8040)",
        active_area_m2=40.9,
        a25_lmh_bar=3.35,
        b25_lmh=0.20,
        element_length_m=1.016,
        effective_length_m=0.900,
        spacer_height_m=0.000711,
        spacer_porosity=0.84,
        max_operating_pressure_bar=41.0,
        max_element_dp_bar=1.0,
    ),
}

# ---------------------------------------------------------------------------
# 2. Industrial Skid Configurations (Including Sagir Enterprises Baseline)
# ---------------------------------------------------------------------------
class _SkidLibraryDict(dict):
    """Dictionary resolving legacy preset keys without duplicating entries in iteration."""

    _ALIASES = {
        "Standard Industrial 2:1 Array (2 PV x 4 El | BW30-400)": (
            "Standard Industrial Single-Stage Array (2 PV x 4 El | BW30-400)"
        ),
    }

    def __getitem__(self, key: str) -> SkidConfiguration:
        return super().__getitem__(self._ALIASES.get(key, key))

    def get(self, key: str, default=None):
        return super().get(self._ALIASES.get(key, key), default)

    def __contains__(self, key: object) -> bool:
        if isinstance(key, str):
            return super().__contains__(self._ALIASES.get(key, key))
        return super().__contains__(key)


SKID_LIBRARY: Dict[str, SkidConfiguration] = _SkidLibraryDict(
    {
        "Sagir Enterprises Calibrated Skid (2 PV x 2 El | CDLF 8-16)": SkidConfiguration(
            skid_name="Sagir Enterprises Calibrated Skid (2x2 8040)",
            membrane=MEMBRANE_LIBRARY["BW30-400 (High-Rejection Brackish 8040)"],
            parallel_vessels=2,
            elements_per_vessel=2,
            pump_name="CDLF 8-16 Multi-Stage Centrifugal Pump",
            pump_hydraulic_efficiency=0.68,
            motor_vfd_efficiency=0.90,
            pump_nominal_flow_m3_hr=7.5,
            pump_min_pressure_bar=14.0,
            pump_max_pressure_bar=20.5,
            min_concentrate_per_vessel_m3_hr=1.4,
            max_beta_limit=1.30,
            pump_curve=PumpCurveSpec(
                design_flow_m3_hr=7.5,
                design_head_bar=16.5,
                bep_hydraulic_efficiency=0.68,
                shutoff_head_bar=22.0,
                min_flow_m3_hr=3.0,
                max_flow_m3_hr=12.5,
            ),
        ),
        "Standard Industrial Single-Stage Array (2 PV x 4 El | BW30-400)": SkidConfiguration(
            skid_name="Industrial Single-Stage Skid (2 PV x 4 Series 8040)",
            membrane=MEMBRANE_LIBRARY["BW30-400 (High-Rejection Brackish 8040)"],
            parallel_vessels=2,
            elements_per_vessel=4,
            pump_name="CDLF 16-14 Multi-Stage Centrifugal Pump",
            pump_hydraulic_efficiency=0.72,
            motor_vfd_efficiency=0.92,
            pump_nominal_flow_m3_hr=14.0,
            pump_min_pressure_bar=12.0,
            pump_max_pressure_bar=25.0,
            min_concentrate_per_vessel_m3_hr=2.2,
            max_beta_limit=1.20,
        ),
        "Industrial 2:1 Tapered Two-Stage Array (2->1 PV x 4 El | BW30-400)": SkidConfiguration(
            skid_name="Industrial 2:1 Tapered Two-Stage Skid (2->1 PV x 4 El)",
            membrane=MEMBRANE_LIBRARY["BW30-400 (High-Rejection Brackish 8040)"],
            parallel_vessels=2,
            elements_per_vessel=4,
            pump_name="CDLF 16-16 Two-Stage Process Pump",
            pump_hydraulic_efficiency=0.73,
            motor_vfd_efficiency=0.92,
            pump_nominal_flow_m3_hr=15.0,
            pump_min_pressure_bar=12.0,
            pump_max_pressure_bar=28.0,
            min_concentrate_per_vessel_m3_hr=2.2,
            max_beta_limit=1.20,
            stages=(
                StageSpec(parallel_vessels=2, elements_per_vessel=4, membrane=None, interstage_boost_bar=0.0),
                StageSpec(parallel_vessels=1, elements_per_vessel=4, membrane=None, interstage_boost_bar=0.0),
            ),
        ),
        "Hybrid Two-Stage Brackish Array (2->1 PV x 3 El | XLE-440 + BW30-400)": SkidConfiguration(
            skid_name="Hybrid Two-Stage Skid (XLE-440 Lead -> BW30-400 Tail)",
            membrane=MEMBRANE_LIBRARY["XLE-440 (Extra-Low Energy Brackish 8040)"],
            parallel_vessels=2,
            elements_per_vessel=3,
            pump_name="CDLF 16-12 Hybrid Feed Pump",
            pump_hydraulic_efficiency=0.72,
            motor_vfd_efficiency=0.92,
            pump_nominal_flow_m3_hr=14.0,
            pump_min_pressure_bar=10.0,
            pump_max_pressure_bar=24.0,
            min_concentrate_per_vessel_m3_hr=2.0,
            max_beta_limit=1.22,
            stages=(
                StageSpec(
                    parallel_vessels=2,
                    elements_per_vessel=3,
                    membrane=MEMBRANE_LIBRARY["XLE-440 (Extra-Low Energy Brackish 8040)"],
                    interstage_boost_bar=0.0,
                ),
                StageSpec(
                    parallel_vessels=1,
                    elements_per_vessel=3,
                    membrane=MEMBRANE_LIBRARY["BW30-400 (High-Rejection Brackish 8040)"],
                    interstage_boost_bar=1.5,
                ),
            ),
        ),
        "Low-Energy Municipal Array (3 PV x 3 El | XLE-440)": SkidConfiguration(
            skid_name="Low-Energy Municipal Skid (3 PV x 3 Series XLE-440)",
            membrane=MEMBRANE_LIBRARY["XLE-440 (Extra-Low Energy Brackish 8040)"],
            parallel_vessels=3,
            elements_per_vessel=3,
            pump_name="CDLF 20-10 Multi-Stage Centrifugal Pump",
            pump_hydraulic_efficiency=0.74,
            motor_vfd_efficiency=0.92,
            pump_nominal_flow_m3_hr=20.0,
            pump_min_pressure_bar=8.0,
            pump_max_pressure_bar=18.0,
            min_concentrate_per_vessel_m3_hr=2.5,
            max_beta_limit=1.20,
        ),
    }
)

# ---------------------------------------------------------------------------
# 3. Curated Water Chemistry Profiles
# ---------------------------------------------------------------------------
WATER_PRESETS: Dict[str, FeedWaterChemistry] = {
    "Sagir Enterprises (Sifawa, Sokoto) Borehole Baseline": FeedWaterChemistry(
        name="Sagir Enterprises (Sifawa, Sokoto) Borehole Baseline",
        tds_mg_L=385.0,
        ph=7.20,
        calcium_hardness_mg_L_caco3=110.0,
        alkalinity_mg_L_caco3=120.0,
        temperature_c=28.0,
    ),
    "Sokoto Hot-Season Peak Borehole (40 °C Thermal Stress)": FeedWaterChemistry(
        name="Sokoto Hot-Season Peak Borehole",
        tds_mg_L=420.0,
        ph=7.35,
        calcium_hardness_mg_L_caco3=125.0,
        alkalinity_mg_L_caco3=135.0,
        temperature_c=40.0,
    ),
    "Moderate Brackish Municipal Well (2,500 mg/L TDS)": FeedWaterChemistry(
        name="Moderate Brackish Municipal Well",
        tds_mg_L=2500.0,
        ph=7.40,
        calcium_hardness_mg_L_caco3=320.0,
        alkalinity_mg_L_caco3=210.0,
        temperature_c=25.0,
    ),
    "High-Salinity Hard Brackish Feed (5,000 mg/L TDS)": FeedWaterChemistry(
        name="High-Salinity Hard Brackish Feed",
        tds_mg_L=5000.0,
        ph=7.60,
        calcium_hardness_mg_L_caco3=520.0,
        alkalinity_mg_L_caco3=260.0,
        temperature_c=25.0,
    ),
    "Cold Temperated Surface/Well Water (15 °C)": FeedWaterChemistry(
        name="Cold Temperated Surface/Well Water",
        tds_mg_L=650.0,
        ph=7.10,
        calcium_hardness_mg_L_caco3=140.0,
        alkalinity_mg_L_caco3=130.0,
        temperature_c=15.0,
    ),
}

# ---------------------------------------------------------------------------
# 4. Calibrated Baseline Operating Setpoints
# ---------------------------------------------------------------------------
SAGIR_BASELINE_SETPOINTS = OperatingSetpoints(
    feed_pressure_bar=16.5,
    feed_flow_m3_hr=7.5,
    permeate_pressure_bar=0.5,
    fouling_factor=0.54,  # Aged/compacted industrial operating factor matching ~4.2 m3/hr yield
    sub_nodes_per_element=4,
)

CLEAN_START_SETPOINTS = OperatingSetpoints(
    feed_pressure_bar=15.5,
    feed_flow_m3_hr=14.0,
    permeate_pressure_bar=0.5,
    fouling_factor=0.85,
    sub_nodes_per_element=4,
)