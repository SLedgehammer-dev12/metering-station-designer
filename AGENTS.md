# AGENTS.md — OpenCode Sub-Agent Task Definitions

This file defines sub-agent roles, file ownership, and task boundaries for parallel AI-assisted development.

---

## Sub-Agent Assignments

### Agent 1: `scoring-engine`
**Files:**
- `metering_designer/core/scoring_engine.py`
- `metering_designer/core/weights.py`
- `metering_designer/meters/specs.py`
- `knowledge/meter_specs.json`
- `knowledge/meter_scoring.json`
- `tests/test_scoring.py`

**Responsibilities:**
- Add/update scoring criteria in the 6-category framework
- Tune default weights based on industry feedback
- Add new meter types to `meter_specs.json` with full parameter sets
- Maintain tier threshold classification logic
- Write corresponding unit tests

---

### Agent 2: `meter-sizing`
**Files:**
- `metering_designer/meters/*.py` (orifice, ultrasonic, turbine, coriolis, pd_meter, vortex, vcone)
- `metering_designer/auxiliaries/straight_pipe.py`
- `metering_designer/auxiliaries/pressure_loss.py`
- `metering_designer/fluids/gas.py`

**Responsibilities:**
- Implement detailed sizing calculations for new meter types (Annubar, Classical Venturi)
- Improve existing sizing algorithms (Cd correlations, expansibility factors)
- Calibrate sizing outputs against commercial software benchmarks
- Maintain `BaseMeter` interface

---

### Agent 3: `inspection-compliance`
**Files:**
- `metering_designer/inspection/*.py`
- `knowledge/inspection_*.json` (6 files)
- `metering_designer/inspection/tolerance_engine.py`
- `metering_designer/inspection/uncertainty_impact.py`
- `metering_designer/inspection/compliance_report.py`

**Responsibilities:**
- Update inspection tolerance databases from latest standard revisions
- Add inspection support for new equipment types (V-Cone, Venturi)
- Improve geometric-uncertainty impact model
- Validate tolerances against ISO 5167-2:2022, AGA 9 latest editions

---

### Agent 4: `ui-frontend`
**Files:**
- `streamlit_app/app.py`
- `streamlit_app/pages/*.py` (8 files)
- `streamlit_app/components/*.py` (3 files)
- `streamlit_app/config.py`

**Responsibilities:**
- UI/UX improvements (layout, styling, accessibility)
- Add new pages for new features
- Responsive design for different screen sizes
- Language/translation improvements (i18n)
- Optimize Streamlit session state management

---

### Agent 5: `backend-infra`
**Files:**
- `metering_designer/core/backends.py`
- `metering_designer/core/validation.py`
- `metering_designer/core/i18n.py`
- `metering_designer/piping/*.py`
- `metering_designer/safety/*.py`
- `metering_designer/metrology/*.py`
- `metering_designer/report/*.py`

**Responsibilities:**
- Maintain fallback chain (pyaga8/CoolProp/thermo compatibility)
- Input validation logic
- Material database updates (new alloys, standards)
- Report generation (Excel, PDF)
- Safety classification updates (IEC/ATEX revisions)

---

## General Rules

| Rule | Detail |
|---|---|
| **File Boundaries** | Each agent works only in its assigned file group. Cross-boundary changes require coordination. |
| **API Changes** | If a public function signature changes, update all downstream callers and increment CHANGELOG. |
| **Tests Required** | No PR accepted without corresponding tests. Minimum 1 test per new feature. |
| **JSON Integrity** | Always validate JSON with `python -m json.tool` before committing database changes. |
| **Branch Strategy** | `feat/<agent>-<description>` branches → PR to `main` |
| **Commit Format** | `agent: brief description` (e.g., `scoring: add V-Cone to meter_specs.json`) |

---

## Quick Start for Agents

```bash
# Clone & install
git clone <repo-url>
cd metering-station-designer
pip install -r requirements.txt

# Run existing tests to confirm baseline
pytest tests/ -v

# Run the app locally
streamlit run streamlit_app/app.py

# Edit assigned files → add tests → open PR
```

---

## File Ownership Matrix

| Module | Agent 1 | Agent 2 | Agent 3 | Agent 4 | Agent 5 |
|---|---|---|---|---|---|
| `core/` scoring | ✅ Owns | — | — | — | — |
| `core/` backends/validation/i18n | — | — | — | — | ✅ Owns |
| `meters/*.py` | — | ✅ Owns | — | — | — |
| `inspection/*.py` | — | — | ✅ Owns | — | — |
| `streamlit_app/` | — | — | — | ✅ Owns | — |
| `piping/` `safety/` `metrology/` `report/` | — | — | — | — | ✅ Owns |
| `knowledge/meter_*.json` | ✅ Owns | — | — | — | — |
| `knowledge/inspection_*.json` | — | — | ✅ Owns | — | — |
| `knowledge/asme_*.json` `gas_*.json` | — | — | — | — | ✅ Owns |
| `tests/` | Share | Share | Share | Share | Share |

---

## Ponytail Mode & Lean Development Guidelines

This project integrates [Ponytail](https://github.com/DietrichGebert/ponytail) for both OpenCode and Antigravity:
- **Core Philosophy:** "The best code is the code never written." Solve the whole problem with the least new code.
- **Decision Ladder:**
  1. Does it need to exist (YAGNI)? Skip unrequested features.
  2. Already in codebase? Reuse existing helpers and patterns.
  3. Standard library or platform feature?
  4. Installed dependency? Never add a dependency for a few lines.
  5. Shortest readable working diff.
- **Engineering Invariants (Never Cut):**
  - Validation at trust boundaries.
  - Gas thermodynamic accuracy & ISO 5167 / AGA calculation formulas.
  - Safety classifications (IECEx / ATEX) and ASME piping stress formulas.
  - Metrological inspection tolerances and calibration checks.
- **Shortcuts:** Any deliberate simplification with a known ceiling must include:
  `# shortcut: <the limit>, <when to upgrade>`
- **Commands & Skills:**
  - `/ponytail [lite|full|ultra|off]` — Configure intensity level
  - `/ponytail-review` — Deep code review of changes (correctness, safety, load, bloat)
  - `/ponytail-audit` — Full repository quality and architecture audit
  - `/ponytail-debt` — Collect and track `shortcut:` comments into a ledger
  - `/ponytail-gain` — View benchmark impact scoreboard
  - `/ponytail-help` — Quick reference guide

---

## Cross-Cutting Quality Personas (Addy Osmani Skills Integration)

In addition to the 5 Domain Sub-Agents, this repository integrates cross-cutting specialist personas from [addyosmani/agent-skills](https://github.com/addyosmani/agent-skills). These personas operate across all modules to enforce SDLC quality gates without modifying physical calculation logic directly:

| Persona | Role | Focus Area | Command / Trigger |
|---|---|---|---|
| `code-reviewer` | Staff Engineer | 5-axis review: correctness, readability, architecture, security, performance | `/review` or Phase A of `/ship` |
| `security-auditor` | Security Engineer | Input validation boundaries, path traversal, CVE audits, ATEX/IECEx safeguards | Phase A of `/ship` |
| `test-engineer` | QA Engineer | Pytest test strategy, edge-case coverage, Prove-It bug reproduction pattern | Phase A of `/ship` or test design |
| `web-performance-auditor` | Performance Engineer | Streamlit UI latency, reactive cycle optimization, `@st.cache_data` caching | `/webperf` |

---

## SDLC Lifecycle Orchestration Matrix

Both **OpenCode** and **Antigravity** follow a standardized lifecycle pipeline:

```
[1. Define: /spec] ➔ [2. Plan: /plan] ➔ [3. Build: /build] ➔ [4. Verify: /test] ➔ [5. Review: /review] ➔ [6. Ship: /ship]
```

1. **`/spec`** — Writes a structured requirement specification (`SPEC.md`) before writing any code.
2. **`/plan`** — Breaks down work into vertically-sliced tasks in `tasks/plan.md`.
3. **`/build [auto]`** — Incremental TDD implementation assigned to the appropriate Domain Sub-Agent.
4. **`/test`** — Runs pytest test suites, regression gates, and bug reproduction.
5. **`/review` & `/code-simplify`** — 5-axis Staff Engineer code review and behavior-preserving simplification.
6. **`/ship` (Parallel Fan-Out Gate)** — Concurrently spawns `code-reviewer`, `security-auditor`, and `test-engineer`, synthesizing a unified Go/No-Go launch decision with a rollback plan.


