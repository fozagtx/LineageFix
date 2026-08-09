from app.models import (
    ChangeKind,
    DbtContractFact,
    LineageImpact,
    RepairDecision,
    RepositoryUsageFact,
    SchemaChange,
    SchemaDiff,
    Severity,
)
from app.planner import arbitrate


MODEL = "urn:li:dataset:(urn:li:dataPlatform:postgres,analytics.test,PROD)"


def diff(kind, old_type="string"):
    return SchemaDiff(
        dataset_urn=MODEL,
        changes=[
            SchemaChange(
                column="legacy",
                kind=kind,
                severity=Severity.BREAKING,
                old_type=old_type,
                new_type="long",
            )
        ],
    )


def contract(expected_type="string", enforced=False):
    return DbtContractFact(model=MODEL, column="legacy", expected_type=expected_type, enforced=enforced)


def usage(reference_count=0):
    return RepositoryUsageFact(
        file_path="models/consumer.sql",
        model=MODEL,
        column="legacy",
        reference_count=reference_count,
    )


def test_removed_column_with_explicit_clear_evidence_is_safe():
    plan = arbitrate(
        diff(ChangeKind.REMOVED),
        LineageImpact(downstream_urns=["urn:downstream"]),
        [contract(enforced=False)],
        [usage(0)],
    )
    assert plan.decision == RepairDecision.SAFE
    assert plan.actions[0].action == "restore_compatibility_alias"


def test_missing_evidence_needs_review():
    plan = arbitrate(diff(ChangeKind.REMOVED), LineageImpact(), None, None)
    assert plan.decision == RepairDecision.NEEDS_REVIEW
    assert plan.actions == []


def test_enforced_old_type_contract_conflicts_with_type_change():
    plan = arbitrate(
        diff(ChangeKind.TYPE_CHANGED),
        LineageImpact(),
        [contract(expected_type="string", enforced=True)],
        [usage(0)],
    )
    assert plan.decision == RepairDecision.CONFLICTED


def test_repository_reference_conflicts_with_removed_column():
    plan = arbitrate(
        diff(ChangeKind.REMOVED),
        LineageImpact(),
        [contract(enforced=False)],
        [usage(2)],
    )
    assert plan.decision == RepairDecision.CONFLICTED


def test_supported_evidence_does_not_make_type_change_safe():
    plan = arbitrate(
        diff(ChangeKind.TYPE_CHANGED),
        LineageImpact(),
        [contract(expected_type="long", enforced=False)],
        [usage(0)],
    )
    assert plan.decision == RepairDecision.UNSAFE


def test_truncated_lineage_is_unsafe_before_evidence_review():
    plan = arbitrate(
        diff(ChangeKind.REMOVED),
        LineageImpact(downstream_urns=["urn:downstream"], truncated=True),
        None,
        None,
    )
    assert plan.decision == RepairDecision.UNSAFE
