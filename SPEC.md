# SPEC: Streamlit Reactive Performance & Caching Optimization

## 1. Objective & Vision
Optimize the performance, reactive execution cycle, and memory efficiency of the **Metering Station Designer** Streamlit application (`streamlit_app/`) and core data access layers (`metering_designer/`). 

The goal is to eliminate unnecessary disk I/O, memoize expensive thermodynamic computations (pyaga8/GERG-2008, AGA 8, CoolProp, DAK), remove cache-busting side effects, and optimize page module execution without modifying physical calculation formulas or engineering outputs.

---

## 2. Assumptions & Constraints
1. **Zero Physics Drift**: Thermodynamic calculations (AGA 8, DAK, CoolProp), ASME stress ratings, and ISO 5167 beta/Cd equations must produce bit-for-bit identical results.
2. **Framework Compatibility**: The application runs both in standard Python 3.10+ environments (`streamlit run streamlit_app/app.py`) and as a frozen desktop executable (`launcher.py` with PyInstaller on macOS and Windows).
3. **Streamlit Lifecycle**: Streamlit executes scripts top-to-bottom on each user interaction; state preservation relies on `st.session_state`, and memoization uses `@st.cache_data` (for data/calculations) or `functools.lru_cache` (for non-Streamlit Python core).
4. **Offline & Air-Gapped**: Caching must work completely offline without external network or remote cache services.

---

## 3. Capability Map & Scope

| Module ID | Focus Area | Key Actions |
|---|---|---|
| `cache-fix` | Cache Hygiene & Invalidation | Remove unconditional `st.cache_data.clear()` from `config.py`; configure sensible TTLs. |
| `data-cache` | Knowledge Database Memoization | Introduce in-memory LRU caching (`@functools.lru_cache`) for all static JSON readers (`meter_specs`, `asme_ratings`, `gas_components`, `inspection_*.json`). |
| `thermo-cache` | Thermodynamic Computation Caching | Memoize Z-factor and gas property calculations based on immutable inputs `(P_bar, T_C, composition_tuple)`. |
| `page-routing` | Dynamic Page Loader Optimization | Cache loaded module specs in `app.py` or avoid redundant filesystem lookups for known page files. |
| `ui-components` | Visual Component Rendering | Memoize Plotly radar chart and score table formatting when inputs have not changed. |

---

## 4. Detailed Requirements & Technical Design

### Requirement 1: Remove Cache Busting in `config.py`
- **Current state**: `streamlit_app/config.py` calls `st.cache_data.clear()` unconditionally upon import.
- **Problem**: Whenever any page imports `config.py`, Streamlit's entire data cache is destroyed.
- **Specification**: Remove `st.cache_data.clear()`. Provide an explicit manual cache clear button only in the Sidebar under "Sıfırla" or advanced settings if needed.

### Requirement 2: In-Memory JSON Knowledge Caching
- **Current state**: `load_meter_specs()`, `load_scoring_criteria()`, `get_asme_b165_rating()`, `calc_min_wall_thickness()`, and `load_inspection_database()` read JSON files from disk on every invocation.
- **Problem**: Hundreds of redundant disk reads during a single user session or parameter adjustment.
- **Specification**:
  - Add `@functools.lru_cache(maxsize=32)` to all static JSON loaders in `metering_designer/core/`, `metering_designer/piping/`, `metering_designer/fluids/`, `metering_designer/inspection/`, and `metering_designer/meters/specs.py`.
  - Ensure dictionary return values are either copied or treated as read-only to avoid mutation bugs.

### Requirement 3: Thermodynamic Function Memoization
- **Current state**: `calc_gas_properties()` and backend Z-factor evaluations (`pyaga8`, `CoolProp`, `DAK`) run repeatedly even when pressure, temperature, and gas composition are identical.
- **Specification**:
  - Implement caching for `calc_density` and `calc_gas_properties` when called with identical parameters.
  - Convert dict composition to a sorted tuple of items `tuple(sorted(comp.items()))` for hashing.

### Requirement 4: Page Module Execution Streamlining
- **Current state**: `streamlit_app/app.py` resolves and executes page scripts via `importlib.util.spec_from_file_location` on every rerun.
- **Specification**:
  - Keep a module spec cache dictionary in `app.py` so specs are created once per session rather than recreated from disk on every interaction.

### Requirement 5: Plotly Radar Chart Rendering Caching
- **Current state**: `render_radar_chart(results)` regenerates Plotly figure objects on every rerun.
- **Specification**:
  - Cache figure generation or guard with `@st.cache_data` keyed by meter scores.

---

## 5. Verification & Testing Strategy
1. **Regression Testing**: All 420+ existing unit and scenario tests (`pytest tests/`) must pass without errors.
2. **Performance Benchmark**: Measure execution time of:
   - 1,000 JSON database lookups before vs after caching.
   - 100 repeated gas property evaluations at identical `(P, T, composition)`.
3. **Integration Test Suite**: Add `tests/test_ui_performance.py` verifying that cache decorators function correctly, cache hits occur, and mutating returned data does not corrupt global knowledge.
4. **Review Gates**:
   - `web-performance-auditor`: Audit Streamlit reactive loop and component caching.
   - `code-reviewer`: Verify 5 axes (correctness, readability, architecture, security, performance).
   - `security-auditor`: Verify that caching does not create cross-session state leakage.

---

## 6. Boundaries (What to do, ask first, never do)

### Always Do:
- Use standard library `functools.lru_cache` in the core engine so it remains usable outside Streamlit (CLI, tests, desktop).
- Use `@st.cache_data` strictly in `streamlit_app/` components where Streamlit context is guaranteed.
- Ensure all tests pass with zero precision loss.

### Ask First:
- If a cache invalidation strategy requires adding external dependencies (e.g. Redis/diskcache) → Rejected: stick to stdlib + Streamlit native.

### Never Do:
- Never alter thermodynamic calculation constants ($R$, critical temperatures/pressures) or ISO 5167 formulas.
- Never use mutable default arguments or shared mutable global state in cached functions.
