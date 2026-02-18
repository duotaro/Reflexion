"""改善案生成モジュール。

Issue リストとプロジェクトコンテキストから LLM を使って改善案を生成する。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from reflexion.models.improvement import Improvement
from reflexion.models.issue import Issue
from reflexion.models.project import ProjectContext
from reflexion.prompts import load_template
from reflexion.services.llm_client import LlmClient
from reflexion.services.project_scanner import ProjectScanner

if TYPE_CHECKING:
    from reflexion.services.regression import RegressionService


class Improver:
    """LLM による改善案生成。"""

    def __init__(
        self,
        llm_client: LlmClient,
        scanner: ProjectScanner,
        regression_service: RegressionService | None = None,
    ) -> None:
        """初期化。

        Args:
            llm_client: LLM クライアント。
            scanner: プロジェクトスキャナー。
            regression_service: リグレッション防止サービス。None なら従来通り。
        """
        self.llm_client = llm_client
        self.scanner = scanner
        self.regression_service = regression_service

    def generate_improvements(
        self,
        issues: list[Issue],
        context: ProjectContext,
    ) -> list[Improvement]:
        """改善案を生成する。

        Args:
            issues: 検出された問題リスト。
            context: プロジェクトコンテキスト。

        Returns:
            生成された改善案リスト。
        """
        if not issues:
            return []

        prompt = self._build_prompt(issues, context)
        system = (
            "あなたは LLM アプリケーションの改善アドバイザーです。"
            "JSON 配列のみを出力してください。"
        )

        improvements = self.llm_client.generate_structured(
            prompt=prompt,
            response_model=Improvement,
            system=system,
        )
        return improvements

    def _build_prompt(
        self,
        issues: list[Issue],
        context: ProjectContext,
    ) -> str:
        """LLM に送るプロンプトを組み立てる。

        Args:
            issues: 検出された問題リスト。
            context: プロジェクトコンテキスト。

        Returns:
            組み立てられたプロンプト文字列。
        """
        template = load_template("generate_improvement")

        issues_text = "\n".join(
            f"- [{issue.severity.upper()}] {issue.type}: {issue.title}\n"
            f"  {issue.description}"
            for issue in issues
        )

        language_hint = self.scanner.get_language_hint()

        prompt_files = (
            "\n".join(f"- {f.path}" for f in context.prompt_files) or "（なし）"
        )

        config_files = (
            "\n".join(f"- {f.path}" for f in context.config_files) or "（なし）"
        )

        llm_code_files = (
            "\n".join(f"- {f.path}" for f in context.llm_code_files) or "（なし）"
        )

        watchlist_context = self._build_watchlist_context(issues)

        return template.format(
            issues=issues_text,
            language_hint=language_hint,
            prompt_files=prompt_files,
            config_files=config_files,
            llm_code_files=llm_code_files,
            watchlist_context=watchlist_context,
        )

    def _build_watchlist_context(self, issues: list[Issue]) -> str:
        """ウォッチリスト情報をプロンプト用のテキストに変換する。

        Args:
            issues: 現在の問題リスト。

        Returns:
            プロンプトに注入するウォッチリストコンテキスト文字列。
        """
        sections: list[str] = []

        # ウォッチリスト情報
        if self.regression_service is not None:
            entries = self.regression_service.load_watchlist()
            active_entries = [e for e in entries if not e.resolved]
            if active_entries:
                items = "\n".join(
                    f"- [{e.issue_type}] {e.title}"
                    f"（修正日: {e.fixed_at.strftime('%Y-%m-%d')}）"
                    for e in active_entries
                )
                sections.append(
                    "## 過去の修正履歴（ウォッチリスト）\n\n"
                    "以下の事象は過去に修正済みです。改善案を生成する際は、"
                    "これらの修正との整合性を考慮してください。\n\n"
                    f"{items}"
                )

        # リグレッション警告
        regression_issues = [i for i in issues if i.is_regression]
        if regression_issues:
            items = "\n".join(f"- [{i.type}] {i.title}" for i in regression_issues)
            sections.append(
                "## リグレッション警告\n\n"
                "以下の問題は過去に修正済みでしたが再発しています。"
                "再発防止を重視した改善案を提案してください。\n\n"
                f"{items}"
            )

        return "\n\n".join(sections)
