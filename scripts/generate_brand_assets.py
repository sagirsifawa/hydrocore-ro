"""
Generate HydroCore-RO branded favicons (>=48x48 transparent PNG), Material logo,
and 1200x630 OpenGraph social preview card matching views.design_tokens.brand_emblem_svg
and TOKENS 1:1.
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.patches as patches  # noqa: E402
from matplotlib.path import Path as MplPath  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from views.design_tokens import TOKENS  # noqa: E402

ASSETS_DIR = PROJECT_ROOT / "docs" / "assets"


def _draw_svg_emblem(
    ax: plt.Axes,
    x0: float,
    y0: float,
    box_size: float,
    fig_width_in: float,
    y_down: bool = False,
) -> None:
    """
    Draw exact 1:1 replica of views.design_tokens.brand_emblem_svg (viewBox 0..44)
    inside square [x0, x0+box_size] x [y0, y0+box_size].
    """
    t = TOKENS
    scale = box_size / 44.0
    # Convert 1 SVG unit -> matplotlib points using axis data width vs figure width
    data_span_x = abs(ax.get_xlim()[1] - ax.get_xlim()[0])
    unit_to_pt = (fig_width_in * 72.0 / data_span_x) * scale

    def tx(sx: float) -> float:
        return x0 + sx * scale

    def ty(sy: float) -> float:
        return (y0 + sy * scale) if y_down else (y0 + (44.0 - sy) * scale)

    # Outer rounded square: x=2, y=2, w=40, h=40, rx=10, stroke-width=1.75
    rx_box = min(tx(2.0), tx(42.0))
    ry_box = min(ty(2.0), ty(42.0))
    outer = patches.FancyBboxPatch(
        (rx_box, ry_box),
        40.0 * scale,
        40.0 * scale,
        boxstyle=f"round,pad=0,rounding_size={10.0 * scale}",
        facecolor=t.accent_soft,
        edgecolor=t.accent_primary,
        linewidth=1.75 * unit_to_pt,
    )
    ax.add_patch(outer)

    # Top cobalt circle: cx=22, cy=12, r=2.3
    dot = patches.Circle(
        (tx(22.0), ty(12.0)),
        radius=2.3 * scale,
        facecolor=t.accent_primary,
        edgecolor="none",
    )
    ax.add_patch(dot)

    # Top & bottom solid horizontal bars (y=17, y=27; x=10..34; stroke-width=2.0)
    bar_lw = 2.0 * unit_to_pt
    ax.plot([tx(10.0), tx(34.0)], [ty(17.0), ty(17.0)], color=t.accent_primary, lw=bar_lw, solid_capstyle="round")
    ax.plot([tx(10.0), tx(34.0)], [ty(27.0), ty(27.0)], color=t.accent_primary, lw=bar_lw, solid_capstyle="round")

    # Middle 5 rounded teal dashes matching stroke-dasharray="3 2.5" over x=10..34
    for d0, d1 in ((10.0, 13.0), (15.5, 18.5), (21.0, 24.0), (26.5, 29.5), (32.0, 34.0)):
        ax.plot([tx(d0), tx(d1)], [ty(22.0), ty(22.0)], color=t.teal_accent, lw=bar_lw, solid_capstyle="round")

    # Bottom rounded teal droplet matching exact SVG cubic Bezier path
    verts = [
        (tx(22.0), ty(29.5)),
        (tx(25.5), ty(34.5)),
        (tx(26.2), ty(35.6)),
        (tx(25.4), ty(37.0)),
        (tx(24.1), ty(37.0)),
        (tx(19.9), ty(37.0)),
        (tx(18.6), ty(37.0)),
        (tx(17.8), ty(35.6)),
        (tx(18.5), ty(34.5)),
        (tx(22.0), ty(29.5)),
    ]
    codes = [
        MplPath.MOVETO,
        MplPath.LINETO,
        MplPath.CURVE4,
        MplPath.CURVE4,
        MplPath.CURVE4,
        MplPath.LINETO,
        MplPath.CURVE4,
        MplPath.CURVE4,
        MplPath.CURVE4,
        MplPath.CLOSEPOLY,
    ]
    droplet = patches.PathPatch(MplPath(verts, codes), facecolor=t.teal_accent, edgecolor="none")
    ax.add_patch(droplet)


def generate_square_icon(out_path: Path, px: int) -> None:
    fig = plt.figure(figsize=(1.0, 1.0), dpi=px)
    fig.patch.set_alpha(0.0)
    ax = fig.add_axes([0.0, 0.0, 1.0, 1.0])
    ax.patch.set_alpha(0.0)
    ax.set_xlim(0.0, 44.0)
    ax.set_ylim(44.0, 0.0)
    ax.axis("off")
    _draw_svg_emblem(ax, 0.0, 0.0, 44.0, fig_width_in=1.0, y_down=True)
    fig.savefig(out_path, dpi=px, transparent=True)
    plt.close(fig)


def generate_og_preview(out_path: Path) -> None:
    t = TOKENS
    fig = plt.figure(figsize=(12.0, 6.3), dpi=100)
    fig.patch.set_facecolor(t.bg_app)
    ax = fig.add_axes([0.0, 0.0, 1.0, 1.0])
    ax.set_xlim(0.0, 12.0)
    ax.set_ylim(0.0, 6.3)
    ax.axis("off")

    card = patches.FancyBboxPatch(
        (0.45, 0.45),
        11.1,
        5.4,
        boxstyle="round,pad=0,rounding_size=0.22",
        facecolor=t.bg_surface,
        edgecolor=t.border_hairline,
        linewidth=1.6,
    )
    ax.add_patch(card)

    stripe = patches.Rectangle((0.45, 5.72), 11.1, 0.13, facecolor=t.accent_primary, edgecolor="none")
    ax.add_patch(stripe)

    _draw_svg_emblem(ax, x0=1.00, y0=3.55, box_size=1.55, fig_width_in=12.0, y_down=False)

    ax.text(2.85, 4.65, "HydroCore-RO", fontsize=34, fontweight="bold", color=t.ink_primary, va="center")
    ax.text(
        2.85,
        3.95,
        "Industrial Brackish Water Reverse Osmosis\nProcess Simulation, Scaling & Optimization Platform",
        fontsize=15.5,
        color=t.ink_secondary,
        va="center",
        linespacing=1.4,
    )

    chips = [
        (1.05, 2.38, 3.15, "1-3 Stage & Recycle Physics", t.accent_soft, t.accent_primary),
        (4.42, 2.38, 3.25, "PHREEQC Multi-Mineral Scaling", t.teal_soft, t.teal_accent),
        (7.90, 2.38, 3.05, "Constrained LCOW & 95% CI", t.emerald_bg, t.emerald),
    ]
    for cx, cy, cw, label, bg_c, fg_c in chips:
        chip = patches.FancyBboxPatch(
            (cx, cy),
            cw,
            0.60,
            boxstyle="round,pad=0,rounding_size=0.14",
            facecolor=bg_c,
            edgecolor=fg_c,
            linewidth=1.1,
        )
        ax.add_patch(chip)
        ax.text(cx + cw / 2.0, cy + 0.30, label, fontsize=11.3, fontweight="bold", color=fg_c, ha="center", va="center")

    ax.plot([1.05, 10.95], [1.72, 1.72], color=t.border_hairline, lw=1.1)
    ax.text(
        1.05,
        1.26,
        "Sagir Mansur Sifawa  ·  Nile University of Nigeria  ·  MIT License",
        fontsize=11.2,
        color=t.ink_secondary,
        va="center",
    )
    ax.text(
        1.05,
        0.88,
        "DOI: 10.5281/zenodo.25430261  ·  ORCID: 0009-0001-8515-6092",
        fontsize=10.5,
        color=t.ink_muted,
        va="center",
    )

    url_pill = patches.FancyBboxPatch(
        (7.95, 0.80),
        3.00,
        0.54,
        boxstyle="round,pad=0,rounding_size=0.13",
        facecolor=t.accent_soft,
        edgecolor=t.accent_primary,
        linewidth=1.1,
    )
    ax.add_patch(url_pill)
    ax.text(
        9.45,
        1.07,
        "hydrocore-ro.streamlit.app",
        fontsize=11.2,
        fontweight="bold",
        color=t.accent_primary,
        ha="center",
        va="center",
    )

    fig.savefig(out_path, dpi=100)
    plt.close(fig)


def main() -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    generate_square_icon(ASSETS_DIR / "favicon-48.png", 48)
    generate_square_icon(ASSETS_DIR / "favicon-192.png", 192)
    generate_square_icon(ASSETS_DIR / "logo.png", 128)
    generate_og_preview(ASSETS_DIR / "og-preview.png")
    print("Regenerated transparent SVG-matched brand assets and overlap-free og-preview.png.")


if __name__ == "__main__":
    main()