"""リグレッション防止サービス。

ウォッチリスト管理、スナップショット比較、リグレッション検出を担当する。
"""

import json
import statistics
import uuid
from datetime import datetime
from pathlib import Path

from reflexion.models.analysis import AnalysisReport
from reflexion.models.issue import Issue, IssueType, Severity
from reflexion.models.regression import MetricsSnapshot, WatchlistEntry
from reflexion.models.trace import Trace


class RegressionService:
    """リグレッション防止サービス。"""

    CONSECUTIVE_CLEAR_THRESHOLD = 3

    def __init__(self, history_dir: str = "reflex-history") -> None:
        """初期化。

        Args:
            history_dir: 履歴ディレクトリのパス。
        """
        self.history_dir = Path(history_dir)
        self.history_dir.mkdir(exist_ok=True)

    # --- ウォッチリスト ---

    def add_to_watchlist(self, issue: Issue, trace_ids: list[str]) -> WatchlistEntry:
        """Issue をウォッチリストに追加する。

        Args:
            issue: 追加する問題。
            trace_ids: 関連するトレース ID リスト。

        Returns:
            作成された WatchlistEntry。
        """
        entry = WatchlistEntry(
            id=str(uuid.uuid4()),
            issue_type=issue.type,
            title=issue.title,
            detection_condition=issue.details or {},
            fixed_at=datetime.now(),
            related_trace_ids=trace_ids,
        )

        entries = self.load_watchlist()
        entries.append(entry)
        self._save_watchlist(entries)
        return entry

    def load_watchlist(self) -> list[WatchlistEntry]:
        """ウォッチリストを読み込む。

        Returns:
            WatchlistEntry のリスト。ファイルがなければ空リスト。
        """
        watchlist_file = self.history_dir / "watchlist.json"
        if not watchlist_file.exists():
            return []

        data = json.loads(watchlist_file.read_text())
        return [WatchlistEntry(**item) for item in data]

    def resolve_entry(self, entry_id: str) -> None:
        """ウォッチリストエントリを resolved にする。

        Args:
            entry_id: 解決するエントリの ID。
        """
        entries = self.load_watchlist()
        for entry in entries:
            if entry.id == entry_id:
                entry.resolved = True
                break
        self._save_watchlist(entries)

    def check_regressions(self, traces: list[Trace]) -> list[Issue]:
        """ウォッチリストの各項目について再発をチェックする。

        Args:
            traces: 現在のトレースリスト。

        Returns:
            再発した Issue のリスト（is_regression=True）。
        """
        entries = self.load_watchlist()
        if not entries:
            return []

        regression_issues: list[Issue] = []

        for entry in entries:
            if entry.resolved:
                continue

            regressed = self._check_entry_regression(entry, traces)

            if regressed:
                entry.consecutive_clear_count = 0
                regression_issues.append(
                    Issue(
                        type=entry.issue_type,
                        severity=Severity.HIGH,
                        title=f"[リグレッション] {entry.title}",
                        description=(
                            f"過去に修正済みの問題が再発しました: {entry.title}"
                        ),
                        is_regression=True,
                    )
                )
            else:
                entry.consecutive_clear_count += 1
                if entry.consecutive_clear_count >= self.CONSECUTIVE_CLEAR_THRESHOLD:
                    entry.resolved = True

        self._save_watchlist(entries)
        return regression_issues

    # --- スナップショット ---

    def save_snapshot(
        self, report: AnalysisReport, traces: list[Trace]
    ) -> MetricsSnapshot:
        """メトリクスのスナップショットを保存する。

        Args:
            report: 分析レポート。
            traces: トレースリスト。

        Returns:
            保存された MetricsSnapshot。
        """
        # メトリクス計算
        error_count = sum(1 for t in traces if t.status == "ERROR")
        error_rate = error_count / len(traces) if traces else 0.0

        latencies = [t.latency for t in traces if t.latency is not None]
        avg_latency = statistics.mean(latencies) if latencies else None

        costs = [t.total_cost for t in traces if t.total_cost is not None]
        avg_cost = statistics.mean(costs) if costs else None

        all_scores: list[float] = []
        for t in traces:
            for s in t.scores:
                all_scores.append(s.value)
        avg_score = statistics.mean(all_scores) if all_scores else None

        now = datetime.now()
        snapshot = MetricsSnapshot(
            snapshot_id=str(uuid.uuid4()),
            captured_at=now,
            period=report.period,
            total_traces=len(traces),
            error_rate=error_rate,
            avg_latency=avg_latency,
            avg_score=avg_score,
            avg_cost=avg_cost,
            issue_count=len(report.issues),
        )

        # ファイルに保存
        snapshots_dir = self.history_dir / "snapshots"
        snapshots_dir.mkdir(exist_ok=True)

        timestamp = now.strftime("%Y%m%d-%H%M%S")
        filename = f"{timestamp}.json"
        (snapshots_dir / filename).write_text(
            json.dumps(
                snapshot.model_dump(mode="json"),
                ensure_ascii=False,
                indent=2,
            )
        )

        return snapshot

    def load_latest_snapshot(self) -> MetricsSnapshot | None:
        """最新のスナップショットを読み込む。

        Returns:
            最新の MetricsSnapshot。なければ None。
        """
        snapshots_dir = self.history_dir / "snapshots"
        if not snapshots_dir.exists():
            return None

        files = sorted(snapshots_dir.glob("*.json"))
        if not files:
            return None

        data = json.loads(files[-1].read_text())
        return MetricsSnapshot(**data)

    def compare_with_snapshot(
        self, current: MetricsSnapshot, previous: MetricsSnapshot
    ) -> list[str]:
        """現在と前回のスナップショットを比較し、劣化警告を返す。

        Args:
            current: 現在のスナップショット。
            previous: 前回のスナップショット。

        Returns:
            劣化警告メッセージのリスト。
        """
        warnings: list[str] = []

        # エラー率上昇
        if current.error_rate > previous.error_rate:
            warnings.append(
                f"エラー率が上昇しました: "
                f"{previous.error_rate:.1%} → {current.error_rate:.1%}"
            )

        # 平均スコア低下
        if (
            current.avg_score is not None
            and previous.avg_score is not None
            and current.avg_score < previous.avg_score
        ):
            warnings.append(
                f"平均スコアが低下しました: "
                f"{previous.avg_score:.2f} → {current.avg_score:.2f}"
            )

        # 平均レイテンシ 20%超上昇
        if (
            current.avg_latency is not None
            and previous.avg_latency is not None
            and previous.avg_latency > 0
        ):
            increase_ratio = (
                current.avg_latency - previous.avg_latency
            ) / previous.avg_latency
            if increase_ratio > 0.2:
                warnings.append(
                    f"平均レイテンシが {increase_ratio:.0%} 上昇しました: "
                    f"{previous.avg_latency:.2f}s → {current.avg_latency:.2f}s"
                )

        return warnings

    # --- プライベートメソッド ---

    def _save_watchlist(self, entries: list[WatchlistEntry]) -> None:
        """ウォッチリストをファイルに保存する。

        Args:
            entries: 保存する WatchlistEntry のリスト。
        """
        watchlist_file = self.history_dir / "watchlist.json"
        data = [entry.model_dump(mode="json") for entry in entries]
        watchlist_file.write_text(json.dumps(data, ensure_ascii=False, indent=2))

    def _check_entry_regression(
        self, entry: WatchlistEntry, traces: list[Trace]
    ) -> bool:
        """ウォッチリストエントリに対する再発チェック。

        Args:
            entry: チェック対象のウォッチリストエントリ。
            traces: 現在のトレースリスト。

        Returns:
            再発していれば True。
        """
        if entry.issue_type == IssueType.HIGH_ERROR_RATE:
            return self._check_high_error_rate(entry, traces)
        elif entry.issue_type == IssueType.LOW_SCORE:
            return self._check_low_score(entry, traces)
        elif entry.issue_type == IssueType.HIGH_LATENCY:
            return self._check_high_latency(entry, traces)
        elif entry.issue_type == IssueType.COST_ANOMALY:
            return self._check_cost_anomaly(entry, traces)
        # TOKEN_WASTE, REPEATED_FAILURE は汎用チェック
        return False

    def _check_high_error_rate(
        self, entry: WatchlistEntry, traces: list[Trace]
    ) -> bool:
        """高エラー率の再発チェック。"""
        if not traces:
            return False
        threshold = entry.detection_condition.get("threshold", 0.10)
        error_count = sum(1 for t in traces if t.status == "ERROR")
        error_rate = error_count / len(traces)
        return error_rate >= threshold

    def _check_low_score(self, entry: WatchlistEntry, traces: list[Trace]) -> bool:
        """低スコアの再発チェック。"""
        threshold = entry.detection_condition.get("threshold", 3.0)
        scored_traces = [t for t in traces if t.scores]
        if not scored_traces:
            return False
        all_scores = [s.value for t in scored_traces for s in t.scores]
        avg = statistics.mean(all_scores)
        return avg <= threshold

    def _check_high_latency(self, entry: WatchlistEntry, traces: list[Trace]) -> bool:
        """高レイテンシの再発チェック。"""
        threshold = entry.detection_condition.get("threshold")
        if threshold is None:
            return False
        latencies = [t.latency for t in traces if t.latency is not None]
        if not latencies:
            return False
        return any(lat > threshold for lat in latencies)

    def _check_cost_anomaly(self, entry: WatchlistEntry, traces: list[Trace]) -> bool:
        """コスト異常の再発チェック。"""
        threshold = entry.detection_condition.get("threshold")
        if threshold is None:
            return False
        costs = [t.total_cost for t in traces if t.total_cost is not None]
        if not costs:
            return False
        return any(c > threshold for c in costs)
