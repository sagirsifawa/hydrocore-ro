"""
Independent External Reference Benchmark Runner for HydroCore-RO.
Validates HydroCore-RO against four non-circular desalination, thermal,
and PHREEQC aqueous geochemical reference cases.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from engines import (  # noqa: E402
    MEMBRANE_LIBRARY,
    SKID_LIBRARY,
    FeedWaterChemistry,
    OperatingSetpoints,
    SkidConfiguration,
    StageSpec,
    compute_multi_mineral_scaling,
    simulate_ro_skid,
    speciate_feed_water,
)


@dataclass(frozen=True)
class BenchmarkCheck:
    case_name: str
    metric: str
    predicted: float
    reference: str
    passed: bool
    detail: str


def run_all_benchmarks() -> List[BenchmarkCheck]:
    checks: List[BenchmarkCheck] = []
    bw30 = MEMBRANE_LIBRARY["BW30-400 (High-Rejection Brackish 8040)"]

    # ------------------------------------------------------------------
    # Case 1: DuPont/FilmTec BW30-400 Single-Element Standard Test Point
    # 2,000 mg/L NaCl, 15.5 bar (225 psi), 25 C, 15% recovery -> 1.667 m3/hr (40 m3/d +/-15%), 99.5% rej
    # ------------------------------------------------------------------
    skid_1el = SkidConfiguration(
        skid_name="Single BW30-400 Benchmark Element",
        membrane=bw30,
        parallel_vessels=1,
        elements_per_vessel=1,
        pump_name="Test Bench Pump",
    )
    water_nacl = FeedWaterChemistry("2000 mg/L NaCl Std", 2000.0, 7.0, 0.0, 0.0, 25.0)
    res_1 = simulate_ro_skid(
        water_nacl,
        skid_1el,
        OperatingSetpoints(feed_pressure_bar=15.5, feed_flow_m3_hr=11.11, permeate_pressure_bar=0.0, fouling_factor=1.0),
    )
    qp_1 = res_1.permeate_stream.flow_m3_hr
    rej_1 = res_1.overall_salt_rejection_pct
    checks.append(
        BenchmarkCheck(
            "1. BW30-400 Datasheet (2000 NaCl, 15.5 bar, 25 C)",
            "Permeate Yield (m3/hr)",
            qp_1,
            "1.667 +/- 15% (1.42-1.92)",
            1.42 <= qp_1 <= 1.92,
            f"Delta vs 1.667 = {((qp_1 - 1.667) / 1.667) * 100.0:+.1f}%",
        )
    )
    checks.append(
        BenchmarkCheck(
            "1. BW30-400 Datasheet (2000 NaCl, 15.5 bar, 25 C)",
            "Salt Rejection (%)",
            rej_1,
            ">= 99.0% (nom 99.5%)",
            99.0 <= rej_1 <= 99.9,
            f"Delta vs 99.5% = {rej_1 - 99.5:+.2f} pts",
        )
    )

    # ------------------------------------------------------------------
    # Case 2: Two-Stage 2:1 Tapered High-Recovery BWRO (~2,000 mg/L, ~75% Rec)
    # Reference: 1D Solution-Diffusion / WaterTAP-class non-ERD 2-stage BWRO envelope
    # ------------------------------------------------------------------
    skid_2to1 = SKID_LIBRARY["Industrial 2:1 Tapered Two-Stage Array (2->1 PV x 4 El | BW30-400)"]
    water_2k = FeedWaterChemistry("2000 mg/L Brackish", 2000.0, 7.2, 180.0, 140.0, 25.0)
    res_2 = simulate_ro_skid(
        water_2k,
        skid_2to1,
        OperatingSetpoints(feed_pressure_bar=14.0, feed_flow_m3_hr=16.0, permeate_pressure_bar=0.5, fouling_factor=0.85),
    )
    checks.append(
        BenchmarkCheck(
            "2. Two-Stage 2:1 BWRO (2000 mg/L, 14.0 bar)",
            "System Recovery (%)",
            res_2.recovery_pct,
            "70.0 - 80.0%",
            70.0 <= res_2.recovery_pct <= 80.0,
            f"Qp={res_2.permeate_stream.flow_m3_hr:.2f} m3/hr",
        )
    )
    checks.append(
        BenchmarkCheck(
            "2. Two-Stage 2:1 BWRO (2000 mg/L, 14.0 bar)",
            "Specific Energy SEC (kWh/m3)",
            res_2.sec_kwh_m3,
            "0.75 - 1.25 kWh/m3",
            0.75 <= res_2.sec_kwh_m3 <= 1.25,
            f"Rej={res_2.overall_salt_rejection_pct:.2f}%",
        )
    )

    # ------------------------------------------------------------------
    # Case 3: Elevated-Temperature Brackish Operation (40 C, ~60% Recovery)
    # Reference: Published thermal-RO Arrhenius normalization & SEC envelope
    # ------------------------------------------------------------------
    skid_2x3 = SkidConfiguration(
        skid_name="2 PV x 3 El Thermal Bench",
        membrane=bw30,
        parallel_vessels=2,
        elements_per_vessel=3,
        pump_name="Bench Pump",
        pump_hydraulic_efficiency=0.72,
        motor_vfd_efficiency=0.92,
    )
    water_40 = FeedWaterChemistry("1500 mg/L Thermal 40C", 1500.0, 7.2, 150.0, 130.0, 40.0)
    res_3 = simulate_ro_skid(
        water_40,
        skid_2x3,
        OperatingSetpoints(feed_pressure_bar=11.5, feed_flow_m3_hr=14.0, permeate_pressure_bar=0.5, fouling_factor=0.85),
    )
    checks.append(
        BenchmarkCheck(
            "3. Elevated-Temp Thermal RO (1500 mg/L, 40 C)",
            "Water TCF_w (25 C = 1.0)",
            res_3.tcf_water,
            "1.45 - 1.60",
            1.45 <= res_3.tcf_water <= 1.60,
            f"Recovery={res_3.recovery_pct:.1f}%",
        )
    )
    checks.append(
        BenchmarkCheck(
            "3. Elevated-Temp Thermal RO (1500 mg/L, 40 C)",
            "Specific Energy SEC (kWh/m3)",
            res_3.sec_kwh_m3,
            "0.65 - 1.15 kWh/m3",
            0.65 <= res_3.sec_kwh_m3 <= 1.15,
            f"Qp={res_3.permeate_stream.flow_m3_hr:.2f} m3/hr",
        )
    )

    # ------------------------------------------------------------------
    # Case 4: PHREEQC phreeqc.dat Multi-Mineral Aqueous Parity (25 C)
    # ------------------------------------------------------------------
    w_phreeqc = FeedWaterChemistry(
        name="PHREEQC Parity Brine",
        tds_mg_L=2769.0,
        ph=7.0,
        calcium_hardness_mg_L_caco3=1000.0,
        alkalinity_mg_L_caco3=50.0,
        temperature_c=25.0,
        sulfate_mg_L=1200.0,
        silica_mg_L=120.0,
        barium_mg_L=0.10,
        strontium_mg_L=15.0,
    )
    elec = speciate_feed_water(w_phreeqc)
    ind = compute_multi_mineral_scaling("PHREEQC Ref", 7.0, 25.0, elec.ions_mg_L, w_phreeqc.tds_mg_L)
    checks.append(
        BenchmarkCheck(
            "4. PHREEQC phreeqc.dat Equilibrium (25 C)",
            "Gypsum SI (CaSO4*2H2O)",
            float(ind.gypsum_si or 0.0),
            "-0.30 +/- 0.12",
            ind.gypsum_si is not None and abs(ind.gypsum_si - (-0.30)) <= 0.12,
            f"Sat={ind.gypsum_pct_saturation:.1f}%",
        )
    )
    checks.append(
        BenchmarkCheck(
            "4. PHREEQC phreeqc.dat Equilibrium (25 C)",
            "Amorphous Silica SI (SiO2(a))",
            float(ind.amorphous_silica_si or 0.0),
            "+0.01 +/- 0.06",
            ind.amorphous_silica_si is not None and abs(ind.amorphous_silica_si - 0.01) <= 0.06,
            f"Sat={ind.amorphous_silica_pct_saturation:.1f}%",
        )
    )
    checks.append(
        BenchmarkCheck(
            "4. PHREEQC phreeqc.dat Equilibrium (25 C)",
            "Barite SI (BaSO4)",
            float(ind.barite_si or 0.0),
            "+0.82 +/- 0.12",
            ind.barite_si is not None and abs(ind.barite_si - 0.82) <= 0.12,
            f"Sat={ind.barite_pct_saturation:.1f}%",
        )
    )
    checks.append(
        BenchmarkCheck(
            "4. PHREEQC phreeqc.dat Equilibrium (25 C)",
            "Celestite SI (SrSO4)",
            float(ind.celestite_si or 0.0),
            "+0.08 +/- 0.25",
            ind.celestite_si is not None and abs(ind.celestite_si - 0.08) <= 0.25,
            f"Sat={ind.celestite_pct_saturation:.1f}%",
        )
    )
    return checks


def format_markdown_report(checks: List[BenchmarkCheck]) -> str:
    lines = [
        "| Benchmark Case | Metric | HydroCore-RO | External Reference | Status | Detail |",
        "| --- | --- | ---: | --- | --- | --- |",
    ]
    for c in checks:
        status = "PASS" if c.passed else "FAIL"
        lines.append(
            f"| {c.case_name} | {c.metric} | {c.predicted:.3f} | {c.reference} | {status} | {c.detail} |"
        )
    return "\n".join(lines)


if __name__ == "__main__":
    results = run_all_benchmarks()
    print(format_markdown_report(results))
    all_ok = all(r.passed for r in results)
    print(f"\nBenchmark Summary: {sum(r.passed for r in results)}/{len(results)} checks PASSED.")
    sys.exit(0 if all_ok else 1)
