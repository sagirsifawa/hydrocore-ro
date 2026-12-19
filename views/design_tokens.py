"""
Centralized design token registry, CSS styling, Matplotlib figure styling,
and geometric brand emblem for HydroCore-RO.
All UI and chart colors originate exclusively from TOKENS.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


@dataclass(frozen=True)
class DesignTokens:
    # Surfaces & Borders
    bg_app: str = "#F6F8FB"
    bg_surface: str = "#FFFFFF"
    bg_subtle: str = "#EEF2F7"
    bg_elevated: str = "#F9FBFD"
    border_hairline: str = "#DCE3EC"
    border_strong: str = "#C3CEDC"

    # Typography Inks
    ink_primary: str = "#0F172A"
    ink_secondary: str = "#334155"
    ink_muted: str = "#64748B"

    # Disciplined Process Accents
    accent_primary: str = "#0E5A8A"
    accent_hover: str = "#0B4A72"
    accent_soft: str = "#E6F1F8"
    teal_accent: str = "#0F766E"
    teal_soft: str = "#E6F4F1"

    # Semantic Status Tones
    emerald: str = "#047857"
    emerald_bg: str = "#ECFDF5"
    emerald_border: str = "#A7F3D0"
    amber: str = "#B45309"
    amber_bg: str = "#FFFBEB"
    amber_border: str = "#FDE68A"
    crimson: str = "#B91C1C"
    crimson_bg: str = "#FEF2F2"
    crimson_border: str = "#FECACA"

    # Chart Series Palette
    series_cobalt: str = "#0E5A8A"
    series_teal: str = "#0F766E"
    series_indigo: str = "#4338CA"
    series_amber: str = "#D97706"
    series_crimson: str = "#DC2626"
    series_slate: str = "#475569"

    # Spacing & Radii
    radius_sm: str = "6px"
    radius_md: str = "10px"
    radius_lg: str = "14px"


TOKENS = DesignTokens()

def clean_html_block(raw: str) -> str:
    """Strip line indentation and blank lines so CommonMark never parses HTML/SVG as code."""
    return "\n".join(line.strip() for line in raw.splitlines() if line.strip())

def brand_emblem_svg(size_px: int = 38) -> str:
    """Clean geometric membrane/fluid vector emblem for HydroCore-RO."""
    t = TOKENS
    raw_svg = f"""
    <svg width="{size_px}" height="{size_px}" viewBox="0 0 44 44" fill="none" xmlns="http://www.w3.org/2000/svg">
      <rect x="2" y="2" width="40" height="40" rx="10" fill="{t.accent_soft}" stroke="{t.accent_primary}" stroke-width="1.75"/>
      <path d="M10 17H34" stroke="{t.accent_primary}" stroke-width="2.0" stroke-linecap="round"/>
      <path d="M10 22H34" stroke="{t.teal_accent}" stroke-width="2.0" stroke-dasharray="3 2.5" stroke-linecap="round"/>
      <path d="M10 27H34" stroke="{t.accent_primary}" stroke-width="2.0" stroke-linecap="round"/>
      <circle cx="22" cy="12" r="2.3" fill="{t.accent_primary}"/>
      <path d="M22 29.5L25.5 34.5C26.2 35.6 25.4 37 24.1 37H19.9C18.6 37 17.8 35.6 18.5 34.5L22 29.5Z" fill="{t.teal_accent}"/>
    </svg>
    """
    return clean_html_block(raw_svg)


def get_global_css() -> str:
    """Global calm, glare-free engineering CSS derived solely from TOKENS."""
    t = TOKENS
    raw_css = f"""
    <style>
      .stApp {{
        background-color: {t.bg_app};
        color: {t.ink_primary};
      }}
      [data-testid="stAppViewContainer"] > section.main {{
        min-width: 0;
        overflow-x: hidden;
        overflow-y: auto;
      }}
      [data-testid="stAppViewBlockContainer"],
      .main .block-container {{
        padding-top: 3.5rem;
        padding-bottom: 2.0rem;
        padding-left: clamp(1.0rem, 1.8vw, 1.75rem);
        padding-right: clamp(1.0rem, 1.8vw, 1.75rem);
      }}
      [data-testid="stSidebarHeader"] {{
        height: 2.25rem;
        min-height: 2.25rem;
        padding-top: 0.5rem;
        padding-bottom: 0;
      }}
      [data-testid="stSidebarUserContent"] {{
        padding-top: 0.75rem;
      }}
      .hc-header-bar {{
        background: {t.bg_surface};
        border: 1px solid {t.border_hairline};
        border-radius: {t.radius_lg};
        padding: 13px 18px;
        margin-bottom: 12px;
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 10px 14px;
      }}
      .hc-brand-wrap {{
        display: flex;
        align-items: center;
        gap: 12px;
        min-width: 0;
        flex: 1 1 auto;
      }}
      .hc-brand-title {{
        font-size: 1.32rem;
        font-weight: 700;
        color: {t.ink_primary};
        line-height: 1.15;
        letter-spacing: -0.015em;
      }}
      .hc-brand-sub {{
        font-size: 0.82rem;
        color: {t.ink_muted};
        margin-top: 2px;
        line-height: 1.3;
      }}
      .hc-status-strip {{
        display: flex;
        flex-wrap: wrap;
        gap: 6px;
        align-items: center;
        justify-content: flex-end;
        flex: 0 1 auto;
        max-width: 100%;
      }}
      .hc-pill {{
        display: inline-block;
        padding: 4px 10px;
        border-radius: 999px;
        font-size: 0.75rem;
        font-weight: 600;
        border: 1px solid {t.border_hairline};
        background: {t.bg_subtle};
        color: {t.ink_secondary};
        max-width: 100%;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
        line-height: 1.25;
      }}
      .hc-pill-accent {{
        background: {t.accent_soft};
        color: {t.accent_primary};
        border-color: {t.border_strong};
      }}
      .hc-pill-ok {{
        background: {t.emerald_bg};
        color: {t.emerald};
        border-color: {t.emerald_border};
      }}
      .hc-pill-warn {{
        background: {t.amber_bg};
        color: {t.amber};
        border-color: {t.amber_border};
      }}
      .hc-pill-crit {{
        background: {t.crimson_bg};
        color: {t.crimson};
        border-color: {t.crimson_border};
      }}
      .hc-quickstart-bar {{
        background: transparent;
        border: none;
        padding: 0;
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 8px 12px;
        box-sizing: border-box;
      }}
      .hc-qs-text {{
        font-size: 0.84rem;
        color: {t.ink_secondary};
        line-height: 1.35;
      }}
      .hc-qs-links {{
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 8px;
      }}
      .hc-qs-link {{
        font-size: 0.82rem;
        font-weight: 600;
        color: {t.accent_primary} !important;
        text-decoration: none;
        padding: 3px 9px;
        border-radius: {t.radius_sm};
        background: {t.accent_soft};
        border: 1px solid {t.border_strong};
      }}
      .hc-qs-link:hover {{
        background: {t.bg_subtle};
        border-color: {t.accent_primary};
        color: {t.accent_hover} !important;
        text-decoration: none;
      }}
      .element-container:has(.hc-qs-anchor),
      [data-testid="stElementContainer"]:has(.hc-qs-anchor) {{
        display: none !important;
      }}
      .element-container:has(.hc-qs-anchor) + [data-testid="stHorizontalBlock"],
      [data-testid="stElementContainer"]:has(.hc-qs-anchor) + [data-testid="stHorizontalBlock"] {{
        background: {t.bg_surface};
        border: 1px solid {t.border_hairline};
        border-left: 3.5px solid {t.accent_primary};
        border-radius: {t.radius_md};
        padding: 10px 14px;
        align-items: center !important;
        margin-bottom: 10px;
        gap: 10px 14px !important;
        box-sizing: border-box;
      }}
      .element-container:has(.hc-qs-anchor) + [data-testid="stHorizontalBlock"] > [data-testid="column"]:first-child,
      [data-testid="stElementContainer"]:has(.hc-qs-anchor) + [data-testid="stHorizontalBlock"] > [data-testid="column"]:first-child {{
        flex: 1 1 0% !important;
        min-width: 0 !important;
      }}
      .element-container:has(.hc-qs-anchor) + [data-testid="stHorizontalBlock"] > [data-testid="column"]:last-child,
      [data-testid="stElementContainer"]:has(.hc-qs-anchor) + [data-testid="stHorizontalBlock"] > [data-testid="column"]:last-child {{
        flex: 0 0 auto !important;
        width: auto !important;
        min-width: 92px !important;
      }}
      [data-testid="stMarkdownContainer"]:has(.hc-quickstart-bar) {{
        margin-bottom: 0 !important;
      }}
      @media (max-width: 680px) {{
        .element-container:has(.hc-qs-anchor) + [data-testid="stHorizontalBlock"],
        [data-testid="stElementContainer"]:has(.hc-qs-anchor) + [data-testid="stHorizontalBlock"] {{
          flex-wrap: wrap !important;
          padding: 11px 12px;
          gap: 10px !important;
        }}
        .element-container:has(.hc-qs-anchor) + [data-testid="stHorizontalBlock"] > [data-testid="column"]:first-child,
        [data-testid="stElementContainer"]:has(.hc-qs-anchor) + [data-testid="stHorizontalBlock"] > [data-testid="column"]:first-child,
        .element-container:has(.hc-qs-anchor) + [data-testid="stHorizontalBlock"] > [data-testid="column"]:last-child,
        [data-testid="stElementContainer"]:has(.hc-qs-anchor) + [data-testid="stHorizontalBlock"] > [data-testid="column"]:last-child {{
          flex: 1 1 100% !important;
          min-width: 100% !important;
          width: 100% !important;
        }}
        .element-container:has(.hc-qs-anchor) + [data-testid="stHorizontalBlock"] .stButton,
        [data-testid="stElementContainer"]:has(.hc-qs-anchor) + [data-testid="stHorizontalBlock"] .stButton,
        .element-container:has(.hc-qs-anchor) + [data-testid="stHorizontalBlock"] .stButton > button,
        [data-testid="stElementContainer"]:has(.hc-qs-anchor) + [data-testid="stHorizontalBlock"] .stButton > button {{
          width: 100% !important;
        }}
      }}
      .hc-footer {{
        margin-top: 20px;
        padding: 10px 14px;
        border-top: 1px solid {t.border_hairline};
        color: {t.ink_muted};
        font-size: 0.78rem;
        line-height: 1.5;
        text-align: center;
      }}
      .hc-footer a {{
        color: {t.accent_primary} !important;
        text-decoration: none;
        font-weight: 600;
      }}
      .hc-footer a:hover {{
        text-decoration: underline;
      }}
      div[data-testid="stRadio"]:not(:has(> div[role="radiogroup"] > label:nth-child(6))) > div[role="radiogroup"] {{
        gap: 6px;
        width: fit-content;
        max-width: 100%;
        align-items: stretch;
      }}
      div[data-testid="stRadio"]:not(:has(> div[role="radiogroup"] > label:nth-child(6))) > div[role="radiogroup"] > label {{
        background: {t.bg_surface};
        border: 1px solid {t.border_hairline};
        border-radius: {t.radius_sm};
        padding: 6px 11px;
        margin-right: 0 !important;
        transition: filter 0.15s ease, border-color 0.15s ease;
      }}
      div[data-testid="stRadio"]:not(:has(> div[role="radiogroup"] > label:nth-child(6))) > div[role="radiogroup"] > label:hover {{
        filter: brightness(0.97);
        border-color: {t.accent_primary};
      }}
      div[data-testid="stRadio"]:not(:has(> div[role="radiogroup"] > label:nth-child(6))) > div[role="radiogroup"] > label:has(input:checked) {{
        background: {t.accent_soft};
        border-color: {t.accent_primary};
      }}
      div[data-testid="stRadio"]:has(> div[role="radiogroup"] > label:nth-child(6)) {{
        container-type: inline-size;
        width: 100%;
      }}
      div[data-testid="stRadio"]:has(> div[role="radiogroup"] > label:nth-child(6)) > div[role="radiogroup"] {{
        display: grid;
        grid-template-columns: repeat(6, minmax(max-content, 1fr));
        gap: 6px;
        align-items: stretch;
        width: 100%;
      }}
      div[data-testid="stRadio"]:has(> div[role="radiogroup"] > label:nth-child(6)) > div[role="radiogroup"] > label {{
        background: {t.bg_surface};
        border: 1px solid {t.border_strong};
        border-radius: {t.radius_sm};
        min-height: 2.5rem;
        padding: 7px 8px;
        margin-right: 0 !important;
        width: 100%;
        height: 100%;
        box-sizing: border-box;
        display: flex;
        align-items: center;
        justify-content: center;
        white-space: nowrap;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
        transition: filter 0.15s ease, border-color 0.15s ease;
      }}
      div[data-testid="stRadio"]:has(> div[role="radiogroup"] > label:nth-child(6)) > div[role="radiogroup"] > label p {{
        font-size: 0.94rem;
        font-weight: 500;
        line-height: 1.25;
        margin: 0;
        white-space: nowrap;
      }}
      div[data-testid="stRadio"]:has(> div[role="radiogroup"] > label:nth-child(6)) > div[role="radiogroup"] > label > div:not(:has([data-testid="stMarkdownContainer"])) {{
        display: none;
      }}
      div[data-testid="stRadio"]:has(> div[role="radiogroup"] > label:nth-child(6)) > div[role="radiogroup"] > label:hover {{
        filter: brightness(0.97);
        border-color: {t.accent_primary};
      }}
      div[data-testid="stRadio"]:has(> div[role="radiogroup"] > label:nth-child(6)) > div[role="radiogroup"] > label:has(input:checked) {{
        background: {t.accent_soft};
        border: 1.5px solid {t.accent_primary};
      }}
      div[data-testid="stRadio"]:has(> div[role="radiogroup"] > label:nth-child(6)) > div[role="radiogroup"] > label:has(input:checked) p {{
        font-weight: 600;
        color: {t.accent_primary};
      }}
      @container (max-width: 979px) and (min-width: 580px) {{
        div[data-testid="stRadio"]:has(> div[role="radiogroup"] > label:nth-child(6)) > div[role="radiogroup"] {{
          grid-template-columns: repeat(3, minmax(0, 1fr));
        }}
      }}
      @container (max-width: 579px) and (min-width: 400px) {{
        div[data-testid="stRadio"]:has(> div[role="radiogroup"] > label:nth-child(6)) > div[role="radiogroup"] {{
          grid-template-columns: repeat(2, minmax(0, 1fr));
        }}
      }}
      @container (max-width: 399px) {{
        div[data-testid="stRadio"]:has(> div[role="radiogroup"] > label:nth-child(6)) > div[role="radiogroup"] {{
          grid-template-columns: 1fr;
        }}
        div[data-testid="stRadio"]:has(> div[role="radiogroup"] > label:nth-child(6)) > div[role="radiogroup"] > label {{
          justify-content: flex-start;
        }}
      }}
      .hc-grid-host {{
        container-type: inline-size;
        width: 100%;
      }}
      .hc-kpi-grid {{
        display: grid;
        grid-template-columns: repeat(5, minmax(0, 1fr));
        gap: 10px;
        align-items: stretch;
        margin-bottom: 14px;
      }}
      .hc-diag-grid {{
        display: grid;
        grid-template-columns: repeat(4, minmax(0, 1fr));
        gap: 10px;
        align-items: stretch;
        margin-bottom: 12px;
      }}
      @container (max-width: 979px) and (min-width: 540px) {{
        .hc-kpi-grid {{
          grid-template-columns: repeat(6, minmax(0, 1fr));
        }}
        .hc-kpi-grid > .hc-card:nth-child(-n+3) {{
          grid-column: span 2;
        }}
        .hc-kpi-grid > .hc-card:nth-child(n+4) {{
          grid-column: span 3;
        }}
      }}
      @container (max-width: 819px) and (min-width: 345px) {{
        .hc-diag-grid {{
          grid-template-columns: repeat(2, minmax(0, 1fr));
        }}
      }}
      @container (max-width: 539px) and (min-width: 345px) {{
        .hc-kpi-grid {{
          grid-template-columns: repeat(2, minmax(0, 1fr));
        }}
        .hc-kpi-grid > .hc-card:nth-child(5) {{
          grid-column: 1 / -1;
        }}
      }}
      @container (max-width: 344px) {{
        .hc-kpi-grid,
        .hc-diag-grid {{
          grid-template-columns: 1fr;
        }}
      }}
      .hc-card {{
        background: {t.bg_surface};
        border: 1px solid {t.border_hairline};
        border-radius: {t.radius_md};
        padding: 13px 14px;
        height: 100%;
        box-sizing: border-box;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
        min-width: 0;
        overflow-wrap: anywhere;
      }}
      .hc-kpi-label {{
        font-size: 0.74rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        color: {t.ink_muted};
        margin-bottom: 4px;
      }}
      .hc-kpi-value {{
        font-size: clamp(1.06rem, 1.45vw, 1.38rem);
        font-weight: 700;
        color: {t.ink_primary};
        font-variant-numeric: tabular-nums;
        line-height: 1.2;
        overflow-wrap: anywhere;
      }}
      .hc-kpi-sub {{
        font-size: 0.77rem;
        color: {t.ink_secondary};
        margin-top: 4px;
        line-height: 1.3;
      }}
      .hc-banner {{
        border-radius: {t.radius_md};
        padding: 12px 15px;
        border: 1px solid {t.border_hairline};
        margin: 8px 0 12px 0;
        font-size: 0.89rem;
        line-height: 1.4;
        overflow-wrap: anywhere;
      }}
      .hc-banner-inline {{
        margin: 0;
        padding: 8px 13px;
        min-height: 2.5rem;
        display: flex;
        align-items: center;
        flex-wrap: wrap;
        gap: 6px;
        box-sizing: border-box;
      }}
      .hc-banner-ok {{
        background: {t.emerald_bg};
        border-color: {t.emerald_border};
        color: {t.emerald};
      }}
      .hc-banner-warn {{
        background: {t.amber_bg};
        border-color: {t.amber_border};
        color: {t.amber};
      }}
      .hc-banner-crit {{
        background: {t.crimson_bg};
        border-color: {t.crimson_border};
        color: {t.crimson};
      }}
      .hc-banner-info {{
        background: {t.accent_soft};
        border-color: {t.border_strong};
        color: {t.accent_primary};
      }}
      .element-container:has(.hc-conservation-anchor),
      [data-testid="stElementContainer"]:has(.hc-conservation-anchor) {{
        display: none !important;
      }}
      .element-container:has(.hc-conservation-anchor) + [data-testid="stHorizontalBlock"],
      [data-testid="stElementContainer"]:has(.hc-conservation-anchor) + [data-testid="stHorizontalBlock"] {{
        align-items: center !important;
      }}
      .element-container:has(.hc-conservation-anchor) + [data-testid="stHorizontalBlock"] > [data-testid="column"],
      [data-testid="stElementContainer"]:has(.hc-conservation-anchor) + [data-testid="stHorizontalBlock"] > [data-testid="column"] {{
        display: flex;
        flex-direction: column;
        justify-content: center;
      }}
      [data-testid="stMarkdownContainer"]:has(.hc-banner-inline) {{
        margin-bottom: 0 !important;
      }}
      .hc-pfd-desktop {{
        display: block;
        width: 100%;
        height: auto;
      }}
      .hc-pfd-mobile {{
        display: none;
        width: 100%;
        height: auto;
      }}
      [data-testid="stMetricValue"] {{
        font-size: clamp(1.04rem, 1.9vw, 1.65rem);
        white-space: normal;
        overflow: visible;
        text-overflow: clip;
        overflow-wrap: anywhere;
        line-height: 1.2;
      }}
      [data-testid="stMetricLabel"],
      [data-testid="stMetricDelta"] {{
        white-space: normal;
        overflow: visible;
        line-height: 1.25;
      }}
      [data-testid="stDataFrame"],
      [data-testid="stDataEditor"] {{
        max-width: 100%;
      }}
      [data-testid="stCodeBlock"],
      [data-baseweb="tab-list"],
      pre {{
        max-width: 100%;
        overflow-x: auto;
      }}
      .katex {{
        font-size: 1.15em;
      }}
      .stButton > button,
      .stDownloadButton > button {{
        min-height: 2.5rem;
        white-space: normal;
        line-height: 1.25;
        padding: 0.42rem 0.75rem;
        border-radius: {t.radius_sm};
        border: 1px solid {t.border_strong};
        transition: filter 0.15s ease, border-color 0.15s ease;
      }}
      .stButton > button:hover,
      .stDownloadButton > button:hover {{
        filter: brightness(0.96);
        border-color: {t.accent_primary};
      }}
      @media (max-width: 1180px) {{
        .element-container:has(.hc-conservation-anchor) + [data-testid="stHorizontalBlock"],
        [data-testid="stElementContainer"]:has(.hc-conservation-anchor) + [data-testid="stHorizontalBlock"] {{
          flex-wrap: wrap !important;
          gap: 0.65rem !important;
        }}
        .element-container:has(.hc-conservation-anchor) + [data-testid="stHorizontalBlock"] > [data-testid="column"]:first-child,
        [data-testid="stElementContainer"]:has(.hc-conservation-anchor) + [data-testid="stHorizontalBlock"] > [data-testid="column"]:first-child {{
          flex: 1 1 100% !important;
          min-width: 100% !important;
        }}
        .element-container:has(.hc-conservation-anchor) + [data-testid="stHorizontalBlock"] > [data-testid="column"]:nth-child(n+2),
        [data-testid="stElementContainer"]:has(.hc-conservation-anchor) + [data-testid="stHorizontalBlock"] > [data-testid="column"]:nth-child(n+2) {{
          flex: 1 1 calc(50% - 0.65rem) !important;
          min-width: calc(45% - 0.65rem) !important;
        }}
      }}
      @media (max-width: 960px) {{
        .hc-header-bar {{
          flex-direction: column;
          align-items: flex-start;
          gap: 9px;
          padding: 12px 14px;
        }}
        .hc-brand-wrap {{
          width: 100%;
          flex: 0 0 auto;
        }}
        .hc-status-strip {{
          justify-content: flex-start;
          width: 100%;
          padding-top: 8px;
          border-top: 1px solid {t.border_hairline};
        }}
        [data-testid="stMetric"] {{
          border-top: 1.5px solid {t.border_strong};
          padding-top: 8px;
          padding-bottom: 4px;
        }}
      }}
      @media (max-width: 960px) and (min-width: 577px) {{
        [data-testid="stHorizontalBlock"] {{
          flex-wrap: wrap !important;
          gap: 0.75rem !important;
        }}
        [data-testid="stHorizontalBlock"] > [data-testid="column"] {{
          flex: 1 1 calc(50% - 0.75rem) !important;
          min-width: calc(45% - 0.75rem) !important;
        }}
      }}
      @media (max-width: 600px) {{
        .hc-status-strip {{
          flex-wrap: nowrap;
          justify-content: space-between;
          gap: 8px;
        }}
        .hc-pill-secondary {{
          display: none;
        }}
        .hc-pill-accent {{
          flex: 1 1 auto;
          min-width: 0;
        }}
        .hc-pill-lsi {{
          flex: 0 0 auto;
        }}
        .hc-brand-sub {{
          font-size: 0.75rem;
        }}
        .hc-pfd-desktop {{
          display: none;
        }}
        .hc-pfd-mobile {{
          display: block;
        }}
        .katex-display {{
          max-width: 100%;
          overflow-x: auto;
          overflow-y: hidden;
        }}
        .katex {{
          font-size: 1.04em;
        }}
      }}
      @media (max-width: 576px) {{
        div[data-testid="stRadio"]:not(:has(> div[role="radiogroup"] > label:nth-child(6))) > div[role="radiogroup"] {{
          display: grid !important;
          grid-template-columns: 1fr !important;
          width: 100% !important;
        }}
        div[data-testid="stRadio"]:not(:has(> div[role="radiogroup"] > label:nth-child(6))) > div[role="radiogroup"] > label {{
          width: 100% !important;
          box-sizing: border-box !important;
        }}
      }}
      @media (max-width: 576px) and (min-width: 345px) {{
        [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]) {{
          flex-wrap: wrap !important;
          gap: 0.6rem !important;
        }}
        [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]) > [data-testid="column"] {{
          flex: 1 1 calc(50% - 0.6rem) !important;
          min-width: calc(46% - 0.6rem) !important;
        }}
        [data-testid="stHorizontalBlock"]:not(:has([data-testid="stMetric"])) {{
          flex-wrap: wrap !important;
          gap: 0.6rem !important;
        }}
        [data-testid="stHorizontalBlock"]:not(:has([data-testid="stMetric"])) > [data-testid="column"] {{
          flex: 1 1 100% !important;
          min-width: 100% !important;
        }}
        .hc-brand-title {{
          font-size: 1.15rem;
        }}
      }}
      @media (max-width: 344px) {{
        [data-testid="stHorizontalBlock"] {{
          flex-wrap: wrap !important;
          gap: 0.55rem !important;
        }}
        [data-testid="stHorizontalBlock"] > [data-testid="column"] {{
          flex: 1 1 100% !important;
          min-width: 100% !important;
        }}
      }}
    </style>
    """
    return clean_html_block(raw_css)


def apply_matplotlib_style() -> None:
    """Configure clean publication-grade Matplotlib styling strictly from TOKENS."""
    t = TOKENS
    plt.rcParams.update(
        {
            "figure.facecolor": t.bg_surface,
            "axes.facecolor": t.bg_elevated,
            "axes.edgecolor": t.border_strong,
            "axes.linewidth": 0.9,
            "axes.labelcolor": t.ink_secondary,
            "axes.titlecolor": t.ink_primary,
            "axes.titlesize": 10.5,
            "axes.titleweight": "bold",
            "axes.labelsize": 9.2,
            "xtick.color": t.ink_secondary,
            "ytick.color": t.ink_secondary,
            "xtick.labelsize": 8.3,
            "ytick.labelsize": 8.3,
            "grid.color": t.border_hairline,
            "grid.linestyle": "--",
            "grid.linewidth": 0.65,
            "legend.frameon": True,
            "legend.facecolor": t.bg_surface,
            "legend.edgecolor": t.border_hairline,
            "legend.fontsize": 8.0,
            "font.family": "sans-serif",
        }
    )


def style_axis(ax: plt.Axes, title: str, xlabel: str, ylabel: str) -> None:
    """Standardize axis grid, spines, and labels across all charts."""
    ax.set_title(title, pad=8, loc="left")
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.grid(True, alpha=0.85)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def semantic_lsi_tone(lsi_val: float, lsi_limit: float) -> Tuple[str, str, str]:
    """Return (text_color, bg_color, border_color) from TOKENS for LSI status."""
    t = TOKENS
    if lsi_val > lsi_limit + 0.01:
        return t.crimson, t.crimson_bg, t.crimson_border
    if lsi_val > 0.0:
        return t.amber, t.amber_bg, t.amber_border
    return t.emerald, t.emerald_bg, t.emerald_border
