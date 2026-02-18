"""トレース関連のデータモデル。"""

from datetime import datetime

from pydantic import BaseModel


class Score(BaseModel):
    """Langfuseのスコアデータ。"""

    id: str
    name: str
    value: float
    trace_id: str
    comment: str | None = None


class Observation(BaseModel):
    """Langfuseのオブザベーションデータ。"""

    id: str
    trace_id: str
    name: str
    type: str
    start_time: datetime | None = None
    end_time: datetime | None = None
    input: str | None = None
    output: str | None = None
    model: str | None = None
    usage_input_tokens: int | None = None
    usage_output_tokens: int | None = None
    usage_total_tokens: int | None = None


class Trace(BaseModel):
    """Langfuseのトレースデータ。"""

    id: str
    name: str
    status: str
    input: str | None = None
    output: str | None = None
    start_time: datetime | None = None
    end_time: datetime | None = None
    latency: float | None = None
    total_cost: float | None = None
    observations: list[Observation] = []
    scores: list[Score] = []
