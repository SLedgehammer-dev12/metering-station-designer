"""Tests for P1 standard-verified fixes (ASME, ISO 5167-2, uncertainty, backends, reports)
and P2 schematic / interactive 3D view."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest


# ── Step 1: ASME B16.5-2020 Flange Ratings & Piping Wall Thickness ──

def test_asme_b165_2020_exact_ratings():
    from metering_designer.piping.wall_thickness import (
        calc_flange_min_class, load_ratings_data, _interpolate_stress,
    )
    ratings = load_ratings_data()["material_groups"]
    assert ratings["ss_316"]["group"] == "2-2.2"
    assert _interpolate_stress(ratings["carbon_steel"]["ratings"]["class_300"], 538.0) == pytest.approx(5.9)
    assert _interpolate_stress(ratings["carbon_steel"]["ratings"]["class_150"], 100.0) == pytest.approx(17.7)
    assert _interpolate_stress(ratings["ss_316"]["ratings"]["class_150"], 100.0) == pytest.approx(16.2)

    # Ambient plateau extends to 38 C: 17.5 bar @ 38 C fits Class 150 CS (19.6 bar)
    assert calc_flange_min_class(17.5, 38.0, "carbon_steel")["flange_class"] == 150
    # Out-of-range temperatures rejected instead of silently clamped
    assert "error" in calc_flange_min_class(10.0, -40.0, "carbon_steel")
    assert "error" in calc_flange_min_class(1.0, 600.0, "carbon_steel")


def test_wall_thickness_standards_and_validation():
    from metering_designer.piping.wall_thickness import (
        calc_min_wall_thickness, _parse_temp_key, flange_group_for_material,
    )
    assert _parse_temp_key("ambient") == 38.0
    assert _parse_temp_key("-29_to_40") == 40.0

    # B31.4 uses 0.72 * SMYS * E directly
    res_314 = calc_min_wall_thickness(50.0, 40.0, 219.1, "A106_GrB", corrosion_mm=0.0, mill_tolerance_pct=0.0, standard="B31.4")
    expected_tm_314 = (50.0 * 0.1) * 219.1 / (2 * 0.72 * 241.0 * 1.0)
    assert res_314["t_min_pressure_mm"] == pytest.approx(expected_tm_314, abs=0.01)

    # B31.8 unknown location class and unknown standard rejected
    assert "error" in calc_min_wall_thickness(50.0, 40.0, 219.1, "A106_GrB", standard="B31.8", location_class="99")
    assert "error" in calc_min_wall_thickness(50.0, 40.0, 219.1, "A106_GrB", standard="INVALID")

    # High-temperature Y factor for austenitic SS (TP304 at 650 C has Y=0.7)
    res_hot = calc_min_wall_thickness(20.0, 650.0, 219.1, "A312_TP304", corrosion_mm=0.0, mill_tolerance_pct=0.0)
    assert "error" not in res_hot
    assert res_hot["allowable_stress_MPa"] == pytest.approx(25.0)
    expected_tm_hot = (2.0 * 219.1) / (2 * (25.0 + 2.0 * 0.7))
    assert res_hot["t_min_pressure_mm"] == pytest.approx(expected_tm_hot, abs=0.01)

    # Flange group mapping
    assert flange_group_for_material("A106_GrB") == "carbon_steel"
    assert flange_group_for_material("A312_TP304") == "ss_304"
    assert flange_group_for_material("A312_TP316") == "ss_316"


# ── Step 2: ISO 5167-2:2022 Inspection Tolerances & Uncertainty ──

def test_iso5167_orifice_inspection_tolerances_and_fail_status():
    from metering_designer.inspection.builder import build_inspection_checklist

    rep_lo = build_inspection_checklist("orifice", None, nps=8, beta=0.2, D_mm=200.0)
    rep_hi = build_inspection_checklist("orifice", None, nps=8, beta=0.75, D_mm=200.0)

    orifice_lo = rep_lo.components[0]
    params_lo = {p.key: p for p in orifice_lo.parameters}
    # E_thickness: e <= E <= 0.05D (10.0 mm for D=200)
    assert params_lo["E_thickness"].points[0].tol_upper == pytest.approx(10.0)
    # Ra_upstream < 10^-4 * d (for D=200, beta=0.2 => d=40 mm => 4.0 um)
    assert params_lo["Ra_upstream"].points[0].tol_upper == pytest.approx(4.0)
    # Flatness slope < 0.5%
    assert params_lo["flatness"].unit == "%"
    assert params_lo["flatness"].points[0].tol_upper == pytest.approx(0.5)

    # Beta-dependent upstream straight length from ISO 5167-2:2022 Table 3 Col 2A
    tube_lo = {p.key: p for p in rep_lo.components[1].parameters}
    tube_hi = {p.key: p for p in rep_hi.components[1].parameters}
    assert tube_hi["upstream_length"].points[0].tol_lower > tube_lo["upstream_length"].points[0].tol_lower

    # CRITICAL failure takes precedence over PENDING points in component_status
    params_lo["e_edge_thickness"].points[0].measured = 0.05  # FAIL (< 0.005 * 200 = 1.0)
    assert orifice_lo.component_status == "FAIL"


def test_uncertainty_impact_and_budget():
    from metering_designer.inspection.builder import build_inspection_checklist, evaluate_report
    from metering_designer.inspection.uncertainty_impact import compute_geometric_uncertainty
    from metering_designer.metrology.uncertainty import (
        calc_uncertainty_budget, calc_uncertainty_budget_detailed,
    )

    rep = build_inspection_checklist("orifice", None, nps=8, beta=0.6, D_mm=200.0)
    d_param = next(p for p in rep.components[0].parameters if p.key == "d_diameter")
    # Uniform 1% deviation across all 4 bore points -> RMS deviation is 1%,
    # multiplied by c_d = 2/(1 - 0.6^4) = 2.29779...
    for pt in d_param.points:
        pt.measured = pt.nominal * 1.01
    evaluate_report(rep)
    geo = compute_geometric_uncertainty(rep)
    expected_cd = 2.0 / (1.0 - 0.6 ** 4)
    assert geo == pytest.approx(expected_cd * 1.0, rel=1e-3)

    # Uncertainty aliases & unknown rejection
    assert calc_uncertainty_budget("classical_venturi")["combined_standard_uncertainty_pct"] > 0
    assert calc_uncertainty_budget("pd_meter")["combined_standard_uncertainty_pct"] > 0
    with pytest.raises(ValueError):
        calc_uncertainty_budget("no_such_meter_xyz")
    with pytest.raises(ValueError):
        calc_uncertainty_budget_detailed("orifice", geometric_contribution_pct=-0.1)


# ── Step 3: Backends, PDF & Excel Hardening ──

def test_backends_pyaga8_and_coolprop_fixes():
    from metering_designer.core import backends

    if backends.HAS_PYAGA8:
        import pyaga8
        comp_split = backends._make_pyaga8_comp({"C1": 0.90, "C6": 0.03, "C6plus": 0.02, "N2": 0.05})
        comp_merged = backends._make_pyaga8_comp({"C1": 0.90, "C6": 0.05, "N2": 0.05})
        d1, d2 = pyaga8.Detail(), pyaga8.Detail()
        d1.set_composition(comp_split); d1.pressure = 4000; d1.temperature = 300; d1.calc_density()
        d2.set_composition(comp_merged); d2.pressure = 4000; d2.temperature = 300; d2.calc_density()
        assert d1.z == pytest.approx(d2.z, rel=1e-9)

    if backends.HAS_COOLPROP:
        # C6plus is absent from CP_FLUID_NAMES; CoolProp still computes valid Z after renormalization
        Z, d_kmol, M, label = backends._z_coolprop(40e5, 300.0, {"C1": 0.95, "N2": 0.03, "C6plus": 0.02})
        assert 0.5 < Z < 1.2


def test_pdf_html_escaping_and_url_fetcher():
    from metering_designer.report.pdf_report import (
        build_pdf_html, _safe_url_fetcher, _make_safe_url_fetcher, HAS_WEASYPRINT,
    )

    html = build_pdf_html({
        "meter_type": "<script>alert(1)</script>",
        "standard_ref": "ISO 5167-2",
        "uncertainty_components": [{"name": "<b>bad</b>", "value_pct": None, "type": "B", "distribution": "normal"}],
        "notes": ["<img src='file:///etc/passwd'>"],
    }, lang="en")
    assert "<script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "<img src='file:///etc/passwd'>" not in html
    assert "&lt;img src=&#x27;file:///etc/passwd&#x27;&gt;" in html

    with pytest.raises(ValueError):
        _safe_url_fetcher("file:///etc/passwd")
    with pytest.raises(ValueError):
        _safe_url_fetcher("http://example.com/evil.png")

    if HAS_WEASYPRINT:
        import weasyprint
        fetcher = _make_safe_url_fetcher()
        if hasattr(weasyprint, "URLFetcher") or hasattr(getattr(weasyprint, "urls", None), "URLFetcher"):
            assert fetcher._allowed_protocols == {"data"}
        else:
            assert callable(fetcher)


def test_excel_standards_and_english_localization():
    from openpyxl import load_workbook
    from metering_designer.report.excel_report import generate_excel_report, HAS_OPENPYXL
    from tests.test_excel_report import _build_mock_scored_meters, _build_mock_selected_meter

    if not HAS_OPENPYXL:
        pytest.skip("openpyxl not installed")

    buf = generate_excel_report(
        {"name": "P", "location": "L", "date": "2026-01-01", "tag": "T"},
        {"fluid_type": "gas"},
        {"h2s": False},
        _build_mock_scored_meters(),
        _build_mock_selected_meter(),
        {},  # empty engineering -> standards must NOT claim ✓
        lang="en",
    )
    wb = load_workbook(buf)
    assert "Summary" in wb.sheetnames
    std_ws = wb["Standards"]
    statuses = [std_ws.cell(row=r, column=2).value for r in range(4, 12)]
    assert all(s == "—" for s in statuses)


# ── Step 4 & 5: 2D Schematic, Layout & 3D Scene ──

def test_layout_and_schematic_geometry_fixes():
    from metering_designer.instruments.layout import compute_instrument_layout
    from metering_designer.instruments.schematic import render_schematic, render_schematic_svg_bytes
    from metering_designer.piping import pipe_id_mm

    layout = compute_instrument_layout("orifice", nps=8, conditioner_key="zanker")
    assert layout["D_m"] == round(pipe_id_mm(8, schedule="40") / 1000.0, 4)

    pts = [i for i in layout["instruments"] if i["type"] == "pressure"]
    assert all(p["position_D"] < 0 for p in pts)
    assert any(p["position_D"] == -1.0 for p in pts)
    assert any(p["position_D"] == -3.0 for p in pts)

    # upstream_required_diameters=0 must not be coerced to 18
    fig = render_schematic("coriolis", nps=8, straight_pipe={"upstream_required_diameters": 0, "downstream_required_diameters": 0})
    xlim = fig.axes[0].get_xlim()
    assert abs(xlim[1] - xlim[0]) < 10.0

    svg = render_schematic_svg_bytes("orifice", nps=8, conditioner_key="perforated_plate", lang="en")
    assert b"<svg" in svg


def test_scene3d_builds_for_all_meters_and_matches_layout():
    import plotly.graph_objects as go
    from metering_designer.instruments.layout import compute_instrument_layout
    from metering_designer.instruments.scene3d import build_station_3d_scene, scene_to_html_bytes

    for m in ("orifice", "venturi", "v_cone", "ultrasonic", "turbine", "coriolis", "vortex", "positive_displacement"):
        fig = build_station_3d_scene(m, nps=8, wall_mm=8.18, conditioner_key="zanker" if m == "orifice" else None, lang="en")
        assert isinstance(fig, go.Figure)
        assert fig.layout.scene.aspectmode == "data"

    # Instrument tag x-coordinates match compute_instrument_layout position_m
    fig_orif = build_station_3d_scene("orifice", nps=8, meter_details={"beta": 0.55}, lang="tr")
    layout = compute_instrument_layout("orifice", nps=8)
    tag_trace = next(t for t in fig_orif.data if getattr(t, "name", "") == "Instrument Tags")
    expected_xs = [inst["position_m"] for inst in layout["instruments"]]
    assert list(tag_trace.x) == pytest.approx(expected_xs)

    html_bytes = scene_to_html_bytes(fig_orif)
    assert b"plotly" in html_bytes.lower()


def test_page_06_engineering_2d_and_3d_tabs():
    testing = pytest.importorskip("streamlit.testing.v1")
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    at = testing.AppTest.from_file(os.path.join(root, "streamlit_app", "app.py"), default_timeout=90)
    at.session_state["process"] = {
        "fluid_type": "doğal_gaz", "nps": 8, "od_mm": 219.1, "oper_p_bar": 40.0,
        "design_p_bar": 50.0, "oper_t_c": 40.0, "design_t_c": 60.0, "qmin": 5000,
        "qnormal": 10000, "qmax": 30000,
        "composition": {"C1": 90.0, "C2": 5.0, "C3": 2.0, "N2": 2.0, "CO2": 1.0},
    }
    at.session_state["project"] = {"name": "t"}
    at.session_state["page"] = "results"
    at.run()
    at.session_state["selected_meter"] = at.session_state["results"][0]
    at.session_state["page"] = "engineering"
    at.run()
    assert not at.exception
    assert len(at.tabs) == 2
