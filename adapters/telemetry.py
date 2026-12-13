"""
Cloud-safe 4-mode telemetry and plant data ingestion adapter layer for HydroCore-RO.
Uses Python standard library networking and parsing only (zero fieldbus/hardware bloat).
"""

from __future__ import annotations

import csv
import io
import json
import math
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from engines.calibration import PlantMeasurementRecord


@dataclass(frozen=True)
class WeatherThermalEstimate:
    """Result of Open-Meteo ambient weather fetch + borehole/tank thermal exchange model."""

    success: bool
    offline_fallback: bool
    latitude: float
    longitude: float
    ambient_temp_c: float
    diurnal_mean_temp_c: float
    borehole_baseline_c: float
    estimated_feed_temp_c: float
    effective_feed_temp_c: float
    manual_override_active: bool
    exchange_fraction: float
    observed_at_iso: str
    status_message: str


@dataclass(frozen=True)
class HistorianRow:
    """Single validated plant historian log entry."""

    row_number: int
    timestamp: str
    feed_pressure_bar: float
    feed_flow_m3_hr: float
    permeate_flow_m3_hr: float
    feed_tds_mg_L: float
    permeate_tds_mg_L: float
    temperature_c: float
    ph: float = 7.2
    calcium_hardness_mg_L_caco3: float = 110.0
    alkalinity_mg_L_caco3: float = 120.0
    observed_dp_bar: Optional[float] = None

    def to_measurement_record(self) -> PlantMeasurementRecord:
        return PlantMeasurementRecord(
            feed_pressure_bar=self.feed_pressure_bar,
            feed_flow_m3_hr=self.feed_flow_m3_hr,
            permeate_flow_m3_hr=self.permeate_flow_m3_hr,
            feed_tds_mg_L=self.feed_tds_mg_L,
            permeate_tds_mg_L=self.permeate_tds_mg_L,
            temperature_c=self.temperature_c,
            ph=self.ph,
            calcium_hardness_mg_L_caco3=self.calcium_hardness_mg_L_caco3,
            alkalinity_mg_L_caco3=self.alkalinity_mg_L_caco3,
            observed_dp_bar=self.observed_dp_bar,
        )


@dataclass(frozen=True)
class HistorianParseResult:
    """Parsed CSV historian dataset with row-level diagnostic isolation."""

    rows: List[HistorianRow] = field(default_factory=list)
    detected_columns: List[str] = field(default_factory=list)
    row_errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class RestTelemetryResult:
    """Normalized snapshot fetched from an external IIoT HTTP/JSON REST endpoint."""

    success: bool
    url: str
    fetched_at_iso: str
    mapped_values: Dict[str, float] = field(default_factory=dict)
    raw_payload_preview: str = ""
    error_message: str = ""


DEFAULT_CSV_COLUMN_MAP: Dict[str, str] = {
    "timestamp": "timestamp",
    "feed_pressure_bar": "feed_pressure_bar",
    "feed_flow_m3_hr": "feed_flow_m3_hr",
    "permeate_flow_m3_hr": "permeate_flow_m3_hr",
    "feed_tds_mg_L": "feed_tds_mg_L",
    "permeate_tds_mg_L": "permeate_tds_mg_L",
    "temperature_c": "temperature_c",
    "ph": "ph",
    "calcium_hardness_mg_L_caco3": "calcium_hardness_mg_L_caco3",
    "alkalinity_mg_L_caco3": "alkalinity_mg_L_caco3",
}

DEFAULT_REST_FIELD_MAP: Dict[str, str] = {
    "feed_pressure_bar": "feed_pressure_bar",
    "feed_flow_m3_hr": "feed_flow_m3_hr",
    "feed_tds_mg_L": "feed_tds_mg_L",
    "temperature_c": "temperature_c",
    "ph": "ph",
    "calcium_hardness_mg_L_caco3": "calcium_hardness_mg_L_caco3",
    "alkalinity_mg_L_caco3": "alkalinity_mg_L_caco3",
}


def compute_tank_feed_temperature(
    borehole_baseline_c: float,
    ambient_temp_c: float,
    diurnal_mean_temp_c: float,
    tank_residence_hr: float = 4.0,
    thermal_time_constant_hr: float = 12.0,
) -> Tuple[float, float]:
    """
    Ground-buffered borehole baseline + damped surface holding-tank thermal exchange:
      alpha = 1 - exp(-tau_residence / tau_exchange)
      T_tank = T_ground + alpha * ((0.65 * T_24h_mean + 0.35 * T_ambient) - T_ground)
    """
    tau_res = max(0.0, float(tank_residence_hr))
    tau_exch = max(0.1, float(thermal_time_constant_hr))
    alpha = 1.0 - math.exp(-tau_res / tau_exch)
    t_drive = 0.65 * float(diurnal_mean_temp_c) + 0.35 * float(ambient_temp_c)
    t_tank = float(borehole_baseline_c) + alpha * (t_drive - float(borehole_baseline_c))
    t_tank_clamped = max(0.5, min(65.0, t_tank))
    return t_tank_clamped, alpha


def fetch_open_meteo_thermal_state(
    latitude: float = 12.88,
    longitude: float = 5.02,
    borehole_baseline_c: float = 26.5,
    tank_residence_hr: float = 4.0,
    thermal_time_constant_hr: float = 12.0,
    manual_override_temp_c: Optional[float] = None,
    timeout_sec: float = 5.0,
) -> WeatherThermalEstimate:
    """
    Query zero-key Open-Meteo API for site ambient conditions and compute
    tank-buffered feed temperature with strict timeout and offline fallback.
    """
    lat = max(-90.0, min(90.0, float(latitude)))
    lon = max(-180.0, min(180.0, float(longitude)))
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    url = (
        f"https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat:.4f}&longitude={lon:.4f}"
        f"&current=temperature_2m&hourly=temperature_2m&forecast_days=2&timezone=auto"
    )

    try:
        req = urllib.request.Request(url, headers={"User-Agent": "HydroCore-RO/1.0"})
        with urllib.request.urlopen(req, timeout=float(timeout_sec)) as resp:
            if resp.status != 200:
                raise RuntimeError(f"HTTP status {resp.status}")
            payload = json.loads(resp.read().decode("utf-8"))

        current_block = payload.get("current", {})
        ambient_now = float(current_block["temperature_2m"])
        obs_time = str(current_block.get("time", now_iso))

        hourly_temps = payload.get("hourly", {}).get("temperature_2m", [])
        valid_temps = [float(x) for x in hourly_temps[:24] if x is not None]
        diurnal_mean = sum(valid_temps) / len(valid_temps) if valid_temps else ambient_now

        est_temp, alpha = compute_tank_feed_temperature(
            borehole_baseline_c=borehole_baseline_c,
            ambient_temp_c=ambient_now,
            diurnal_mean_temp_c=diurnal_mean,
            tank_residence_hr=tank_residence_hr,
            thermal_time_constant_hr=thermal_time_constant_hr,
        )
        override_active = manual_override_temp_c is not None
        eff_temp = float(manual_override_temp_c) if override_active else est_temp

        return WeatherThermalEstimate(
            success=True,
            offline_fallback=False,
            latitude=lat,
            longitude=lon,
            ambient_temp_c=ambient_now,
            diurnal_mean_temp_c=diurnal_mean,
            borehole_baseline_c=float(borehole_baseline_c),
            estimated_feed_temp_c=est_temp,
            effective_feed_temp_c=eff_temp,
            manual_override_active=override_active,
            exchange_fraction=alpha,
            observed_at_iso=obs_time,
            status_message="Live Open-Meteo climate feed synchronized.",
        )

    except (urllib.error.URLError, TimeoutError, ValueError, KeyError, RuntimeError) as exc:
        est_temp = max(0.5, min(65.0, float(borehole_baseline_c)))
        override_active = manual_override_temp_c is not None
        eff_temp = float(manual_override_temp_c) if override_active else est_temp
        return WeatherThermalEstimate(
            success=False,
            offline_fallback=True,
            latitude=lat,
            longitude=lon,
            ambient_temp_c=float(borehole_baseline_c),
            diurnal_mean_temp_c=float(borehole_baseline_c),
            borehole_baseline_c=float(borehole_baseline_c),
            estimated_feed_temp_c=est_temp,
            effective_feed_temp_c=eff_temp,
            manual_override_active=override_active,
            exchange_fraction=0.0,
            observed_at_iso=now_iso,
            status_message=f"Open-Meteo unavailable ({exc}); using borehole baseline fallback.",
        )


def generate_sample_historian_csv() -> str:
    """Return a clean downloadable sample factory historian CSV log template."""
    header = (
        "timestamp,feed_pressure_bar,feed_flow_m3_hr,permeate_flow_m3_hr,"
        "feed_tds_mg_L,permeate_tds_mg_L,temperature_c,ph,"
        "calcium_hardness_mg_L_caco3,alkalinity_mg_L_caco3\n"
    )
    sample_rows = [
        "2025-03-10 08:00,16.2,7.50,4.08,385.0,6.2,26.8,7.20,110.0,120.0",
        "2025-03-10 10:00,16.5,7.55,4.24,386.0,6.4,27.9,7.20,110.0,120.0",
        "2025-03-10 12:00,16.8,7.60,4.45,388.0,6.8,29.4,7.22,112.0,121.0",
        "2025-03-10 14:00,17.0,7.50,4.55,390.0,7.3,30.8,7.25,112.0,122.0",
        "2025-03-10 16:00,16.6,7.45,4.36,387.0,6.9,29.6,7.22,110.0,120.0",
        "2025-03-10 18:00,16.4,7.48,4.20,385.0,6.3,28.1,7.20,110.0,120.0",
    ]
    return header + "\n".join(sample_rows) + "\n"


def _parse_optional_float(raw: Any, default: float) -> float:
    if raw is None:
        return default
    text = str(raw).strip()
    if text == "":
        return default
    val = float(text)
    if not math.isfinite(val):
        raise ValueError("Non-finite float value")
    return val


def parse_historian_csv(
    csv_text: str,
    column_map: Optional[Dict[str, str]] = None,
) -> HistorianParseResult:
    """
    Parse plant historian CSV logs with flexible column mapping and row-level
    physical validation so malformed rows never crash the ingestion pipeline.
    """
    if not csv_text or not csv_text.strip():
        return HistorianParseResult(warnings=["Uploaded CSV is empty."])

    cleaned = csv_text.lstrip("\ufeff")
    reader = csv.DictReader(io.StringIO(cleaned))
    if not reader.fieldnames:
        return HistorianParseResult(warnings=["No CSV header columns detected."])

    detected = [str(col).strip() for col in reader.fieldnames if col is not None]
    cmap = dict(DEFAULT_CSV_COLUMN_MAP)
    if column_map:
        cmap.update(column_map)

    required_fields = (
        "feed_pressure_bar",
        "feed_flow_m3_hr",
        "permeate_flow_m3_hr",
        "feed_tds_mg_L",
        "permeate_tds_mg_L",
        "temperature_c",
    )
    missing_cols = [cmap[f] for f in required_fields if cmap[f] not in detected]
    if missing_cols:
        return HistorianParseResult(
            detected_columns=detected,
            warnings=[f"Missing required mapped columns: {', '.join(missing_cols)}"],
        )

    rows: List[HistorianRow] = []
    row_errors: List[str] = []
    warnings: List[str] = []

    for idx, raw_row in enumerate(reader, start=2):
        # Normalize stripped column keys
        norm_row = {str(k).strip(): v for k, v in raw_row.items() if k is not None}
        if all((v is None or str(v).strip() == "") for v in norm_row.values()):
            continue
        try:
            ts = str(norm_row.get(cmap["timestamp"], f"Row {idx}")).strip() or f"Row {idx}"
            p_f = float(str(norm_row[cmap["feed_pressure_bar"]]).strip())
            q_f = float(str(norm_row[cmap["feed_flow_m3_hr"]]).strip())
            q_p = float(str(norm_row[cmap["permeate_flow_m3_hr"]]).strip())
            c_f = float(str(norm_row[cmap["feed_tds_mg_L"]]).strip())
            c_p = float(str(norm_row[cmap["permeate_tds_mg_L"]]).strip())
            t_c = float(str(norm_row[cmap["temperature_c"]]).strip())

            for val in (p_f, q_f, q_p, c_f, c_p, t_c):
                if not math.isfinite(val):
                    raise ValueError("Non-finite sensor reading")

            ph_val = _parse_optional_float(norm_row.get(cmap.get("ph", "ph")), 7.2)
            ca_val = _parse_optional_float(
                norm_row.get(cmap.get("calcium_hardness_mg_L_caco3", "calcium_hardness_mg_L_caco3")),
                110.0,
            )
            alk_val = _parse_optional_float(
                norm_row.get(cmap.get("alkalinity_mg_L_caco3", "alkalinity_mg_L_caco3")),
                120.0,
            )

            rec = PlantMeasurementRecord(
                feed_pressure_bar=p_f,
                feed_flow_m3_hr=q_f,
                permeate_flow_m3_hr=q_p,
                feed_tds_mg_L=c_f,
                permeate_tds_mg_L=c_p,
                temperature_c=t_c,
                ph=ph_val,
                calcium_hardness_mg_L_caco3=ca_val,
                alkalinity_mg_L_caco3=alk_val,
            )
            rec_warns = rec.validate()
            for w in rec_warns:
                warnings.append(f"Line {idx} ({ts}): {w}")

            rows.append(
                HistorianRow(
                    row_number=idx,
                    timestamp=ts,
                    feed_pressure_bar=p_f,
                    feed_flow_m3_hr=q_f,
                    permeate_flow_m3_hr=q_p,
                    feed_tds_mg_L=c_f,
                    permeate_tds_mg_L=c_p,
                    temperature_c=t_c,
                    ph=ph_val,
                    calcium_hardness_mg_L_caco3=ca_val,
                    alkalinity_mg_L_caco3=alk_val,
                )
            )
        except (KeyError, ValueError, TypeError) as exc:
            row_errors.append(f"Line {idx} skipped: {exc}")

    return HistorianParseResult(
        rows=rows,
        detected_columns=detected,
        row_errors=row_errors,
        warnings=warnings,
    )


def _extract_json_path(payload: Any, path_expr: str) -> Any:
    """Resolve dot-separated JSON path such as 'sensors.ro.feed_pressure_bar'."""
    curr = payload
    for part in path_expr.strip().split("."):
        if isinstance(curr, dict) and part in curr:
            curr = curr[part]
        else:
            raise KeyError(f"Path '{path_expr}' missing segment '{part}'")
    return curr


def fetch_rest_telemetry(
    url: str,
    field_map: Optional[Dict[str, str]] = None,
    timeout_sec: float = 5.0,
) -> RestTelemetryResult:
    """
    Poll an external HTTP/JSON IIoT REST gateway with strict scheme validation,
    timeout isolation, and safe dot-path field normalization.
    """
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    clean_url = (url or "").strip()
    parsed_url = urllib.parse.urlparse(clean_url)
    if parsed_url.scheme not in ("http", "https") or not parsed_url.netloc:
        return RestTelemetryResult(
            success=False,
            url=clean_url,
            fetched_at_iso=now_iso,
            error_message="Invalid URL: only http:// or https:// endpoints are permitted.",
        )

    fmap = dict(DEFAULT_REST_FIELD_MAP)
    if field_map:
        fmap.update({k: v for k, v in field_map.items() if v and v.strip()})

    try:
        req = urllib.request.Request(clean_url, headers={"Accept": "application/json", "User-Agent": "HydroCore-RO"})
        with urllib.request.urlopen(req, timeout=float(timeout_sec)) as resp:
            if resp.status != 200:
                raise RuntimeError(f"HTTP {resp.status}")
            raw_text = resp.read().decode("utf-8", errors="replace")

        payload = json.loads(raw_text)
        mapped: Dict[str, float] = {}
        missing_notes: List[str] = []

        for target_key, json_path in fmap.items():
            try:
                raw_val = _extract_json_path(payload, json_path)
                val = float(raw_val)
                if not math.isfinite(val):
                    raise ValueError("Non-finite float")
                mapped[target_key] = val
            except (KeyError, ValueError, TypeError) as exc:
                missing_notes.append(f"{target_key}<-{json_path}: {exc}")

        if not mapped:
            return RestTelemetryResult(
                success=False,
                url=clean_url,
                fetched_at_iso=now_iso,
                raw_payload_preview=raw_text[:800],
                error_message="No mapped numeric telemetry fields could be extracted (" + "; ".join(missing_notes) + ").",
            )

        err_msg = (
            "Partial fields extracted; missing: " + "; ".join(missing_notes)
            if missing_notes
            else ""
        )
        return RestTelemetryResult(
            success=True,
            url=clean_url,
            fetched_at_iso=now_iso,
            mapped_values=mapped,
            raw_payload_preview=raw_text[:800],
            error_message=err_msg,
        )

    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, RuntimeError, ValueError) as exc:
        return RestTelemetryResult(
            success=False,
            url=clean_url,
            fetched_at_iso=now_iso,
            error_message=f"Endpoint poll failed: {exc}",
        )
