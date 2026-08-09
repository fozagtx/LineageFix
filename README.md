# LineageFix

LineageFix reviews database schema changes through Change Contract Arbitration. It compares bounded DataHub lineage, the checked-in dbt source contract, and repository usage before preparing a constrained dbt repair for human review. The project is an early implementation with a FastAPI backend and a React review workspace.

## Change Contract Arbitration

The arbiter keeps three evidence sources together:

- **DataHub** identifies downstream assets through bounded lineage when a configured integration is available.
- **dbt contract** records the source columns, types, and constraints in the target repository.
- **Repository usage** shows the actual SQL references to changed columns.

It records one decision: `safe`, `conflicted`, `needs_review`, `unsafe`, or `no_repair`.

- `safe` means the evidence agrees, the impact is bounded, and policy covers the repair. Human review is still required.
- `conflicted` means evidence sources disagree.
- `needs_review` means evidence is incomplete or the change needs judgment outside automatic repair.
- `unsafe` means impact is truncated, the change cannot be bounded, or validation cannot establish safety.
- `no_repair` means there is no repository change to make.

See [the architecture notes](docs/architecture.md) for component boundaries, evidence handling, and safety rules.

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

## Checked-in arbitration fixture

The reproducible fixture at `examples/arbitration_fixture` contains a small dbt project:

- `models/sources.yml` declares the `commerce.orders` source contract, including `order_total_cents`.
- `models/order_totals.sql` is one downstream model and explicitly references `order_total_cents` through `source('commerce', 'orders')`.
- `contract-evidence.json` is manifest-like contract evidence connecting the source contract to the repository reference and naming the three evidence sources.

Run the fixture sanity check from the repository root:

```bash
python -m json.tool examples/arbitration_fixture/contract-evidence.json
python - <<'PY'
from pathlib import Path

root = Path("examples/arbitration_fixture")
source = (root / "models/sources.yml").read_text()
sql = (root / "models/order_totals.sql").read_text()
evidence = (root / "contract-evidence.json").read_text()
assert "order_total_cents" in source
assert "order_total_cents" in sql
assert "order_total_cents" in evidence
print("arbitration fixture references verified")
PY
```

This checks the checked-in evidence and explicit column reference. A full `dbt parse` or `dbt build` needs dbt plus an adapter profile and is not claimed as part of this fixture check.

## Current capabilities

- Deterministic schema diff classification
- Bounded lineage impact model
- Deterministic dbt evidence collection from a checked-out dbt project, covering the declared source contract and repository column usage
- Conservative arbitration decisions across bounded lineage, dbt contracts, and repository usage
- Decisions: `safe`, `conflicted`, `needs_review`, `unsafe`, and `no_repair`
- Readiness checks for DataHub, GitHub, and dbt project configuration
- Review UI for readiness, schema changes, evidence collection, impact, and arbitration decisions
- A checked-in dbt fixture for contract and repository-usage evidence

## Prerequisites

- Python 3.9 or newer
- Node.js and pnpm 10.15.1
- A reachable DataHub deployment and access token for the live DataHub integration
- A GitHub token with access to the target dbt repository for the live repository integration
- A dbt repository with its own validation commands

Actual DataHub and GitHub integrations require real credentials and live services. Copy `.env.example` to `.env` and supply values locally. Missing DataHub or GitHub configuration yields `not_ready`. LineageFix does not substitute sample lineage or pull request data.

## Getting started

### Backend

The package metadata confirms the following setup:

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[datahub,test]"
```

Expected development server command:

```bash
uvicorn app.main:app --reload
```

Confirm the server command in your environment before using it in automation. The backend exposes `GET /health`, `GET /readiness`, `POST /collect`, and `POST /analyze`.

### Collecting dbt evidence

`POST /collect` derives two of the three evidence sources from a dbt project on disk. Point `LINEAGEFIX_DBT_PROJECT_DIR` at a directory containing a `dbt_project.yml`, then post the dataset URN:

```bash
LINEAGEFIX_DBT_PROJECT_DIR="$PWD/examples/arbitration_fixture" uvicorn app.main:app --reload
curl -s localhost:8000/collect -H 'Content-Type: application/json' \
  -d '{"dataset_urn":"urn:li:dataset:(urn:li:dataPlatform:postgres,commerce.orders,PROD)"}'
```

The collector reads `sources:` blocks for the declared column types and constraints, then counts column references in SQL files that read the dataset through `source()`. SQL comments are stripped before counting. It emits `notes` for anything it could not establish and never fills a gap with an assumption: a column with no declared `data_type` produces no contract fact, which makes arbitration return `needs_review`.

The dataset URN's middle segment must match the dbt `source_name.table_name`. Collection is a read-only local file scan; the request cannot specify a path, so only the operator-configured directory is ever read. Its output is returned for review and is not fed into `/analyze` automatically. Pass it back explicitly as `dbt_contracts` and `repository_usages`.

Run the existing backend tests with:

```bash
cd backend
pytest
```

### Frontend

The frontend package defines these commands:

```bash
cd frontend
pnpm install
pnpm dev
```

Set `VITE_API_URL` when the backend is not available at `http://127.0.0.1:8000`.

Additional confirmed scripts are `pnpm build`, `pnpm typecheck`, and `pnpm test`.

## Configuration

| Variable | Purpose |
| --- | --- |
| `DATAHUB_GMS_URL` | DataHub GMS endpoint |
| `DATAHUB_GMS_TOKEN` | DataHub access token used only by the backend |
| `GITHUB_TOKEN` | GitHub token for the target repository |
| `GITHUB_REPOSITORY` | Planned target dbt repository identifier |
| `GITHUB_BASE_BRANCH` | Planned pull request base branch |
| `LINEAGEFIX_DBT_PROJECT_DIR` | Local dbt project directory read by `POST /collect` |
| `LINEAGEFIX_FRONTEND_ORIGIN` | Single allowed CORS origin for the backend |
| `VITE_API_URL` | Frontend URL for the LineageFix API |

`GITHUB_REPOSITORY` and `GITHUB_BASE_BRANCH` describe the planned GitHub integration. The current backend readiness check only evaluates `GITHUB_TOKEN`.

Overall readiness `status` reflects DataHub and GitHub only, because `POST /analyze` does not require a dbt project. The `dbt` entry is reported separately so the UI can tell whether `POST /collect` is available.

## Hackathon submission checklist

- [x] Apache License 2.0 included in `LICENSE`
- [x] Project overview, workflow, setup notes, limitations, and architecture documented
- [x] Architecture diagram in this README
- [ ] Confirm all remaining submission fields and deadlines against the official hackathon rules
- [ ] Add the public repository URL when available
- [ ] Record a 60-90 second demo showing collection and a `conflicted` decision, and add the URL
- [ ] Add 4-6 annotated screenshots of the review workspace
- [ ] Verify the documented end-to-end workflow with real DataHub and GitHub credentials
- [ ] Run `pytest` and `pnpm typecheck && pnpm test` and confirm both pass

## Current limitations

- The DataHub adapter performs bounded two-hop downstream lineage reads through the official Python SDK. It does not write metadata yet.
- dbt contract and repository usage collection reads a local dbt project. Column usage is counted by word-boundary matching after comment stripping, so a column name that also appears as an alias or a string literal can be over-counted. Over-counting is deliberately biased toward `conflicted`, never toward `safe`.
- The collector reads `sources:` blocks only. Model-level `contract: {enforced: true}` on `ref()` chains is not yet traversed.
- SQL modification and validation execution are planned.
- GitHub branch creation, commits, and pull request creation are planned.
- DataHub write-back is planned.
- The frontend accepts a dataset URN and before/after schema JSON from the user; it does not seed a schema or lineage result. It can populate the evidence fields from a configured dbt project through `POST /collect`.
- No integration test currently exercises a real DataHub deployment or GitHub repository. The dbt collector is covered by tests against the checked-in fixture.
- Repair planning only marks removed-column compatibility aliases as safe, and every repository change still requires review.

## License

Licensed under the Apache License, Version 2.0. See `LICENSE`.
