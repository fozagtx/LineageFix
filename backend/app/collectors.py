"""Deterministic dbt evidence collection.

Arbitration needs three independent evidence sources. DataHub lineage is
fetched by ``app.adapters``; this module derives the other two from a
checked-in dbt project: the declared source contract and the actual
repository usage of each column.

Nothing here contacts a network service and nothing is inferred when the
project does not state it. A column the contract does not describe produces
no contract fact, which makes arbitration return ``needs_review`` rather
than an invented conclusion. Skipped input is reported through ``notes`` so
a reviewer can see exactly what the collector could not establish.
"""

import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

from .models import DbtContractFact, EvidenceCollection, RepositoryUsageFact

_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
_LINE_COMMENT = re.compile(r"--[^\n]*")
_SOURCE_REF = re.compile(
    r"""source\s*\(\s*(['"])(?P<source>[^'"]+)\1\s*,\s*(['"])(?P<table>[^'"]+)\3\s*\)"""
)
_YAML_SUFFIXES = (".yml", ".yaml")


def _require_yaml():
    try:
        import yaml
    except ImportError as exc:  # pragma: no cover - exercised by readiness
        raise RuntimeError(
            "dbt collector unavailable: PyYAML is not installed; reinstall lineagefix-backend"
        ) from exc
    return yaml


def dataset_name_from_urn(dataset_urn: str) -> str:
    """Return the platform-relative dataset name from a DataHub dataset URN."""
    start = dataset_urn.find("(")
    end = dataset_urn.rfind(")")
    if start == -1 or end <= start:
        raise ValueError("dataset URN is missing its parenthesised body")
    parts = [part.strip() for part in dataset_urn[start + 1 : end].split(",")]
    if len(parts) < 2 or not parts[1]:
        raise ValueError("dataset URN does not contain a dataset name segment")
    return parts[1]


def _strip_sql_comments(sql: str) -> str:
    return _LINE_COMMENT.sub(" ", _BLOCK_COMMENT.sub(" ", sql))


def _references_dataset(sql: str, dataset_name: str) -> bool:
    for match in _SOURCE_REF.finditer(sql):
        if f"{match.group('source')}.{match.group('table')}" == dataset_name:
            return True
    return False


def _count_column(sql: str, column: str) -> int:
    return len(re.findall(r"\b{0}\b".format(re.escape(column)), sql))


def _is_enforced(column: Dict[str, Any], table: Dict[str, Any]) -> bool:
    if column.get("constraints"):
        return True
    contract = (table.get("config") or {}).get("contract") or {}
    return bool(contract.get("enforced"))


def _sorted_files(project_dir: Path, suffixes: Tuple[str, ...], limit: int) -> Tuple[List[Path], bool]:
    found = sorted(
        path
        for path in project_dir.rglob("*")
        if path.is_file() and path.suffix.lower() in suffixes
    )
    return found[:limit], len(found) > limit


def collect_dbt_contracts(
    project_dir: Path, dataset_name: str, max_files: int
) -> Tuple[List[DbtContractFact], List[str]]:
    """Read declared source columns for ``dataset_name`` out of the dbt project."""
    yaml = _require_yaml()
    facts: List[DbtContractFact] = []
    notes: List[str] = []
    files, truncated = _sorted_files(project_dir, _YAML_SUFFIXES, max_files)
    if truncated:
        notes.append("YAML scan stopped at max_files; contract evidence may be incomplete")

    for path in files:
        try:
            document = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError) as exc:
            notes.append("Could not read {0}: {1}".format(path.name, type(exc).__name__))
            continue
        except yaml.YAMLError:
            notes.append("Could not parse {0} as YAML".format(path.name))
            continue
        if not isinstance(document, dict):
            continue

        for source in document.get("sources") or []:
            if not isinstance(source, dict) or not source.get("name"):
                continue
            for table in source.get("tables") or []:
                if not isinstance(table, dict) or not table.get("name"):
                    continue
                if "{0}.{1}".format(source["name"], table["name"]) != dataset_name:
                    continue
                for column in table.get("columns") or []:
                    if not isinstance(column, dict) or not column.get("name"):
                        continue
                    expected_type = column.get("data_type")
                    if not isinstance(expected_type, str) or not expected_type.strip():
                        notes.append(
                            "Column {0} declares no data_type in {1}; no contract fact emitted".format(
                                column["name"], path.name
                            )
                        )
                        continue
                    facts.append(
                        DbtContractFact(
                            model=dataset_name,
                            column=column["name"],
                            expected_type=expected_type.strip(),
                            enforced=_is_enforced(column, table),
                        )
                    )
    return facts, notes


def collect_repository_usages(
    project_dir: Path, dataset_name: str, columns: List[str], max_files: int
) -> Tuple[List[RepositoryUsageFact], List[str]]:
    """Count references to ``columns`` in SQL files that read ``dataset_name``."""
    facts: List[RepositoryUsageFact] = []
    notes: List[str] = []
    if not columns:
        return facts, notes
    files, truncated = _sorted_files(project_dir, (".sql",), max_files)
    if truncated:
        notes.append("SQL scan stopped at max_files; repository evidence may be incomplete")

    for path in files:
        try:
            raw = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            notes.append("Could not read {0}: {1}".format(path.name, type(exc).__name__))
            continue
        sql = _strip_sql_comments(raw)
        if not _references_dataset(sql, dataset_name):
            continue
        relative = path.relative_to(project_dir).as_posix()
        for column in columns:
            facts.append(
                RepositoryUsageFact(
                    file_path=relative,
                    model=dataset_name,
                    column=column,
                    reference_count=_count_column(sql, column),
                )
            )
    return facts, notes


def collect_evidence(project_dir: Path, dataset_urn: str, max_files: int = 2000) -> EvidenceCollection:
    """Collect dbt contract and repository usage evidence for one dataset."""
    dataset_name = dataset_name_from_urn(dataset_urn)
    contracts, notes = collect_dbt_contracts(project_dir, dataset_name, max_files)
    columns = sorted({fact.column for fact in contracts})
    usages, usage_notes = collect_repository_usages(project_dir, dataset_name, columns, max_files)
    notes = notes + usage_notes
    if not contracts:
        notes.append("No dbt source contract declares {0}".format(dataset_name))
    if contracts and not usages:
        notes.append("No SQL file in the project reads {0}".format(dataset_name))
    return EvidenceCollection(
        status="collected",
        dataset_name=dataset_name,
        dbt_contracts=contracts,
        repository_usages=usages,
        notes=notes,
    )
