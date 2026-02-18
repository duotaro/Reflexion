"""RegressionService のテスト（TDD: 実装前に書く）。

ウォッチリスト管理、スナップショット比較、リグレッション検出のテスト。
"""

import json
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import pytest

from reflexion.models.analysis import AnalysisReport
from reflexion.models.issue import Issue, IssueType, Severity
from reflexion.models.regression import MetricsSnapshot, WatchlistEntry
from reflexion.models.trace import Observation, Score, Trace
from reflexion.services.regression import RegressionService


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


def _make_issue(
    issue_type: IssueType = IssueType.HIGH_ERROR_RATE,
    severity: Severity = Severity.HIGH,
    title: str = "高エラー率を検出",
    trace_ids: list[str] | None = None,
    details: dict | None = None,
) -> Issue:
    """テスト用 Issue を生成する。"""
    return Issue(
        type=issue_type,
        severity=severity,
        title=title,
        description="テスト用の問題",
        affected_trace_ids=trace_ids or ["t1", "t2"],
        details=details or {"error_rate": 0.15, "threshold": 0.10},
    )


@pytest.fixture
def tmp_history_dir(tmp_path: Path) -> Path:
    """テスト用の一時 reflex-history ディレクトリを返す。"""
    history_dir = tmp_path / "reflex-history"
    history_dir.mkdir()
    return history_dir


@pytest.fixture
def service(tmp_history_dir: Path) -> RegressionService:
    """テスト用の RegressionService を返す。"""
    return RegressionService(history_dir=str(tmp_history_dir))


# === ウォッチリスト CRUD テスト ===


class TestWatchlistCRUD:
    """ウォッチリストの基本操作テスト。"""

    def test_load_watchlist_empty(self, service: RegressionService) -> None:
        """ウォッチリストファイルがない場合、空リストを返す。"""
        result = service.load_watchlist()
        assert result == []

    def test_add_to_watchlist(self, service: RegressionService) -> None:
        """Issue をウォッチリストに追加できる。"""
        issue = _make_issue()
        entry = service.add_to_watchlist(issue, trace_ids=["t1", "t2"])

        assert isinstance(entry, WatchlistEntry)
        assert entry.issue_type == IssueType.HIGH_ERROR_RATE
        assert entry.title == "高エラー率を検出"
        assert entry.related_trace_ids == ["t1", "t2"]
        assert entry.resolved is False

    def test_add_to_watchlist_saves_to_file(
        self, service: RegressionService, tmp_history_dir: Path
    ) -> None:
        """ウォッチリストに追加するとファイルに保存される。"""
        issue = _make_issue()
        service.add_to_watchlist(issue, trace_ids=["t1"])

        watchlist_file = tmp_history_dir / "watchlist.json"
        assert watchlist_file.exists()

        data = json.loads(watchlist_file.read_text())
        assert len(data) == 1
        assert data[0]["issue_type"] == "high_error_rate"

    def test_load_watchlist_returns_entries(
        self, service: RegressionService
    ) -> None:
        """保存したウォッチリストを読み込める。"""
        issue1 = _make_issue(issue_type=IssueType.HIGH_ERROR_RATE)
        issue2 = _make_issue(
            issue_type=IssueType.LOW_SCORE, title="低スコア検出"
        )
        service.add_to_watchlist(issue1, trace_ids=["t1"])
        service.add_to_watchlist(issue2, trace_ids=["t2"])

        entries = service.load_watchlist()
        assert len(entries) == 2
        types = {e.issue_type for e in entries}
        assert IssueType.HIGH_ERROR_RATE in types
        assert IssueType.LOW_SCORE in types

    def test_add_to_watchlist_stores_detection_condition(
        self, service: RegressionService
    ) -> None:
        """Issue の details が detection_condition として保存される。"""
        issue = _make_issue(
            details={"error_rate": 0.15, "threshold": 0.10}
        )
        entry = service.add_to_watchlist(issue, trace_ids=["t1"])
        assert entry.detection_condition == {
            "error_rate": 0.15,
            "threshold": 0.10,
        }

    def test_resolve_entry(self, service: RegressionService) -> None:
        """エントリを resolved にできる。"""
        issue = _make_issue()
        entry = service.add_to_watchlist(issue, trace_ids=["t1"])

        service.resolve_entry(entry.id)

        entries = service.load_watchlist()
        assert len(entries) == 1
        assert entries[0].resolved is True


# === リグレッション検出テスト ===


class TestCheckRegressions:
    """check_regressions() のテスト。"""

    def test_no_watchlist_returns_empty(
        self, service: RegressionService
    ) -> None:
        """ウォッチリストが空なら空リストを返す。"""
        traces = [_make_trace()]
        result = service.check_regressions(traces)
        assert result == []

    def test_detect_high_error_rate_regression(
        self, service: RegressionService
    ) -> None:
        """HIGH_ERROR_RATE の再発を検出する。"""
        # ウォッチリストにエラー率の問題を登録
        issue = _make_issue(
            issue_type=IssueType.HIGH_ERROR_RATE,
            details={"error_rate": 0.15, "threshold": 0.10},
        )
        service.add_to_watchlist(issue, trace_ids=["old-t1"])

        # 現在のトレース: エラー率が高い
        traces = [
            _make_trace(trace_id="t1", status="ERROR"),
            _make_trace(trace_id="t2", status="ERROR"),
            _make_trace(trace_id="t3", status="OK"),
        ]

        result = service.check_regressions(traces)
        assert len(result) == 1
        assert result[0].is_regression is True
        assert result[0].type == IssueType.HIGH_ERROR_RATE
        assert "[リグレッション]" in result[0].title

    def test_no_regression_when_error_rate_below_threshold(
        self, service: RegressionService
    ) -> None:
        """エラー率が閾値以下なら再発とみなさない。"""
        issue = _make_issue(
            issue_type=IssueType.HIGH_ERROR_RATE,
            details={"error_rate": 0.15, "threshold": 0.10},
        )
        service.add_to_watchlist(issue, trace_ids=["old-t1"])

        # エラーなしのトレース
        traces = [
            _make_trace(trace_id="t1", status="OK"),
            _make_trace(trace_id="t2", status="OK"),
        ]

        result = service.check_regressions(traces)
        assert result == []

    def test_detect_low_score_regression(
        self, service: RegressionService
    ) -> None:
        """LOW_SCORE の再発を検出する。"""
        issue = _make_issue(
            issue_type=IssueType.LOW_SCORE,
            title="低スコア検出",
            details={"threshold": 3.0},
        )
        service.add_to_watchlist(issue, trace_ids=["old-t1"])

        traces = [
            _make_trace(
                trace_id="t1",
                scores=[
                    Score(
                        id="s1",
                        name="quality",
                        value=2.0,
                        trace_id="t1",
                    )
                ],
            ),
        ]

        result = service.check_regressions(traces)
        assert len(result) == 1
        assert result[0].is_regression is True
        assert result[0].type == IssueType.LOW_SCORE

    def test_resolved_entry_not_checked(
        self, service: RegressionService
    ) -> None:
        """resolved=True のエントリはチェックしない。"""
        issue = _make_issue()
        entry = service.add_to_watchlist(issue, trace_ids=["t1"])
        service.resolve_entry(entry.id)

        traces = [
            _make_trace(trace_id="t1", status="ERROR"),
            _make_trace(trace_id="t2", status="ERROR"),
        ]

        result = service.check_regressions(traces)
        assert result == []

    def test_consecutive_clear_increments(
        self, service: RegressionService
    ) -> None:
        """再発なしの場合 consecutive_clear_count が増える。"""
        issue = _make_issue(
            issue_type=IssueType.HIGH_ERROR_RATE,
            details={"error_rate": 0.15, "threshold": 0.10},
        )
        service.add_to_watchlist(issue, trace_ids=["old-t1"])

        # 問題なしのトレース
        traces = [_make_trace(trace_id="t1", status="OK")]

        service.check_regressions(traces)
        entries = service.load_watchlist()
        assert entries[0].consecutive_clear_count == 1

    def test_auto_resolve_after_three_clears(
        self, service: RegressionService
    ) -> None:
        """3回連続で再発なしなら自動で resolved=True。"""
        issue = _make_issue(
            issue_type=IssueType.HIGH_ERROR_RATE,
            details={"error_rate": 0.15, "threshold": 0.10},
        )
        service.add_to_watchlist(issue, trace_ids=["old-t1"])

        traces = [_make_trace(trace_id="t1", status="OK")]

        # 3回チェック
        for _ in range(3):
            service.check_regressions(traces)

        entries = service.load_watchlist()
        assert entries[0].resolved is True

    def test_regression_resets_clear_count(
        self, service: RegressionService
    ) -> None:
        """再発検出時は consecutive_clear_count がリセットされる。"""
        issue = _make_issue(
            issue_type=IssueType.HIGH_ERROR_RATE,
            details={"error_rate": 0.15, "threshold": 0.10},
        )
        service.add_to_watchlist(issue, trace_ids=["old-t1"])

        # 1回クリア
        ok_traces = [_make_trace(trace_id="t1", status="OK")]
        service.check_regressions(ok_traces)

        entries = service.load_watchlist()
        assert entries[0].consecutive_clear_count == 1

        # 次に再発
        error_traces = [
            _make_trace(trace_id="t1", status="ERROR"),
            _make_trace(trace_id="t2", status="ERROR"),
        ]
        service.check_regressions(error_traces)

        entries = service.load_watchlist()
        assert entries[0].consecutive_clear_count == 0


# === スナップショットテスト ===


class TestSnapshots:
    """スナップショット保存・読み込み・比較のテスト。"""

    def test_save_snapshot(
        self, service: RegressionService, tmp_history_dir: Path
    ) -> None:
        """スナップショットをファイルに保存できる。"""
        report = AnalysisReport(
            issues=[_make_issue()],
            total_traces=10,
            analyzed_at=datetime(2026, 2, 18, 12, 0, 0),
            period="24h",
        )
        traces = [
            _make_trace(trace_id=f"t{i}", latency=1.0, total_cost=0.01)
            for i in range(10)
        ]

        snapshot = service.save_snapshot(report, traces)

        assert isinstance(snapshot, MetricsSnapshot)
        assert snapshot.total_traces == 10
        assert snapshot.issue_count == 1

        # ファイルが保存されていること
        snapshots_dir = tmp_history_dir / "snapshots"
        assert snapshots_dir.exists()
        files = list(snapshots_dir.glob("*.json"))
        assert len(files) == 1

    def test_load_latest_snapshot_none(
        self, service: RegressionService
    ) -> None:
        """スナップショットがない場合は None を返す。"""
        result = service.load_latest_snapshot()
        assert result is None

    def test_load_latest_snapshot(
        self, service: RegressionService
    ) -> None:
        """最新のスナップショットを読み込める。"""
        report = AnalysisReport(
            issues=[],
            total_traces=5,
            analyzed_at=datetime(2026, 2, 18, 12, 0, 0),
            period="24h",
        )
        traces = [_make_trace(trace_id=f"t{i}") for i in range(5)]
        service.save_snapshot(report, traces)

        result = service.load_latest_snapshot()
        assert result is not None
        assert result.total_traces == 5

    def test_save_snapshot_calculates_metrics(
        self, service: RegressionService
    ) -> None:
        """スナップショット保存時にメトリクスが計算される。"""
        report = AnalysisReport(
            issues=[_make_issue(), _make_issue(issue_type=IssueType.LOW_SCORE)],
            total_traces=10,
            analyzed_at=datetime(2026, 2, 18, 12, 0, 0),
            period="24h",
        )
        traces = [
            _make_trace(trace_id="t1", status="ERROR", latency=2.0, total_cost=0.05),
            _make_trace(trace_id="t2", status="ERROR", latency=3.0, total_cost=0.10),
            _make_trace(
                trace_id="t3",
                status="OK",
                latency=1.0,
                total_cost=0.01,
                scores=[
                    Score(id="s1", name="q", value=4.0, trace_id="t3")
                ],
            ),
            _make_trace(
                trace_id="t4",
                status="OK",
                latency=1.5,
                total_cost=0.02,
                scores=[
                    Score(id="s2", name="q", value=3.0, trace_id="t4")
                ],
            ),
        ]

        snapshot = service.save_snapshot(report, traces)

        assert snapshot.error_rate == 0.5  # 2/4
        assert snapshot.avg_latency == pytest.approx(1.875)  # (2+3+1+1.5)/4
        assert snapshot.avg_cost == pytest.approx(0.045)  # (0.05+0.10+0.01+0.02)/4
        assert snapshot.avg_score == pytest.approx(3.5)  # (4+3)/2
        assert snapshot.issue_count == 2

    def test_compare_no_degradation(
        self, service: RegressionService
    ) -> None:
        """劣化なしの場合は空リストを返す。"""
        previous = MetricsSnapshot(
            snapshot_id="prev",
            captured_at=datetime(2026, 2, 17),
            period="24h",
            total_traces=10,
            error_rate=0.2,
            avg_latency=2.0,
            avg_score=4.0,
            avg_cost=0.01,
            issue_count=2,
        )
        current = MetricsSnapshot(
            snapshot_id="curr",
            captured_at=datetime(2026, 2, 18),
            period="24h",
            total_traces=10,
            error_rate=0.1,
            avg_latency=1.5,
            avg_score=4.5,
            avg_cost=0.01,
            issue_count=1,
        )

        warnings = service.compare_with_snapshot(current, previous)
        assert warnings == []

    def test_compare_error_rate_increase(
        self, service: RegressionService
    ) -> None:
        """エラー率上昇を検出する。"""
        previous = MetricsSnapshot(
            snapshot_id="prev",
            captured_at=datetime(2026, 2, 17),
            period="24h",
            total_traces=10,
            error_rate=0.1,
            avg_latency=1.0,
            avg_score=4.0,
            avg_cost=0.01,
            issue_count=1,
        )
        current = MetricsSnapshot(
            snapshot_id="curr",
            captured_at=datetime(2026, 2, 18),
            period="24h",
            total_traces=10,
            error_rate=0.3,
            avg_latency=1.0,
            avg_score=4.0,
            avg_cost=0.01,
            issue_count=2,
        )

        warnings = service.compare_with_snapshot(current, previous)
        assert len(warnings) >= 1
        assert any("エラー率" in w for w in warnings)

    def test_compare_score_decrease(
        self, service: RegressionService
    ) -> None:
        """平均スコア低下を検出する。"""
        previous = MetricsSnapshot(
            snapshot_id="prev",
            captured_at=datetime(2026, 2, 17),
            period="24h",
            total_traces=10,
            error_rate=0.1,
            avg_latency=1.0,
            avg_score=4.0,
            avg_cost=0.01,
            issue_count=1,
        )
        current = MetricsSnapshot(
            snapshot_id="curr",
            captured_at=datetime(2026, 2, 18),
            period="24h",
            total_traces=10,
            error_rate=0.1,
            avg_latency=1.0,
            avg_score=3.0,
            avg_cost=0.01,
            issue_count=1,
        )

        warnings = service.compare_with_snapshot(current, previous)
        assert any("スコア" in w for w in warnings)

    def test_compare_latency_increase_over_20_percent(
        self, service: RegressionService
    ) -> None:
        """平均レイテンシ 20%超上昇を検出する。"""
        previous = MetricsSnapshot(
            snapshot_id="prev",
            captured_at=datetime(2026, 2, 17),
            period="24h",
            total_traces=10,
            error_rate=0.1,
            avg_latency=1.0,
            avg_score=4.0,
            avg_cost=0.01,
            issue_count=1,
        )
        current = MetricsSnapshot(
            snapshot_id="curr",
            captured_at=datetime(2026, 2, 18),
            period="24h",
            total_traces=10,
            error_rate=0.1,
            avg_latency=1.5,
            avg_score=4.0,
            avg_cost=0.01,
            issue_count=1,
        )

        warnings = service.compare_with_snapshot(current, previous)
        assert any("レイテンシ" in w for w in warnings)

    def test_compare_latency_increase_under_20_percent_no_warning(
        self, service: RegressionService
    ) -> None:
        """レイテンシ上昇が 20%以下なら警告なし。"""
        previous = MetricsSnapshot(
            snapshot_id="prev",
            captured_at=datetime(2026, 2, 17),
            period="24h",
            total_traces=10,
            error_rate=0.1,
            avg_latency=1.0,
            avg_score=4.0,
            avg_cost=0.01,
            issue_count=1,
        )
        current = MetricsSnapshot(
            snapshot_id="curr",
            captured_at=datetime(2026, 2, 18),
            period="24h",
            total_traces=10,
            error_rate=0.1,
            avg_latency=1.15,
            avg_score=4.0,
            avg_cost=0.01,
            issue_count=1,
        )

        warnings = service.compare_with_snapshot(current, previous)
        assert not any("レイテンシ" in w for w in warnings)

    def test_compare_handles_none_values(
        self, service: RegressionService
    ) -> None:
        """None 値のメトリクスはスキップされる。"""
        previous = MetricsSnapshot(
            snapshot_id="prev",
            captured_at=datetime(2026, 2, 17),
            period="24h",
            total_traces=10,
            error_rate=0.1,
            avg_latency=None,
            avg_score=None,
            avg_cost=None,
            issue_count=1,
        )
        current = MetricsSnapshot(
            snapshot_id="curr",
            captured_at=datetime(2026, 2, 18),
            period="24h",
            total_traces=10,
            error_rate=0.1,
            avg_latency=None,
            avg_score=None,
            avg_cost=None,
            issue_count=1,
        )

        warnings = service.compare_with_snapshot(current, previous)
        assert warnings == []


# === Analyzer 統合テスト ===


class TestAnalyzerIntegration:
    """TraceAnalyzer と RegressionService の統合テスト。"""

    def test_analyzer_with_regression_service(
        self, service: RegressionService
    ) -> None:
        """Analyzer にリグレッションサービスを渡すと、リグレッション Issue が追加される。"""
        from reflexion.core.analyzer import TraceAnalyzer
        from reflexion.services.config import AnalysisConfig

        # ウォッチリストにエラー率の問題を登録
        issue = _make_issue(
            issue_type=IssueType.HIGH_ERROR_RATE,
            details={"error_rate": 0.15, "threshold": 0.10},
        )
        service.add_to_watchlist(issue, trace_ids=["old-t1"])

        # 50% エラー率のトレース
        traces = [
            _make_trace(trace_id="t1", status="ERROR"),
            _make_trace(trace_id="t2", status="OK"),
        ]

        config = AnalysisConfig(error_rate_threshold=0.10)
        analyzer = TraceAnalyzer(config=config, regression_service=service)
        report = analyzer.analyze(traces)

        # 通常の検出 + リグレッション検出
        regression_issues = [i for i in report.issues if i.is_regression]
        assert len(regression_issues) >= 1

    def test_analyzer_without_regression_service(self) -> None:
        """regression_service=None の場合、従来通り動作する。"""
        from reflexion.core.analyzer import TraceAnalyzer
        from reflexion.services.config import AnalysisConfig

        traces = [
            _make_trace(trace_id="t1", status="ERROR"),
            _make_trace(trace_id="t2", status="OK"),
        ]

        config = AnalysisConfig(error_rate_threshold=0.10)
        analyzer = TraceAnalyzer(config=config)
        report = analyzer.analyze(traces)

        # リグレッション Issue はない
        regression_issues = [i for i in report.issues if i.is_regression]
        assert len(regression_issues) == 0


# === Applier 統合テスト ===


class TestApplierIntegration:
    """Applier と RegressionService の統合テスト。"""

    def test_applier_registers_watchlist_on_apply(
        self, service: RegressionService, tmp_path: Path
    ) -> None:
        """Applier が適用時にウォッチリストに登録する。"""
        from unittest.mock import MagicMock

        from reflexion.core.applier import Applier
        from reflexion.models.improvement import (
            Improvement,
            ImprovementCategory,
            Risk,
        )
        from reflexion.services.config import SafetyConfig

        mock_git = MagicMock()
        mock_git.is_available.return_value = False
        mock_git.working_dir = str(tmp_path)

        mock_verifier = MagicMock()

        config = SafetyConfig(
            auto_approve=True,
            create_branch=False,
            require_tests=False,
        )

        # ダミーファイルを作成
        target_file = tmp_path / "prompts" / "system.md"
        target_file.parent.mkdir(parents=True, exist_ok=True)
        target_file.write_text("You are a helpful assistant.")

        improvements = [
            Improvement(
                category=ImprovementCategory.PROMPT_TUNING,
                risk=Risk.LOW,
                title="プロンプト改善",
                description="出力フォーマットの指示を追加",
                target_file="prompts/system.md",
                diff="--- a/prompts/system.md\n+++ b/prompts/system.md\n@@ -1 +1,2 @@\n You are a helpful assistant.\n+Always respond in JSON format.",
            ),
        ]

        # issues を設定
        issues = [_make_issue()]

        applier = Applier(
            git=mock_git,
            verifier=mock_verifier,
            config=config,
            regression_service=service,
        )
        applier.apply(improvements, issues=issues)

        # ウォッチリストに登録されていること
        entries = service.load_watchlist()
        assert len(entries) >= 1
