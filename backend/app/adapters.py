import os
from typing import List, Protocol

from .models import LineageImpact


class LineageAdapter(Protocol):
    def downstream(self, dataset_urn: str, limit: int) -> LineageImpact:
        ...


class DataHubLineageAdapter:
    def __init__(self) -> None:
        try:
            from datahub.sdk.main_client import DataHubClient
        except ImportError as exc:
            raise RuntimeError("DataHub adapter unavailable: install lineagefix-backend[datahub]") from exc

        server = os.getenv("DATAHUB_GMS_URL")
        token = os.getenv("DATAHUB_GMS_TOKEN") or os.getenv("DATAHUB_TOKEN")
        if not server or not token:
            raise RuntimeError("DataHub adapter is not configured: set DATAHUB_GMS_URL and DATAHUB_GMS_TOKEN")
        self._client = DataHubClient(server=server, token=token)

    def downstream(self, dataset_urn: str, limit: int) -> LineageImpact:
        try:
            results = self._client.lineage.get_lineage(
                source_urn=dataset_urn,
                direction="downstream",
                max_hops=2,
                count=limit,
            )
        except Exception as exc:
            raise RuntimeError(f"DataHub lineage query failed: {type(exc).__name__}") from exc

        downstream_urns = [result.urn for result in results[:limit]]
        return LineageImpact(downstream_urns=downstream_urns, truncated=len(results) >= limit)


class BoundedLineageAdapter:
    def __init__(self, delegate: LineageAdapter) -> None:
        self.delegate = delegate

    def downstream(self, dataset_urn: str, limit: int) -> LineageImpact:
        impact = self.delegate.downstream(dataset_urn, limit)
        urns: List[str] = impact.downstream_urns[:limit]
        return LineageImpact(downstream_urns=urns, truncated=impact.truncated or len(impact.downstream_urns) > limit)
