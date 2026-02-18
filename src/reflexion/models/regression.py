"""リグレッション防止関連のデータモデル。"""

from datetime import datetime

from pydantic import BaseModel, Field

from reflexion.models.issue import IssueType


class WatchlistEntry(BaseModel):
    """修正済み事象のウォッチリスト項目。"""

    id: str
    issue_type: IssueType
    title: str
    detection_condition: dict = Field(default_factory=dict)
    fixed_at: datetime
    related_trace_ids: list[str] = []
    resolved: bool = False
    consecutive_clear_count: int = 0


class MetricsSnapshot(BaseModel):
    """改善前後のメトリクスのスナップショット。"""

    snapshot_id: str
    captured_at: datetime
    period: str
    total_traces: int
    error_rate: float
    avg_latency: float | None = None
    avg_score: float | None = None
    avg_cost: float | None = None
    issue_count: int
