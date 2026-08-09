# Architecture

## Purpose

LineageFix reviews database schema changes through Change Contract Arbitration. The arbiter compares three evidence sources before it considers a repair:

1. **DataHub**: bounded downstream lineage for the affected dataset, when a configured DataHub integration is available.
2. **dbt contract**: the checked-in source schema contract, including declared column types and constraints.
3. **Repository usage**: SQL and other repository references that show whether a downstream model actually uses the changed column.

The result is a review decision with preserved evidence. Repair eligibility is determined separately by policy. Repository writes remain subject to validation and human review.

## Change Contract Arbitration

```text
Before/after schema
        |
        v
DataHub lineage + dbt contract + repository usage
        |
        v
Evidence comparison and bounded impact
        |
        v
Arbitration decision
        |
        v
Optional constrained dbt repair, validation, and review
```

The arbiter uses these decisions:

- `safe`: the evidence agrees, the impact is bounded, and the allowed repair policy covers the change.
- `conflicted`: evidence sources disagree, such as lineage naming a model that repository usage cannot locate.
- `needs_review`: evidence is incomplete or the change requires a judgment that is outside automatic repair.
- `unsafe`: the impact is truncated, a breaking change cannot be bounded, or validation cannot establish a safe result.
- `no_repair`: the change has no downstream repair to make, or the evidence supports leaving repository code unchanged.

A `safe` decision still requires human review before merge. The arbiter must preserve the evidence used for the decision so a reviewer can inspect the conclusion.

## End-to-end flow

Steps 1 through 7 are implemented. Steps 8 through 10 are planned.

1. Receive the before and after schema for one dataset. *(implemented)*
2. Classify added, removed, type-changed, and nullability-changed columns. *(implemented)*
3. Collect bounded DataHub downstream lineage when credentials and connectivity are configured. *(implemented)*
4. Read the target dbt source contract. *(implemented, `POST /collect`)*
5. Inspect repository usage for references to changed columns. *(implemented, `POST /collect`)*
6. Arbitrate the three evidence sources and emit one of the decisions above. *(implemented)*
7. If policy allows, prepare a constrained dbt repair for human review. *(implemented as proposed actions; no file is written)*
8. Run validation commands defined by the target repository. *(planned)*
9. Open a GitHub pull request only after validation succeeds. *(planned)*
10. Write the decision and pull request reference back to DataHub when that integration is implemented. *(planned)*

## Checked-in fixture

`examples/arbitration_fixture` is a small reproducible dbt fixture for arbitration. It contains:

- `dbt_project.yml`, a minimal dbt project configuration.
- `models/sources.yml`, the source schema contract for `commerce.orders`.
- `models/order_totals.sql`, one downstream model that explicitly references `order_total_cents`.
- `contract-evidence.json`, manifest-like evidence tying the source contract to the repository reference and recording the three evidence sources.

The fixture does not claim to be a runtime execution result. It is checked-in input for deterministic inspection and future adapter tests.

From the repository root, inspect the exact fixture with:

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

A full `dbt parse` or `dbt build` requires dbt and an adapter profile. This repository does not claim those commands have been run here.

## Current components

### FastAPI backend

- `app.diff` performs deterministic schema comparison.
- `app.models` defines request, response, impact, readiness, evidence, and repair contracts.
- `app.planner` applies the constrained repair policy.
- `app.collectors` derives dbt contract and repository usage evidence from a local dbt project.
- `app.readiness` checks the DataHub package and credentials, the GitHub token, and the dbt project directory.
- `app.adapters` defines the lineage adapter boundary.
- `app.main` exposes health, readiness, evidence collection, and analysis endpoints.

The current backend executes schema classification, bounded DataHub lineage retrieval, deterministic dbt evidence collection, and evidence arbitration.

### dbt evidence collector

`app.collectors` reads a dbt project directory named by `LINEAGEFIX_DBT_PROJECT_DIR` and returns two of the three evidence sources:

- **Contract**: every `sources:` entry whose `source_name.table_name` matches the dataset URN's middle segment yields one `DbtContractFact` per declared column. `enforced` is true when the column declares `constraints` or the table sets `config.contract.enforced`.
- **Usage**: every `.sql` file that reads the dataset through `source('name', 'table')` yields one `RepositoryUsageFact` per contract column, counting word-boundary matches after block and line comments are stripped.

The collector is deliberately incomplete rather than speculative. A column with no declared `data_type` yields no contract fact, an unmatched dataset yields no facts at all, and unreadable or unparsable files are recorded in `notes`. Each of those absences drives arbitration to `needs_review`. Because usage counting is textual, it can over-count; over-counting can only push a decision toward `conflicted`, never toward `safe`.

Collection is a read-only local scan bounded by `max_files`. The request supplies only a dataset URN, never a path, so a caller cannot direct the collector outside the operator-configured directory. Its output is returned for review and is not injected into `/analyze`; a caller passes it back explicitly, which keeps the evidence a reviewer sees identical to the evidence the arbiter used.

### React frontend

The Vite React application presents dependency readiness, user-supplied before/after schemas, optional dbt contract and repository-usage evidence, bounded lineage impact, and the arbitration decision. It calls the backend configured by `VITE_API_URL`.

## Safety boundaries

- Lineage queries must be bounded.
- Truncated lineage produces an `unsafe` decision.
- Type changes and nullability tightening are outside the current automatic repair policy.
- Conflicting evidence produces `conflicted`; missing evidence produces `needs_review` rather than an invented conclusion.
- Repository changes require target-project validation.
- Pull requests require human review before merge.
- Missing required configuration returns `not_ready`.
- The system must not manufacture lineage, validation results, commit identifiers, or pull request URLs.
- Credentials stay in environment variables and must not be committed.

## Readiness and failure behavior

`GET /readiness` reports DataHub and GitHub dependency state. `POST /analyze` still returns the deterministic schema diff when dependencies are unavailable, sets `status` to `not_ready`, and omits impact and repair data.

A ready status currently confirms that the DataHub package and required environment variables are present. It does not prove connectivity or authorization. Actual DataHub and GitHub integrations require credentials and live adapter checks.

## Integration contracts to implement

### DataHub

Inputs:

- Dataset URN
- Maximum downstream node count

Outputs:

- Downstream dataset URNs
- Truncation indicator
- Evidence reference for arbitration

The write-back contract should include the source dataset, arbitration decision, impacted assets, validation summary, and GitHub pull request URL.

### dbt repository

Inputs:

- Target repository and base branch
- dbt source contract
- Impacted DataHub assets
- Repository references to changed columns
- Approved repair actions

Outputs:

- Changed files
- Validation commands and results
- Evidence used by arbitration
- Refusal reason when mapping or editing is ambiguous

Validation commands must come from the target repository configuration. LineageFix should not assume a universal dbt invocation.

### GitHub

Inputs:

- Validated file changes
- Base branch
- Pull request title and evidence summary

Outputs:

- Branch, commit, and pull request identifiers

The token should use the minimum permissions required for repository content and pull requests.

## Current gaps

- The DataHub adapter performs bounded two-hop downstream lineage reads through the official Python SDK.
- The dbt collector reads `sources:` contracts and `source()`-based column usage from a local project. It does not traverse `ref()` chains or model-level contracts, and it does not parse SQL into an AST.
- No dbt repository adapter or validator exists.
- No GitHub write adapter exists.
- No DataHub write-back adapter exists.
- The frontend accepts user-supplied schemas and can populate the dbt contract and repository usage fields from `POST /collect`.
- Tests cover schema classification, repair policy, dbt evidence collection against the checked-in fixture, and missing-credential behavior.
