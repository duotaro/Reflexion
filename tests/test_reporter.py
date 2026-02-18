"""Reporter のテスト（TDD: 実装前に書く）。

Rich テーブル、Markdown、JSON の3フォーマット出力をテスト。
"""

import json
from datetime import datetime

import pytest

from reflexion.core.reporter import ReportFormat, Reporter
from reflexion.models.analysis import AnalysisReport
from reflexion.models.issue import Issue, IssueType, Severity


# --- ヘルパー ---


def _make_report(issues: list[Issue] | None = None) -> AnalysisReport:
    """テスト用の AnalysisReport を生成する。"""
    return AnalysisReport(
        issues=issues or [],
        total_traces=100,
        analyzed_at=datetime(2026, 2, 17, 12, 0, 0),
        period="24h",
        summary="テスト分析レポート",
    )


def _sample_issue() -> Issue:
    """テスト用 Issue を生成する。"""
    return Issue(
        type=IssueType.HIGH_ERROR_RATE,
        severity=Severity.HIGH,
        title="高エラー率を検出",
        description="ERROR トレースが全体の 20% を占めています。",
        affected_trace_ids=["trace-001", "trace-002"],
        details={"error_rate": 0.20, "threshold": 0.10},
    )


# --- ReportFormat ---


class TestReportFormat:
    """ReportFormat enum のテスト。"""

    def test_has_rich(self) -> None:
        assert ReportFormat.RICH == "rich"

    def test_has_markdown(self) -> None:
        assert ReportFormat.MARKDOWN == "markdown"

    def test_has_json(self) -> None:
        assert ReportFormat.JSON == "json"


# --- Reporter: Rich 出力 ---


class TestReporterRich:
    """Rich テーブル出力のテスト。"""

    def test_rich_output_contains_issue_info(self) -> None:
        """Rich 出力に Issue 情報が含まれること。"""
        report = _make_report(issues=[_sample_issue()])
        reporter = Reporter()
        output = reporter.render(report, ReportFormat.RICH)

        assert "高エラー率" in output
        assert "HIGH" in output.upper() or "high" in output

    def test_rich_output_no_issues(self) -> None:
        """Issue なしの場合のメッセージ。"""
        report = _make_report(issues=[])
        reporter = Reporter()
        output = reporter.render(report, ReportFormat.RICH)

        assert "問題は検出されませんでした" in output or "No issues" in output.lower()


# --- Reporter: Markdown 出力 ---


class TestReporterMarkdown:
    """Markdown 出力のテスト。"""

    def test_markdown_contains_header(self) -> None:
        """Markdown 出力にヘッダーが含まれること。"""
        report = _make_report(issues=[_sample_issue()])
        reporter = Reporter()
        output = reporter.render(report, ReportFormat.MARKDOWN)

        assert "# " in output or "## " in output

    def test_markdown_contains_issue_details(self) -> None:
        """Markdown 出力に Issue の詳細が含まれること。"""
        report = _make_report(issues=[_sample_issue()])
        reporter = Reporter()
        output = reporter.render(report, ReportFormat.MARKDOWN)

        assert "高エラー率" in output
        assert "HIGH" in output.upper() or "high" in output

    def test_markdown_no_issues(self) -> None:
        """Issue なしの場合のメッセージ。"""
        report = _make_report(issues=[])
        reporter = Reporter()
        output = reporter.render(report, ReportFormat.MARKDOWN)

        assert "問題は検出されませんでした" in output or "No issues" in output.lower()


# --- Reporter: JSON 出力 ---


class TestReporterJson:
    """JSON 出力のテスト。"""

    def test_json_is_valid(self) -> None:
        """JSON 出力がパース可能であること。"""
        report = _make_report(issues=[_sample_issue()])
        reporter = Reporter()
        output = reporter.render(report, ReportFormat.JSON)

        parsed = json.loads(output)
        assert isinstance(parsed, dict)

    def test_json_contains_issues(self) -> None:
        """JSON 出力に issues 配列が含まれること。"""
        report = _make_report(issues=[_sample_issue()])
        reporter = Reporter()
        output = reporter.render(report, ReportFormat.JSON)

        parsed = json.loads(output)
        assert "issues" in parsed
        assert len(parsed["issues"]) == 1

    def test_json_contains_metadata(self) -> None:
        """JSON 出力にメタデータが含まれること。"""
        report = _make_report(issues=[_sample_issue()])
        reporter = Reporter()
        output = reporter.render(report, ReportFormat.JSON)

        parsed = json.loads(output)
        assert "total_traces" in parsed
        assert parsed["total_traces"] == 100

    def test_json_no_issues(self) -> None:
        """Issue なしの場合、空の issues 配列。"""
        report = _make_report(issues=[])
        reporter = Reporter()
        output = reporter.render(report, ReportFormat.JSON)

        parsed = json.loads(output)
        assert parsed["issues"] == []
