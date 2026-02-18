"""Verifier のテスト。

テスト検証機能のテスト。
subprocess.run をモックしてテストする。
"""

import subprocess
from unittest.mock import patch

from reflexion.core.verifier import Verifier
from reflexion.models.improvement import VerificationResult


def _make_completed_process(
    stdout: str = "",
    stderr: str = "",
    returncode: int = 0,
) -> subprocess.CompletedProcess:
    """テスト用の CompletedProcess を生成する。"""
    return subprocess.CompletedProcess(
        args=["test"],
        returncode=returncode,
        stdout=stdout,
        stderr=stderr,
    )


class TestVerifierWithExplicitCommand:
    """test_command が明示的に指定された場合のテスト。"""

    def test_runs_specified_command(self) -> None:
        """指定されたコマンドで検証を実行すること。"""
        v = Verifier(test_command="pytest tests/")
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(
                stdout="3 passed"
            )
            result = v.verify()

            assert isinstance(result, VerificationResult)
            assert result.passed is True
            assert result.command == "pytest tests/"
            assert "3 passed" in result.output

            mock_run.assert_called_once()
            call_args = mock_run.call_args
            assert call_args[0][0] == "pytest tests/"
            assert call_args[1]["shell"] is True

    def test_returns_failed_on_nonzero_exit(self) -> None:
        """テスト失敗時に passed=False を返すこと。"""
        v = Verifier(test_command="pytest tests/")
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(
                returncode=1,
                stdout="1 failed",
                stderr="FAILURES",
            )
            result = v.verify()

            assert result.passed is False
            assert result.command == "pytest tests/"
            assert "1 failed" in result.output


class TestVerifierAutoDetect:
    """test_command 未指定時の自動検出テスト。"""

    def test_detects_pytest(self) -> None:
        """pytest を自動検出して実行すること。"""
        v = Verifier(language="python")
        with patch("shutil.which") as mock_which, patch(
            "subprocess.run"
        ) as mock_run:
            mock_which.side_effect = lambda cmd: (
                "/usr/bin/pytest" if cmd == "pytest" else None
            )
            mock_run.return_value = _make_completed_process(
                stdout="5 passed"
            )
            result = v.verify()

            assert result.passed is True
            assert "pytest" in result.command

    def test_detects_npm_test_for_nextjs(self) -> None:
        """Next.js プロジェクトで pnpm test を検出すること。"""
        v = Verifier(language="nextjs")
        with patch("shutil.which") as mock_which, patch(
            "subprocess.run"
        ) as mock_run:
            mock_which.side_effect = lambda cmd: (
                "/usr/bin/pnpm" if cmd == "pnpm" else None
            )
            mock_run.return_value = _make_completed_process(
                stdout="Tests passed"
            )
            result = v.verify()

            assert result.passed is True
            assert "pnpm test" in result.command

    def test_skips_when_no_command_found(self) -> None:
        """テストコマンドが見つからない場合にスキップすること。"""
        v = Verifier(language="python")
        with patch("shutil.which") as mock_which:
            mock_which.return_value = None
            result = v.verify()

            assert result.passed is True
            assert result.command == "(skipped)"
            assert "テストコマンドが見つかりません" in result.output


class TestVerifierDetectTestCommand:
    """Verifier.detect_test_command() のテスト。"""

    def test_detects_first_available(self) -> None:
        """最初に見つかったコマンドを返すこと。"""
        v = Verifier(language="python")
        with patch("shutil.which") as mock_which:
            mock_which.side_effect = lambda cmd: (
                "/usr/bin/pytest" if cmd == "pytest" else None
            )
            cmd = v.detect_test_command()
            assert cmd == "pytest"

    def test_returns_none_when_nothing_found(self) -> None:
        """何も見つからない場合は None を返すこと。"""
        v = Verifier(language="python")
        with patch("shutil.which") as mock_which:
            mock_which.return_value = None
            cmd = v.detect_test_command()
            assert cmd is None

    def test_skips_multi_word_commands_uses_first_word(self) -> None:
        """'make test' のようなマルチワードコマンドは先頭のみ which で確認すること。"""
        v = Verifier(language="python")
        with patch("shutil.which") as mock_which:
            # pytest は見つからないが make は見つかる
            mock_which.side_effect = lambda cmd: (
                "/usr/bin/make" if cmd == "make" else None
            )
            cmd = v.detect_test_command()
            assert cmd == "make test"
