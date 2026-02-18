"""Applier のテスト。

改善提案の適用機能のテスト。
GitManager, Verifier, typer.confirm をモックしてテストする。
"""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from reflexion.core.applier import Applier
from reflexion.models.improvement import (
    ApplyResult,
    Improvement,
    ImprovementCategory,
    Risk,
    VerificationResult,
)
from reflexion.services.config import SafetyConfig


@pytest.fixture
def mock_git() -> MagicMock:
    """モック GitManager を返す。"""
    git = MagicMock()
    git.is_available.return_value = True
    git.create_branch.return_value = "reflex/improve-20260218-120000"
    git.commit.return_value = "abc1234"
    git.working_dir = "."
    return git


@pytest.fixture
def mock_verifier() -> MagicMock:
    """モック Verifier を返す。"""
    verifier = MagicMock()
    verifier.verify.return_value = VerificationResult(
        passed=True, command="pytest", output="5 passed"
    )
    return verifier


@pytest.fixture
def sample_improvements() -> list[Improvement]:
    """テスト用の Improvement リストを返す。"""
    return [
        Improvement(
            category=ImprovementCategory.PROMPT_TUNING,
            risk=Risk.LOW,
            title="プロンプト改善",
            description="出力フォーマットの指示を追加",
            target_file="prompts/system.md",
            diff="--- a/prompts/system.md\n+++ b/prompts/system.md\n@@ -1 +1,2 @@\n You are a helpful assistant.\n+Always respond in JSON format.",
        ),
        Improvement(
            category=ImprovementCategory.GUARDRAIL,
            risk=Risk.LOW,
            title="ガードレール追加",
            description="入力バリデーション",
            target_file="src/agent.py",
            diff="--- a/src/agent.py\n+++ b/src/agent.py\n@@ -1 +1,2 @@\n def run(input):\n+    validate(input)",
        ),
    ]


@pytest.fixture
def default_config() -> SafetyConfig:
    """デフォルトの SafetyConfig を返す。"""
    return SafetyConfig(
        auto_approve=True,
        max_changes_per_run=5,
        require_tests=False,
        create_branch=False,
    )


class TestApplierDryRun:
    """dry_run モードのテスト。"""

    def test_dry_run_does_not_write(
        self,
        mock_git: MagicMock,
        mock_verifier: MagicMock,
        sample_improvements: list[Improvement],
        default_config: SafetyConfig,
    ) -> None:
        """dry_run=True で変更を適用せず ApplyResult を返すこと。"""
        applier = Applier(
            git=mock_git, verifier=mock_verifier, config=default_config
        )
        result = applier.apply(sample_improvements, dry_run=True)

        assert isinstance(result, ApplyResult)
        assert result.success is True
        assert result.applied_count == 0
        assert result.skipped_count == 0
        # ファイル書き込みされないこと
        mock_git.commit.assert_not_called()


class TestApplierApply:
    """実際の適用テスト。"""

    def test_applies_improvements(
        self,
        mock_git: MagicMock,
        mock_verifier: MagicMock,
        sample_improvements: list[Improvement],
        default_config: SafetyConfig,
        tmp_path: Path,
    ) -> None:
        """Improvement の diff に基づきファイルに書き込むこと。"""
        # ターゲットファイルを作成
        (tmp_path / "prompts").mkdir()
        (tmp_path / "prompts" / "system.md").write_text(
            "You are a helpful assistant.\n"
        )
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "agent.py").write_text("def run(input):\n")

        mock_git.working_dir = str(tmp_path)
        applier = Applier(
            git=mock_git, verifier=mock_verifier, config=default_config
        )

        with patch.object(applier, "_save_history"):
            result = applier.apply(sample_improvements, dry_run=False)

        assert result.success is True
        assert result.applied_count == 2
        assert len(result.applied_improvements) == 2

    def test_max_changes_per_run_limits(
        self,
        mock_git: MagicMock,
        mock_verifier: MagicMock,
        sample_improvements: list[Improvement],
        tmp_path: Path,
    ) -> None:
        """max_changes_per_run を超えた分は打ち切ること。"""
        config = SafetyConfig(
            auto_approve=True,
            max_changes_per_run=1,
            require_tests=False,
            create_branch=False,
        )
        (tmp_path / "prompts").mkdir()
        (tmp_path / "prompts" / "system.md").write_text(
            "You are a helpful assistant.\n"
        )
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "agent.py").write_text("def run(input):\n")
        mock_git.working_dir = str(tmp_path)

        applier = Applier(
            git=mock_git, verifier=mock_verifier, config=config
        )
        with patch.object(applier, "_save_history"):
            result = applier.apply(sample_improvements, dry_run=False)

        assert result.applied_count == 1
        assert result.skipped_count == 1


class TestApplierBranch:
    """ブランチ作成のテスト。"""

    def test_creates_branch_when_configured(
        self,
        mock_git: MagicMock,
        mock_verifier: MagicMock,
        sample_improvements: list[Improvement],
        tmp_path: Path,
    ) -> None:
        """create_branch=True 時に GitManager.create_branch() が呼ばれること。"""
        config = SafetyConfig(
            auto_approve=True,
            max_changes_per_run=5,
            require_tests=False,
            create_branch=True,
        )
        (tmp_path / "prompts").mkdir()
        (tmp_path / "prompts" / "system.md").write_text(
            "You are a helpful assistant.\n"
        )
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "agent.py").write_text("def run(input):\n")
        mock_git.working_dir = str(tmp_path)

        applier = Applier(
            git=mock_git, verifier=mock_verifier, config=config
        )
        with patch.object(applier, "_save_history"):
            result = applier.apply(sample_improvements, dry_run=False)

        mock_git.create_branch.assert_called_once()
        assert result.branch == "reflex/improve-20260218-120000"


class TestApplierVerification:
    """テスト検証のテスト。"""

    def test_runs_verification_when_configured(
        self,
        mock_git: MagicMock,
        mock_verifier: MagicMock,
        sample_improvements: list[Improvement],
        default_config: SafetyConfig,
        tmp_path: Path,
    ) -> None:
        """require_tests=True 時に Verifier.verify() が呼ばれること。"""
        config = SafetyConfig(
            auto_approve=True,
            max_changes_per_run=5,
            require_tests=True,
            create_branch=False,
        )
        (tmp_path / "prompts").mkdir()
        (tmp_path / "prompts" / "system.md").write_text(
            "You are a helpful assistant.\n"
        )
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "agent.py").write_text("def run(input):\n")
        mock_git.working_dir = str(tmp_path)

        applier = Applier(
            git=mock_git, verifier=mock_verifier, config=config
        )
        with patch.object(applier, "_save_history"):
            result = applier.apply(sample_improvements, dry_run=False)

        mock_verifier.verify.assert_called_once()
        assert result.verification is not None
        assert result.verification.passed is True

    def test_does_not_commit_on_test_failure(
        self,
        mock_git: MagicMock,
        sample_improvements: list[Improvement],
        tmp_path: Path,
    ) -> None:
        """テスト失敗時にコミットしないこと。"""
        config = SafetyConfig(
            auto_approve=True,
            max_changes_per_run=5,
            require_tests=True,
            create_branch=True,
        )
        mock_verifier = MagicMock()
        mock_verifier.verify.return_value = VerificationResult(
            passed=False, command="pytest", output="1 failed"
        )
        (tmp_path / "prompts").mkdir()
        (tmp_path / "prompts" / "system.md").write_text(
            "You are a helpful assistant.\n"
        )
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "agent.py").write_text("def run(input):\n")
        mock_git.working_dir = str(tmp_path)

        applier = Applier(
            git=mock_git, verifier=mock_verifier, config=config
        )
        with patch.object(applier, "_save_history"):
            result = applier.apply(sample_improvements, dry_run=False)

        assert result.success is False
        assert result.verification is not None
        assert result.verification.passed is False
        mock_git.commit.assert_not_called()


class TestApplierConfirmation:
    """対話的確認のテスト。"""

    def test_asks_confirmation_when_not_auto_approve(
        self,
        mock_git: MagicMock,
        mock_verifier: MagicMock,
        sample_improvements: list[Improvement],
        tmp_path: Path,
    ) -> None:
        """auto_approve=False 時に typer.confirm が呼ばれること。"""
        config = SafetyConfig(
            auto_approve=False,
            max_changes_per_run=5,
            require_tests=False,
            create_branch=False,
        )
        (tmp_path / "prompts").mkdir()
        (tmp_path / "prompts" / "system.md").write_text(
            "You are a helpful assistant.\n"
        )
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "agent.py").write_text("def run(input):\n")
        mock_git.working_dir = str(tmp_path)

        applier = Applier(
            git=mock_git, verifier=mock_verifier, config=config
        )
        with patch("typer.confirm", return_value=True) as mock_confirm, patch.object(
            applier, "_save_history"
        ):
            result = applier.apply(sample_improvements, dry_run=False)

        assert mock_confirm.call_count == 2  # 2 improvements
        assert result.applied_count == 2

    def test_skips_rejected_improvements(
        self,
        mock_git: MagicMock,
        mock_verifier: MagicMock,
        sample_improvements: list[Improvement],
        tmp_path: Path,
    ) -> None:
        """拒否された改善案はスキップされること。"""
        config = SafetyConfig(
            auto_approve=False,
            max_changes_per_run=5,
            require_tests=False,
            create_branch=False,
        )
        (tmp_path / "prompts").mkdir()
        (tmp_path / "prompts" / "system.md").write_text(
            "You are a helpful assistant.\n"
        )
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "agent.py").write_text("def run(input):\n")
        mock_git.working_dir = str(tmp_path)

        applier = Applier(
            git=mock_git, verifier=mock_verifier, config=config
        )
        # 1つ目を承認、2つ目を拒否
        with patch(
            "typer.confirm", side_effect=[True, False]
        ), patch.object(applier, "_save_history"):
            result = applier.apply(sample_improvements, dry_run=False)

        assert result.applied_count == 1
        assert result.skipped_count == 1


class TestApplierHistory:
    """履歴保存のテスト。"""

    def test_saves_history_to_reflex_history(
        self,
        mock_git: MagicMock,
        mock_verifier: MagicMock,
        sample_improvements: list[Improvement],
        tmp_path: Path,
    ) -> None:
        """reflex-history/ に JSON ファイルが保存されること。"""
        config = SafetyConfig(
            auto_approve=True,
            max_changes_per_run=5,
            require_tests=False,
            create_branch=False,
        )
        (tmp_path / "prompts").mkdir()
        (tmp_path / "prompts" / "system.md").write_text(
            "You are a helpful assistant.\n"
        )
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "agent.py").write_text("def run(input):\n")
        mock_git.working_dir = str(tmp_path)

        applier = Applier(
            git=mock_git, verifier=mock_verifier, config=config
        )
        result = applier.apply(sample_improvements, dry_run=False)

        history_dir = tmp_path / "reflex-history"
        assert history_dir.exists()
        history_files = list(history_dir.glob("*.json"))
        assert len(history_files) == 1

        # JSON の内容を検証
        data = json.loads(history_files[0].read_text())
        assert data["success"] is True
        assert data["applied_count"] == 2
