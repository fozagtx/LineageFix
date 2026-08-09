from typing import List, Optional

from .models import (
    ChangeKind,
    DbtContractFact,
    LineageImpact,
    RepairAction,
    RepairDecision,
    RepairPlan,
    RepositoryUsageFact,
    SchemaChange,
    SchemaDiff,
    Severity,
)


def _matches_model(model: str, dataset_urn: str) -> bool:
    return model == dataset_urn or f",{model}," in dataset_urn


def _contracts_for(change: SchemaChange, diff: SchemaDiff, contracts: List[DbtContractFact]) -> List[DbtContractFact]:
    return [fact for fact in contracts if _matches_model(fact.model, diff.dataset_urn) and fact.column == change.column]


def _usages_for(change: SchemaChange, diff: SchemaDiff, usages: List[RepositoryUsageFact]) -> List[RepositoryUsageFact]:
    return [fact for fact in usages if _matches_model(fact.model, diff.dataset_urn) and fact.column == change.column]


def arbitrate(
    diff: SchemaDiff,
    impact: LineageImpact,
    contracts: Optional[List[DbtContractFact]],
    usages: Optional[List[RepositoryUsageFact]],
) -> RepairPlan:
    """Decide whether evidence supports an automatic compatibility repair."""
    if not diff.changes:
        return RepairPlan(
            decision=RepairDecision.NO_REPAIR,
            reason="Schemas are identical",
            impacted_urns=impact.downstream_urns,
        )
    if impact.truncated:
        return RepairPlan(
            decision=RepairDecision.UNSAFE,
            reason="Lineage impact exceeds the configured bound",
            impacted_urns=impact.downstream_urns,
        )

    breaking = [change for change in diff.changes if change.severity == Severity.BREAKING]
    if not breaking:
        return RepairPlan(
            decision=RepairDecision.NO_REPAIR,
            reason="Only non-breaking changes were detected",
            impacted_urns=impact.downstream_urns,
        )

    contract_facts = contracts or []
    usage_facts = usages or []
    missing = [
        change.column
        for change in breaking
        if not _contracts_for(change, diff, contract_facts) or not _usages_for(change, diff, usage_facts)
    ]
    if missing:
        return RepairPlan(
            decision=RepairDecision.NEEDS_REVIEW,
            reason=f"Missing dbt contract or repository evidence for: {', '.join(sorted(set(missing)))}",
            impacted_urns=impact.downstream_urns,
        )

    for change in breaking:
        change_contracts = _contracts_for(change, diff, contract_facts)
        change_usages = _usages_for(change, diff, usage_facts)
        if change.kind == ChangeKind.TYPE_CHANGED and any(
            fact.enforced and fact.expected_type == change.old_type for fact in change_contracts
        ):
            return RepairPlan(
                decision=RepairDecision.CONFLICTED,
                reason=f"Enforced dbt contract for {change.column} expects the previous type",
                impacted_urns=impact.downstream_urns,
            )
        if change.kind == ChangeKind.REMOVED and any(fact.reference_count > 0 for fact in change_usages):
            return RepairPlan(
                decision=RepairDecision.CONFLICTED,
                reason=f"Removed column {change.column} is still referenced in the repository",
                impacted_urns=impact.downstream_urns,
            )

    unsupported = [change for change in breaking if change.kind != ChangeKind.REMOVED]
    if unsupported:
        kinds = ", ".join(sorted({change.kind.value for change in unsupported}))
        return RepairPlan(
            decision=RepairDecision.UNSAFE,
            reason=f"Automatic repair is forbidden for: {kinds}",
            impacted_urns=impact.downstream_urns,
        )

    for change in breaking:
        if any(fact.enforced for fact in _contracts_for(change, diff, contract_facts)):
            return RepairPlan(
                decision=RepairDecision.UNSAFE,
                reason=f"Removed column {change.column} is required by an enforced dbt contract",
                impacted_urns=impact.downstream_urns,
            )

    actions = [
        RepairAction(
            action="restore_compatibility_alias",
            column=change.column,
            details={"source_type": change.old_type or "unknown"},
        )
        for change in breaking
    ]
    return RepairPlan(
        decision=RepairDecision.SAFE,
        reason="Bounded lineage and explicit dbt and repository evidence support compatibility aliases",
        actions=actions,
        impacted_urns=impact.downstream_urns,
    )


def plan_repair(diff: SchemaDiff, impact: LineageImpact) -> RepairPlan:
    """Backward-compatible entry point; absent evidence requires review."""
    return arbitrate(diff, impact, None, None)
