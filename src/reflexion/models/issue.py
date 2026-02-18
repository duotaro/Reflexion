"""問題検出関連のデータモデル。"""

from enum import StrEnum

from pydantic import BaseModel


class IssueType(StrEnum):
    """検出される問題の種類。"""

    HIGH_ERROR_RATE = "high_error_rate"
    HIGH_LATENCY = "high_latency"
    TOKEN_WASTE = "token_waste"
    LOW_SCORE = "low_score"
    REPEATED_FAILURE = "repeated_failure"
    COST_ANOMALY = "cost_anomaly"


class Severity(StrEnum):
    """問題の深刻度。"""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class Issue(BaseModel):
    """検出された問題。"""

    type: IssueType
    severity: Severity
    title: str
    description: str
    affected_trace_ids: list[str] = []
    details: dict | None = None
    is_regression: bool = False
