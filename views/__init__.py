"""UI views and centralized design system for HydroCore-RO."""

from views.design_tokens import TOKENS, brand_emblem_svg, get_global_css
from views.analytics_view import render_analytics_view
from views.code_vault_view import render_code_vault_view
from views.dashboard_view import render_dashboard_view
from views.diagnostics_view import render_diagnostics_view
from views.optimization_view import render_optimization_view
from views.telemetry_view import render_telemetry_view

__all__ = [
    "TOKENS",
    "brand_emblem_svg",
    "get_global_css",
    "render_dashboard_view",
    "render_optimization_view",
    "render_analytics_view",
    "render_diagnostics_view",
    "render_telemetry_view",
    "render_code_vault_view",
]
