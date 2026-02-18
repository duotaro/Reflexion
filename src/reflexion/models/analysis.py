"""分析レポート関連のデータモデル。"""

from datetime import datetime

from pydantic import BaseModel

from reflexion.models.issue import Issue


class AnalysisReport(BaseModel):
    """トレース分析の結果レポート。"""

    issues: list[Issue] = []
    total_traces: int = 0
    analyzed_at: datetime | None = None
    period: str = ""
    summary: str = ""
