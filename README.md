# LineageFix

LineageFix reviews database schema changes before they reach production. Given a before and after schema for one dataset, it compares three independent evidence sources: bounded DataHub lineage, the dbt source contract, and repository usage. It returns one decision and, only when the evidence agrees, proposes a constrained dbt repair for a human to review.

## Features

- Deterministic schema diff classification (added, removed, type-changed, nullability changes)
- Bounded two-hop DataHub downstream lineage via the `acryl-datahub` SDK
- Deterministic dbt evidence collection from a checked-out project, covering the declared source contract and real SQL column usage
- Conservative arbitration across three evidence sources with one of five decisions: `safe`, `conflicted`, `needs_review`, `unsafe`, `no_repair`
- Honest degradation: missing configuration returns `not_ready`, missing evidence returns `needs_review`. The system never fabricates lineage, validation results, or pull request data.
- Readiness checks for DataHub, GitHub, and dbt project configuration
- A review UI for schemas, evidence, impact, and decisions

## Architecture

```mermaid
flowchart TB
    U["Reviewer<br/>dataset URN + before/after schema"]

    subgraph FE["React review workspace"]
        UI["Evidence inputs<br/>and decision panel"]
    end

    subgraph BE["FastAPI backend"]
        RD["GET /readiness<br/>app.readiness"]
        CO["POST /collect<br/>app.collectors"]
        AN["POST /analyze<br/>app.main"]
        DF["app.diff<br/>deterministic classification"]
        AR["app.planner<br/>arbitrate()"]
        AD["app.adapters<br/>bounded lineage"]
    end

    DBT[("dbt project<br/>sources.yml + models/*.sql")]
    DH[("DataHub GMS<br/>2-hop downstream")]

    U --> UI
    UI -->|"readiness"| RD
    UI -->|"collect evidence"| CO
    CO -->|"read-only scan"| DBT
    CO -->|"contract + usage facts"| UI
    UI -->|"schemas + evidence"| AN
    AN --> DF
    AN --> AD
    AD -->|"bounded query"| DH
    DF -->|"schema changes"| AR
    AD -->|"impact"| AR
    AN -->|"evidence facts"| AR
    AR -->|"safe / conflicted / needs_review<br/>unsafe / no_repair"| UI

    style AR fill:#ccfbf1,stroke:#0f766e,stroke-width:2px
    style DBT fill:#f1f5f9,stroke:#64748b
    style DH fill:#f1f5f9,stroke:#64748b
```

Evidence collection is a separate step from analysis on purpose. `POST /collect` returns facts for a human to inspect; the caller passes them back to `POST /analyze` explicitly, so the evidence a reviewer sees is the evidence the arbiter used.

For component boundaries and safety rules, see [docs/architecture.md](docs/architecture.md).

## Prerequisites

- Python 3.10 or newer (`acryl-datahub` does not support 3.9)
- Node.js and pnpm 10.15.1
- A reachable DataHub deployment and access token for live lineage
- A GitHub token for the planned repository integration
- A dbt project with its own validation commands

`POST /collect` needs only a dbt project directory. `POST /analyze` needs DataHub and GitHub configuration, otherwise it returns `not_ready`. LineageFix does not substitute sample lineage or pull request data.

## Getting started

### Backend

```bash
cd backend
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[datahub,test]"
uvicorn app.main:app --reload
```

> [!IMPORTANT]
> Use Python 3.10 or newer. On 3.9 the `datahub` extra resolves to nothing and installs silently without the SDK, so lineage reads fail at runtime rather than at install time.

Endpoints: `GET /health`, `GET /readiness`, `POST /collect`, `POST /analyze`.

Run tests:

```bash
pytest
```

### Frontend

```bash
cd frontend
pnpm install
pnpm dev
```

Set `VITE_API_URL` when the backend is not at `http://127.0.0.1:8000`.

Quality gates: `pnpm typecheck`, `pnpm test`, `pnpm build`.

## Usage

### Collect evidence from a dbt project

Point `LINEAGEFIX_DBT_PROJECT_DIR` at a directory containing a `dbt_project.yml`, then post the dataset URN. The checked-in fixture works:

```bash
LINEAGEFIX_DBT_PROJECT_DIR="$PWD/examples/arbitration_fixture" uvicorn app.main:app --reload
curl -s localhost:8000/collect -H 'Content-Type: application/json' \
  -d '{"dataset_urn":"urn:li:dataset:(urn:li:dataPlatform:postgres,commerce.orders,PROD)"}'
```

The collector reads `sources:` blocks for declared column types and constraints, then counts column references in SQL files that read the dataset through `source()`. SQL comments are stripped before counting. Anything it cannot establish becomes a `notes` entry and never an assumption: a column with no declared `data_type` yields no contract fact, which drives arbitration to `needs_review`.

The dataset URN's middle segment must match the dbt `source_name.table_name`. Collection is a read-only scan of the operator-configured directory only; the request supplies just a dataset URN, never a path. Its output is returned for review and is not fed into `/analyze` automatically.

### Analyze a schema change

```bash
curl -s localhost:8000/analyze -H 'Content-Type: application/json' \
  -d '{
    "before": {"dataset_urn": "urn:li:dataset:(urn:li:dataPlatform:postgres,commerce.orders,PROD)", "columns": [{"name": "order_total_cents", "data_type": "bigint", "nullable": false}]},
    "after": {"dataset_urn": "urn:li:dataset:(urn:li:dataPlatform:postgres,commerce.orders,PROD)", "columns": []},
    "dbt_contracts": [{"model": "commerce.orders", "column": "order_total_cents", "expected_type": "bigint", "enforced": true}],
    "repository_usages": [{"file_path": "models/order_totals.sql", "model": "commerce.orders", "column": "order_total_cents", "reference_count": 1}]
  }'
```

Removing a column that is still referenced returns `conflicted`. Truncated lineage returns `unsafe`. Missing evidence returns `needs_review`. Without a configured DataHub, the same call returns `not_ready` with the diff only.

## Configuration

| Variable | Purpose |
| --- | --- |
| `DATAHUB_GMS_URL` | DataHub GMS endpoint |
| `DATAHUB_GMS_TOKEN` | DataHub access token (backend only); `DATAHUB_TOKEN` is accepted as an alias |
| `GITHUB_TOKEN` | GitHub token for the target repository |
| `GITHUB_REPOSITORY` | Planned target dbt repository identifier |
| `GITHUB_BASE_BRANCH` | Planned pull request base branch |
| `LINEAGEFIX_DBT_PROJECT_DIR` | Local dbt project directory read by `POST /collect` |
| `LINEAGEFIX_FRONTEND_ORIGIN` | Single allowed CORS origin for the backend |
| `VITE_API_URL` | Frontend URL for the LineageFix API |

Copy `.env.example` to `.env` and supply values locally. `.env` is git-ignored.

Overall readiness `status` reflects DataHub and GitHub only, because `POST /analyze` does not need a dbt project. The `dbt` entry is reported separately so the UI can show whether `POST /collect` is available. `GITHUB_REPOSITORY` and `GITHUB_BASE_BRANCH` describe the planned GitHub integration; the readiness check currently evaluates only `GITHUB_TOKEN`.

## Troubleshooting

- **`/analyze` returns `not_ready`.** DataHub or GitHub configuration is missing, or the DataHub SDK is absent. Ready means "configured", not "reachable or authorized"; the check does not contact either service.
- **`acryl-datahub` is missing after installing the extra.** The venv is on Python 3.9. The dependency requires 3.10 or newer, so pip resolves the extra to nothing and reports success. Check with `python -V` and `pip show acryl-datahub`.
- **`/collect` returns `not_ready`.** `LINEAGEFIX_DBT_PROJECT_DIR` is unset, is not a directory, contains no `dbt_project.yml`, or PyYAML is missing.
- **`app` cannot be imported in tests.** The package must be installed editable. `pip install .` without `-e` leaves a stale copy in `site-packages` that shadows the source tree.
- **Column usage looks over-counted.** Counting is word-boundary matching after comment stripping, so a column name used as an alias or string literal can inflate the count. That bias is deliberate: it can push a decision toward `conflicted`, never toward `safe`.

## License

Licensed under the Apache License, Version 2.0. See [LICENSE](LICENSE).
