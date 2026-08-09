from typing import Dict, List

from .models import ChangeKind, ColumnSchema, DatasetSchema, SchemaChange, SchemaDiff, Severity


def classify_schema_diff(before: DatasetSchema, after: DatasetSchema) -> SchemaDiff:
    old: Dict[str, ColumnSchema] = {column.name: column for column in before.columns}
    new: Dict[str, ColumnSchema] = {column.name: column for column in after.columns}
    changes: List[SchemaChange] = []

    for name in sorted(set(old) - set(new)):
        changes.append(SchemaChange(column=name, kind=ChangeKind.REMOVED, severity=Severity.BREAKING, old_type=old[name].data_type))
    for name in sorted(set(new) - set(old)):
        changes.append(SchemaChange(column=name, kind=ChangeKind.ADDED, severity=Severity.NON_BREAKING, new_type=new[name].data_type))
    for name in sorted(set(old) & set(new)):
        if old[name].data_type != new[name].data_type:
            changes.append(SchemaChange(column=name, kind=ChangeKind.TYPE_CHANGED, severity=Severity.BREAKING, old_type=old[name].data_type, new_type=new[name].data_type))
        elif old[name].nullable and not new[name].nullable:
            changes.append(SchemaChange(column=name, kind=ChangeKind.NULLABILITY_TIGHTENED, severity=Severity.BREAKING))
        elif not old[name].nullable and new[name].nullable:
            changes.append(SchemaChange(column=name, kind=ChangeKind.NULLABILITY_RELAXED, severity=Severity.NON_BREAKING))
    return SchemaDiff(dataset_urn=before.dataset_urn, changes=changes)
