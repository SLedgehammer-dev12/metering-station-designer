# Agent Orchestration & Lifecycle Quality Framework

This document defines the orchestration architecture connecting domain subagents, cross-cutting engineering personas, and SDLC lifecycle commands across **OpenCode** and **Google Antigravity**.

---

## 1. Two-Tier Agent Architecture

```
┌────────────────────────────────────────────────────────────────────────┐
│                      User / Orchestrator Command                       │
│           (/spec  ➔  /plan  ➔  /build  ➔  /test  ➔  /review  ➔  /ship)  │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
         ┌──────────────────────────┴──────────────────────────┐
         ▼                                                     ▼
┌──────────────────────────────┐              ┌──────────────────────────────┐
│  Tier 1: Domain Subagents    │              │  Tier 2: Quality Personas    │
│  (Code Ownership & Physics)  │              │  (Cross-Cutting SDLC Gates)  │
├──────────────────────────────┤              ├──────────────────────────────┤
│ • scoring-engine             │              │ • code-reviewer              │
│ • meter-sizing               │              │ • security-auditor           │
│ • inspection-compliance      │              │ • test-engineer              │
│ • ui-frontend                │              │ • web-performance-auditor   │
│ • backend-infra              │              │                              │
└──────────────────────────────┘              └──────────────────────────────┘
```

### Tier 1: Domain Subagents (Module Owners)
Each domain agent owns specific source directories and standards:
- **`scoring-engine`**: Multi-criteria meter evaluation (`core/scoring_engine.py`, `knowledge/meter_*.json`).
- **`meter-sizing`**: Sizing formulas, beta ratio calculations (`meters/*.py`, ISO 5167, AGA 3/7/9/11).
- **`inspection-compliance`**: Tolerances, geometric deviations (`inspection/*.py`, `knowledge/inspection_*.json`).
- **`ui-frontend`**: Streamlit pages, visual layout, session state (`streamlit_app/`).
- **`backend-infra`**: EOS Z-factor backends, piping stress, safety, and metrology (`core/backends.py`, `piping/`, `safety/`, `metrology/`).

### Tier 2: Cross-Cutting Engineering Personas (Quality Gates)
Personas operate across all modules without taking code ownership:
- **`code-reviewer`**: 5-axis review (correctness, readability, architecture, security, performance).
- **`security-auditor`**: Input boundary validation, SQL/path injection, supply chain risk, ATEX/IECEx safeguards.
- **`test-engineer`**: Pytest strategy, edge cases, Prove-It bug reproduction pattern.
- **`web-performance-auditor`**: Streamlit reactive cycle, `@st.cache_data` optimization, startup latency.

---

## 2. SDLC Lifecycle Pipeline & Commands

| Phase | Command | Primary Skill | Action |
|---|---|---|---|
| **1. Define** | `/spec` | `spec-driven-development` | Clarify objective, constraints, boundaries, and write `SPEC.md`. |
| **2. Plan** | `/plan` | `planning-and-task-breakdown` | Create atomic, vertically sliced tasks in `tasks/plan.md`. |
| **3. Build** | `/build` | `incremental-implementation` | Domain subagents implement slices using TDD. |
| **4. Verify** | `/test` | `test-driven-development` | Run full test suite; use Prove-It pattern for bug fixes. |
| **5. Review** | `/review` / `/code-simplify` | `code-review-and-quality` | 5-axis Staff Engineer review + lean code simplification. |
| **6. Ship** | `/ship` | `shipping-and-launch` | Parallel fan-out to 3 personas; generate Go/No-Go decision. |

---

## 3. Parallel Fan-Out Orchestration (`/ship`)

When executing `/ship`:
1. **Parallel Execution**: Concurrently spawn:
   - `code-reviewer` (5-axis review)
   - `security-auditor` (vulnerability & boundary review)
   - `test-engineer` (test coverage & regression review)
2. **Merge & Synthesis**: Collect all findings into a unified launch report.
3. **Gate Decision**:
   - **GO**: No Critical issues, tests pass 100%, rollback plan ready.
   - **NO-GO**: Any blocker or regression identified. Fix assigned to domain agent.

---

## 4. Engineering Invariants & Conflict Rules

1. **Separation of Concerns**: Quality personas audit and report; domain subagents author and modify calculation code.
2. **Never Cut Physics**: No optimization, simplification, or refactoring may alter gas thermodynamics (AGA 8, GERG-2008), ASME piping stress, or ISO 5167 discharge coefficients.
3. **Lean Code Rule**: All agents follow Ponytail principles — solve with the least new code, reject unnecessary boilerplate, and leave behind tests for non-trivial logic.
