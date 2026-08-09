from enum import Enum
from typing import Dict, List, Optional

from pydantic import BaseModel, Field, model_validator


class ChangeKind(str, Enum):
    ADDED = "added"
    REMOVED = "removed"
    TYPE_CHANGED = "type_changed"
    NULLABILITY_TIGHTENED = "nullability_tightened"
    NULLABILITY_RELAXED = "nullability_relaxed"


class Severity(str, Enum):
    NON_BREAKING = "non_breaking"
    BREAKING = "breaking"


class ColumnSchema(BaseModel):
    name: str = Field(min_length=1, max_length=256)
    data_type: str = Field(min_length=1, max_length=256)
    nullable: bool = True


class DatasetSchema(BaseModel):
    dataset_urn: str = Field(min_length=1, max_length=2048, pattern=r"^urn:li:dataset:\(.+\)$")
    columns: List[ColumnSchema] = Field(max_length=5000)

    @model_validator(mode="after")
    def unique_columns(self) -> "DatasetSchema":
        names = [column.name for column in self.columns]
        if len(names) != len(set(names)):
            raise ValueError("column names must be unique")
        return self


class SchemaChange(BaseModel):
    column: str
    kind: ChangeKind
    severity: Severity
    old_type: Optional[str] = None
    new_type: Optional[str] = None


class SchemaDiff(BaseModel):
    dataset_urn: str
    changes: List[SchemaChange]

    @property
    def breaking(self) -> bool:
        return any(change.severity == Severity.BREAKING for change in self.changes)


class LineageImpact(BaseModel):
    downstream_urns: List[str] = Field(default_factory=list)
    truncated: bool = False


class DbtContractFact(BaseModel):
    model: str = Field(min_length=1, max_length=2048)
    column: str = Field(min_length=1, max_length=256)
    expected_type: str = Field(min_length=1, max_length=256)
    enforced: bool


class RepositoryUsageFact(BaseModel):
    file_path: str = Field(min_length=1, max_length=4096)
    model: str = Field(min_length=1, max_length=2048)
    column: str = Field(min_length=1, max_length=256)
    reference_count: int = Field(ge=0)


class RepairDecision(str, Enum):
    SAFE = "safe"
    UNSAFE = "unsafe"
    NO_REPAIR = "no_repair"
    CONFLICTED = "conflicted"
    NEEDS_REVIEW = "needs_review"


class RepairAction(BaseModel):
    action: str
    column: str
    details: Dict[str, str] = Field(default_factory=dict)


class RepairPlan(BaseModel):
    decision: RepairDecision
    reason: str
    actions: List[RepairAction] = Field(default_factory=list)
    impacted_urns: List[str] = Field(default_factory=list)


class AnalyzeRequest(BaseModel):
    before: DatasetSchema
    after: DatasetSchema
    max_downstream_nodes: int = Field(default=100, ge=1, le=1000)
    dbt_contracts: Optional[List[DbtContractFact]] = None
    repository_usages: Optional[List[RepositoryUsageFact]] = None

    @model_validator(mode="after")
    def same_dataset(self) -> "AnalyzeRequest":
        if self.before.dataset_urn != self.after.dataset_urn:
            raise ValueError("before and after must describe the same dataset")
        return self


class AnalyzeResponse(BaseModel):
    status: str
    diff: SchemaDiff
    impact: Optional[LineageImpact] = None
    repair: Optional[RepairPlan] = None
    detail: Optional[str] = None


class EvidenceCollectionRequest(BaseModel):
    dataset_urn: str = Field(min_length=1, max_length=2048, pattern=r"^urn:li:dataset:\(.+\)$")
    max_files: int = Field(default=2000, ge=1, le=20000)


class EvidenceCollection(BaseModel):
    status: str
    dataset_name: Optional[str] = None
    dbt_contracts: List[DbtContractFact] = Field(default_factory=list)
    repository_usages: List[RepositoryUsageFact] = Field(default_factory=list)
    notes: List[str] = Field(default_factory=list)
    detail: Optional[str] = None


class DependencyReadiness(BaseModel):
    ready: bool
    detail: str


class ReadinessResponse(BaseModel):
    status: str
    datahub: DependencyReadiness
    github: DependencyReadiness
    dbt: DependencyReadiness
