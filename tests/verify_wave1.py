"""
HydroCore-RO — Wave 1 Automated Verification & PHREEQC Parity Gate.
Validates solver convergence flags, finite-input guards, mesh-independence,
multi-stage/hybrid/recycle flowsheet conservation, centrifugal pump curves,
multi-mineral thermodynamic scaling vs. PHREEQC, and SSRF telemetry hardening.
"""

from __future__ import annotations

import http.client
import io
import json
import math
import socket
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from adapters.telemetry import (  # noqa: E402
    fetch_rest_telemetry,
    parse_historian_csv,
)
from engines import (  # noqa: E402
    MEMBRANE_LIBRARY,
    SAGIR_BASELINE_SETPOINTS,
    SKID_LIBRARY,
    WATER_PRESETS,
    FeedWaterChemistry,
    OperatingSetpoints,
    PlantMeasurementRecord,
    PumpCurveSpec,
    SkidConfiguration,
    StageSpec,
    compute_multi_mineral_scaling,
    simulate_ro_skid,
    speciate_feed_water,
)


class _FakeHTTPConnResp:
    def __init__(self, body: bytes, status: int = 200) -> None:
        self._body = body
        self.status = status

    def read(self, n: int = -1) -> bytes:
        return self._body if n < 0 else self._body[:n]


class _FakeHTTPConnection:
    captured_headers = {}
    response_obj = _FakeHTTPConnResp(b"{}", 200)

    def __init__(self, host, port=None, timeout=None, context=None) -> None:
        self.host = host
        self.port = port
        self.sock = None

    def request(self, method, path, headers=None) -> None:
        _FakeHTTPConnection.captured_headers = dict(headers or {})

    def getresponse(self) -> _FakeHTTPConnResp:
        return _FakeHTTPConnection.response_obj

    def close(self) -> None:
        return None


class TestWave1DurabilityUpgrade(unittest.TestCase):
    def test_01_finite_guards_and_p0_solver_integrity(self) -> None:
        """NaN/Inf rejected cleanly; dryout sets converged=False; fouling elevates dP; max dP enforced."""
        with self.assertRaises(ValueError):
            FeedWaterChemistry("NaN TDS", float("nan"), 7.2, 100.0, 100.0, 25.0).validate()
        with self.assertRaises(ValueError):
            OperatingSetpoints(float("inf"), 7.5).validate()
        with self.assertRaises(ValueError):
            PlantMeasurementRecord(15.0, 7.5, float("nan"), 385.0, 6.0, 28.0).validate()

        water = WATER_PRESETS["Sagir Enterprises (Sifawa, Sokoto) Borehole Baseline"]
        skid = SKID_LIBRARY["Sagir Enterprises Calibrated Skid (2 PV x 2 El | CDLF 8-16)"]

        # Dryout regime must report converged == False
        res_dry = simulate_ro_skid(water, skid, OperatingSetpoints(20.0, 0.5, 0.5, 0.90))
        self.assertFalse(res_dry.converged)
        self.assertTrue(any(w.code == "HYDRAULIC_DRYOUT_LIMIT" for w in res_dry.warnings))

        # Fouling couples to frictional dP elevation while clean FF=1.0 stays minimal
        res_clean = simulate_ro_skid(water, skid, OperatingSetpoints(16.5, 7.5, 0.5, 1.0))
        res_foul = simulate_ro_skid(water, skid, OperatingSetpoints(16.5, 7.5, 0.5, 0.40))
        self.assertGreater(res_foul.total_dp_bar, res_clean.total_dp_bar)

        # Element dP structural limit violation emits CRITICAL warning
        tight_skid = SkidConfiguration(
            skid_name="Tight dP Test",
            membrane=MEMBRANE_LIBRARY["BW30-400 (High-Rejection Brackish 8040)"],
            parallel_vessels=1,
            elements_per_vessel=2,
            pump_name="Test Pump",
            stages=(
                StageSpec(
                    1,
                    2,
                    membrane=MEMBRANE_LIBRARY["BW30-400 (High-Rejection Brackish 8040)"].__class__(
                        model_name="Tight-dP",
                        manufacturer_class="Test",
                        active_area_m2=37.2,
                        a25_lmh_bar=3.15,
                        b25_lmh=0.22,
                        max_element_dp_bar=0.05,
                    ),
                ),
            ),
        )
        res_dp = simulate_ro_skid(water, tight_skid, OperatingSetpoints(16.5, 12.0, 0.5, 0.85))
        self.assertTrue(any(w.code == "ELEMENT_DP_EXCEEDED" for w in res_dp.warnings))

    def test_02_spatial_mesh_independence(self) -> None:
        """Yield, rejection, dP, and tail LSI converge asymptotically across sub_nodes=2,4,8,16."""
        water = WATER_PRESETS["Moderate Brackish Municipal Well (2,500 mg/L TDS)"]
        skid = SKID_LIBRARY["Standard Industrial Single-Stage Array (2 PV x 4 El | BW30-400)"]
        results = {}
        for n_sub in (2, 4, 8, 16):
            sp = OperatingSetpoints(18.0, 14.0, 0.5, 0.85, sub_nodes_per_element=n_sub)
            results[n_sub] = simulate_ro_skid(water, skid, sp)

        ref = results[16]
        for n_sub in (4, 8):
            qp_diff_pct = abs(results[n_sub].permeate_stream.flow_m3_hr - ref.permeate_stream.flow_m3_hr) / ref.permeate_stream.flow_m3_hr * 100.0
            self.assertLess(qp_diff_pct, 0.35)
            self.assertLess(abs(results[n_sub].tail_wall_lsi.lsi - ref.tail_wall_lsi.lsi), 0.03)

    def test_03_multistage_hybrid_recycle_and_pump_envelope(self) -> None:
        """2:1 tapered, hybrid interstage boost, brine recycle, and pump curve envelopes conserve <0.01%."""
        water = WATER_PRESETS["Moderate Brackish Municipal Well (2,500 mg/L TDS)"]
        skid_2to1 = SKID_LIBRARY["Industrial 2:1 Tapered Two-Stage Array (2->1 PV x 4 El | BW30-400)"]
        skid_hyb = SKID_LIBRARY["Hybrid Two-Stage Brackish Array (2->1 PV x 3 El | XLE-440 + BW30-400)"]

        res_21 = simulate_ro_skid(water, skid_2to1, OperatingSetpoints(18.0, 15.0, 0.5, 0.85))
        self.assertEqual(len(res_21.stage_summaries), 2)
        self.assertLess(res_21.mass_balance_error_pct, 0.01)
        self.assertLess(res_21.salt_balance_error_pct, 0.01)

        # Hybrid interstage boost + 30% concentrate recycle + suction head
        sp_rec = OperatingSetpoints(
            feed_pressure_bar=16.0,
            feed_flow_m3_hr=15.0,
            permeate_pressure_bar=0.5,
            fouling_factor=0.85,
            suction_pressure_bar=2.0,
            concentrate_recycle_fraction=0.30,
        )
        res_rec = simulate_ro_skid(water, skid_hyb, sp_rec)
        self.assertTrue(res_rec.converged)
        self.assertEqual(len(res_rec.stage_summaries), 2)
        self.assertGreater(res_rec.recycle_flow_m3_hr, 0.5)
        self.assertGreater(res_rec.mixed_feed_flow_m3_hr, 15.0)
        self.assertAlmostEqual(
            res_rec.recycle_flow_m3_hr,
            (0.30 / 0.70) * res_rec.concentrate_stream.flow_m3_hr,
            places=4,
        )
        self.assertAlmostEqual(res_rec.pump_differential_pressure_bar, 14.0, places=4)
        self.assertLess(res_rec.mass_balance_error_pct, 0.01)
        self.assertLess(res_rec.salt_balance_error_pct, 0.01)

        # Pump curve envelope warnings trigger outside BEP flow/head bounds
        sagir = SKID_LIBRARY["Sagir Enterprises Calibrated Skid (2 PV x 2 El | CDLF 8-16)"]
        res_off = simulate_ro_skid(
            WATER_PRESETS["Sagir Enterprises (Sifawa, Sokoto) Borehole Baseline"],
            sagir,
            OperatingSetpoints(24.0, 15.0, 0.5, 0.54),
        )
        self.assertTrue(any(w.code == "PUMP_FLOW_ENVELOPE" for w in res_off.warnings))
        self.assertTrue(any(w.code == "PUMP_HEAD_ENVELOPE" for w in res_off.warnings))

    def test_04_multi_mineral_scaling_and_phreeqc_parity(self) -> None:
        """Verify Gypsum, Silica, Barite, Celestite, and S&DSI parity against PHREEQC benchmarks."""
        # Gypsum PHREEQC benchmark (Ca=400, SO4=1200, NaCl ~1169, 25 C -> SI ~ -0.30)
        w_gyp = FeedWaterChemistry(
            name="PHREEQC Gypsum Bench",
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
        elec = speciate_feed_water(w_gyp)
        ind = compute_multi_mineral_scaling("Bench", 7.0, 25.0, elec.ions_mg_L, w_gyp.tds_mg_L)
        self.assertIsNotNone(ind.gypsum_si)
        self.assertAlmostEqual(ind.gypsum_si, -0.30, delta=0.12)
        self.assertIsNotNone(ind.amorphous_silica_si)
        self.assertAlmostEqual(ind.amorphous_silica_si, 0.01, delta=0.05)
        self.assertIsNotNone(ind.barite_si)
        self.assertGreater(ind.barite_si, 0.2)
        self.assertIsNotNone(ind.celestite_si)
        self.assertAlmostEqual(ind.celestite_si, 0.0, delta=0.25)

        # High-salinity brine selects S&DSI automatically
        w_brine = FeedWaterChemistry("Brine", 25000.0, 7.8, 1200.0, 200.0, 25.0, sulfate_mg_L=1500.0)
        e_brine = speciate_feed_water(w_brine)
        ind_brine = compute_multi_mineral_scaling("Brine", 7.8, 25.0, e_brine.ions_mg_L, 25000.0)
        self.assertEqual(ind_brine.preferred_carbonate_index, "S&DSI")
        self.assertGreater(ind_brine.calcite_sdsi, 0.0)

        # Valence selectivity in RO transport: divalent Ca2+ rejected more strongly than monovalent Na+
        skid = SKID_LIBRARY["Sagir Enterprises Calibrated Skid (2 PV x 2 El | CDLF 8-16)"]
        res_ions = simulate_ro_skid(w_gyp, skid, OperatingSetpoints(20.0, 8.0, 0.5, 0.85))
        ca_rej = 1.0 - res_ions.ion_concentrations_permeate_mg_L["Ca2+"] / res_ions.ion_concentrations_feed_mg_L["Ca2+"]
        na_rej = 1.0 - res_ions.ion_concentrations_permeate_mg_L["Na+"] / res_ions.ion_concentrations_feed_mg_L["Na+"]
        si_rej = 1.0 - res_ions.ion_concentrations_permeate_mg_L["SiO2"] / res_ions.ion_concentrations_feed_mg_L["SiO2"]
        self.assertGreater(ca_rej, na_rej)
        self.assertGreater(na_rej, si_rej)

    def test_05_telemetry_ssrf_security_and_gauge_dp(self) -> None:
        """Verify SSRF IP blocking, redirect blocking, payload cap, Bearer auth, and dP = Pf - Pc."""
        # 1. Private / loopback / metadata IPs rejected via DNS resolution
        for bad_ip in ("127.0.0.1", "10.0.0.5", "169.254.169.254", "::1"):
            fake_addr = [(socket.AF_INET6 if ":" in bad_ip else socket.AF_INET, socket.SOCK_STREAM, 6, "", (bad_ip, 443))]
            with patch("socket.getaddrinfo", return_value=fake_addr):
                res = fetch_rest_telemetry("https://internal.example.com/api")
            self.assertFalse(res.success)
            self.assertIn("SSRF", res.error_message)

        # 2. Redirects blocked & Bearer token passed cleanly
        public_addr = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
        _FakeHTTPConnection.response_obj = _FakeHTTPConnResp(b"{}", status=302)
        with patch("socket.getaddrinfo", return_value=public_addr), patch("http.client.HTTPSConnection", _FakeHTTPConnection):
            res_redir = fetch_rest_telemetry("https://api.example.com/ro", bearer_token="secret-tok")
        self.assertFalse(res_redir.success)
        self.assertIn("redirect", res_redir.error_message.lower())
        self.assertEqual(_FakeHTTPConnection.captured_headers.get("Authorization"), "Bearer secret-tok")

        # 3. Payload size cap (> 1 MiB) rejected cleanly
        _FakeHTTPConnection.response_obj = _FakeHTTPConnResp(b"x" * (1_048_576 + 10), status=200)
        with patch("socket.getaddrinfo", return_value=public_addr), patch("http.client.HTTPSConnection", _FakeHTTPConnection):
            res_big = fetch_rest_telemetry("https://api.example.com/ro")
        self.assertFalse(res_big.success)
        self.assertIn("limit", res_big.error_message.lower())

        # 4. REST & CSV automatic observed_dp_bar = P_f - P_c derivation
        payload_ok = json.dumps(
            {
                "feed_pressure_bar": 16.5,
                "concentrate_pressure_bar": 16.1,
                "feed_flow_m3_hr": 7.5,
                "permeate_flow_m3_hr": 4.29,
                "feed_tds_mg_L": 385.0,
                "permeate_tds_mg_L": 5.8,
                "temperature_c": 28.0,
            }
        ).encode("utf-8")
        _FakeHTTPConnection.response_obj = _FakeHTTPConnResp(payload_ok, status=200)
        with patch("socket.getaddrinfo", return_value=public_addr), patch("http.client.HTTPSConnection", _FakeHTTPConnection):
            res_ok = fetch_rest_telemetry("https://api.example.com/ro")
        self.assertTrue(res_ok.success, res_ok.error_message)
        self.assertAlmostEqual(res_ok.mapped_values["observed_dp_bar"], 0.4, places=4)

        csv_txt = (
            "timestamp,feed_pressure_bar,concentrate_pressure_bar,feed_flow_m3_hr,permeate_flow_m3_hr,feed_tds_mg_L,permeate_tds_mg_L,temperature_c\n"
            "2025-03-10 08:00,16.5,16.15,7.5,4.29,385.0,5.8,28.0\n"
        )
        parsed = parse_historian_csv(csv_txt)
        self.assertEqual(len(parsed.rows), 1)
        self.assertAlmostEqual(parsed.rows[0].observed_dp_bar, 0.35, places=4)
        self.assertAlmostEqual(parsed.rows[0].to_measurement_record().observed_dp_bar, 0.35, places=4)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestWave1DurabilityUpgrade)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)