"""
Interactive 3D metering station model using Plotly (no Streamlit dependency).

Generates an isometric, zoomable, rotatable 3D visualization of the metering run,
sharing a single geometric source of truth (`D_m`, straight lengths, instrument
positions, orifice bore) with the 2D schematic.
"""

from __future__ import annotations

import numpy as np
import plotly.graph_objects as go

from metering_designer.instruments.layout import (
    _normalize_meter_key,
    compute_instrument_layout,
)

_INST_COLORS = {
    "pressure": "#1f77b4",
    "temperature": "#d62728",
    "differential_pressure": "#2ca02c",
}


def _text(lang: str, tr: str, en: str) -> str:
    return tr if lang != "en" else en


def _cylinder_x(
    x_start: float,
    x_end: float,
    radius: float,
    name: str,
    color: str = "#607d8b",
    opacity: float = 0.35,
    n_theta: int = 28,
    hovertext: str | None = None,
) -> go.Surface:
    theta = np.linspace(0.0, 2.0 * np.pi, n_theta)
    xs = np.array([x_start, x_end])
    TH, X = np.meshgrid(theta, xs)
    Y = radius * np.cos(TH)
    Z = radius * np.sin(TH)
    return go.Surface(
        x=X,
        y=Y,
        z=Z,
        name=name,
        showlegend=False,
        showscale=False,
        colorscale=[[0, color], [1, color]],
        opacity=opacity,
        hoverinfo="text" if hovertext else "skip",
        text=np.full_like(X, hovertext or name, dtype=object),
    )


def _cylinder_z(
    x_center: float,
    y_center: float,
    z_start: float,
    z_end: float,
    radius: float,
    name: str,
    color: str = "#1f77b4",
    opacity: float = 0.9,
    n_theta: int = 16,
    hovertext: str | None = None,
) -> go.Surface:
    theta = np.linspace(0.0, 2.0 * np.pi, n_theta)
    zs = np.array([z_start, z_end])
    TH, Z = np.meshgrid(theta, zs)
    X = x_center + radius * np.cos(TH)
    Y = y_center + radius * np.sin(TH)
    return go.Surface(
        x=X,
        y=Y,
        z=Z,
        name=name,
        showlegend=False,
        showscale=False,
        colorscale=[[0, color], [1, color]],
        opacity=opacity,
        hoverinfo="text" if hovertext else "skip",
        text=np.full_like(X, hovertext or name, dtype=object),
    )


def _annulus_disc_x(
    x_pos: float,
    r_inner: float,
    r_outer: float,
    name: str,
    color: str = "#1a5276",
    opacity: float = 0.85,
    n_theta: int = 36,
    hovertext: str | None = None,
) -> go.Surface:
    theta = np.linspace(0.0, 2.0 * np.pi, n_theta)
    radii = np.array([r_inner, r_outer])
    TH, R = np.meshgrid(theta, radii)
    X = np.full_like(R, x_pos)
    Y = R * np.cos(TH)
    Z = R * np.sin(TH)
    return go.Surface(
        x=X,
        y=Y,
        z=Z,
        name=name,
        showlegend=False,
        showscale=False,
        colorscale=[[0, color], [1, color]],
        opacity=opacity,
        hoverinfo="text" if hovertext else "skip",
        text=np.full_like(X, hovertext or name, dtype=object),
    )


def _revolved_profile_x(
    xs: list[float] | np.ndarray,
    radii: list[float] | np.ndarray,
    name: str,
    color: str = "#1565c0",
    opacity: float = 0.78,
    n_theta: int = 32,
    hovertext: str | None = None,
) -> go.Surface:
    theta = np.linspace(0.0, 2.0 * np.pi, n_theta)
    xs_arr = np.asarray(xs, dtype=float)
    r_arr = np.asarray(radii, dtype=float)
    TH, X = np.meshgrid(theta, xs_arr)
    _, R = np.meshgrid(theta, r_arr)
    Y = R * np.cos(TH)
    Z = R * np.sin(TH)
    return go.Surface(
        x=X,
        y=Y,
        z=Z,
        name=name,
        showlegend=False,
        showscale=False,
        colorscale=[[0, color], [1, color]],
        opacity=opacity,
        hoverinfo="text" if hovertext else "skip",
        text=np.full_like(X, hovertext or name, dtype=object),
    )


def _elbow_torus_x(
    x_join: float,
    r_pipe: float,
    r_bend: float,
    color: str = "#795548",
    opacity: float = 0.45,
) -> go.Surface:
    """90-degree upstream elbow entering at x_join flowing in +x from -y."""
    phi = np.linspace(0.0, np.pi / 2.0, 14)   # sweep along bend centerline
    theta = np.linspace(0.0, 2.0 * np.pi, 20)
    PHI, TH = np.meshgrid(phi, theta)
    # Centerline curve from (x_join - r_bend, -r_bend) curving to (x_join, 0)
    cx = x_join - r_bend * np.cos(PHI)
    cy = -r_bend + r_bend * np.sin(PHI)
    # Local radial vectors perpendicular to centerline in x-y and z
    tx = np.sin(PHI)
    ty = np.cos(PHI)
    nx = -ty
    ny = tx
    X = cx + r_pipe * np.cos(TH) * nx
    Y = cy + r_pipe * np.cos(TH) * ny
    Z = r_pipe * np.sin(TH)
    return go.Surface(
        x=X,
        y=Y,
        z=Z,
        name="Upstream Elbow",
        showlegend=False,
        showscale=False,
        colorscale=[[0, color], [1, color]],
        opacity=opacity,
        hoverinfo="text",
        text=np.full_like(X, "Upstream Disturbance", dtype=object),
    )


def build_station_3d_scene(
    meter_key: str,
    nps: int = 8,
    wall_mm: float = 8.18,
    upstream_config: str = "single_bend_90",
    conditioner_key: str | None = None,
    straight_pipe: dict | None = None,
    meter_details: dict | None = None,
    lang: str = "tr",
) -> go.Figure:
    """Build an interactive Plotly 3D scene of the metering run."""
    layout = compute_instrument_layout(meter_key, nps, conditioner_key=conditioner_key)
    D_m = float(layout.get("D_m", layout["od_m"]))
    r_in = D_m / 2.0
    wall_m = max(float(wall_mm or 8.18) / 1000.0, 0.002)
    r_out = r_in + wall_m
    r_flange = r_out * 1.48

    raw_up = (straight_pipe or {}).get("upstream_required_diameters")
    raw_down = (straight_pipe or {}).get("downstream_required_diameters")
    up_D = float(raw_up) if raw_up is not None else 18.0
    down_D = float(raw_down) if raw_down is not None else 5.0

    x0 = -(up_D + 1.5) * D_m
    x1 = (down_D + 1.5) * D_m
    dist_x = -(up_D + 1.0) * D_m

    traces: list = []

    # 1. Main pipe cylinder (semi-transparent shell so internal plate/cone/thermowells show)
    traces.append(
        _cylinder_x(
            x0,
            x1,
            r_out,
            name="Metering Pipe",
            color="#607d8b",
            opacity=0.28,
            hovertext=f"NPS {nps} | ID={D_m * 1000:.1f} mm | wall={wall_mm:.2f} mm",
        )
    )
    # End flanges
    traces.append(_annulus_disc_x(x0, r_in, r_flange, "Inlet Flange", color="#455a64", opacity=0.65))
    traces.append(_annulus_disc_x(x1, r_in, r_flange, "Outlet Flange", color="#455a64", opacity=0.65))

    # 2. Flow direction arrow inside pipe
    arrow_x = x0 + 0.4 * D_m
    traces.append(
        go.Cone(
            x=[arrow_x + 0.55 * D_m],
            y=[0.0],
            z=[0.0],
            u=[0.8 * D_m],
            v=[0.0],
            w=[0.0],
            sizemode="absolute",
            sizeref=r_in * 0.85,
            showscale=False,
            colorscale=[[0, "#0d47a1"], [1, "#0d47a1"]],
            name=_text(lang, "Akış Yönü", "Flow Direction"),
            hoverinfo="name",
        )
    )

    # 3. Upstream disturbance at -(up_D + 1) * D_m
    cfg = (upstream_config or "").lower()
    if "bend" in cfg:
        traces.append(_elbow_torus_x(x0, r_out, 1.5 * D_m, color="#795548", opacity=0.45))
    elif "valve" in cfg:
        traces.append(_cylinder_z(dist_x, 0.0, r_out, r_out * 2.2, r_out * 0.25, "Valve Stem", color="#795548"))
        traces.append(_annulus_disc_x(dist_x, r_in * 0.2, r_flange * 1.05, "Valve Body", color="#795548", opacity=0.7))
    elif "reducer" in cfg or "expander" in cfg:
        traces.append(
            _revolved_profile_x(
                [x0 - 1.2 * D_m, x0],
                [r_out * 1.35, r_out],
                "Reducer",
                color="#795548",
                opacity=0.45,
            )
        )
    else:
        traces.append(
            _cylinder_z(dist_x, 0.0, r_out, r_out * 2.4, r_out * 0.45, "Upstream Tee", color="#795548", opacity=0.45)
        )

    # 4. Flow conditioner at -2.0 * D_m
    if conditioner_key:
        cond_x = -2.0 * D_m
        traces.append(
            _cylinder_x(
                cond_x - 0.12 * D_m,
                cond_x + 0.12 * D_m,
                r_in * 0.98,
                name=f"Conditioner ({conditioner_key})",
                color="#00897b",
                opacity=0.80,
                hovertext=f"Flow Conditioner: {conditioner_key} @ -2.0D ({cond_x:.2f} m)",
            )
        )

    # 5. Meter body at x = 0
    mkey = _normalize_meter_key(meter_key)
    beta = float((meter_details or {}).get("beta") or 0.6)
    beta = max(0.2, min(0.75, beta))

    if mkey == "orifice":
        r_bore = r_in * beta
        traces.append(
            _annulus_disc_x(
                0.0,
                r_bore,
                r_flange * 1.08,
                name="Orifice Plate",
                color="#1a5276",
                opacity=0.92,
                hovertext=f"Orifice Plate | beta={beta:.3f} | d={beta * D_m * 1000:.1f} mm",
            )
        )
        traces.append(_annulus_disc_x(-0.08 * D_m, r_in, r_flange, "Upstream Orifice Flange", color="#37474f", opacity=0.75))
        traces.append(_annulus_disc_x(0.08 * D_m, r_in, r_flange, "Downstream Orifice Flange", color="#37474f", opacity=0.75))
    elif mkey == "venturi":
        r_throat = r_in * beta
        traces.append(
            _revolved_profile_x(
                [-0.6 * D_m, -0.1 * D_m, 0.1 * D_m, 0.9 * D_m],
                [r_in, r_throat, r_throat, r_in],
                name="Venturi Tube",
                color="#1565c0",
                opacity=0.78,
                hovertext=f"Classical Venturi | beta={beta:.3f}",
            )
        )
    elif mkey == "v_cone":
        traces.append(
            _revolved_profile_x(
                [-0.35 * D_m, 0.15 * D_m, 0.25 * D_m],
                [0.01 * D_m, r_in * beta, 0.01 * D_m],
                name="V-Cone",
                color="#1565c0",
                opacity=0.88,
                hovertext=f"V-Cone | beta={beta:.3f}",
            )
        )
    elif mkey == "coriolis":
        traces.append(_cylinder_x(-0.5 * D_m, 0.5 * D_m, r_out * 1.35, "Coriolis Housing", color="#1a5276", opacity=0.72))
        traces.append(_cylinder_z(0.0, 0.0, -r_out * 2.0, -r_out, r_out * 0.55, "Coriolis Loop", color="#283593", opacity=0.82))
    else:
        traces.append(
            _cylinder_x(
                -0.55 * D_m,
                0.55 * D_m,
                r_out * 1.25,
                name=f"Meter Body ({mkey})",
                color="#1565c0",
                opacity=0.75,
                hovertext=f"Meter: {mkey}",
            )
        )
        traces.append(_annulus_disc_x(-0.55 * D_m, r_in, r_flange, "Meter Inlet Flange", color="#37474f", opacity=0.75))
        traces.append(_annulus_disc_x(0.55 * D_m, r_in, r_flange, "Meter Outlet Flange", color="#37474f", opacity=0.75))

    # 6. Instruments (PT, TT, FT/dP) at exact position_m
    tag_x: list[float] = []
    tag_y: list[float] = []
    tag_z: list[float] = []
    tag_labels: list[str] = []
    tag_hover: list[str] = []

    for inst in layout["instruments"]:
        ix = float(inst["position_m"])
        itype = inst["type"]
        color = _INST_COLORS.get(itype, "#333333")
        tag = ", ".join(inst.get("tag_list") or [inst.get("auto_tag", "TX")])
        z_top = r_out + 1.3 * D_m
        # Immersion thermowell stub inside pipe for TT
        z_bottom = -0.35 * r_in if itype == "temperature" else r_in
        traces.append(
            _cylinder_z(
                ix,
                0.0,
                z_bottom,
                z_top,
                radius=max(0.045 * D_m, 0.008),
                name=tag,
                color=color,
                opacity=0.95,
                hovertext=f"{tag} ({itype}) | {inst['position_D']:+.1f}D ({ix:.3f} m) | {inst.get('standard', '')}",
            )
        )
        # Transmitter head
        traces.append(
            _cylinder_z(
                ix,
                0.0,
                z_top,
                z_top + 0.35 * D_m,
                radius=max(0.14 * D_m, 0.025),
                name=f"{tag} Head",
                color=color,
                opacity=0.98,
                hovertext=f"{tag} | {inst['position_D']:+.1f}D ({ix:.3f} m)",
            )
        )
        tag_x.append(ix)
        tag_y.append(0.0)
        tag_z.append(z_top + 0.55 * D_m)
        tag_labels.append(f"{tag} ({inst['position_D']:+.1f}D)")
        tag_hover.append(f"{tag}<br>{inst['position_D']:+.1f}D = {ix:.3f} m<br>{inst.get('standard', '')}")

    if tag_x:
        traces.append(
            go.Scatter3d(
                x=tag_x,
                y=tag_y,
                z=tag_z,
                mode="markers+text",
                text=tag_labels,
                textposition="top center",
                textfont=dict(size=10, color="#1a237e"),
                marker=dict(size=4, color="#1a237e"),
                hovertext=tag_hover,
                hoverinfo="text",
                showlegend=False,
                name="Instrument Tags",
            )
        )

    # 7. Straight-pipe dimension lines underneath the pipe
    z_dim = -r_out - 0.95 * D_m
    up_txt = _text(lang, f"Giriş: {up_D:.0f}D ({up_D * D_m:.2f} m)", f"Upstream: {up_D:.0f}D ({up_D * D_m:.2f} m)")
    down_txt = _text(lang, f"Çıkış: {down_D:.0f}D ({down_D * D_m:.2f} m)", f"Downstream: {down_D:.0f}D ({down_D * D_m:.2f} m)")
    traces.append(
        go.Scatter3d(
            x=[x0, 0.0, x1],
            y=[0.0, 0.0, 0.0],
            z=[z_dim, z_dim, z_dim],
            mode="lines+text",
            line=dict(color="#1a5276", width=4),
            text=["", "", ""],
            hoverinfo="skip",
            showlegend=False,
        )
    )
    traces.append(
        go.Scatter3d(
            x=[x0 / 2.0, x1 / 2.0],
            y=[0.0, 0.0],
            z=[z_dim - 0.25 * D_m, z_dim - 0.25 * D_m],
            mode="text",
            text=[up_txt, down_txt],
            textfont=dict(size=10, color="#1a5276"),
            hoverinfo="skip",
            showlegend=False,
        )
    )

    fig = go.Figure(data=traces)
    fig.update_layout(
        title=_text(
            lang,
            f"3D Ölçüm İstasyonu Hattı — NPS {nps} (D = {D_m * 1000:.1f} mm)",
            f"3D Metering Station Run — NPS {nps} (D = {D_m * 1000:.1f} mm)",
        ),
        height=560,
        margin=dict(l=0, r=0, t=55, b=10),
        scene=dict(
            aspectmode="data",
            xaxis_title=_text(lang, "Eksen (m)", "Axial (m)"),
            yaxis_title="Y (m)",
            zaxis_title="Z (m)",
            camera=dict(eye=dict(x=0.8, y=-1.9, z=0.9)),
            bgcolor="#f7f9fc",
        ),
        updatemenus=[
            dict(
                type="buttons",
                direction="left",
                x=0.02,
                y=0.98,
                showactive=True,
                buttons=[
                    dict(
                        label=_text(lang, "İzometrik", "Isometric"),
                        method="relayout",
                        args=[{"scene.camera": dict(eye=dict(x=0.8, y=-1.9, z=0.9))}],
                    ),
                    dict(
                        label=_text(lang, "Yandan", "Side"),
                        method="relayout",
                        args=[{"scene.camera": dict(eye=dict(x=0.0, y=-2.4, z=0.05))}],
                    ),
                    dict(
                        label=_text(lang, "Üstten", "Top"),
                        method="relayout",
                        args=[{"scene.camera": dict(eye=dict(x=0.0, y=-0.01, z=2.5))}],
                    ),
                ],
            )
        ],
    )
    return fig


def scene_to_html_bytes(fig: go.Figure) -> bytes:
    """Export the 3D scene as a standalone interactive HTML document."""
    return fig.to_html(include_plotlyjs="cdn", full_html=True).encode("utf-8")
