# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

Backend (`backend/`, Python 3.9+, venv at `backend/.venv`):

```bash
cd backend
source .venv/bin/activate                      # existing venv
python -m pip install -e ".[datahub,test]"     # datahub extra is optional but readiness fails without it
pytest                                          # addopts = -q, testpaths = tests
pytest tests/test_planner.py::test_name         # single test
uvicorn app.main:app --reload                   # dev server on :8000

# POST /collect needs a dbt project directory; the checked-in fixture works
LINEAGEFIX_DBT_PROJECT_DIR="$PWD/../examples/arbitration_fixture" uvicorn app.main:app --reload
```

Frontend (`frontend/`, pnpm 10.15.1):

```bash
cd frontend
pnpm install
pnpm dev          # vite on 127.0.0.1:5173
pnpm typecheck    # tsc -b, project references
pnpm test         # vitest run
pnpm test src/arbitration.test.ts   # single test file
pnpm build        # tsc -b && vite build
```

There is no linter configured in either package. `pnpm typecheck` and `pytest` are the quality gates.

Fixture sanity check (from repo root) is documented in `README.md`; it verifies that `examples/arbitration_fixture` still references `order_total_cents` across the source contract, the SQL model, and the evidence JSON.

## Architecture

LineageFix classifies a database schema change, then decides whether an automatic dbt repair is defensible. The decision is called **Change Contract Arbitration**: it requires agreement between three independent evidence sources before it will propose anything.

### Request pipeline

`POST /analyze` runs a fixed sequence:

1. `check_readiness()`: if DataHub is not ready, return `status: "not_ready"` with the schema diff only. Impact and repair stay `None`.
2. `classify_schema_diff(before, after)` (`app/diff.py`): pure, deterministic column comparison. No I/O.
3. `DataHubLineageAdapter().downstream(urn, max_downstream_nodes)` (`app/adapters.py`): bounded two-hop downstream lineage via the `acryl-datahub` SDK. Adapter construction and query failures raise `RuntimeError`, which the endpoint converts to `not_ready` rather than a 5xx.
4. `arbitrate(diff, impact, dbt_contracts, repository_usages)` (`app/planner.py`).

The three evidence sources are **DataHub lineage** (fetched by the adapter), **dbt contract facts**, and **repository usage facts**. The latter two arrive as validated request fields (`DbtContractFact`, `RepositoryUsageFact`) and are collected separately by `POST /collect`.

### Evidence collection

`app/collectors.py` derives the dbt contract and repository usage facts from a local dbt project at `LINEAGEFIX_DBT_PROJECT_DIR`. It parses `sources:` blocks for declared column types and constraints, then counts word-boundary column references in `.sql` files that read the dataset through `source('name','table')`, after stripping `--` and `/* */` comments.

`/collect` is deliberately **not** wired into `/analyze`. The caller posts the collected facts back explicitly. That keeps the evidence a human reviews byte-identical to the evidence the arbiter consumed, which is the point of the whole design.

Two invariants to preserve when touching the collector:

- **Absence is never filled in.** A column with no `data_type`, an unmatched dataset, an unreadable file: each yields no fact plus a `notes` entry, which drives arbitration to `needs_review`. Tests assert this.
- **Bias only toward refusal.** Textual counting can over-count a column name (aliases, string literals). Over-counting can push a decision to `conflicted`; it must never be able to produce `safe`. Any change to counting must keep that direction.

The dataset URN's middle segment must equal the dbt `source_name.table_name` (`dataset_name_from_urn`), which is why the collector emits bare names and hits `_matches_model`'s comma-segment path.

### Arbitration decision ladder

`arbitrate()` returns exactly one `RepairDecision`, checked in this order. The order is the policy; reordering changes behavior:

1. no changes → `no_repair`
2. `impact.truncated` → `unsafe` (an unbounded blast radius can never be safe)
3. no breaking changes → `no_repair`
4. any breaking column missing either a contract fact or a usage fact → `needs_review` (never assume absence means safety)
5. enforced contract still expects the old type on a `type_changed`, or a `removed` column still has `reference_count > 0` → `conflicted`
6. any breaking change that is not `removed` → `unsafe` (type changes and nullability tightening are outside the repair policy)
7. removed column required by an enforced contract → `unsafe`
8. otherwise → `safe` with `restore_compatibility_alias` actions

`safe` still means "human must review", never "apply this". `plan_repair()` is a thin backward-compatible wrapper that calls `arbitrate()` with no evidence, so it can only ever reach `needs_review` or earlier.

### Evidence-to-dataset matching

`_matches_model` (`app/planner.py`) treats a fact as relevant if `fact.model` equals the full dataset URN **or** appears as a comma-delimited segment inside it (`,{model},`). This lets callers pass either a full URN or the bare `schema.table` from the middle of a DataHub URN. Backend tests pass full URNs; the collector and frontend placeholders use bare names. Keep both working when touching this.

### Validation as a safety boundary

Constraints live in the Pydantic models (`app/models.py`), not in handler code: `dataset_urn` must match `^urn:li:dataset:\(.+\)$`, column names must be unique, `max_downstream_nodes` is 1-1000, `reference_count` is `>= 0`, and `before`/`after` must describe the same dataset. Malformed input is a 422 before any adapter runs; several tests assert exactly that.

### Frontend

Single-view Vite React app. `src/App.tsx` renders readiness, the schema/evidence inputs, the diff, bounded lineage, and the decision panel. Two modules hold all the logic worth testing and are the only files with tests:

- `src/schema.ts`: parses the before/after JSON textareas into typed columns, throwing per-column messages.
- `src/arbitration.ts`: `normalizeArbitration()` defensively reads a decision, reason, conflicts, and evidence facts out of several possible response shapes (`repair.*`, `arbitration.*`, top-level, `evidence.{datahub,dbt,repository}`). It exists so the UI tolerates backend response evolution; extend it rather than reaching into raw JSON from components.

`App.tsx` is written in a deliberately dense one-statement-per-line style with multiple declarations per `const`. Match it when editing that file; prefer normal formatting in new files.

Theming is `data-theme` on `<html>` (`glass-light`, `default-light`, `brutalism-light`, `mouve-light`) with variables in `src/themes.css`.

## Conventions

**Never fabricate evidence.** This is the project's core rule and it is asserted by tests. Do not invent lineage results, validation output, commit SHAs, or pull request URLs; do not seed demo schemas; do not let a missing credential fall through to a plausible-looking answer. Missing configuration returns `not_ready`; missing evidence returns `needs_review`.

Backend modules stay single-purpose and import-light: `diff` and `planner` are pure functions over Pydantic models, `adapters` owns all DataHub contact behind a `LineageAdapter` Protocol, `readiness` owns all env-var probing. Keep `main.py` as thin wiring.

Config comes from environment variables only (see `.env.example`): `DATAHUB_GMS_URL`, `DATAHUB_GMS_TOKEN` (or `DATAHUB_TOKEN`), `GITHUB_TOKEN`, `GITHUB_REPOSITORY`, `GITHUB_BASE_BRANCH`, `LINEAGEFIX_DBT_PROJECT_DIR`, `LINEAGEFIX_FRONTEND_ORIGIN`, `VITE_API_URL`. Readiness reports DataHub, GitHub, and dbt separately, but overall `status` is DataHub AND GitHub only; `/analyze` does not need a dbt project, so a missing one must not make the whole system look unready. Ready means "configured", not "reachable or authorized". Do not upgrade that claim without a live check.

Paths are never accepted from a request. `/collect` reads only `LINEAGEFIX_DBT_PROJECT_DIR`; a caller supplies just a dataset URN. Keep it that way; accepting a client-supplied path would turn this into an arbitrary file-read endpoint.

CORS allows a single origin from `LINEAGEFIX_FRONTEND_ORIGIN`, methods GET and POST only.

`README.md` and `docs/architecture.md` are written to claim only what has actually been run, and carry an explicit "current gaps" / "current limitations" list. When you implement one of those gaps, update both files in the same change.

The repo has no commits yet on `master`; `main` is the intended PR base.
