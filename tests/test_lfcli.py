"""LfCliRunner のテスト。

lf-cli の subprocess 実行ラッパーのテスト。
subprocess.run をモックしてテストする。
"""

import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from reflexion.services.lfcli import LfCliError, LfCliParseError, LfCliRunner


@pytest.fixture
def runner() -> LfCliRunner:
    """デフォルト設定の LfCliRunner を返す。"""
    return LfCliRunner()


@pytest.fixture
def runner_with_profile() -> LfCliRunner:
    """profile 指定の LfCliRunner を返す。"""
    return LfCliRunner(profile="production")


@pytest.fixture
def traces_list_json(lfcli_output_dir: Path) -> str:
    """traces_list.json の内容を返す。"""
    return (lfcli_output_dir / "traces_list.json").read_text()


@pytest.fixture
def trace_detail_json(lfcli_output_dir: Path) -> str:
    """trace_detail.json の内容を返す。"""
    return (lfcli_output_dir / "trace_detail.json").read_text()


@pytest.fixture
def observations_list_json(lfcli_output_dir: Path) -> str:
    """observations_list.json の内容を返す。"""
    return (lfcli_output_dir / "observations_list.json").read_text()


@pytest.fixture
def scores_list_json(lfcli_output_dir: Path) -> str:
    """scores_list.json の内容を返す。"""
    return (lfcli_output_dir / "scores_list.json").read_text()


def _make_completed_process(
    stdout: str = "",
    stderr: str = "",
    returncode: int = 0,
) -> subprocess.CompletedProcess:
    """テスト用の CompletedProcess を生成する。"""
    return subprocess.CompletedProcess(
        args=["lf"],
        returncode=returncode,
        stdout=stdout,
        stderr=stderr,
    )


class TestLfCliRunnerInit:
    """LfCliRunner の初期化テスト。"""

    def test_default_command(self, runner: LfCliRunner) -> None:
        """デフォルトのコマンドが 'lf' であること。"""
        assert runner.command == "lf"

    def test_default_profile_is_none(self, runner: LfCliRunner) -> None:
        """デフォルトの profile が None であること。"""
        assert runner.profile is None

    def test_custom_command(self) -> None:
        """カスタムコマンドを指定できること。"""
        r = LfCliRunner(command="/usr/local/bin/lf")
        assert r.command == "/usr/local/bin/lf"

    def test_custom_profile(self, runner_with_profile: LfCliRunner) -> None:
        """profile を指定できること。"""
        assert runner_with_profile.profile == "production"


class TestLfCliRunnerRun:
    """LfCliRunner.run() のテスト。"""

    def test_format_json_always_added(self, runner: LfCliRunner) -> None:
        """--format json が常に付与されること。"""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(stdout="[]")
            runner.run(["traces", "list"])

            args = mock_run.call_args[0][0]
            assert "--format" in args
            assert "json" in args

    def test_profile_added_when_set(
        self, runner_with_profile: LfCliRunner
    ) -> None:
        """profile が設定されていれば --profile が付与されること。"""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(stdout="[]")
            runner_with_profile.run(["traces", "list"])

            args = mock_run.call_args[0][0]
            assert "--profile" in args
            assert "production" in args

    def test_profile_not_added_when_none(self, runner: LfCliRunner) -> None:
        """profile が None なら --profile が付与されないこと。"""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(stdout="[]")
            runner.run(["traces", "list"])

            args = mock_run.call_args[0][0]
            assert "--profile" not in args

    def test_command_prefix(self, runner: LfCliRunner) -> None:
        """コマンドの先頭が 'lf' であること。"""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(stdout="[]")
            runner.run(["traces", "list"])

            args = mock_run.call_args[0][0]
            assert args[0] == "lf"

    def test_returns_parsed_json(
        self, runner: LfCliRunner, traces_list_json: str
    ) -> None:
        """JSON パース結果を返すこと。"""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(
                stdout=traces_list_json
            )
            result = runner.run(["traces", "list"])

            assert isinstance(result, list)
            assert len(result) == 3

    def test_nonzero_exit_raises_lfcli_error(
        self, runner: LfCliRunner
    ) -> None:
        """非ゼロ終了コードで LfCliError が raise されること。"""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(
                returncode=1, stderr="Error: connection failed"
            )
            with pytest.raises(LfCliError, match="connection failed"):
                runner.run(["traces", "list"])

    def test_invalid_json_raises_parse_error(
        self, runner: LfCliRunner
    ) -> None:
        """JSON パースエラーで LfCliParseError が raise されること。"""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(
                stdout="not valid json"
            )
            with pytest.raises(LfCliParseError):
                runner.run(["traces", "list"])

    def test_capture_output_and_text(self, runner: LfCliRunner) -> None:
        """subprocess.run に capture_output=True, text=True が渡されること。"""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(stdout="[]")
            runner.run(["traces", "list"])

            kwargs = mock_run.call_args[1]
            assert kwargs.get("capture_output") is True
            assert kwargs.get("text") is True


class TestLfCliRunnerCommands:
    """LfCliRunner の各コマンドメソッドのテスト。"""

    def test_traces_list(
        self, runner: LfCliRunner, traces_list_json: str
    ) -> None:
        """traces_list が lf traces list を実行すること。"""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(
                stdout=traces_list_json
            )
            result = runner.traces_list()

            args = mock_run.call_args[0][0]
            assert "traces" in args
            assert "list" in args
            assert isinstance(result, list)
            assert len(result) == 3

    def test_traces_list_with_options(self, runner: LfCliRunner) -> None:
        """traces_list にオプションが正しく渡されること。"""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(stdout="[]")
            runner.traces_list(limit=50, from_period="48h ago", name="chat")

            args = mock_run.call_args[0][0]
            assert "--limit" in args
            assert "50" in args
            assert "--from" in args
            assert "48h ago" in args
            assert "--name" in args
            assert "chat" in args

    def test_traces_get(
        self, runner: LfCliRunner, trace_detail_json: str
    ) -> None:
        """traces_get が lf traces get TRACE_ID を実行すること。"""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(
                stdout=trace_detail_json
            )
            result = runner.traces_get("trace-001")

            args = mock_run.call_args[0][0]
            assert "traces" in args
            assert "get" in args
            assert "trace-001" in args
            assert isinstance(result, dict)
            assert result["id"] == "trace-001"

    def test_observations_list(
        self, runner: LfCliRunner, observations_list_json: str
    ) -> None:
        """observations_list が lf observations list を実行すること。"""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(
                stdout=observations_list_json
            )
            result = runner.observations_list()

            args = mock_run.call_args[0][0]
            assert "observations" in args
            assert "list" in args
            assert isinstance(result, list)
            assert len(result) == 2

    def test_observations_list_with_trace_id(
        self, runner: LfCliRunner
    ) -> None:
        """observations_list に trace_id を渡せること。"""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(stdout="[]")
            runner.observations_list(trace_id="trace-001")

            args = mock_run.call_args[0][0]
            assert "--trace-id" in args
            assert "trace-001" in args

    def test_scores_list(
        self, runner: LfCliRunner, scores_list_json: str
    ) -> None:
        """scores_list が lf scores list を実行すること。"""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(
                stdout=scores_list_json
            )
            result = runner.scores_list()

            args = mock_run.call_args[0][0]
            assert "scores" in args
            assert "list" in args
            assert isinstance(result, list)
            assert len(result) == 3


class TestLfCliRunnerCheckInstallation:
    """LfCliRunner.check_installation() のテスト。"""

    def test_returns_true_when_installed(self, runner: LfCliRunner) -> None:
        """lf-cli がインストール済みなら True を返すこと。"""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(
                stdout="lf-cli 0.5.0"
            )
            assert runner.check_installation() is True

    def test_returns_false_when_not_installed(
        self, runner: LfCliRunner
    ) -> None:
        """lf-cli が見つからなければ False を返すこと。"""
        with patch("subprocess.run") as mock_run:
            mock_run.side_effect = FileNotFoundError("lf not found")
            assert runner.check_installation() is False

    def test_returns_false_on_error(self, runner: LfCliRunner) -> None:
        """lf-cli が非ゼロ終了なら False を返すこと。"""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(returncode=1)
            assert runner.check_installation() is False


class TestLfCliRunnerGetVersion:
    """LfCliRunner.get_version() のテスト。"""

    def test_returns_version_string(self, runner: LfCliRunner) -> None:
        """バージョン文字列を返すこと。"""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(
                stdout="lf-cli 0.5.0\n"
            )
            version = runner.get_version()
            assert version is not None
            assert "0.5.0" in version

    def test_returns_none_when_not_installed(
        self, runner: LfCliRunner
    ) -> None:
        """lf-cli が見つからなければ None を返すこと。"""
        with patch("subprocess.run") as mock_run:
            mock_run.side_effect = FileNotFoundError("lf not found")
            assert runner.get_version() is None
