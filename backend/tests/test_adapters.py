from app.adapters import BoundedLineageAdapter
from app.models import LineageImpact


class RecordingLineageAdapter:
    def __init__(self, impact: LineageImpact) -> None:
        self.impact = impact
        self.calls = []

    def downstream(self, dataset_urn: str, limit: int) -> LineageImpact:
        self.calls.append((dataset_urn, limit))
        return self.impact


def test_bounded_adapter_caps_results_and_marks_truncation():
    delegate = RecordingLineageAdapter(LineageImpact(downstream_urns=["urn:one", "urn:two", "urn:three"]))
    result = BoundedLineageAdapter(delegate).downstream("urn:source", 2)
    assert result.downstream_urns == ["urn:one", "urn:two"]
    assert result.truncated
    assert delegate.calls == [("urn:source", 2)]


def test_bounded_adapter_preserves_upstream_truncation():
    delegate = RecordingLineageAdapter(LineageImpact(downstream_urns=["urn:one"], truncated=True))
    result = BoundedLineageAdapter(delegate).downstream("urn:source", 2)
    assert result.downstream_urns == ["urn:one"]
    assert result.truncated
