"""Improver のテスト。

LLM による改善案生成のテスト。
LlmClient をモックしてテストする。
"""

from unittest.mock import MagicMock

import pytest

from reflexion.core.improver import Improver
from reflexion.models.improvement import Improvement, ImprovementCategory, Risk
from reflexion.models.issue import Issue, IssueType, Severity
from reflexion.models.project import FileInfo, ProjectContext


@pytest.fixture
def mock_llm_client() -> MagicMock:
    """モック LlmClient を返す。"""
    client = MagicMock()
    client.generate_structured.return_value = [
        Improvement(
            category=ImprovementCategory.PROMPT_TUNING,
            risk=Risk.LOW,
            title="システムプロンプトの改善",
            description="出力フォーマットの指示を追加",
            target_file="prompts/system.md",
        ),
        Improvement(
            category=ImprovementCategory.GUARDRAIL,
            risk=Risk.LOW,
            title="エラーガードレール追加",
            description="入力バリデーションの強化",
            target_file="src/agents/chat_agent.py",
        ),
    ]
    return client


@pytest.fixture
def mock_scanner() -> MagicMock:
    """モック ProjectScanner を返す。"""
    scanner = MagicMock()
    scanner.get_language_hint.return_value = (
        "対象プロジェクトは Python で構築されています。"
    )
    return scanner


@pytest.fixture
def sample_issues() -> list[Issue]:
    """テスト用の Issue リストを返す。"""
    return [
        Issue(
            type=IssueType.HIGH_ERROR_RATE,
            severity=Severity.HIGH,
            title="高エラー率検出",
            description="ERROR トレースが全体の 15% を占めています",
            affected_trace_ids=["trace-1", "trace-2"],
        ),
        Issue(
            type=IssueType.LOW_SCORE,
            severity=Severity.MEDIUM,
            title="低スコア検出",
            description="平均スコアが 2.5 です",
            affected_trace_ids=["trace-3"],
        ),
    ]


@pytest.fixture
def sample_context() -> ProjectContext:
    """テスト用の ProjectContext を返す。"""
    return ProjectContext(
        project_dir="/path/to/project",
        language="python",
        prompt_files=[
            FileInfo(path="prompts/system.md", content="You are a helpful assistant."),
        ],
        config_files=[
            FileInfo(path="config.yaml"),
        ],
        llm_code_files=[
            FileInfo(path="src/agents/chat_agent.py"),
        ],
    )


class TestImproverInit:
    """Improver の初期化テスト。"""

    def test_improver_creation(
        self, mock_llm_client: MagicMock, mock_scanner: MagicMock
    ) -> None:
        """Improver が正しく初期化されること。"""
        improver = Improver(llm_client=mock_llm_client, scanner=mock_scanner)
        assert improver.llm_client is mock_llm_client
        assert improver.scanner is mock_scanner


class TestImproverGenerateImprovements:
    """Improver.generate_improvements() のテスト。"""

    def test_returns_improvement_list(
        self,
        mock_llm_client: MagicMock,
        mock_scanner: MagicMock,
        sample_issues: list[Issue],
        sample_context: ProjectContext,
    ) -> None:
        """改善案リストが返されること。"""
        improver = Improver(llm_client=mock_llm_client, scanner=mock_scanner)
        improvements = improver.generate_improvements(
            issues=sample_issues, context=sample_context
        )

        assert isinstance(improvements, list)
        assert len(improvements) > 0
        assert all(isinstance(imp, Improvement) for imp in improvements)

    def test_improvement_categories(
        self,
        mock_llm_client: MagicMock,
        mock_scanner: MagicMock,
        sample_issues: list[Issue],
        sample_context: ProjectContext,
    ) -> None:
        """改善案に適切なカテゴリが設定されていること。"""
        improver = Improver(llm_client=mock_llm_client, scanner=mock_scanner)
        improvements = improver.generate_improvements(
            issues=sample_issues, context=sample_context
        )

        categories = {imp.category for imp in improvements}
        # 少なくとも 1 つのカテゴリが有効な ImprovementCategory であること
        valid_categories = set(ImprovementCategory)
        assert categories.issubset(valid_categories)

    def test_improvement_risk_levels(
        self,
        mock_llm_client: MagicMock,
        mock_scanner: MagicMock,
        sample_issues: list[Issue],
        sample_context: ProjectContext,
    ) -> None:
        """改善案に適切なリスクレベルが設定されていること。"""
        improver = Improver(llm_client=mock_llm_client, scanner=mock_scanner)
        improvements = improver.generate_improvements(
            issues=sample_issues, context=sample_context
        )

        for imp in improvements:
            assert imp.risk in list(Risk)

    def test_language_hint_in_prompt(
        self,
        mock_llm_client: MagicMock,
        mock_scanner: MagicMock,
        sample_issues: list[Issue],
        sample_context: ProjectContext,
    ) -> None:
        """LLM プロンプトに言語ヒントが含まれること。"""
        improver = Improver(llm_client=mock_llm_client, scanner=mock_scanner)
        improver.generate_improvements(
            issues=sample_issues, context=sample_context
        )

        # generate_structured が呼ばれたことを確認
        mock_llm_client.generate_structured.assert_called_once()
        call_args = mock_llm_client.generate_structured.call_args
        prompt = call_args[1].get("prompt", call_args[0][0] if call_args[0] else "")
        # 言語ヒントがプロンプトに含まれていること
        assert "Python" in prompt or "python" in prompt

    def test_empty_issues_returns_empty(
        self,
        mock_llm_client: MagicMock,
        mock_scanner: MagicMock,
        sample_context: ProjectContext,
    ) -> None:
        """Issue が空の場合、空リストが返されること。"""
        improver = Improver(llm_client=mock_llm_client, scanner=mock_scanner)
        improvements = improver.generate_improvements(
            issues=[], context=sample_context
        )
        assert improvements == []
        # LLM は呼ばれないこと
        mock_llm_client.generate_structured.assert_not_called()

    def test_all_six_categories_valid(self) -> None:
        """6 種の改善カテゴリが定義されていること。"""
        assert len(ImprovementCategory) == 6
        assert ImprovementCategory.PROMPT_TUNING
        assert ImprovementCategory.FEW_SHOT
        assert ImprovementCategory.GUARDRAIL
        assert ImprovementCategory.RAG_IMPROVEMENT
        assert ImprovementCategory.PARAMETER_TUNING
        assert ImprovementCategory.CODE_FIX


class TestImproverWatchlistIntegration:
    """Improver とウォッチリストの統合テスト。"""

    def test_watchlist_context_in_prompt(
        self,
        mock_llm_client: MagicMock,
        mock_scanner: MagicMock,
        sample_issues: list[Issue],
        sample_context: ProjectContext,
        tmp_path,
    ) -> None:
        """ウォッチリストがある場合、プロンプトに過去修正情報が含まれること。"""
        from reflexion.services.regression import RegressionService

        service = RegressionService(history_dir=str(tmp_path / "history"))
        # ウォッチリストにエントリを追加
        watch_issue = Issue(
            type=IssueType.HIGH_ERROR_RATE,
            severity=Severity.HIGH,
            title="以前のエラー率問題",
            description="以前修正した問題",
            details={"error_rate": 0.2, "threshold": 0.10},
        )
        service.add_to_watchlist(watch_issue, trace_ids=["old-t1"])

        improver = Improver(
            llm_client=mock_llm_client,
            scanner=mock_scanner,
            regression_service=service,
        )
        improver.generate_improvements(
            issues=sample_issues, context=sample_context
        )

        call_args = mock_llm_client.generate_structured.call_args
        prompt = call_args[1].get("prompt", call_args[0][0] if call_args[0] else "")
        assert "過去の修正履歴" in prompt
        assert "以前のエラー率問題" in prompt

    def test_regression_warning_in_prompt(
        self,
        mock_llm_client: MagicMock,
        mock_scanner: MagicMock,
        sample_context: ProjectContext,
    ) -> None:
        """リグレッション Issue がある場合、プロンプトに警告が含まれること。"""
        issues = [
            Issue(
                type=IssueType.HIGH_ERROR_RATE,
                severity=Severity.HIGH,
                title="[リグレッション] 高エラー率再発",
                description="過去に修正した問題が再発",
                is_regression=True,
            ),
        ]

        improver = Improver(
            llm_client=mock_llm_client,
            scanner=mock_scanner,
        )
        improver.generate_improvements(
            issues=issues, context=sample_context
        )

        call_args = mock_llm_client.generate_structured.call_args
        prompt = call_args[1].get("prompt", call_args[0][0] if call_args[0] else "")
        assert "リグレッション警告" in prompt

    def test_no_watchlist_no_extra_context(
        self,
        mock_llm_client: MagicMock,
        mock_scanner: MagicMock,
        sample_issues: list[Issue],
        sample_context: ProjectContext,
    ) -> None:
        """ウォッチリストもリグレッションもない場合、追加コンテキストなし。"""
        improver = Improver(
            llm_client=mock_llm_client,
            scanner=mock_scanner,
        )
        improver.generate_improvements(
            issues=sample_issues, context=sample_context
        )

        call_args = mock_llm_client.generate_structured.call_args
        prompt = call_args[1].get("prompt", call_args[0][0] if call_args[0] else "")
        assert "過去の修正履歴" not in prompt
        assert "リグレッション警告" not in prompt
