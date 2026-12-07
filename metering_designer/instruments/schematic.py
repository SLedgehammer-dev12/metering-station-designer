"""
Single-line flow schematic (SFG) of the metering run.

Renders a matplotlib figure showing pipe run, upstream disturbance,
flow conditioner, meter symbol, instrument tap locations (PT/TT/dP),
straight-pipe length requirements in D and metres, and optional
manufacturing-tolerance callouts for informative purposes.
"""

import io

from metering_designer.instruments.layout import compute_instrument_layout

# Meter drawing styles per normalized key
METER_DRAWING = {
    "orifice": "plate",
    "venturi": "venturi",
    "v_cone": "cone",
    "ultrasonic": "usm",
    "turbine": "turbine",
    "coriolis": "coriolis",
    "vortex": "vortex",
    "positive_displacement": "pd",
}

_INSTRUMENT_COLOR = {
    "pressure": "#1f77b4",
    "temperature": "#d62728",
    "differential_pressure": "#2ca02c",
}


def _text(lang: str, tr: str, en: str) -> str:
    return tr if lang != "en" else en


def render_schematic(
    meter_key: str,
    nps: int = 8,
    upstream_config: str = "single_bend_90",
    conditioner_key: str | None = None,
    straight_pipe: dict | None = None,
    tolerances: dict | None = None,
    lang: str = "tr",
    upstream_config_label: str | None = None,
) -> "figure":
    """Build a matplotlib Figure of the metering run (thread-safe, no global pyplot state).

    Returns a Figure; the caller renders it (st.pyplot) or serializes it.
    """
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.patches import FancyArrow, FancyBboxPatch

    fig = Figure(figsize=(13, 5), facecolor="white")
    FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)

    layout = compute_instrument_layout(meter_key, nps, conditioner_key=conditioner_key)

    D_m = layout.get("D_m", layout["od_m"])
    raw_up = (straight_pipe or {}).get("upstream_required_diameters")
    raw_down = (straight_pipe or {}).get("downstream_required_diameters")
    up_D = float(raw_up) if raw_up is not None else 18.0
    down_D = float(raw_down) if raw_down is not None else 5.0

    x0 = -(up_D + 2)      # start of drawn pipe
    x1 = (down_D + 2)     # end of drawn pipe

    # Pipeline (single line)
    ax.plot([x0, x1], [0, 0], color="#333", linewidth=3.0, solid_capstyle="butt")

    # Flow arrow (at far left of the run, pointing right)
    ax.add_patch(FancyArrow(
        x0 + 0.3, 0.32, 1.6, 0, width=0.06, length_includes_head=True,
        head_width=0.25, head_length=0.5, color="#333",
    ))

    # Upstream disturbance symbol + label
    dist_label = upstream_config_label or upstream_config.replace("_", " ").title()
    disturbance_D = -(up_D + 1)
    ax.plot([disturbance_D, disturbance_D], [-0.22, -0.06], color="#795548", linewidth=2.5)
    _draw_disturbance(ax, disturbance_D, upstream_config)
    ax.text(disturbance_D, 0.50, dist_label, ha="center", va="bottom", fontsize=7.5, color="#795548")

    # Conditioner (if any) upstream of meter
    if conditioner_key:
        cond_x = -2.0
        ax.text(cond_x, -0.34, condenser_label(conditioner_key, lang),
                ha="center", va="top", fontsize=8, color="#00897b")
        rect = FancyBboxPatch((cond_x - 0.35, -0.11), 0.7, 0.22,
                              boxstyle="round,pad=0.02", linewidth=1.5,
                              edgecolor="#00897b", facecolor="#e0f2f1")
        ax.add_patch(rect)
        ax.text(cond_x, 0.0, "FC", ha="center", va="center", fontsize=8, color="#004d40")

    # Meter symbol
    _draw_meter(ax, meter_key, D_m)

    # Straight-pipe dimension lines & labels (both anchored at the meter)
    up_prefix = _text(lang, "Giriş", "Up")
    down_prefix = _text(lang, "Çıkış", "Down")
    _draw_dimension(ax, x0, 0, -0.20,
                    f"{up_prefix} (D): {up_D:.0f}D = {up_D * D_m:.2f} m", "#1a5276")
    _draw_dimension(ax, 0, x1, -0.20,
                    f"{down_prefix} (D): {down_D:.0f}D = {down_D * D_m:.2f} m", "#7d3c98")

    # Instruments
    for inst in layout["instruments"]:
        x = inst["position_D"]
        _draw_instrument(ax, x, inst["type"], inst["tag_list"][0] if inst["tag_list"] else "",
                         lang)

    # Tolerance callouts (manufacturing info only)
    if tolerances:
        _draw_tolerances(ax, tolerances, lang)

    title = _text(lang, "Akış Hattı Şematik (SFG)",
                  "Metering Run Schematic (SFG)")
    ax.set_title(title, fontsize=13, fontweight="bold", color="#1a5276", pad=18)
    ax.set_xlim(x0 - 0.5, x1 + 0.5)
    ax.set_ylim(-0.85, 1.0)
    ax.axis("off")

    footer_x = sum(ax.get_xlim()) * 0.5
    ax.text(footer_x, -0.75, _text(lang,
            f"NPS {nps}  •  D = {D_m * 1000:.1f} mm  •  sayaç: {meter_key}",
            f"NPS {nps}  •  D = {D_m * 1000:.1f} mm  •  meter: {meter_key}"),
            ha="center", va="center", fontsize=9, color="#666")

    fig.tight_layout()
    return fig


def condenser_label(key: str, lang: str) -> str:
    labels = {
        "zanker": ("Zanker", "Zanker"),
        "cpa_50e": ("CPA 50E", "CPA 50E"),
        "tube_bundle_19": ("19-Tüp Demeti", "19-Tube Bundle"),
        "perforated": ("Perfore Plaka", "Perforated Plate"),
        "perforated_plate": ("Perfore Plaka", "Perforated Plate"),
        "gallagher": ("Gallagher", "Gallagher"),
    }
    return labels.get(key, (key.title(), key.title()))[0 if lang != "en" else 1]


def render_measurement_points_schematic(
    param_label: str,
    points: list,
    meter_key: str = "orifice",
    nps: int = 8,
    lang: str = "tr",
) -> "figure":
    """Draw a measurement-point schematic for a single inspection parameter.

    Shows where each 'hangi ölçü nereden' reading is taken:
      * left panel — pipe cross-section with angular measurement points;
      * right panel — axial measurement planes along the pipe (in D).
    Points are coloured by their inspection status (PASS/FAIL/PENDING).
    """
    import math
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.lines import Line2D
    from matplotlib.patches import Circle

    parsed = [_parse_point_position(p.position_label) for p in points]
    has_angle = any(a is not None for a, _ in parsed)
    has_axial = any(d is not None for _, d in parsed)

    n_panels = max((1 if has_angle else 0) + (1 if has_axial else 0), 1)
    fig = Figure(figsize=(4.6 * n_panels, 3.8), facecolor="white")
    FigureCanvasAgg(fig)
    axes = [fig.add_subplot(1, n_panels, i + 1) for i in range(n_panels)]

    panel = 0
    if has_angle:
        ax = axes[panel]
        panel += 1
        ax.add_patch(Circle((0, 0), 1.0, linewidth=1.6, edgecolor="#333",
                            facecolor="#e8f0f8"))
        ax.add_patch(Circle((0, 0), 1.0, linewidth=0.8, edgecolor="#999",
                            facecolor="none"))
        ax.plot([-1.35, 1.35], [0, 0], color="#ccd6e0", linewidth=0.8)
        ax.plot([0, 0], [-1.35, 1.35], color="#ccd6e0", linewidth=0.8)
        for pt, (ang, _) in zip(points, parsed):
            if ang is None:
                continue
            color = _MEASURE_COLOR.get(pt.status, "#9e9e9e")
            rad = math.radians(ang)
            x = 1.0 * math.sin(rad)
            y = 1.0 * math.cos(rad)
            ax.plot([0, x], [0, y], color=color, linewidth=1, alpha=0.4)
            marker = "o" if pt.status in ("PASS", "FAIL") else "o"
            ax.plot(x, y, marker=marker, markersize=8, color=color,
                    markerfacecolor="white", markeredgewidth=1.6)
            # Short 12h-style hour marker for the label side
            lx = 1.35 * math.sin(rad)
            ly = 1.35 * math.cos(rad)
            ax.text(lx, ly, pt.position_label.replace("@", "\n"), ha="center",
                    va="center", fontsize=6.5, color=color)
        ax.set_xlim(-1.6, 1.6)
        ax.set_ylim(-1.6, 1.6)
        ax.set_aspect("equal")
        ax.axis("off")
        ax.set_title(_text(lang, "Kesit — açısal ölçüm noktaları",
                           "Cross-section — angular measuring points"),
                     fontsize=9, color="#1a5276")

    if has_axial:
        ax = axes[panel]
        panel += 1
        # Pipe side view along the run
        ax.plot([-0.35, 3.6], [0, 0], color="#333", linewidth=3.0,
                solid_capstyle="butt")
        ax.plot([-0.35, 3.6], [0.30, 0.30], color="#555", linewidth=1.0,
                linestyle="--", alpha=0.4)
        ax.plot([-0.35, 3.6], [-0.30, -0.30], color="#555", linewidth=1.0,
                linestyle="--", alpha=0.4)
        used_d = sorted({d for _, d in parsed if d is not None})
        label_counts = {}
        for d in used_d:
            label_counts[d] = sum(1 for _, dd in parsed if dd == d)
        for d in used_d:
            x = d
            ax.plot([x, x], [-0.26, 0.26], color="#888", linewidth=1.0)
            lx = max(x, 0.15)
            ax.text(lx, 0.42, f"{d:+g}D\n({label_counts[d]} {_text(lang, 'nokta', 'pts')})",
                    ha="center", va="bottom", fontsize=7, color="#444")
        max_d = max(used_d) if used_d else 1.0
        ax.set_xlim(min(used_d) - 0.8 if used_d else -0.8, max_d + 1.6)
        ax.set_ylim(-0.9, 0.9)
        ax.set_aspect("auto")
        ax.axis("off")
        ax.set_title(_text(lang, "Hat boyunca — ölçüm düzlemleri (D)",
                           "Along the run — measuring planes (D)"),
                     fontsize=9, color="#1a5276")

    if n_panels == 1 and not has_angle and not has_axial:
        # Single-point parameter: highlight the single measurement location
        ax = axes[0]
        ax.add_patch(Circle((0, 0), 1.0, linewidth=1.6, edgecolor="#333",
                            facecolor="#e8f0f8"))
        pt = points[0]
        color = _MEASURE_COLOR.get(pt.status, "#9e9e9e")
        ax.plot(0, 0, marker="o", markersize=9, color=color,
                markerfacecolor="white", markeredgewidth=1.8)
        ax.text(0.28, 0.0, pt.position_label, fontsize=8, color=color,
                ha="left", va="center")
        ax.set_xlim(-1.4, 1.6)
        ax.set_ylim(-1.4, 1.4)
        ax.set_aspect("equal")
        ax.axis("off")
        ax.set_title(_text(lang, "Ölçüm noktası",
                           "Measurement point"),
                     fontsize=9, color="#1a5276")

    # Legend
    handles = [
        Line2D([0], [0], marker="o", color="w", label=_text(
            lang, "Geçti", "Pass"), markerfacecolor="white",
            markeredgecolor=_MEASURE_COLOR["PASS"], markeredgewidth=1.6),
        Line2D([0], [0], marker="o", color="w", label=_text(
            lang, "Kaldı", "Fail"), markerfacecolor="white",
            markeredgecolor=_MEASURE_COLOR["FAIL"], markeredgewidth=1.6),
        Line2D([0], [0], marker="o", color="w", label=_text(
            lang, "Beklemede", "Pending"), markerfacecolor="white",
            markeredgecolor=_MEASURE_COLOR["PENDING"], markeredgewidth=1.6),
    ]
    fig.legend(handles=handles, loc="lower center", ncol=3,
               fontsize=8, frameon=False, bbox_to_anchor=(0.5, -0.02))
    fig.suptitle(param_label, fontsize=11, fontweight="bold", color="#1a5276")
    fig.tight_layout(rect=(0, 0.045, 1, 0.97))
    return fig


_MEASURE_COLOR = {
    "PASS": "#2e7d32",
    "FAIL": "#c62828",
    "PENDING": "#9e9e9e",
    "CONDITIONAL": "#f9a825",
}


def _parse_point_position(label: str) -> tuple[float | None, float | None]:
    """Parse a position label like '0°@1D' / '90°' / '1D' into (angle_deg, axial_D).

    Angles measured clockwise from the test tap (12 o'clock = 0°).
    Axial distances are expressed in diameters D from a reference plane.
    """
    import re

    angle = None
    m_ang = re.search(r"(\d+(?:\.\d+)?)\s*°", label)
    if m_ang:
        angle = float(m_ang.group(1))
    axial = None
    m_d = re.search(r"\-?(\d+(?:\.\d+)?)\s*D", label)
    if m_d:
        axial = float(m_d.group(1))
    return angle, axial


def render_schematic_png_bytes(
    meter_key: str,
    nps: int = 8,
    upstream_config: str = "single_bend_90",
    conditioner_key: str | None = None,
    straight_pipe: dict | None = None,
    tolerances: dict | None = None,
    lang: str = "tr",
    dpi: int = 110,
) -> bytes:
    """Serialize the schematic to PNG bytes (used for reports/UI)."""
    fig = render_schematic(meter_key, nps, upstream_config, conditioner_key,
                           straight_pipe, tolerances, lang)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, bbox_inches="tight", facecolor="white")
    fig.clf()
    return buf.getvalue()


def render_schematic_svg_bytes(
    meter_key: str,
    nps: int = 8,
    upstream_config: str = "single_bend_90",
    conditioner_key: str | None = None,
    straight_pipe: dict | None = None,
    tolerances: dict | None = None,
    lang: str = "tr",
) -> bytes:
    """Serialize the schematic to vector SVG bytes."""
    fig = render_schematic(meter_key, nps, upstream_config, conditioner_key,
                           straight_pipe, tolerances, lang)
    buf = io.BytesIO()
    fig.savefig(buf, format="svg", bbox_inches="tight", facecolor="white")
    fig.clf()
    return buf.getvalue()


# ── internal drawing helpers ────────────────────────────────────────────
def _draw_disturbance(ax, x, upstream_config):
    """Small glyphs for common upstream disturbances."""
    cfg = upstream_config or ""
    if "bend" in cfg:
        from matplotlib.patches import Arc, FancyArrow
        ax.add_patch(Arc((x + 0.3, -0.12), 0.55, 0.35, theta1=90, theta2=360,
                          color="#795548", linewidth=2.0))
    elif "valve" in cfg:
        ax.text(x, 0.14, "V", ha="center", va="center", fontsize=10, color="#795548")
        ax.plot([x, x], [-0.09, 0.09], color="#795548", linewidth=2.0)
    elif "reducer" in cfg:
        ax.plot([x - 0.25, x + 0.25], [0.10, -0.10], color="#795548", linewidth=2.0)
        ax.plot([x - 0.25, x + 0.25], [-0.10, 0.10], color="#795548", linewidth=2.0)
    else:
        ax.text(x, 0.0, "○", ha="center", va="center", fontsize=12, color="#795548")


def _draw_meter(ax, meter_key, od_m):
    from matplotlib.patches import Circle, Rectangle, Polygon

    key = meter_key.lower()
    drawing = "plate"
    if "v_cone" in key or "vcone" in key:
        drawing = "cone"
    elif "venturi" in key:
        drawing = "venturi"
    elif "ultrasonic" in key:
        drawing = "usm"
    elif "turbine" in key:
        drawing = "turbine"
    elif "coriolis" in key:
        drawing = "coriolis"
    elif "vortex" in key:
        drawing = "vortex"
    elif "positive_displacement" in key or "pd_meter" in key or "pd" == key:
        drawing = "pd"

    label = {
        "plate": "Orifice", "venturi": "Venturi", "cone": "V-Cone",
        "usm": "USM", "turbine": "Turbine", "coriolis": "Coriolis",
        "vortex": "Vortex", "pd": "PD Meter",
    }[drawing]

    if drawing == "plate":
        ax.plot([0, 0], [-0.12, 0.12], color="#1a5276", linewidth=4.0)
    elif drawing == "venturi":
        ax.add_patch(Polygon([[-0.45, 0.0], [0.0, 0.08], [0.0, -0.08]], closed=True,
                              edgecolor="#1a5276", facecolor="#cfe2f3", linewidth=1.5))
        ax.plot([0.0, 0.45], [0.08, 0.0], color="#1a5276", linewidth=2.0)
        ax.plot([0.0, 0.45], [-0.08, 0.0], color="#1a5276", linewidth=2.0)
    elif drawing == "cone":
        ax.add_patch(Polygon([[-0.15, 0.22], [-0.20, -0.22], [0.55, -0.16], [0.55, 0.16]],
                              closed=True, edgecolor="#1a5276", facecolor="#cfe2f3",
                              linewidth=1.5))
    elif drawing == "usm":
        ax.add_patch(Rectangle((-0.45, -0.18), 0.9, 0.36, linewidth=1.5,
                                edgecolor="#1a5276", facecolor="#cfe2f3"))
        ax.plot([-0.3, 0.3], [0.0, 0.0], color="#1a5276", linewidth=1.5)
    elif drawing == "turbine":
        axes_circle = Circle((0.0, 0.0), 0.20, linewidth=1.5,
                             edgecolor="#1a5276", facecolor="#cfe2f3")
        ax.add_patch(axes_circle)
        ax.plot([-0.14, 0.14], [0.0, 0.0], color="#1a5276", linewidth=1.2)
        ax.plot([0.0, 0.0], [-0.14, 0.14], color="#1a5276", linewidth=1.2)
    elif drawing == "coriolis":
        ax.add_patch(Circle((-0.3, 0.0), 0.18, linewidth=1.5,
                            edgecolor="#1a5276", facecolor="#cfe2f3"))
        ax.add_patch(Circle((0.3, 0.0), 0.18, linewidth=1.5,
                            edgecolor="#1a5276", facecolor="#cfe2f3"))
    elif drawing == "vortex":
        ax.add_patch(Rectangle((-0.35, -0.16), 0.7, 0.32, linewidth=1.5,
                                edgecolor="#1a5276", facecolor="#cfe2f3"))
        ax.plot([0.0, 0.0], [-0.10, 0.10], color="#1a5276", linewidth=2.0)
    else:  # pd
        ax.add_patch(Rectangle((-0.40, -0.16), 0.8, 0.32, linewidth=1.5,
                                edgecolor="#1a5276", facecolor="#cfe2f3"))

    ax.text(0.0, 0.30, label, ha="center", va="bottom", fontsize=9,
            color="#1a5276", fontweight="bold")


def _draw_instrument(ax, x, itype, tag, lang):
    from matplotlib.patches import Circle

    color = _INSTRUMENT_COLOR.get(itype, "#333")
    cx = x
    symbol = {
        "pressure": "PT", "temperature": "TT", "differential_pressure": "dP",
    }.get(itype, "TX")

    # Tap line
    ax.plot([cx, cx], [0.0, 0.10], color=color, linewidth=1.2)

    if itype == "differential_pressure":
        # Two taps (high/low) with small connector
        ax.plot([cx - 0.18, cx + 0.18], [0.0, 0.0], color=color, linewidth=1.2)
        circ = Circle((cx - 0.18, 0.14), 0.10, linewidth=1.3, edgecolor=color,
                      facecolor="white")
        circ2 = Circle((cx + 0.18, 0.14), 0.10, linewidth=1.3, edgecolor=color,
                       facecolor="white")
        ax.add_patch(circ)
        ax.add_patch(circ2)
        ax.text(cx - 0.18, 0.14, "H", ha="center", va="center", fontsize=7, color=color)
        ax.text(cx + 0.18, 0.14, "L", ha="center", va="center", fontsize=7, color=color)
        tag_x = cx
    else:
        circ = Circle((cx, 0.14), 0.10, linewidth=1.3, edgecolor=color, facecolor="white")
        ax.add_patch(circ)
        ax.text(cx, 0.14, symbol, ha="center", va="center", fontsize=6.5, color=color,
                fontweight="bold")
        tag_x = cx

    if tag:
        ax.text(tag_x, 0.27, tag, ha="center", va="bottom", fontsize=8, color=color)
    # Position label in diameters below the line
    ax.text(cx, -0.30, f"{x:+g}D", ha="center", va="top", fontsize=7, color="#888")


def _draw_dimension(ax, xa, xb, y, text, color):
    txt = text
    ax.annotate("", xy=(xb, y), xytext=(xa, y),
                arrowprops=dict(arrowstyle="<->", color="#555", lw=1.0))
    ax.plot([xa, xa], [y, y + 0.02], color="#555", lw=1.0)
    ax.plot([xb, xb], [y, y + 0.02], color="#555", lw=1.0)
    ax.text((xa + xb) / 2, y - 0.06, txt, ha="center", va="top", fontsize=8, color=color)


def _draw_tolerances(ax, tolerances, lang):
    """Informative manufacturing tolerance callouts near the meter."""
    # Render as a stacked text block (info box) under the schematic legend
    lines = [_text(lang, "Üretim Toleransları (bilgilendirme):",
                   "Manufacturing tolerances (informational):")]
    for key, val in list(tolerances.items())[:5]:
        lines.append(f"  • {key}: {val}")

    box_x = -0.05
    ax.text(box_x, 0.55, "\n".join(lines), ha="left", va="center",
            fontsize=8, color="#7f5f00",
            bbox=dict(boxstyle="round,pad=0.4", facecolor="#fff9db",
                      edgecolor="#f0d264", alpha=0.95))