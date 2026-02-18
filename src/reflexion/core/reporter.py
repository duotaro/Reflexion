"""レポート生成モジュール。

AnalysisReport を Rich テーブル、Markdown、JSON の3フォーマットで出力する。
"""

import json
from enum import StrEnum
from io import StringIO

from rich.console import Console
from rich.table import Table

from reflexion.models.analysis import AnalysisReport


class ReportFormat(StrEnum):
    """レポート出力フォーマット。"""

    RICH = "rich"
    MARKDOWN = "markdown"
    JSON = "json"


class Reporter:
    """分析レポートを指定フォーマットで出力する。"""

    def render(self, report: AnalysisReport, fmt: ReportFormat) -> str:
        """レポートを文字列として出力する。

        Args:
            report: 分析レポート。
            fmt: 出力フォーマット。

        Returns:
            フォーマット済みのレポート文字列。
        """
        if fmt == ReportFormat.RICH:
            return self._render_rich(report)
        if fmt == ReportFormat.MARKDOWN:
            return self._render_markdown(report)
        if fmt == ReportFormat.JSON:
            return self._render_json(report)
        msg = f"Unknown format: {fmt}"
        raise ValueError(msg)

    def _render_rich(self, report: AnalysisReport) -> str:
        """Rich テーブル形式でレポートを出力する。"""
        if not report.issues:
            return "問題は検出されませんでした。"

        table = Table(title=f"分析レポート（{report.total_traces} トレース）")
        table.add_column("種別", style="cyan")
        table.add_column("深刻度", style="bold")
        table.add_column("タイトル")
        table.add_column("影響トレース数", justify="right")
        table.add_column("詳細")

        for issue in report.issues:
            severity_style = self._severity_style(issue.severity.value)
            table.add_row(
                issue.type.value,
                f"[{severity_style}]{issue.severity.value}[/{severity_style}]",
                issue.title,
                str(len(issue.affected_trace_ids)),
                issue.description,
            )

        buf = StringIO()
        console = Console(file=buf, force_terminal=False, width=120)
        console.print(table)
        return buf.getvalue()

    def _render_markdown(self, report: AnalysisReport) -> str:
        """Markdown 形式でレポートを出力する。"""
        lines: list[str] = []
        lines.append("# 分析レポート")
        lines.append("")
        lines.append(f"- 分析トレース数: {report.total_traces}")
        if report.analyzed_at:
            lines.append(f"- 分析日時: {report.analyzed_at.isoformat()}")
        if report.period:
            lines.append(f"- 分析期間: {report.period}")
        lines.append("")

        if not report.issues:
            lines.append("問題は検出されませんでした。")
            return "\n".join(lines)

        lines.append(f"## 検出された問題（{len(report.issues)} 件）")
        lines.append("")

        for i, issue in enumerate(report.issues, 1):
            lines.append(f"### {i}. {issue.title}")
            lines.append("")
            lines.append(f"- **種別**: {issue.type.value}")
            lines.append(f"- **深刻度**: {issue.severity.value}")
            lines.append(f"- **影響トレース数**: {len(issue.affected_trace_ids)}")
            lines.append(f"- **詳細**: {issue.description}")
            lines.append("")

        return "\n".join(lines)

    def _render_json(self, report: AnalysisReport) -> str:
        """JSON 形式でレポートを出力する。"""
        data = {
            "total_traces": report.total_traces,
            "analyzed_at": (
                report.analyzed_at.isoformat() if report.analyzed_at else None
            ),
            "period": report.period,
            "issues": [
                {
                    "type": issue.type.value,
                    "severity": issue.severity.value,
                    "title": issue.title,
                    "description": issue.description,
                    "affected_trace_ids": issue.affected_trace_ids,
                    "details": issue.details,
                }
                for issue in report.issues
            ],
        }
        return json.dumps(data, ensure_ascii=False, indent=2)

    @staticmethod
    def _severity_style(severity: str) -> str:
        """深刻度に応じた Rich スタイルを返す。"""
        styles = {
            "critical": "bold red",
            "high": "red",
            "medium": "yellow",
            "low": "green",
        }
        return styles.get(severity, "white")
