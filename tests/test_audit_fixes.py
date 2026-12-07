"""Regression tests for the Dec-2026 deep audit fixes (calc engines, safety, inspection, UI)."""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from metering_designer.core import backends
from metering_designer.fluids.gas import (
    calc_gas_properties, calc_ideal_cp, calc_ideal_cv, calc_kappa,
    compute_isentropic_kappa,
)
from metering_designer.meters.orifice import _discharge_coefficient_rhg, calc_beta_ratio


# ── Orifice discharge coefficient vs independent ISO 5167-2 implementation ──

@pytest.mark.parametrize("our_tap,ref_tap", [("corner", "corner"), ("flange", "flange"), ("D_D", "D")])
@pytest.mark.parametrize("beta", [0.2, 0.4, 0.6, 0.75])
@pytest.mark.parametrize("Re", [1e4, 5e4, 2e5, 1e6, 5e6])
def test_orifice_cd_matches_reader_harris_gallagher(our_tap, ref_tap, beta, Re):
    ref_mod = pytest.importorskip("fluids.flow_meter")
    D, mu, rho = 0.2027, 1.2e-5, 30.0
    m = Re * math.pi * D * mu / 4  # Re_D = 4m/(pi D mu)
    ref = ref_mod.C_Reader_Harris_Gallagher(D=D, Do=beta * D, rho=rho, mu=mu, m=m, taps=ref_tap)
    ours = _discharge_coefficient_rhg(beta, Re, D * 1000, our_tap)
    assert ours == pytest.approx(ref, rel=5e-4)


def test_orifice_rejects_invalid_inputs():
    ok = dict(qm_kg_s=5.0, D_mm=200.0, rho_kg_m3=30.0, mu_Pa_s=1.2e-5, p1_Pa=4.1e6)
    assert calc_beta_ratio(**ok)["beta"] > 0
    for bad in ({"rho_kg_m3": 0.0}, {"rho_kg_m3": float("nan")}, {"qm_kg_s": 0.0},
                {"D_mm": -1.0}, {"mu_Pa_s": 0.0}):
        with pytest.raises(ValueError):
            calc_beta_ratio(**{**ok, **bad})


# ── Gas thermodynamics ──

def test_ideal_gas_cp_and_kappa_physical():
    cp_ch4 = calc_ideal_cp({"C1": 1.0}, 288.15)
    assert 34.5 < cp_ch4 < 36.5                      # real ≈ 35.4 J/mol·K
    assert 1.28 < calc_kappa(cp_ch4, calc_ideal_cv(cp_ch4)) < 1.33
    assert 28.5 < calc_ideal_cp({"N2": 1.0}, 288.15) < 29.7
    k = compute_isentropic_kappa({"C1": .90, "C2": .05, "C3": .02, "N2": .02, "CO2": .01}, 40)
    assert 1.2 < k < 1.35


def test_standard_density_is_real_gas():
    comp = {"C1": 0.90, "C2": 0.04, "C3": 0.015, "N2": 0.02, "CO2": 0.025}
    props = calc_gas_properties(comp, 45.0, 40.0)
    ideal = 101325 * props["M_mix"] / (1000 * 8.314462618 * 288.15)
    # Real gas at 15 °C / 1 atm is slightly denser than ideal (Z_std ≈ 0.997-0.999)
    assert 1.0005 < props["rho_std_kg_m3"] / ideal < 1.01


def test_backend_failure_is_not_cached_and_not_masked(monkeypatch):
    failed = {"Z": 1.0, "density_kg_m3": 0.0, "density_kmol_m3": 0.0, "M_mix": 20.0,
              "backend": "None (all backends failed)", "backend_layer": 5, "errors": ["boom"]}
    monkeypatch.setattr(backends, "_calc_z_factor_impl", lambda *a, **k: dict(failed))
    backends._calc_z_factor_cached.cache_clear()
    from metering_designer.fluids import gas
    gas._calc_gas_properties_cached.cache_clear()

    comp = {"C1": 0.95, "N2": 0.05}
    assert backends.calc_z_factor(40.0, 20.0, comp)["backend_layer"] == 5
    assert backends._calc_z_factor_cached.cache_info().currsize == 0   # failure not memoized
    assert "error" in gas.calc_gas_properties(comp, 40.0, 20.0)         # not silently Z=1/rho=0
    assert gas._calc_gas_properties_cached.cache_info().currsize == 0


# ── Inspection builder ──

def test_perforated_plate_conditioner_is_not_dropped():
    from metering_designer.inspection.builder import build_inspection_checklist
    rep = build_inspection_checklist("orifice", "perforated_plate")
    assert any("Perfore" in c.component_name for c in rep.components)


def test_inspection_builder_rejects_bad_inputs():
    from metering_designer.inspection.builder import build_inspection_checklist
    with pytest.raises(ValueError):
        build_inspection_checklist("orifice", "no_such_conditioner")
    with pytest.raises(ValueError):
        build_inspection_checklist("orifice", None, beta=1.5)
    with pytest.raises(ValueError):
        build_inspection_checklist("orifice", None, D_mm=0)


# ── UI smoke: every page renders without exceptions ──

def test_all_pages_render_without_exception():
    testing = pytest.importorskip("streamlit.testing.v1")
    at = testing.AppTest.from_file(
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "streamlit_app", "app.py"),
        default_timeout=90)
    at.session_state["process"] = {
        "fluid_type": "doğal_gaz", "nps": 8, "od_mm": 219.1, "oper_p_bar": 40.0,
        "design_p_bar": 50.0, "oper_t_c": 40.0, "design_t_c": 60.0, "qmin": 5000,
        "qnormal": 10000, "qmax": 30000,
        "composition": {"C1": 90.0, "C2": 5.0, "C3": 2.0, "N2": 2.0, "CO2": 1.0}}
    at.session_state["project"] = {"name": "t"}
    for page in ("project", "process", "requirements", "weights", "results",
                 "engineering", "report", "inspection"):
        at.session_state["page"] = page
        at.run()
        assert not at.exception, f"{page}: {[e.value[:200] for e in at.exception]}"


def test_results_invalidate_when_inputs_change():
    testing = pytest.importorskip("streamlit.testing.v1")
    at = testing.AppTest.from_file(
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "streamlit_app", "app.py"),
        default_timeout=90)
    proc = {"fluid_type": "doğal_gaz", "nps": 8, "od_mm": 219.1, "oper_p_bar": 40.0,
            "design_p_bar": 50.0, "oper_t_c": 40.0, "design_t_c": 60.0, "qmin": 5000,
            "qnormal": 10000, "qmax": 30000,
            "composition": {"C1": 90.0, "C2": 5.0, "C3": 2.0, "N2": 2.0, "CO2": 1.0}}
    at.session_state["process"] = proc
    at.session_state["project"] = {"name": "t"}
    at.session_state["page"] = "results"
    at.run()
    first = at.session_state["results"]
    assert first
    at.session_state["process"] = {**proc, "qmax": 60000}
    at.run()
    second = at.session_state["results"]
    assert second is not first       # recomputed, not stale
