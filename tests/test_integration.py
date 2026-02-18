"""統合テスト。

e2e パイプラインのテスト。
lf-cli と LLM API を subprocess/SDK モックで差し替えてテストする。
"""

import json
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from typer.testing import CliRunner

from reflexion.cli import app

runner = CliRunner()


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


@pytest.fixture
def traces_json() -> str:
    """テスト用のトレース JSON を返す。"""
    traces = [
        {
            "id": f"trace-{i:03d}",
            "name": "chat",
            "status": "ERROR" if i <= 3 else "OK",
            "input": f"input-{i}",
            "output": f"output-{i}" if i > 3 else None,
            "startTime": "2026-02-17T10:00:00.000Z",
            "endTime": "2026-02-17T10:00:02.500Z",
            "latency": 2.5,
            "totalCost": 0.003,
        }
        for i in range(1, 21)
    ]
    return json.dumps(traces)


@pytest.fixture
def empty_traces_json() -> str:
    """空のトレース JSON を返す。"""
    return "[]"


@pytest.fixture
def normal_traces_json() -> str:
    """全トレースが正常な JSON を返す。"""
    traces = [
        {
            "id": f"trace-{i:03d}",
            "name": "chat",
            "status": "OK",
            "input": f"input-{i}",
            "output": f"output-{i}",
            "startTime": "2026-02-17T10:00:00.000Z",
            "endTime": "2026-02-17T10:00:02.500Z",
            "latency": 2.5,
            "totalCost": 0.003,
        }
        for i in range(1, 21)
    ]
    return json.dumps(traces)


@pytest.fixture
def mock_improvements_json() -> str:
    """LLM が返す改善案 JSON を返す。"""
    return json.dumps([
        {
            "category": "prompt_tuning",
            "risk": "low",
            "title": "システムプロンプトの改善",
            "description": "出力フォーマットの指示を追加",
            "target_file": "prompts/system.md",
            "diff": None,
        }
    ])


class TestAnalyzeCommand:
    """reflex analyze コマンドの統合テスト。"""

    def test_analyze_shows_report(self, traces_json: str) -> None:
        """分析結果がレポートとして表示されること。"""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(stdout=traces_json)
            result = runner.invoke(app, ["analyze", "--period", "24h"])

        # エラーなしで終了
        assert result.exit_code == 0

    def test_analyze_lfcli_error(self) -> None:
        """lf-cli エラー時にエラーメッセージを表示すること。"""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(
                returncode=1, stderr="connection refused"
            )
            result = runner.invoke(app, ["analyze"])

        assert result.exit_code == 1
        assert "トレース取得エラー" in result.output
        assert "reflex doctor" in result.output

    def test_analyze_empty_traces(self, empty_traces_json: str) -> None:
        """トレースが空の場合に警告が表示されること。"""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(
                stdout=empty_traces_json
            )
            result = runner.invoke(app, ["analyze"])

        # min_traces (10) 未満なので警告
        assert result.exit_code == 0
        assert "トレース数が少ない" in result.output

    def test_analyze_no_issues(self, normal_traces_json: str) -> None:
        """問題なしの場合にレポートが出力されること。"""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(
                stdout=normal_traces_json
            )
            result = runner.invoke(app, ["analyze"])

        assert result.exit_code == 0


class TestImproveCommand:
    """reflex improve コマンドの統合テスト。"""

    def test_improve_no_traces(self, empty_traces_json: str) -> None:
        """トレースなしでメッセージが表示されること。"""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(
                stdout=empty_traces_json
            )
            result = runner.invoke(app, ["improve"])

        assert result.exit_code == 0
        assert "トレースが見つかりません" in result.output

    def test_improve_no_issues(self, normal_traces_json: str) -> None:
        """問題なしでメッセージが表示されること。"""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(
                stdout=normal_traces_json
            )
            result = runner.invoke(app, ["improve"])

        assert result.exit_code == 0
        assert "問題は検出されませんでした" in result.output

    def test_improve_llm_api_key_missing(self, traces_json: str) -> None:
        """LLM API キー未設定時にエラーメッセージが表示されること。"""
        with patch("subprocess.run") as mock_run, patch.dict(
            "os.environ", {}, clear=True
        ):
            mock_run.return_value = _make_completed_process(stdout=traces_json)
            # API キーなしの設定を強制
            with patch(
                "reflexion.cli._load_config"
            ) as mock_config:
                from reflexion.services.config import ReflexConfig

                cfg = ReflexConfig()
                cfg.llm.api_key = ""
                mock_config.return_value = cfg
                result = runner.invoke(app, ["improve"])

        assert result.exit_code == 1
        assert "LLM クライアントエラー" in result.output

    def test_improve_with_improvements(
        self, traces_json: str, mock_improvements_json: str
    ) -> None:
        """改善案が生成されテーブル表示されること。"""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(stdout=traces_json)

            # LlmClient.generate をモック
            with patch(
                "reflexion.services.llm_client.LlmClient.__init__",
                return_value=None,
            ), patch(
                "reflexion.services.llm_client.LlmClient.generate",
                return_value=mock_improvements_json,
            ):
                result = runner.invoke(app, ["improve"])

        assert result.exit_code == 0
        assert "改善提案" in result.output
        assert "システムプロンプトの改善" in result.output


class TestRunCommand:
    """reflex run コマンドの統合テスト。"""

    def test_run_no_traces(self, empty_traces_json: str) -> None:
        """トレースなしで終了すること。"""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(
                stdout=empty_traces_json
            )
            result = runner.invoke(app, ["run"])

        assert result.exit_code == 0
        assert "トレースが見つかりません" in result.output

    def test_run_no_issues(self, normal_traces_json: str) -> None:
        """問題なしで終了すること。"""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = _make_completed_process(
                stdout=normal_traces_json
            )
            result = runner.invoke(app, ["run"])

        assert result.exit_code == 0
        assert "問題は検出されませんでした" in result.output


class TestHistoryCommand:
    """reflex history コマンドの統合テスト。"""

    def test_history_no_files(self) -> None:
        """履歴がない場合にメッセージが表示されること。"""
        with patch("glob.glob", return_value=[]):
            result = runner.invoke(app, ["history"])

        assert result.exit_code == 0
        assert "履歴がありません" in result.output

    def test_history_shows_table(self, tmp_path: Path) -> None:
        """履歴ファイルがある場合にテーブルが表示されること。"""
        history_dir = tmp_path / "reflex-history"
        history_dir.mkdir()
        data = {
            "success": True,
            "branch": "reflex/improve-20260218-120000",
            "applied_count": 2,
            "skipped_count": 0,
            "verification": None,
            "applied_improvements": [],
        }
        history_file = history_dir / "apply-20260218-120000.json"
        history_file.write_text(json.dumps(data))

        with patch(
            "glob.glob", return_value=[str(history_file)]
        ):
            result = runner.invoke(app, ["history"])

        assert result.exit_code == 0
        assert "改善履歴" in result.output
        assert "成功" in result.output

    def test_history_json_format(self, tmp_path: Path) -> None:
        """JSON フォーマットで出力されること。"""
        history_dir = tmp_path / "reflex-history"
        history_dir.mkdir()
        data = {
            "success": True,
            "branch": None,
            "applied_count": 1,
            "skipped_count": 1,
            "verification": None,
            "applied_improvements": [],
        }
        history_file = history_dir / "apply-20260218-130000.json"
        history_file.write_text(json.dumps(data))

        with patch(
            "glob.glob", return_value=[str(history_file)]
        ):
            result = runner.invoke(app, ["history", "--format", "json"])

        assert result.exit_code == 0
        # JSON パース可能であること
        output_data = json.loads(result.output)
        assert isinstance(output_data, list)
        assert len(output_data) == 1
        assert output_data[0]["applied_count"] == 1


class TestDoctorCommand:
    """reflex doctor コマンドの統合テスト。"""

    def test_doctor_lfcli_not_installed(self) -> None:
        """lf-cli 未インストール時にエラーが表示されること。"""
        with patch("subprocess.run") as mock_run:
            mock_run.side_effect = FileNotFoundError("lf not found")
            result = runner.invoke(app, ["doctor"])

        assert result.exit_code == 0
        assert "lf-cli" in result.output


class TestApplyCommand:
    """reflex apply コマンドの統合テスト。"""

    def test_apply_no_pending(self) -> None:
        """適用可能な改善案がない場合にエラーメッセージが表示されること。"""
        with patch("glob.glob", return_value=[]):
            result = runner.invoke(app, ["apply"])

        assert result.exit_code == 1
        assert "適用可能な改善案が見つかりません" in result.output
