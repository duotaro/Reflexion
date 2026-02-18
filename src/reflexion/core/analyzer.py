"""トレース分析・問題検出モジュール。

list[Trace] を受け取り、6つの検出パターンで問題を検出する。
Fetcher の実装に依存しない純粋な分析ロジック。
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from datetime import datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from reflexion.services.regression import RegressionService

from reflexion.models.analysis import AnalysisReport
from reflexion.models.issue import Issue, IssueType, Severity
from reflexion.models.trace import Trace
from reflexion.services.config import AnalysisConfig


class TraceAnalyzer:
    """トレースデータを分析して問題を検出する。"""

    def __init__(
        self,
        config: AnalysisConfig | None = None,
        regression_service: RegressionService | None = None,
    ) -> None:
        """初期化。

        Args:
            config: 分析設定。None の場合はデフォルト設定を使用。
            regression_service: リグレッション防止サービス。None なら従来通り動作。
        """
        self.config = config or AnalysisConfig()
        self.regression_service = regression_service

    def analyze(self, traces: list[Trace]) -> AnalysisReport:
        """全検出メソッドを実行して統合レポートを返す。

        Args:
            traces: 分析対象のトレースリスト。

        Returns:
            全検出結果を統合した AnalysisReport。
        """
        if not traces:
            return AnalysisReport(
                issues=[],
                total_traces=0,
                analyzed_at=datetime.now(),
            )

        issues: list[Issue] = []
        issues.extend(self.detect_high_error_rate(traces))
        issues.extend(self.detect_high_latency(traces))
        issues.extend(self.detect_token_waste(traces))
        issues.extend(self.detect_low_scores(traces))
        issues.extend(self.detect_repeated_failures(traces))
        issues.extend(self.detect_cost_anomaly(traces))

        # リグレッションチェック（オプショナル）
        if self.regression_service is not None:
            regression_issues = self.regression_service.check_regressions(traces)
            issues.extend(regression_issues)

        return AnalysisReport(
            issues=issues,
            total_traces=len(traces),
            analyzed_at=datetime.now(),
        )

    def detect_high_error_rate(self, traces: list[Trace]) -> list[Issue]:
        """ERROR トレースが全体の閾値以上で Issue を返す。

        Args:
            traces: 分析対象のトレースリスト。

        Returns:
            検出された Issue のリスト（0 or 1件）。
        """
        if not traces:
            return []

        error_traces = [t for t in traces if t.status == "ERROR"]
        error_rate = len(error_traces) / len(traces)

        if error_rate >= self.config.error_rate_threshold:
            return [
                Issue(
                    type=IssueType.HIGH_ERROR_RATE,
                    severity=self._error_rate_severity(error_rate),
                    title="高エラー率を検出",
                    description=(
                        f"ERROR トレースが全体の {error_rate:.1%} を占めています "
                        f"（閾値: {self.config.error_rate_threshold:.1%}）。"
                    ),
                    affected_trace_ids=[t.id for t in error_traces],
                    details={
                        "error_rate": error_rate,
                        "error_count": len(error_traces),
                        "total_count": len(traces),
                        "threshold": self.config.error_rate_threshold,
                    },
                )
            ]
        return []

    def detect_high_latency(self, traces: list[Trace]) -> list[Issue]:
        """レイテンシが平均 +2σ 超のトレースを検出する。

        Args:
            traces: 分析対象のトレースリスト。

        Returns:
            検出された Issue のリスト（0 or 1件）。
        """
        latency_traces = [(t, t.latency) for t in traces if t.latency is not None]
        if len(latency_traces) < 2:
            return []

        latencies = [lat for _, lat in latency_traces]
        mean = statistics.mean(latencies)
        stdev = statistics.stdev(latencies)

        if stdev == 0:
            return []

        threshold = mean + self.config.latency_sigma * stdev
        anomalies = [t for t, lat in latency_traces if lat > threshold]

        if anomalies:
            return [
                Issue(
                    type=IssueType.HIGH_LATENCY,
                    severity=Severity.MEDIUM,
                    title="高レイテンシトレースを検出",
                    description=(
                        f"{len(anomalies)} 件のトレースでレイテンシが "
                        f"平均 +{self.config.latency_sigma}σ"
                        f"（{threshold:.2f}s）を超えています。"
                    ),
                    affected_trace_ids=[t.id for t in anomalies],
                    details={
                        "mean_latency": mean,
                        "stdev": stdev,
                        "threshold": threshold,
                    },
                )
            ]
        return []

    def detect_token_waste(self, traces: list[Trace]) -> list[Issue]:
        """出力トークンが平均 +2σ 超のトレースを検出する。

        Args:
            traces: 分析対象のトレースリスト。

        Returns:
            検出された Issue のリスト（0 or 1件）。
        """
        token_data: list[tuple[Trace, int]] = []
        for t in traces:
            total_output = sum(
                obs.usage_output_tokens
                for obs in t.observations
                if obs.usage_output_tokens is not None
            )
            if total_output > 0:
                token_data.append((t, total_output))

        if len(token_data) < 2:
            return []

        tokens = [tok for _, tok in token_data]
        mean = statistics.mean(tokens)
        stdev = statistics.stdev(tokens)

        if stdev == 0:
            return []

        threshold = mean + self.config.latency_sigma * stdev  # 同じ sigma 倍率を使用
        anomalies = [t for t, tok in token_data if tok > threshold]

        if anomalies:
            return [
                Issue(
                    type=IssueType.TOKEN_WASTE,
                    severity=Severity.MEDIUM,
                    title="トークン浪費トレースを検出",
                    description=(
                        f"{len(anomalies)} 件のトレースで出力トークンが "
                        f"平均 +{self.config.latency_sigma}σ を超えています。"
                    ),
                    affected_trace_ids=[t.id for t in anomalies],
                    details={
                        "mean_tokens": mean,
                        "stdev": stdev,
                        "threshold": threshold,
                    },
                )
            ]
        return []

    def detect_low_scores(self, traces: list[Trace]) -> list[Issue]:
        """スコアが閾値以下のトレースを検出する。

        Args:
            traces: 分析対象のトレースリスト。

        Returns:
            検出された Issue のリスト（0 or 1件）。
        """
        low_score_traces: list[Trace] = []
        for t in traces:
            if not t.scores:
                continue
            avg_score = statistics.mean(s.value for s in t.scores)
            if avg_score <= self.config.score_threshold:
                low_score_traces.append(t)

        if low_score_traces:
            return [
                Issue(
                    type=IssueType.LOW_SCORE,
                    severity=Severity.HIGH,
                    title="低スコアトレースを検出",
                    description=(
                        f"{len(low_score_traces)} 件のトレースでスコアが "
                        f"閾値（{self.config.score_threshold}）以下です。"
                    ),
                    affected_trace_ids=[t.id for t in low_score_traces],
                    details={
                        "threshold": self.config.score_threshold,
                        "low_score_count": len(low_score_traces),
                    },
                )
            ]
        return []

    def detect_repeated_failures(self, traces: list[Trace]) -> list[Issue]:
        """同一入力パターンでの繰り返し失敗を検出する。

        Args:
            traces: 分析対象のトレースリスト。

        Returns:
            検出された Issue のリスト（0 or 1件）。
        """
        error_traces = [t for t in traces if t.status == "ERROR" and t.input]

        # 入力テキストでグルーピング
        input_groups: dict[str, list[Trace]] = defaultdict(list)
        for t in error_traces:
            input_groups[t.input].append(t)  # type: ignore[arg-type]

        # 2回以上失敗した入力パターンを検出
        repeated: list[Trace] = []
        for group_traces in input_groups.values():
            if len(group_traces) >= 2:
                repeated.extend(group_traces)

        if repeated:
            return [
                Issue(
                    type=IssueType.REPEATED_FAILURE,
                    severity=Severity.HIGH,
                    title="反復的な失敗パターンを検出",
                    description=(
                        f"同一入力で {len(repeated)} 件の繰り返し失敗があります。"
                    ),
                    affected_trace_ids=[t.id for t in repeated],
                    details={
                        "repeated_count": len(repeated),
                    },
                )
            ]
        return []

    def detect_cost_anomaly(self, traces: list[Trace]) -> list[Issue]:
        """コストが平均 +3σ 超のトレースを検出する。

        Args:
            traces: 分析対象のトレースリスト。

        Returns:
            検出された Issue のリスト（0 or 1件）。
        """
        cost_traces = [(t, t.total_cost) for t in traces if t.total_cost is not None]
        if len(cost_traces) < 2:
            return []

        costs = [cost for _, cost in cost_traces]
        mean = statistics.mean(costs)
        stdev = statistics.stdev(costs)

        if stdev == 0:
            return []

        # コスト異常は 3σ で検出（より厳しい基準）
        threshold = mean + 3.0 * stdev
        anomalies = [t for t, cost in cost_traces if cost > threshold]

        if anomalies:
            return [
                Issue(
                    type=IssueType.COST_ANOMALY,
                    severity=Severity.HIGH,
                    title="コスト異常トレースを検出",
                    description=(
                        f"{len(anomalies)} 件のトレースでコストが "
                        f"平均 +3σ（{threshold:.4f}）を超えています。"
                    ),
                    affected_trace_ids=[t.id for t in anomalies],
                    details={
                        "mean_cost": mean,
                        "stdev": stdev,
                        "threshold": threshold,
                    },
                )
            ]
        return []

    @staticmethod
    def _error_rate_severity(error_rate: float) -> Severity:
        """エラー率から深刻度を判定する。

        Args:
            error_rate: エラー率（0.0-1.0）。

        Returns:
            Severity レベル。
        """
        if error_rate >= 0.5:
            return Severity.CRITICAL
        if error_rate >= 0.3:
            return Severity.HIGH
        return Severity.HIGH
