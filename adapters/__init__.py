"""Cloud-safe telemetry and historian adapters for HydroCore-RO."""

from adapters.telemetry import (
    DEFAULT_CSV_COLUMN_MAP,
    DEFAULT_REST_FIELD_MAP,
    HistorianParseResult,
    HistorianRow,
    RestTelemetryResult,
    WeatherThermalEstimate,
    compute_tank_feed_temperature,
    fetch_open_meteo_thermal_state,
    fetch_rest_telemetry,
    generate_sample_historian_csv,
    parse_historian_csv,
)

__all__ = [
    "DEFAULT_CSV_COLUMN_MAP",
    "DEFAULT_REST_FIELD_MAP",
    "WeatherThermalEstimate",
    "HistorianRow",
    "HistorianParseResult",
    "RestTelemetryResult",
    "compute_tank_feed_temperature",
    "fetch_open_meteo_thermal_state",
    "generate_sample_historian_csv",
    "parse_historian_csv",
    "fetch_rest_telemetry",
]
