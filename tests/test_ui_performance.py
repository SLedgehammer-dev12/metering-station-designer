"""
Unit and integration tests for UI performance and reactive caching optimizations.
Verifies memoization hit rates, static knowledge caching, defensive copying, and cache hygiene.
"""

import sys
import os
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from metering_designer.core.backends import calc_z_factor, calc_heating_value, _calc_z_factor_cached, _calc_heating_value_cached
from metering_designer.fluids.gas import calc_gas_properties, _calc_gas_properties_cached
from metering_designer.meters.specs import load_meter_specs
from metering_designer.core.scoring_engine import load_json
from metering_designer.piping.wall_thickness import load_stress_data
from metering_designer.conditioners.scoring import load_conditioner_data


def test_backends_z_factor_memoization():
    _calc_z_factor_cached.cache_clear()
    comp = {"C1": 0.92, "C2": 0.05, "CO2": 0.02, "N2": 0.01}
    
    # First call - cache miss
    res1 = calc_z_factor(50.0, 30.0, comp)
    info1 = _calc_z_factor_cached.cache_info()
    assert info1.misses >= 1
    initial_hits = info1.hits

    # Second call with identical values - cache hit
    res2 = calc_z_factor(50.0, 30.0, comp)
    info2 = _calc_z_factor_cached.cache_info()
    assert info2.hits == initial_hits + 1
    assert res1["Z"] == res2["Z"]

    # Mutation test: mutating res2 should NOT mutate the cached value
    res2["Z"] = 999.0
    res3 = calc_z_factor(50.0, 30.0, comp)
    assert res3["Z"] == res1["Z"]
    assert res3["Z"] != 999.0


def test_backends_heating_value_memoization():
    _calc_heating_value_cached.cache_clear()
    comp = {"C1": 0.90, "C2": 0.06, "C3": 0.02, "N2": 0.02}

    res1 = calc_heating_value(comp)
    info1 = _calc_heating_value_cached.cache_info()
    initial_hits = info1.hits

    res2 = calc_heating_value(comp)
    info2 = _calc_heating_value_cached.cache_info()
    assert info2.hits == initial_hits + 1
    assert res1["gross_CV_MJ_m3"] == res2["gross_CV_MJ_m3"]


def test_gas_properties_memoization():
    _calc_gas_properties_cached.cache_clear()
    comp = {"C1": 0.90, "C2": 0.04, "C3": 0.015, "N2": 0.02, "CO2": 0.025}

    # First call
    res1 = calc_gas_properties(comp, 45.0, 40.0)
    info1 = _calc_gas_properties_cached.cache_info()
    initial_hits = info1.hits

    # Second call - should hit cache
    res2 = calc_gas_properties(comp, 45.0, 40.0)
    info2 = _calc_gas_properties_cached.cache_info()
    assert info2.hits == initial_hits + 1
    assert res1["rho_oper_kg_m3"] == res2["rho_oper_kg_m3"]

    # Defensive copy of nested composition dictionary
    res2["composition"]["C1"] = 0.0
    res3 = calc_gas_properties(comp, 45.0, 40.0)
    assert res3["composition"]["C1"] > 0


def test_static_knowledge_lru_caches():
    # Meter specs
    specs1 = load_meter_specs()
    info_specs1 = load_meter_specs.cache_info()
    specs2 = load_meter_specs()
    info_specs2 = load_meter_specs.cache_info()
    assert info_specs2.hits > info_specs1.hits
    assert specs1 == specs2

    # Scoring engine JSON loader
    json1 = load_json("meter_scoring.json")
    info_json1 = load_json.cache_info()
    json2 = load_json("meter_scoring.json")
    info_json2 = load_json.cache_info()
    assert info_json2.hits > info_json1.hits
    assert json1 == json2

    # Piping stress data
    stress1 = load_stress_data()
    info_stress1 = load_stress_data.cache_info()
    stress2 = load_stress_data()
    info_stress2 = load_stress_data.cache_info()
    assert info_stress2.hits > info_stress1.hits
    assert stress1 == stress2

    # Conditioner data
    cond1 = load_conditioner_data()
    info_cond1 = load_conditioner_data.cache_info()
    cond2 = load_conditioner_data()
    info_cond2 = load_conditioner_data.cache_info()
    assert info_cond2.hits > info_cond1.hits
    assert cond1 == cond2


def test_app_page_spec_caching():
    from streamlit_app.app import _run_page, _PAGE_SPECS, _PAGE_DIR, PAGE_FILES
    
    page_file = os.path.join(_PAGE_DIR, PAGE_FILES["project"])
    assert os.path.exists(page_file)
    
    # Pre-populate or run page lookup
    if "project" in _PAGE_SPECS:
        del _PAGE_SPECS["project"]
        
    _run_page("project", page_file)
    assert "project" in _PAGE_SPECS
    first_spec = _PAGE_SPECS["project"]
    
    # Second run should reuse the exact same spec instance
    _run_page("project", page_file)
    assert _PAGE_SPECS["project"] is first_spec


def test_config_import_does_not_bust_streamlit_cache():
    import streamlit as st
    import importlib
    import streamlit_app.config
    
    with patch.object(st.cache_data, "clear") as mock_clear:
        importlib.reload(streamlit_app.config)
        mock_clear.assert_not_called()


def test_backends_z_factor_miss_on_parameter_change():
    """Verify that changing physical parameters registers as a cache miss."""
    _calc_z_factor_cached.cache_clear()
    comp1 = {"C1": 0.95, "N2": 0.05}
    comp2 = {"C1": 0.90, "N2": 0.10}

    # Baseline call
    calc_z_factor(50.0, 30.0, comp1)
    misses_after_1 = _calc_z_factor_cached.cache_info().misses

    # Different pressure -> cache miss
    calc_z_factor(60.0, 30.0, comp1)
    misses_after_2 = _calc_z_factor_cached.cache_info().misses
    assert misses_after_2 == misses_after_1 + 1

    # Different temperature -> cache miss
    calc_z_factor(60.0, 40.0, comp1)
    misses_after_3 = _calc_z_factor_cached.cache_info().misses
    assert misses_after_3 == misses_after_2 + 1

    # Different composition -> cache miss
    calc_z_factor(60.0, 40.0, comp2)
    misses_after_4 = _calc_z_factor_cached.cache_info().misses
    assert misses_after_4 == misses_after_3 + 1


def test_backends_rounding_key_stability():
    """Verify that floating point jitter below rounding threshold reuses cached entry."""
    _calc_z_factor_cached.cache_clear()
    comp = {"C1": 0.95, "N2": 0.05}

    calc_z_factor(50.00001, 30.0001, comp)
    hits_before = _calc_z_factor_cached.cache_info().hits

    # Jitter within 4 decimal places for P and 3 for T
    calc_z_factor(50.00004, 30.0004, comp)
    hits_after = _calc_z_factor_cached.cache_info().hits
    assert hits_after == hits_before + 1


def test_empty_and_zero_composition_resilience():
    """Verify cached wrappers gracefully handle empty and zero-fraction compositions."""
    empty_res = calc_gas_properties({}, 50.0, 30.0)
    assert "error" in empty_res

    zero_comp = {"C1": 0.0, "N2": 0.0}
    zero_res = calc_gas_properties(zero_comp, 50.0, 30.0)
    assert "error" in zero_res

    z_empty = calc_z_factor(50.0, 30.0, {})
    assert "Z" in z_empty

    cv_empty = calc_heating_value({})
    assert cv_empty["gross_CV_MJ_m3"] == 0


def test_inspection_builder_json_caching():
    """Verify inspection builder static JSON reader memoization."""
    from metering_designer.inspection.builder import _load_json
    _load_json.cache_clear()

    d1 = _load_json("inspection_orifice.json")
    info1 = _load_json.cache_info()
    d2 = _load_json("inspection_orifice.json")
    info2 = _load_json.cache_info()

    assert info2.hits == info1.hits + 1
    assert d1 == d2


def test_radar_chart_figure_caching():
    """Verify Plotly radar chart figure generation from tuple series."""
    from streamlit_app.components.radar_chart import _build_radar_figure
    import plotly.graph_objects as go

    series = (("Ultrasonic (88.5)", (8.0, 9.0, 7.5, 8.5, 9.0, 8.0)),)
    categories = ("Accuracy", "Rangeability", "Pressure Loss", "OPEX", "CAPEX", "Compliance")

    fig1 = _build_radar_figure(series, categories)
    assert isinstance(fig1, go.Figure)
    assert len(fig1.data) == 1

