# Implementation Plan: Streamlit Performance & Caching Optimization

This plan details the vertical implementation steps to optimize the Streamlit reactive lifecycle, in-memory caching, and data access layers without modifying physical calculation formulas.

---

## Architecture & Dependency Flow

```
[Phase 1: Cache Hygiene & Static JSON LRU]
                   │
                   ▼
[Phase 2: Thermodynamic Property Memoization]
                   │
                   ▼
[Phase 3: Streamlit Dynamic Page Loader & Component Caching]
                   │
                   ▼
[Phase 4: Verification, Benchmarking & SDLC Quality Gates]
```

---

## Phase 1: Cache Hygiene & Static JSON LRU Caching
**Assigned Sub-Agent:** `backend-infra`
- **Task 1.1**: Clean up `streamlit_app/config.py` by removing top-level `st.cache_data.clear()`.
- **Task 1.2**: Implement `@functools.lru_cache(maxsize=32)` on static knowledge database loaders:
  - `metering_designer/core/scoring_engine.py` (`load_scoring_criteria`)
  - `metering_designer/meters/specs.py` (`load_meter_specs`)
  - `metering_designer/fluids/data.py` (`load_gas_components`)
  - `metering_designer/piping/wall_thickness.py` (`get_asme_b165_rating`, `get_b313_allowable_stress`)
  - `metering_designer/inspection/builder.py` (`load_inspection_database`)

---

## Phase 2: Thermodynamic Property Memoization
**Assigned Sub-Agent:** `backend-infra` (reviewed by `meter-sizing`)
- **Task 2.1**: Implement hashable parameter wrapper for `calc_gas_properties` in `metering_designer/fluids/gas.py` using `tuple(sorted(composition.items()))`.
- **Task 2.2**: Ensure returned property dictionaries are defensive copies to prevent in-place mutation side effects.
- **Task 2.3**: Verify exact equivalence with existing tests (`tests/test_fallback_chain.py`, `tests/test_calc_scenarios.py`).

---

## Phase 3: Streamlit Dynamic Page Loader & Component Caching
**Assigned Sub-Agent:** `ui-frontend`
- **Task 3.1**: Cache compiled module specs in `streamlit_app/app.py` to avoid repeated disk reads on each user click.
- **Task 3.2**: Add `@st.cache_data` to `streamlit_app/components/radar_chart.py` for Plotly figure generation.
- **Task 3.3**: Ensure safe cache clearing via the reset button (`🔄 Sıfırla`) in the sidebar.

---

## Phase 4: Verification, Benchmarking & Quality Gates
**Assigned Personas:** `test-engineer`, `code-reviewer`, `security-auditor`, `web-performance-auditor`
- **Task 4.1**: Create `tests/test_ui_performance.py` testing LRU cache hit ratios and data immutability.
- **Task 4.2**: Run full pytest regression suite (420+ tests).
- **Task 4.3**: Execute `/review` (5-axis Staff Engineer code review).
- **Task 4.4**: Execute `/ship` (Parallel fan-out: code review + security pass + QA coverage -> Go/No-Go).
