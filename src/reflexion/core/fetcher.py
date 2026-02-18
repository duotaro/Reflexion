"""lf-cli 出力 → 内部モデル変換モジュール。

LfCliRunner の JSON 出力を Pydantic モデルに変換する。
パース部分は lf-cli の出力フォーマットに合わせた変換関数に分離し、
フォーマット変更時の影響範囲を限定する。
"""

from reflexion.models.trace import Observation, Score, Trace
from reflexion.services.lfcli import LfCliRunner


def _convert_trace(data: dict) -> Trace:
    """lf-cli のトレース JSON を Trace モデルに変換する。

    Args:
        data: lf-cli の traces list/get の出力の1要素。

    Returns:
        Trace モデル。
    """
    observations = [_convert_observation(obs) for obs in data.get("observations", [])]
    scores = [_convert_score(score) for score in data.get("scores", [])]

    return Trace(
        id=data["id"],
        name=data["name"],
        status=data["status"],
        input=data.get("input"),
        output=data.get("output"),
        start_time=data.get("startTime"),
        end_time=data.get("endTime"),
        latency=data.get("latency"),
        total_cost=data.get("totalCost"),
        observations=observations,
        scores=scores,
    )


def _convert_observation(data: dict) -> Observation:
    """lf-cli のオブザベーション JSON を Observation モデルに変換する。

    Args:
        data: lf-cli の observations list の出力の1要素。

    Returns:
        Observation モデル。
    """
    usage = data.get("usage", {}) or {}

    return Observation(
        id=data["id"],
        trace_id=data["traceId"],
        name=data["name"],
        type=data["type"],
        start_time=data.get("startTime"),
        end_time=data.get("endTime"),
        input=data.get("input"),
        output=data.get("output"),
        model=data.get("model"),
        usage_input_tokens=usage.get("inputTokens"),
        usage_output_tokens=usage.get("outputTokens"),
        usage_total_tokens=usage.get("totalTokens"),
    )


def _convert_score(data: dict) -> Score:
    """lf-cli のスコア JSON を Score モデルに変換する。

    Args:
        data: lf-cli の scores list の出力の1要素。

    Returns:
        Score モデル。
    """
    return Score(
        id=data["id"],
        name=data["name"],
        value=data["value"],
        trace_id=data["traceId"],
        comment=data.get("comment"),
    )


class LangfuseFetcher:
    """lf-cli の JSON 出力を内部モデルに変換する。"""

    def __init__(self, runner: LfCliRunner) -> None:
        """初期化。

        Args:
            runner: lf-cli の実行ランナー。
        """
        self.runner = runner

    def fetch_traces(
        self,
        period: str = "24h",
        name: str | None = None,
        limit: int = 500,
    ) -> list[Trace]:
        """lf traces list → Trace モデルのリスト。

        Args:
            period: 分析期間（例: "24h"）。
            name: トレース名フィルタ。
            limit: 取得件数。

        Returns:
            Trace モデルのリスト。
        """
        raw_traces = self.runner.traces_list(
            limit=limit,
            from_period=period,
            name=name,
        )
        return [_convert_trace(t) for t in raw_traces]

    def fetch_trace_detail(self, trace_id: str) -> Trace:
        """lf traces get → Trace モデル（observations 含む）。

        Args:
            trace_id: トレース ID。

        Returns:
            observations と scores を含む Trace モデル。
        """
        raw = self.runner.traces_get(trace_id)
        return _convert_trace(raw)

    def fetch_scores(self) -> list[Score]:
        """lf scores list → Score モデルのリスト。

        Returns:
            Score モデルのリスト。
        """
        raw_scores = self.runner.scores_list()
        return [_convert_score(s) for s in raw_scores]
