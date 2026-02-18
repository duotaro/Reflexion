"""GitManager のテスト。

Git 操作のラッパーのテスト。
subprocess.run をモックしてテストする。
"""

import subprocess
from unittest.mock import patch

import pytest

from reflexion.services.git_manager import GitManager


def _make_completed_process(
    stdout: str = "",
    stderr: str = "",
    returncode: int = 0,
) -> subprocess.CompletedProcess:
    """テスト用の CompletedProcess を生成する。"""
    return subprocess.CompletedProcess(
        args=["git"],
        returncode=returncode,
        stdout=stdout,
        stderr=stderr,
    )


class TestGitManagerIsAvailable:
    """GitManager.is_available() のテスト。"""

    def test_returns_true_when_inside_repo(self) -> None:
        """Git リポジトリ内で True を返すこと。"""
        gm = GitManager()
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(stdout="true\n")
            assert gm.is_available() is True

    def test_returns_false_when_git_not_installed(self) -> None:
        """Git 未インストールで False を返すこと。"""
        gm = GitManager()
        with patch("subprocess.run") as mock_run:
            mock_run.side_effect = FileNotFoundError("git not found")
            assert gm.is_available() is False

    def test_returns_false_when_not_in_repo(self) -> None:
        """Git リポジトリ外で False を返すこと。"""
        gm = GitManager()
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(
                returncode=128, stderr="fatal: not a git repository"
            )
            assert gm.is_available() is False


class TestGitManagerHasUncommittedChanges:
    """GitManager.has_uncommitted_changes() のテスト。"""

    def test_returns_true_when_changes_exist(self) -> None:
        """未コミット変更がある場合 True を返すこと。"""
        gm = GitManager()
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(
                stdout=" M src/main.py\n"
            )
            assert gm.has_uncommitted_changes() is True

    def test_returns_false_when_clean(self) -> None:
        """未コミット変更がない場合 False を返すこと。"""
        gm = GitManager()
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(stdout="")
            assert gm.has_uncommitted_changes() is False


class TestGitManagerCreateBranch:
    """GitManager.create_branch() のテスト。"""

    def test_creates_branch_with_timestamp(self) -> None:
        """reflex/improve-YYYYMMDD-HHMMSS 形式のブランチを作成すること。"""
        gm = GitManager()
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process()
            branch = gm.create_branch()

            assert branch.startswith("reflex/improve-")
            # YYYYMMDD-HHMMSS のパターン確認
            suffix = branch.replace("reflex/improve-", "")
            assert len(suffix) == 15  # YYYYMMDD-HHMMSS
            assert suffix[8] == "-"

            # git checkout -b が呼ばれたことを確認
            args = mock_run.call_args[0][0]
            assert args[0] == "git"
            assert "checkout" in args
            assert "-b" in args

    def test_custom_prefix(self) -> None:
        """カスタムプレフィックスでブランチを作成できること。"""
        gm = GitManager()
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process()
            branch = gm.create_branch(prefix="reflex/fix")

            assert branch.startswith("reflex/fix-")

    def test_raises_on_failure(self) -> None:
        """ブランチ作成失敗時にエラーを返すこと。"""
        gm = GitManager()
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(
                returncode=128,
                stderr="fatal: a branch named 'reflex/improve-xxx' already exists",
            )
            with pytest.raises(RuntimeError, match="ブランチ作成に失敗"):
                gm.create_branch()


class TestGitManagerCommit:
    """GitManager.commit() のテスト。"""

    def test_commits_with_message(self) -> None:
        """git add + git commit を実行しコミットハッシュを返すこと。"""
        gm = GitManager()
        with patch("subprocess.run") as mock_run:
            # git add → git commit → git rev-parse
            mock_run.side_effect = [
                _make_completed_process(),  # git add
                _make_completed_process(),  # git commit
                _make_completed_process(stdout="abc1234\n"),  # git rev-parse
            ]
            commit_hash = gm.commit(
                message="reflex: apply improvements",
                files=["src/main.py", "prompts/system.md"],
            )

            assert commit_hash == "abc1234"
            assert mock_run.call_count == 3

            # git add の引数を確認
            add_args = mock_run.call_args_list[0][0][0]
            assert add_args[0] == "git"
            assert "add" in add_args
            assert "src/main.py" in add_args
            assert "prompts/system.md" in add_args

            # git commit の引数を確認
            commit_args = mock_run.call_args_list[1][0][0]
            assert "commit" in commit_args
            assert "-m" in commit_args

    def test_returns_none_on_failure(self) -> None:
        """コミット失敗時に None を返すこと。"""
        gm = GitManager()
        with patch("subprocess.run") as mock_run:
            mock_run.side_effect = [
                _make_completed_process(),  # git add
                _make_completed_process(returncode=1, stderr="error"),  # git commit fails
            ]
            result = gm.commit(message="test", files=["a.py"])
            assert result is None


class TestGitManagerCurrentBranch:
    """GitManager.current_branch() のテスト。"""

    def test_returns_current_branch_name(self) -> None:
        """現在のブランチ名を返すこと。"""
        gm = GitManager()
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(stdout="main\n")
            assert gm.current_branch() == "main"


class TestGitManagerWorkingDir:
    """GitManager の working_dir のテスト。"""

    def test_default_working_dir(self) -> None:
        """デフォルトの working_dir が '.' であること。"""
        gm = GitManager()
        assert gm.working_dir == "."

    def test_custom_working_dir(self) -> None:
        """カスタムの working_dir を指定できること。"""
        gm = GitManager(working_dir="/tmp/myproject")
        assert gm.working_dir == "/tmp/myproject"
