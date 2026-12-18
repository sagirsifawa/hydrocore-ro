"""
Auto-calibration solver (inferring hydraulic fouling factor FF and salt passage
factor SPF from floor telemetry) and ASTM D4516-aligned membrane diagnostics.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import numpy as np
from scipy.optimize import least_squares
from scipy.stats import t as student_t

from engines.fluid_mechanics import simulate_ro_skid
from engines.models import (
    FeedWaterChemistry,
    OperatingSetpoints,
    SimulationResult,
    SkidConfiguration,
)


@dataclass(frozen=True)
class PlantMeasurementRecord:
    """Single observed plant operating snapshot from floor gauges/meters."""

    feed_pressure_bar: float
    feed_flow_m3_hr: float
    permeate_flow_m3_hr: float
    feed_tds_mg_L: float
    permeate_tds_mg_L: float
    temperature_c: float
    permeate_pressure_bar: float = 0.5
    ph: float = 7.2
    calcium_hardness_mg_L_caco3: float = 110.0
    alkalinity_mg_L_caco3: float = 120.0
    observed_dp_bar: Optional[float] = None

    def validate(self) -> List[str]:
        warnings: List[str] = []
        for fname, val in (
            ("feed_pressure_bar", self.feed_pressure_bar),
            ("feed_flow_m3_hr", self.feed_flow_m3_hr),
            ("permeate_flow_m3_hr", self.permeate_flow_m3_hr),
            ("feed_tds_mg_L", self.feed_tds_mg_L),
            ("permeate_tds_mg_L", self.permeate_tds_mg_L),
            ("temperature_c", self.temperature_c),
            ("permeate_pressure_bar", self.permeate_pressure_bar),
            ("ph", self.ph),
            ("calcium_hardness_mg_L_caco3", self.calcium_hardness_mg_L_caco3),
            ("alkalinity_mg_L_caco3", self.alkalinity_mg_L_caco3),
        ):
            if not math.isfinite(float(val)):
                raise ValueError(f"{fname} must be a finite number (got {val}).")
        if self.observed_dp_bar is not None and not math.isfinite(float(self.observed_dp_bar)):
            raise ValueError(f"observed_dp_bar must be finite (got {self.observed_dp_bar}).")
        if self.feed_pressure_bar <= 0.0 or self.feed_flow_m3_hr <= 0.0:
            raise ValueError("Observed feed pressure and feed flow must be > 0.")
        if self.permeate_flow_m3_hr < 0.0:
            raise ValueError("Observed permeate flow cannot be negative.")
        if self.permeate_flow_m3_hr >= self.feed_flow_m3_hr:
            raise ValueError(
                f"Impossible observation: permeate flow ({self.permeate_flow_m3_hr} m3/hr) "
                f">= feed flow ({self.feed_flow_m3_hr} m3/hr)."
            )
        if self.feed_tds_mg_L < 0.0 or self.permeate_tds_mg_L < 0.0:
            raise ValueError("Observed TDS concentrations cannot be negative.")
        if self.feed_tds_mg_L > 0.0 and self.permeate_tds_mg_L > self.feed_tds_mg_L:
            warnings.append(
                f"Observed permeate TDS ({self.permeate_tds_mg_L:.1f} mg/L) exceeds feed TDS "
                f"({self.feed_tds_mg_L:.1f} mg/L), indicating negative rejection or sensor fault."
            )
        return warnings


@dataclass(frozen=True)
class AutoCalibrationResult:
    """Fitted FF and SPF transport parameters with residuals and consistency flags."""

    converged: bool
    fitted_fouling_factor: float
    fitted_salt_passage_factor: float
    qp_rmse_m3_hr: float
    qp_mape_pct: float
    cp_rmse_mg_L: float
    cp_mape_pct: float
    predicted_results: List[SimulationResult] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    identifiable: bool = True
    identifiability_status: str = "Identifiable"
    ff_std_err: Optional[float] = None
    spf_std_err: Optional[float] = None
    ff_ci95: Optional[Tuple[float, float]] = None
    spf_ci95: Optional[Tuple[float, float]] = None
    param_correlation: Optional[float] = None
    jacobian_condition_number: Optional[float] = None
    observed_dp_count: int = 0
    mean_observed_dp_bar: Optional[float] = None
    mean_predicted_dp_bar: Optional[float] = None
    dp_bias_bar: Optional[float] = None


@dataclass(frozen=True)
class DiagnosticReport:
    """ASTM D4516-aligned normalized performance loss and CIP maintenance plan."""

    health_status: str  # "Healthy", "Watch", "CIP Recommended", "Urgent Integrity Check"
    normalized_productivity_loss_pct: float
    normalized_salt_passage_shift_pct: float
    normalized_dp_rise_pct: float
    recommended_actions: List[str] = field(default_factory=list)
    likely_mechanisms: List[str] = field(default_factory=list)
    summary: str = ""
    screening_disclaimer: str = (
        "Engineering screening indicator only; confirm CIP chemistry, pH/temperature "
        "limits, and warranty rules against membrane OEM cleaning manuals."
    )


def auto_calibrate_plant(
    records: List[PlantMeasurementRecord],
    skid: SkidConfiguration,
    sub_nodes_per_element: int = 4,
) -> AutoCalibrationResult:
    """
    Fit effective hydraulic Fouling Factor FF in [0.10, 1.00] and Salt Passage Factor
    SPF in [0.50, 10.0] across one or multiple operating observations.
    """
    if not records:
        raise ValueError("At least one PlantMeasurementRecord is required for calibration.")
    skid.validate()

    warnings: List[str] = []
    waters: List[FeedWaterChemistry] = []
    for idx, rec in enumerate(records, start=1):
        rec_warns = rec.validate()
        for w in rec_warns:
            warnings.append(f"Record #{idx}: {w}")
        waters.append(
            FeedWaterChemistry(
                name=f"Calib Record {idx}",
                tds_mg_L=rec.feed_tds_mg_L,
                ph=rec.ph,
                calcium_hardness_mg_L_caco3=rec.calcium_hardness_mg_L_caco3,
                alkalinity_mg_L_caco3=rec.alkalinity_mg_L_caco3,
                temperature_c=rec.temperature_c,
            )
        )

    # Physics-informed initial guess from nominal FF=0.80, SPF=1.0
    qp_ratios: List[float] = []
    cp_ratios: List[float] = []
    for w, rec in zip(waters, records):
        probe = simulate_ro_skid(
            w,
            skid,
            OperatingSetpoints(
                feed_pressure_bar=rec.feed_pressure_bar,
                feed_flow_m3_hr=rec.feed_flow_m3_hr,
                permeate_pressure_bar=rec.permeate_pressure_bar,
                fouling_factor=0.80,
                sub_nodes_per_element=sub_nodes_per_element,
                salt_passage_factor=1.0,
            ),
        )
        if probe.permeate_stream.flow_m3_hr > 1e-4:
            qp_ratios.append(rec.permeate_flow_m3_hr / probe.permeate_stream.flow_m3_hr)
        if probe.permeate_stream.tds_mg_L > 1e-3:
            cp_ratios.append(rec.permeate_tds_mg_L / probe.permeate_stream.tds_mg_L)

    ff0 = float(np.clip(0.80 * (np.mean(qp_ratios) if qp_ratios else 1.0), 0.12, 0.98))
    spf0 = float(np.clip(np.mean(cp_ratios) if cp_ratios else 1.0, 0.55, 8.0))

    def _residuals(theta: np.ndarray) -> np.ndarray:
        ff_val, spf_val = float(theta[0]), float(theta[1])
        res_vec: List[float] = []
        for w, rec in zip(waters, records):
            sim = simulate_ro_skid(
                w,
                skid,
                OperatingSetpoints(
                    feed_pressure_bar=rec.feed_pressure_bar,
                    feed_flow_m3_hr=rec.feed_flow_m3_hr,
                    permeate_pressure_bar=rec.permeate_pressure_bar,
                    fouling_factor=ff_val,
                    sub_nodes_per_element=sub_nodes_per_element,
                    salt_passage_factor=spf_val,
                ),
            )
            r_q = (sim.permeate_stream.flow_m3_hr - rec.permeate_flow_m3_hr) / max(
                rec.permeate_flow_m3_hr, 0.1
            )
            r_c = (sim.permeate_stream.tds_mg_L - rec.permeate_tds_mg_L) / max(
                rec.permeate_tds_mg_L, 1.0
            )
            res_vec.extend([r_q, r_c])
        return np.array(res_vec, dtype=float)

    opt = least_squares(
        _residuals,
        x0=np.array([ff0, spf0], dtype=float),
        bounds=([0.10, 0.50], [1.00, 10.0]),
        ftol=1e-10,
        xtol=1e-10,
        gtol=1e-10,
        max_nfev=120,
    )

    ff_fit = float(opt.x[0])
    spf_fit = float(opt.x[1])

    predicted_results: List[SimulationResult] = []
    qp_errs: List[float] = []
    qp_pcts: List[float] = []
    cp_errs: List[float] = []
    cp_pcts: List[float] = []

    for w, rec in zip(waters, records):
        sim = simulate_ro_skid(
            w,
            skid,
            OperatingSetpoints(
                feed_pressure_bar=rec.feed_pressure_bar,
                feed_flow_m3_hr=rec.feed_flow_m3_hr,
                permeate_pressure_bar=rec.permeate_pressure_bar,
                fouling_factor=ff_fit,
                sub_nodes_per_element=sub_nodes_per_element,
                salt_passage_factor=spf_fit,
            ),
        )
        predicted_results.append(sim)
        dq = sim.permeate_stream.flow_m3_hr - rec.permeate_flow_m3_hr
        dc = sim.permeate_stream.tds_mg_L - rec.permeate_tds_mg_L
        qp_errs.append(dq)
        cp_errs.append(dc)
        if rec.permeate_flow_m3_hr > 1e-4:
            qp_pcts.append(abs(dq) / rec.permeate_flow_m3_hr * 100.0)
        if rec.permeate_tds_mg_L > 1e-3:
            cp_pcts.append(abs(dc) / rec.permeate_tds_mg_L * 100.0)

    qp_rmse = float(math.sqrt(np.mean(np.square(qp_errs))))
    cp_rmse = float(math.sqrt(np.mean(np.square(cp_errs))))
    qp_mape = float(np.mean(qp_pcts)) if qp_pcts else 0.0
    cp_mape = float(np.mean(cp_pcts)) if cp_pcts else 0.0

    if ff_fit >= 0.995:
        warnings.append(
            "Fitted fouling factor saturated at 1.00 (observed yield exceeds clean membrane rating)."
        )
    elif ff_fit <= 0.105:
        warnings.append(
            "Fitted fouling factor reached lower bound 0.10 (severe fouling or sensor discrepancy)."
        )
    if spf_fit >= 9.95:
        warnings.append(
            "Fitted salt passage factor reached upper bound 10.0 (severe membrane/O-ring bypass suspected)."
        )
    if qp_mape > 8.0 or cp_mape > 15.0:
        warnings.append(
            f"High calibration residual (Qp MAPE={qp_mape:.1f}%, Cp MAPE={cp_mape:.1f}%): inspect sensor outliers."
        )

    # Parameter uncertainty (95% CI), SVD covariance & identifiability checks
    n_obs = len(opt.fun)
    dof = n_obs - 2
    ff_se: Optional[float] = None
    spf_se: Optional[float] = None
    ff_ci: Optional[Tuple[float, float]] = None
    spf_ci: Optional[Tuple[float, float]] = None
    corr_val: Optional[float] = None
    cond_num: Optional[float] = None
    identifiable = True
    ident_status = "Identifiable"

    if len(records) <= 1 or dof <= 0:
        identifiable = False
        ident_status = "Under-Determined (Single-Snapshot, 0 DoF)"
        warnings.append(
            "Single-snapshot calibration has 0 degrees of freedom; supply >=2 varied operating "
            "snapshots to compute statistical confidence bounds and separate FF/SPF effects."
        )
    else:
        jac = np.asarray(opt.jac, dtype=float)
        _, s_vals, vt = np.linalg.svd(jac, full_matrices=False)
        s_max = float(s_vals[0]) if len(s_vals) > 0 else 0.0
        s_min = float(s_vals[-1]) if len(s_vals) > 1 else 0.0
        cond_num = (s_max / s_min) if s_min > 1e-14 else float("inf")

        p_vals = [r.feed_pressure_bar for r in records]
        q_vals = [r.feed_flow_m3_hr for r in records]
        t_vals = [r.temperature_c for r in records]
        tds_vals = [r.feed_tds_mg_L for r in records]
        low_diversity = (
            (max(p_vals) - min(p_vals) < 0.1)
            and (max(q_vals) - min(q_vals) < 0.1)
            and (max(t_vals) - min(t_vals) < 0.5)
            and (max(tds_vals) - min(tds_vals) < 5.0)
        )
        bound_active = ff_fit <= 0.105 or ff_fit >= 0.995 or spf_fit <= 0.505 or spf_fit >= 9.95

        if s_max <= 1e-12 or s_min <= 1e-8 * s_max or not math.isfinite(cond_num) or cond_num > 1.0e5:
            identifiable = False
            ident_status = "Ill-Conditioned / Rank-Deficient Jacobian"
            warnings.append(
                "Calibration Jacobian is rank-deficient or ill-conditioned; FF and SPF cannot be uniquely identified."
            )
        elif low_diversity:
            identifiable = False
            ident_status = "Collinear Operating Snapshots"
            warnings.append(
                "Calibration records share nearly identical operating conditions; vary feed pressure/flow for robust parameter separation."
            )
        elif bound_active:
            identifiable = False
            ident_status = "Active Parameter Bound"

        inv_s2 = np.array(
            [(1.0 / (sv**2)) if (s_max > 0.0 and sv > 1.0e-10 * s_max) else 0.0 for sv in s_vals],
            dtype=float,
        )
        jtj_pinv = (vt.T * inv_s2) @ vt
        s2 = float(np.sum(np.square(opt.fun))) / float(dof)
        cov = s2 * jtj_pinv

        ff_se = math.sqrt(max(0.0, float(cov[0, 0])))
        spf_se = math.sqrt(max(0.0, float(cov[1, 1])))
        t_crit = float(student_t.ppf(0.975, df=dof))
        ff_ci = (max(0.10, ff_fit - t_crit * ff_se), min(1.00, ff_fit + t_crit * ff_se))
        spf_ci = (max(0.50, spf_fit - t_crit * spf_se), min(10.0, spf_fit + t_crit * spf_se))
        if ff_se > 1e-12 and spf_se > 1e-12:
            corr_val = max(-1.0, min(1.0, float(cov[0, 1]) / (ff_se * spf_se)))
        else:
            corr_val = 0.0

    dp_pairs = [
        (rec.observed_dp_bar, pred.total_dp_bar)
        for rec, pred in zip(records, predicted_results)
        if rec.observed_dp_bar is not None
    ]
    obs_dp_cnt = len(dp_pairs)
    mean_obs_dp = float(np.mean([p[0] for p in dp_pairs])) if obs_dp_cnt > 0 else None
    mean_pred_dp = float(np.mean([p[1] for p in dp_pairs])) if obs_dp_cnt > 0 else None
    dp_bias = (mean_obs_dp - mean_pred_dp) if (mean_obs_dp is not None and mean_pred_dp is not None) else None

    return AutoCalibrationResult(
        converged=bool(opt.success),
        fitted_fouling_factor=ff_fit,
        fitted_salt_passage_factor=spf_fit,
        qp_rmse_m3_hr=qp_rmse,
        qp_mape_pct=qp_mape,
        cp_rmse_mg_L=cp_rmse,
        cp_mape_pct=cp_mape,
        predicted_results=predicted_results,
        warnings=warnings,
        identifiable=identifiable,
        identifiability_status=ident_status,
        ff_std_err=ff_se,
        spf_std_err=spf_se,
        ff_ci95=ff_ci,
        spf_ci95=spf_ci,
        param_correlation=corr_val,
        jacobian_condition_number=cond_num,
        observed_dp_count=obs_dp_cnt,
        mean_observed_dp_bar=mean_obs_dp,
        mean_predicted_dp_bar=mean_pred_dp,
        dp_bias_bar=dp_bias,
    )

def _log_mean_concentration(c_feed: float, c_conc: float) -> float:
    """ASTM D4516 log-mean feed-brine salinity with L'Hopital limit guard."""
    c_f = max(0.0, float(c_feed))
    c_c = max(0.0, float(c_conc))
    if c_f <= 1e-6 or c_c <= 1e-6:
        return 0.5 * (c_f + c_c)
    if abs(c_c - c_f) <= 1e-6 * c_f:
        return 0.5 * (c_f + c_c)
    return (c_c - c_f) / math.log(c_c / c_f)

def run_membrane_diagnostics(
    current_result: SimulationResult,
    clean_baseline_result: SimulationResult,
    current_setpoints: OperatingSetpoints,
    clean_setpoints: OperatingSetpoints | None = None,
    observed_dp_bar: float | None = None,
    clean_dp_bar: float | None = None,
) -> DiagnosticReport:
    """
    Compute ASTM D4516-aligned normalized productivity loss, salt passage shift,
    and differential pressure rise to diagnose fouling, scaling, or integrity loss.
    """
    ndp_curr = float(np.mean([n.net_driving_pressure_bar for n in current_result.nodes]))
    ndp_base = float(np.mean([n.net_driving_pressure_bar for n in clean_baseline_result.nodes]))

    # ASTM D4516 Normalized Permeate Flow (NPF)
    if ndp_curr > 0.1 and ndp_base > 0.1 and current_result.tcf_water > 1e-4:
        npf_curr = (
            current_result.permeate_stream.flow_m3_hr
            * (ndp_base / ndp_curr)
            * (clean_baseline_result.tcf_water / current_result.tcf_water)
        )
    else:
        npf_curr = current_result.permeate_stream.flow_m3_hr

    npf_base = max(clean_baseline_result.permeate_stream.flow_m3_hr, 1e-6)
    prod_loss_pct = max(0.0, ((npf_base - npf_curr) / npf_base) * 100.0)

    # Normalized Salt Passage shift
    c_fb_curr = _log_mean_concentration(
        current_result.feed_stream.tds_mg_L,
        current_result.concentrate_stream.tds_mg_L,
    )
    c_fb_base = _log_mean_concentration(
        clean_baseline_result.feed_stream.tds_mg_L,
        clean_baseline_result.concentrate_stream.tds_mg_L,
    )
    sp_curr = current_result.permeate_stream.tds_mg_L / max(c_fb_curr, 1.0)
    sp_base = clean_baseline_result.permeate_stream.tds_mg_L / max(c_fb_base, 1.0)

    if sp_base > 1e-6 and current_result.tcf_salt > 1e-4:
        nsp_curr = (
            sp_curr
            * (clean_baseline_result.tcf_salt / current_result.tcf_salt)
            * (current_result.permeate_stream.flow_m3_hr / npf_base)
        )
        salt_shift_pct = ((nsp_curr - sp_base) / sp_base) * 100.0
    else:
        salt_shift_pct = (current_setpoints.salt_passage_factor - 1.0) * 100.0

    # Normalized differential pressure rise
    dp_curr_val = observed_dp_bar if observed_dp_bar is not None else current_result.total_dp_bar
    dp_base_val = clean_dp_bar if clean_dp_bar is not None else clean_baseline_result.total_dp_bar

    q_avg_curr = 0.5 * (
        current_result.feed_stream.flow_m3_hr + current_result.concentrate_stream.flow_m3_hr
    )
    q_avg_base = 0.5 * (
        clean_baseline_result.feed_stream.flow_m3_hr
        + clean_baseline_result.concentrate_stream.flow_m3_hr
    )
    if dp_base_val > 1e-5 and q_avg_curr > 1e-4:
        dp_norm = (
            dp_curr_val
            * ((clean_baseline_result.feed_stream.viscosity_pa_s / current_result.feed_stream.viscosity_pa_s) ** 0.30)
            * ((q_avg_base / q_avg_curr) ** 1.7)
        )
        dp_rise_pct = ((dp_norm - dp_base_val) / dp_base_val) * 100.0
    else:
        dp_rise_pct = 0.0

    # Effective compaction/fouling drop vs clean setpoint
    clean_ff = clean_setpoints.fouling_factor if clean_setpoints is not None else 1.0
    ff_drop_pct = max(0.0, (1.0 - current_setpoints.fouling_factor / max(clean_ff, 0.1)) * 100.0)
    eff_loss_pct = max(prod_loss_pct, ff_drop_pct)

    mechanisms: List[str] = []
    actions: List[str] = []

    scaling_active = current_result.tail_wall_lsi.lsi > 0.35
    integrity_issue = (
        current_setpoints.salt_passage_factor >= 1.35 or salt_shift_pct >= 35.0
    )
    fouling_trigger = eff_loss_pct >= 12.0 or dp_rise_pct >= 15.0

    if fouling_trigger and scaling_active:
        mechanisms.append("Mineral CaCO3 Scaling (Tail-Wall Supersaturation)")
        actions.append(
            "Execute Acid CIP (low-pH Citric or inhibited HCl at pH 2.0-3.0) and verify antiscalant dosing."
        )
    if fouling_trigger and not scaling_active:
        mechanisms.append("Bio/Organic Fouling or Colloidal Spacer Plugging")
        actions.append(
            "Execute Alkaline/Surfactant CIP (high-pH NaOH/detergent at pH 10.5-11.0) and inspect pre-filtration cartridges."
        )
    elif eff_loss_pct >= 20.0 and scaling_active:
        mechanisms.append("Combined Hydraulic Compaction / Organic Fouling")
        actions.append("Follow Acid CIP with an Alkaline CIP sequence if permeability recovery remains incomplete.")

    if integrity_issue:
        mechanisms.append("Oxidative Membrane Damage or Mechanical O-Ring Bypass")
        actions.append(
            "Perform vessel-by-vessel permeate conductivity probing, vacuum decay / dye test, and inspect interconnector O-rings and free-chlorine SCADA logs."
        )

    if integrity_issue:
        status = "Urgent Integrity Check"
    elif eff_loss_pct >= 15.0 or dp_rise_pct >= 15.0:
        status = "CIP Recommended"
    elif eff_loss_pct >= 7.0 or salt_shift_pct >= 15.0 or current_result.tail_wall_lsi.lsi > 0.5:
        status = "Watch"
    else:
        status = "Healthy"
        mechanisms.append("Normal Membrane Transport Condition")
        actions.append("Continue routine logging; no chemical CIP intervention required.")

    summary = (
        f"Status={status} | Norm. Productivity Loss={eff_loss_pct:.1f}% | "
        f"Norm. Salt Passage Shift={salt_shift_pct:+.1f}% | Norm. dP Rise={dp_rise_pct:+.1f}% | "
        f"Tail LSI={current_result.tail_wall_lsi.lsi:+.2f}"
    )

    return DiagnosticReport(
        health_status=status,
        normalized_productivity_loss_pct=eff_loss_pct,
        normalized_salt_passage_shift_pct=salt_shift_pct,
        normalized_dp_rise_pct=dp_rise_pct,
        recommended_actions=actions,
        likely_mechanisms=mechanisms,
        summary=summary,
    )