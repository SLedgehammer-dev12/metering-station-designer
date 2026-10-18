---
name: repo-indexer
description: Repository indexing, structural mapping, dependency graphing, change hotspot detection, and token-efficient context summarization for AI-assisted development workflows. Use when scanning repositories, mapping entry points, analyzing module dependencies, identifying change hotspots, generating PROJECT_INDEX.md/json, or evaluating index freshness.
---

# Repository Indexer Skill

This skill provides an automated, engineering-grade methodology for indexing codebases, generating compact structural maps, tracing internal/external dependencies, detecting git change hotspots, and generating token-efficient context documents (`PROJECT_INDEX.md` and `PROJECT_INDEX.json`) for downstream AI agents and developers.

---

## 1. Core Workflow Pipeline

```
[1. Freshness Detection] ➔ [2. Structure Scan] ➔ [3. Entry Point Mapping]
                                                        │
[6. Validation & Publish] ⬅ [5. Index Generation] ⬅ [4. Dependency & Risk Analysis]
```

### Step 1: Detect Index Freshness
1. Check for `PROJECT_INDEX.md` and `PROJECT_INDEX.json` in the project root.
2. Inspect `updated_at` against staleness threshold (default: 7 days).
3. Check commit count since last update: `git rev-list --count <last-hash>..HEAD`.
4. Detect structural drift (new/deleted folders, renamed packages).
5. If fresh (<7 days, <5 commits, no structural drift), confirm validity and halt. Otherwise proceed.

### Step 2: Scan Repository Structure
1. Execute parallel directory traversal across the 5 focus areas:
   - **Source Code**: core libraries, business logic, components.
   - **Tests**: unit tests, integration tests, fixtures, mocks.
   - **Configuration**: manifests, CI/CD pipelines, Dockerfiles, packaging scripts.
   - **Documentation**: README, architecture notes, changelogs, ADRs.
   - **Knowledge / Data**: schemas, lookup tables, static JSON/YAML databases.
2. Record directory tree depth, file counts, and dominant file types.
3. Compute baseline metrics: total files, total lines, language distribution percentages.

### Step 3: Map Entry Points & Service Boundaries
1. Identify primary execution entry points:
   - CLI tools and launchers (`main()`, `if __name__ == '__main__':`)
   - Web application entry points (Streamlit `app.py`, FastAPI/Flask `app`, Next.js routes)
   - Packaging bootloaders (PyInstaller specs, Docker entrypoints)
2. Trace module boundaries, exported public APIs, and cross-cutting utilities.
3. Annotate each entry point with runtime parameters, dependencies, and execution mode.

### Step 4: Analyze Dependencies & Risk Surfaces
1. Build internal import dependency graph using AST parsing.
2. Calculate key coupling metrics:
   - **Fan-In ($C_a$)**: Number of incoming module dependencies.
   - **Fan-Out ($C_e$)**: Number of outgoing module dependencies.
   - **Instability Index ($I$)**: $I = \frac{C_e}{C_a + C_e}$ (0 = maximally stable, 1 = unstable).
3. Catalog external dependencies with declared versions vs. installed versions.
4. Detect git change hotspots:
   - File commit churn: `git log --stat`
   - High commit frequency files over 30/90/180 days.
   - Logical coupling: files frequently committed together.
   - Author concentration & bus factor (single-author critical paths).
5. Surface risk surfaces: files with low test coverage, high complexity, or skipped tests.

### Step 5: Generate Token-Efficient Index Documents
1. **`PROJECT_INDEX.md`**: Human-readable, structured markdown document (<2,000 tokens) highlighting entry points, core subsystems, key files, and recent changes.
2. **`PROJECT_INDEX.json`**: Strict JSON schema conforming machine-parseable index for AI agent consumption.
3. Record token savings compared to reading full raw repository context (>90% reduction target).

### Step 6: Validate & Publish
1. Validate all referenced file paths exist in the workspace.
2. Validate JSON syntax using `python -m json.tool PROJECT_INDEX.json`.
3. Verify no secrets, credentials, or private keys are exposed.
4. Record generation metadata: commit hash, ISO timestamp, author, and tool version.

---

## 2. Directory Classification Rules

| Directory Role | Typical Patterns | Handling |
|---|---|---|
| **Source** | `src/`, `lib/`, `<pkg_name>/`, `app/` | Deeply index classes, functions, interfaces |
| **Tests** | `tests/`, `spec/`, `__tests__/` | Index test counts, pass rates, test categories |
| **Config** | `pyproject.toml`, `package.json`, `.github/` | Catalog build & CI workflows |
| **Docs** | `docs/`, `*.md` | Index architecture summaries & guidelines |
| **Knowledge** | `knowledge/`, `data/`, `schemas/` | Catalog data formats and schema purposes |
| **Build Artifacts**| `build/`, `dist/`, `*.egg-info`, `__pycache__` | Exclude from indexing |

---

## 3. Recommended Commands

```bash
# Check test status and coverage
pytest tests/ --cov=<package> --cov-report=term-missing:skip-covered

# Validate JSON databases
python -m json.tool knowledge/*.json > /dev/null

# Inspect recent git churn
git log --name-only --format="COMMIT:%h|%an|%ad|%s" -n 50
```
