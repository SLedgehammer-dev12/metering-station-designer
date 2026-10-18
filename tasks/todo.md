# Task Checklist: Streamlit Performance & Caching Optimization

- [x] **Task 1.1**: Remove unconditional `st.cache_data.clear()` from `streamlit_app/config.py`.
- [x] **Task 1.2**: Add `@functools.lru_cache` to `metering_designer` static JSON knowledge loaders (`scoring_engine.py`, `specs.py`, `data.py`, `wall_thickness.py`, `builder.py`).
- [x] **Task 2.1**: Implement memoized gas property calculation with tuple-hashed composition in `metering_designer/fluids/gas.py`.
- [x] **Task 3.1**: Optimize dynamic page execution in `streamlit_app/app.py` with compiled module caching.
- [x] **Task 3.2**: Add caching to `streamlit_app/components/radar_chart.py` for Plotly chart rendering.
- [x] **Task 4.1**: Write and run `tests/test_ui_performance.py` verifying cache functionality, hit rates, and zero regression.
- [x] **Task 4.2**: Run full regression test suite (420+ tests).
- [x] **Task 4.3**: Execute `/review` and `/ship` quality gates.
