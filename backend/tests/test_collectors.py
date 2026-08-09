from pathlib import Path

import pytest

from app.collectors import collect_evidence, dataset_name_from_urn

FIXTURE = Path(__file__).resolve().parents[2] / "examples" / "arbitration_fixture"
ORDERS_URN = "urn:li:dataset:(urn:li:dataPlatform:postgres,commerce.orders,PROD)"


def test_dataset_name_from_urn_reads_the_middle_segment():
    assert dataset_name_from_urn(ORDERS_URN) == "commerce.orders"


@pytest.mark.parametrize("urn", ["urn:li:dataset:", "urn:li:dataset:(only_one_segment)"])
def test_dataset_name_from_urn_rejects_malformed_input(urn):
    with pytest.raises(ValueError):
        dataset_name_from_urn(urn)


def test_collector_reads_the_checked_in_source_contract():
    result = collect_evidence(FIXTURE, ORDERS_URN)
    assert result.status == "collected"
    assert result.dataset_name == "commerce.orders"
    contracts = {fact.column: fact for fact in result.dbt_contracts}
    assert set(contracts) == {"order_id", "customer_id", "order_total_cents"}
    assert contracts["order_total_cents"].expected_type == "bigint"
    assert contracts["order_total_cents"].model == "commerce.orders"
    # sources.yml declares a not_null constraint on every column.
    assert all(fact.enforced for fact in result.dbt_contracts)


def test_collector_counts_the_explicit_repository_reference():
    result = collect_evidence(FIXTURE, ORDERS_URN)
    usages = {fact.column: fact for fact in result.repository_usages}
    assert usages["order_total_cents"].file_path == "models/order_totals.sql"
    assert usages["order_total_cents"].reference_count == 1
    assert usages["order_id"].reference_count == 1


def test_collector_reports_an_unknown_dataset_instead_of_inventing_evidence():
    result = collect_evidence(FIXTURE, "urn:li:dataset:(urn:li:dataPlatform:postgres,commerce.absent,PROD)")
    assert result.dbt_contracts == []
    assert result.repository_usages == []
    assert any("commerce.absent" in note for note in result.notes)


def test_collector_ignores_columns_in_files_that_do_not_read_the_dataset(tmp_path):
    project = tmp_path / "project"
    (project / "models").mkdir(parents=True)
    (project / "dbt_project.yml").write_text("name: t\n")
    (project / "models" / "sources.yml").write_text(
        "version: 2\n"
        "sources:\n"
        "  - name: commerce\n"
        "    tables:\n"
        "      - name: orders\n"
        "        columns:\n"
        "          - name: order_total_cents\n"
        "            data_type: bigint\n"
    )
    (project / "models" / "unrelated.sql").write_text(
        "select order_total_cents from {{ source('billing', 'invoices') }}\n"
    )
    result = collect_evidence(project, ORDERS_URN)
    assert len(result.dbt_contracts) == 1
    assert result.dbt_contracts[0].enforced is False
    assert result.repository_usages == []
    assert any("No SQL file" in note for note in result.notes)


def test_collector_does_not_count_commented_out_references(tmp_path):
    project = tmp_path / "project"
    (project / "models").mkdir(parents=True)
    (project / "dbt_project.yml").write_text("name: t\n")
    (project / "models" / "sources.yml").write_text(
        "version: 2\n"
        "sources:\n"
        "  - name: commerce\n"
        "    tables:\n"
        "      - name: orders\n"
        "        columns:\n"
        "          - name: order_total_cents\n"
        "            data_type: bigint\n"
        "            constraints:\n"
        "              - type: not_null\n"
    )
    (project / "models" / "consumer.sql").write_text(
        "-- order_total_cents used to be selected here\n"
        "/* order_total_cents\n   order_total_cents */\n"
        "select order_id from {{ source('commerce', 'orders') }}\n"
    )
    result = collect_evidence(project, ORDERS_URN)
    usage = result.repository_usages[0]
    assert usage.column == "order_total_cents"
    assert usage.reference_count == 0
    assert result.dbt_contracts[0].enforced is True


def test_collector_skips_a_column_without_a_declared_type(tmp_path):
    project = tmp_path / "project"
    (project / "models").mkdir(parents=True)
    (project / "dbt_project.yml").write_text("name: t\n")
    (project / "models" / "sources.yml").write_text(
        "version: 2\n"
        "sources:\n"
        "  - name: commerce\n"
        "    tables:\n"
        "      - name: orders\n"
        "        columns:\n"
        "          - name: order_id\n"
        "            description: no data_type declared\n"
    )
    result = collect_evidence(project, ORDERS_URN)
    assert result.dbt_contracts == []
    assert any("declares no data_type" in note for note in result.notes)


def test_collector_reports_unparsable_yaml_without_failing(tmp_path):
    project = tmp_path / "project"
    (project / "models").mkdir(parents=True)
    (project / "dbt_project.yml").write_text("name: t\n")
    (project / "models" / "broken.yml").write_text("version: 2\nsources: [unclosed\n")
    result = collect_evidence(project, ORDERS_URN)
    assert result.status == "collected"
    assert any("broken.yml" in note for note in result.notes)
