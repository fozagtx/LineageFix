from app.diff import classify_schema_diff
from app.models import ChangeKind, ColumnSchema, DatasetSchema, Severity


def schema(columns):
    return DatasetSchema(dataset_urn="urn:li:dataset:(urn:li:dataPlatform:postgres,analytics.test,PROD)", columns=columns)


def test_diff_classifies_and_orders_changes():
    before = schema([ColumnSchema(name="gone", data_type="string"), ColumnSchema(name="id", data_type="int", nullable=True), ColumnSchema(name="relax", data_type="int", nullable=False), ColumnSchema(name="typed", data_type="int")])
    after = schema([ColumnSchema(name="added", data_type="string"), ColumnSchema(name="id", data_type="int", nullable=False), ColumnSchema(name="relax", data_type="int", nullable=True), ColumnSchema(name="typed", data_type="long")])
    diff = classify_schema_diff(before, after)
    assert [(c.column, c.kind, c.severity) for c in diff.changes] == [
        ("gone", ChangeKind.REMOVED, Severity.BREAKING),
        ("added", ChangeKind.ADDED, Severity.NON_BREAKING),
        ("id", ChangeKind.NULLABILITY_TIGHTENED, Severity.BREAKING),
        ("relax", ChangeKind.NULLABILITY_RELAXED, Severity.NON_BREAKING),
        ("typed", ChangeKind.TYPE_CHANGED, Severity.BREAKING),
    ]


def test_identical_schema_has_no_changes():
    value = schema([ColumnSchema(name="id", data_type="int")])
    assert classify_schema_diff(value, value).changes == []
