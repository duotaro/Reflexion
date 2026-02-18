"""TraceAnalyzer のテスト（TDD: 実装前に書く）。

6つの検出パターン + analyze 統合メソッドのテスト。
"""

from datetime import datetime

import pytest

from reflexion.core.analyzer import TraceAnalyzer
from reflexion.models.analysis import AnalysisReport
from reflexion.models.issue import Issue, IssueType, Severity
from reflexion.models.trace import Observation, Score, Trace
from reflexion.services.config import AnalysisConfig


# --- ヘルパー ---


def _make_trace(
    trace_id: str = "t1",
    name: str = "test",
    status: str = "OK",
    latency: float | None = 1.0,
    total_cost: float | None = 0.01,
    scores: list[Score] | None = None,
    observations: list[Observation] | None = None,
    input_text: str | None = "hello",
) -> Trace:
    """テスト用 Trace を生成する。"""
    return Trace(
        id=trace_id,
        name=name,
        status=status,
        input=input_text,
        output="world",
        start_time=datetime(2026, 2, 17, 10, 0, 0),
        end_time=datetime(2026, 2, 17, 10, 0, 1),
        latency=latency,
        total_cost=total_cost,
        observations=observations or [],
        scores=scores or [],
    )


def _make_observation(
    obs_id: str = "obs1",
    trace_id: str = "t1",
    output_tokens: int | None = 100,
) -> Observation:
    """テスト用 Observation を生成する。"""
    return Observation(
        id=obs_id,
        trace_id=trace_id,
        name="generation",
        type="GENERATION",
        usage_output_tokens=output_tokens,
    )


def _make_score(
    score_id: str = "s1",
    trace_id: str = "t1",
    value: float = 4.0,
    name: str = "quality",
) -> Score:
    """テスト用 Score を生成する。"""
    return Score(id=score_id, name=name, value=value, trace_id=trace_id)


# --- detect_high_error_rate ---


class TestDetectHighErrorRate:
    """エラー率検出のテスト。"""

    def test_detects_when_error_rate_exceeds_threshold(self) -> None:
        """ERROR トレースが全体の 10% 以上で Issue を返す。"""
        # 10件中2件ERROR = 20% > 10%
        traces = [_make_trace(trace_id=f"ok-{i}") for i in range(8)]
        traces += [
            _make_trace(trace_id="err-1", status="ERROR"),
            _make_trace(trace_id="err-2", status="ERROR"),
        ]

        analyzer = TraceAnalyzer()
        issues = analyzer.detect_high_error_rate(traces)

        assert len(issues) == 1
        assert issues[0].type == IssueType.HIGH_ERROR_RATE
        assert issues[0].severity in (Severity.HIGH, Severity.CRITICAL)
        assert "err-1" in issues[0].affected_trace_ids
        assert "err-2" in issues[0].affected_trace_ids

    def test_no_issue_when_below_threshold(self) -> None:
        """エラー率が閾値未満では Issue を返さない。"""
        # 20件中1件ERROR = 5% < 10%
        traces = [_make_trace(trace_id=f"ok-{i}") for i in range(19)]
        traces += [_make_trace(trace_id="err-1", status="ERROR")]

        analyzer = TraceAnalyzer()
        issues = analyzer.detect_high_error_rate(traces)

        assert len(issues) == 0

    def test_custom_threshold(self) -> None:
        """カスタム閾値を指定できる。"""
        # 10件中1件ERROR = 10% > 5%（カスタム閾値）
        traces = [_make_trace(trace_id=f"ok-{i}") for i in range(9)]
        traces += [_make_trace(trace_id="err-1", status="ERROR")]

        config = AnalysisConfig(error_rate_threshold=0.05)
        analyzer = TraceAnalyzer(config=config)
        issues = analyzer.detect_high_error_rate(traces)

        assert len(issues) == 1

    def test_exact_threshold(self) -> None:
        """閾値ちょうどの場合も Issue を返す。"""
        # 10件中1件ERROR = 10% == 10%
        traces = [_make_trace(trace_id=f"ok-{i}") for i in range(9)]
        traces += [_make_trace(trace_id="err-1", status="ERROR")]

        analyzer = TraceAnalyzer()
        issues = analyzer.detect_high_error_rate(traces)

        assert len(issues) == 1


# --- detect_high_latency ---


class TestDetectHighLatency:
    """高レイテンシ検出のテスト。"""

    def test_detects_latency_above_2sigma(self) -> None:
        """レイテンシが平均 +2σ 超のトレースを検出する。"""
        # 9件は latency=1.0、1件は latency=100.0（明らかに外れ値）
        traces = [_make_trace(trace_id=f"normal-{i}", latency=1.0) for i in range(9)]
        traces.append(_make_trace(trace_id="slow", latency=100.0))

        analyzer = TraceAnalyzer()
        issues = analyzer.detect_high_latency(traces)

        assert len(issues) == 1
        assert issues[0].type == IssueType.HIGH_LATENCY
        assert "slow" in issues[0].affected_trace_ids

    def test_no_issue_when_all_similar(self) -> None:
        """全トレースが同程度のレイテンシなら Issue なし。"""
        traces = [_make_trace(trace_id=f"t-{i}", latency=1.0 + i * 0.1) for i in range(10)]

        analyzer = TraceAnalyzer()
        issues = analyzer.detect_high_latency(traces)

        assert len(issues) == 0

    def test_skips_traces_without_latency(self) -> None:
        """latency が None のトレースはスキップする。"""
        traces = [_make_trace(trace_id=f"t-{i}", latency=1.0) for i in range(9)]
        traces.append(_make_trace(trace_id="no-latency", latency=None))

        analyzer = TraceAnalyzer()
        issues = analyzer.detect_high_latency(traces)

        assert len(issues) == 0


# --- detect_token_waste ---


class TestDetectTokenWaste:
    """トークン浪費検出のテスト。"""

    def test_detects_high_output_tokens(self) -> None:
        """出力トークンが平均 +2σ 超のトレースを検出する。"""
        normal_obs = [_make_observation(obs_id=f"obs-{i}", trace_id=f"t-{i}", output_tokens=100) for i in range(9)]
        traces = [
            _make_trace(trace_id=f"t-{i}", observations=[normal_obs[i]])
            for i in range(9)
        ]
        high_obs = _make_observation(obs_id="obs-high", trace_id="t-high", output_tokens=10000)
        traces.append(_make_trace(trace_id="t-high", observations=[high_obs]))

        analyzer = TraceAnalyzer()
        issues = analyzer.detect_token_waste(traces)

        assert len(issues) == 1
        assert issues[0].type == IssueType.TOKEN_WASTE
        assert "t-high" in issues[0].affected_trace_ids

    def test_no_issue_when_tokens_similar(self) -> None:
        """全トレースが同程度のトークン消費なら Issue なし。"""
        traces = []
        for i in range(10):
            obs = _make_observation(obs_id=f"obs-{i}", trace_id=f"t-{i}", output_tokens=100 + i * 5)
            traces.append(_make_trace(trace_id=f"t-{i}", observations=[obs]))

        analyzer = TraceAnalyzer()
        issues = analyzer.detect_token_waste(traces)

        assert len(issues) == 0

    def test_skips_traces_without_observations(self) -> None:
        """observations がないトレースはスキップする。"""
        traces = [_make_trace(trace_id=f"t-{i}") for i in range(10)]

        analyzer = TraceAnalyzer()
        issues = analyzer.detect_token_waste(traces)

        assert len(issues) == 0


# --- detect_low_scores ---


class TestDetectLowScores:
    """低スコア検出のテスト。"""

    def test_detects_low_score(self) -> None:
        """スコアが閾値以下を検出する。"""
        traces = [
            _make_trace(trace_id="good", scores=[_make_score("s1", "good", 4.5)]),
            _make_trace(trace_id="bad", scores=[_make_score("s2", "bad", 2.0)]),
        ]

        analyzer = TraceAnalyzer()
        issues = analyzer.detect_low_scores(traces)

        assert len(issues) == 1
        assert issues[0].type == IssueType.LOW_SCORE
        assert "bad" in issues[0].affected_trace_ids

    def test_no_issue_when_all_scores_high(self) -> None:
        """全スコアが閾値超ならIssue なし。"""
        traces = [
            _make_trace(trace_id=f"t-{i}", scores=[_make_score(f"s{i}", f"t-{i}", 4.0)])
            for i in range(5)
        ]

        analyzer = TraceAnalyzer()
        issues = analyzer.detect_low_scores(traces)

        assert len(issues) == 0

    def test_custom_score_threshold(self) -> None:
        """カスタムスコア閾値を指定できる。"""
        traces = [
            _make_trace(trace_id="t1", scores=[_make_score("s1", "t1", 3.5)]),
        ]

        config = AnalysisConfig(score_threshold=4.0)
        analyzer = TraceAnalyzer(config=config)
        issues = analyzer.detect_low_scores(traces)

        assert len(issues) == 1

    def test_skips_traces_without_scores(self) -> None:
        """スコアのないトレースはスキップする。"""
        traces = [_make_trace(trace_id=f"t-{i}") for i in range(5)]

        analyzer = TraceAnalyzer()
        issues = analyzer.detect_low_scores(traces)

        assert len(issues) == 0


# --- detect_repeated_failures ---


class TestDetectRepeatedFailures:
    """反復失敗検出のテスト。"""

    def test_detects_repeated_failures_with_same_input(self) -> None:
        """同一入力パターンでの繰り返し失敗を検出する。"""
        traces = [
            _make_trace(trace_id="f1", name="chat", status="ERROR", input_text="same input"),
            _make_trace(trace_id="f2", name="chat", status="ERROR", input_text="same input"),
            _make_trace(trace_id="ok1", name="chat", status="OK", input_text="different input"),
        ]

        analyzer = TraceAnalyzer()
        issues = analyzer.detect_repeated_failures(traces)

        assert len(issues) == 1
        assert issues[0].type == IssueType.REPEATED_FAILURE
        assert "f1" in issues[0].affected_trace_ids
        assert "f2" in issues[0].affected_trace_ids

    def test_no_issue_for_single_failure(self) -> None:
        """1回きりの失敗では Issue を返さない。"""
        traces = [
            _make_trace(trace_id="f1", status="ERROR", input_text="input A"),
            _make_trace(trace_id="f2", status="ERROR", input_text="input B"),
        ]

        analyzer = TraceAnalyzer()
        issues = analyzer.detect_repeated_failures(traces)

        assert len(issues) == 0

    def test_no_issue_when_no_errors(self) -> None:
        """エラーがなければ Issue なし。"""
        traces = [_make_trace(trace_id=f"t-{i}", input_text=f"input {i}") for i in range(5)]

        analyzer = TraceAnalyzer()
        issues = analyzer.detect_repeated_failures(traces)

        assert len(issues) == 0


# --- detect_cost_anomaly ---


class TestDetectCostAnomaly:
    """コスト異常検出のテスト。"""

    def test_detects_cost_above_3sigma(self) -> None:
        """コストが平均 +3σ 超のトレースを検出する。"""
        traces = [_make_trace(trace_id=f"normal-{i}", total_cost=0.01) for i in range(19)]
        traces.append(_make_trace(trace_id="expensive", total_cost=100.0))

        analyzer = TraceAnalyzer()
        issues = analyzer.detect_cost_anomaly(traces)

        assert len(issues) == 1
        assert issues[0].type == IssueType.COST_ANOMALY
        assert "expensive" in issues[0].affected_trace_ids

    def test_no_issue_when_costs_similar(self) -> None:
        """全トレースが同程度のコストなら Issue なし。"""
        traces = [_make_trace(trace_id=f"t-{i}", total_cost=0.01 + i * 0.001) for i in range(10)]

        analyzer = TraceAnalyzer()
        issues = analyzer.detect_cost_anomaly(traces)

        assert len(issues) == 0

    def test_skips_traces_without_cost(self) -> None:
        """total_cost が None のトレースはスキップする。"""
        traces = [_make_trace(trace_id=f"t-{i}", total_cost=0.01) for i in range(9)]
        traces.append(_make_trace(trace_id="no-cost", total_cost=None))

        analyzer = TraceAnalyzer()
        issues = analyzer.detect_cost_anomaly(traces)

        assert len(issues) == 0


# --- analyze (統合) ---


class TestAnalyze:
    """analyze 統合メソッドのテスト。"""

    def test_returns_analysis_report(self) -> None:
        """analyze は AnalysisReport を返す。"""
        traces = [_make_trace(trace_id=f"t-{i}") for i in range(10)]

        analyzer = TraceAnalyzer()
        report = analyzer.analyze(traces)

        assert isinstance(report, AnalysisReport)
        assert report.total_traces == 10

    def test_aggregates_all_issues(self) -> None:
        """全検出メソッドの Issue を統合する。"""
        # ERROR トレースが多い + コスト異常の複合ケース
        traces = [_make_trace(trace_id=f"ok-{i}", total_cost=0.01) for i in range(5)]
        traces += [
            _make_trace(trace_id=f"err-{i}", status="ERROR", total_cost=0.01)
            for i in range(5)
        ]
        traces.append(_make_trace(trace_id="expensive", total_cost=100.0))

        analyzer = TraceAnalyzer()
        report = analyzer.analyze(traces)

        # 少なくとも high_error_rate と cost_anomaly の Issue がある
        issue_types = {issue.type for issue in report.issues}
        assert IssueType.HIGH_ERROR_RATE in issue_types
        assert IssueType.COST_ANOMALY in issue_types

    def test_empty_traces(self) -> None:
        """空のトレースリストでは Issue なしの AnalysisReport を返す。"""
        analyzer = TraceAnalyzer()
        report = analyzer.analyze([])

        assert isinstance(report, AnalysisReport)
        assert report.total_traces == 0
        assert len(report.issues) == 0

    def test_all_traces_normal(self) -> None:
        """全トレース正常なら Issue なし。"""
        traces = [
            _make_trace(
                trace_id=f"t-{i}",
                latency=1.0,
                total_cost=0.01,
                scores=[_make_score(f"s{i}", f"t-{i}", 4.5)],
            )
            for i in range(10)
        ]

        analyzer = TraceAnalyzer()
        report = analyzer.analyze(traces)

        assert len(report.issues) == 0
