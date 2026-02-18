"""Fetcher のテスト。

lf-cli 出力 JSON → 内部モデル変換のテスト。
"""

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from reflexion.core.fetcher import LangfuseFetcher
from reflexion.models.trace import Observation, Score, Trace
from reflexion.services.lfcli import LfCliRunner


@pytest.fixture
def mock_runner() -> MagicMock:
    """モック化した LfCliRunner を返す。"""
    return MagicMock(spec=LfCliRunner)


@pytest.fixture
def fetcher(mock_runner: MagicMock) -> LangfuseFetcher:
    """LangfuseFetcher インスタンスを返す。"""
    return LangfuseFetcher(runner=mock_runner)


@pytest.fixture
def traces_list_data(lfcli_output_dir: Path) -> list[dict]:
    """traces_list.json をパースしたデータを返す。"""
    return json.loads((lfcli_output_dir / "traces_list.json").read_text())


@pytest.fixture
def trace_detail_data(lfcli_output_dir: Path) -> dict:
    """trace_detail.json をパースしたデータを返す。"""
    return json.loads((lfcli_output_dir / "trace_detail.json").read_text())


@pytest.fixture
def observations_list_data(lfcli_output_dir: Path) -> list[dict]:
    """observations_list.json をパースしたデータを返す。"""
    return json.loads(
        (lfcli_output_dir / "observations_list.json").read_text()
    )


@pytest.fixture
def scores_list_data(lfcli_output_dir: Path) -> list[dict]:
    """scores_list.json をパースしたデータを返す。"""
    return json.loads((lfcli_output_dir / "scores_list.json").read_text())


class TestFetchTraces:
    """fetch_traces のテスト。"""

    def test_returns_list_of_traces(
        self,
        fetcher: LangfuseFetcher,
        mock_runner: MagicMock,
        traces_list_data: list[dict],
    ) -> None:
        """Trace モデルのリストを返すこと。"""
        mock_runner.traces_list.return_value = traces_list_data
        result = fetcher.fetch_traces()

        assert isinstance(result, list)
        assert len(result) == 3
        assert all(isinstance(t, Trace) for t in result)

    def test_trace_fields_mapped(
        self,
        fetcher: LangfuseFetcher,
        mock_runner: MagicMock,
        traces_list_data: list[dict],
    ) -> None:
        """トレースのフィールドが正しくマッピングされること。"""
        mock_runner.traces_list.return_value = traces_list_data
        result = fetcher.fetch_traces()

        trace = result[0]
        assert trace.id == "trace-001"
        assert trace.name == "chat-completion"
        assert trace.status == "OK"
        assert trace.latency == 2.5
        assert trace.total_cost == 0.003

    def test_passes_options_to_runner(
        self,
        fetcher: LangfuseFetcher,
        mock_runner: MagicMock,
    ) -> None:
        """オプションが LfCliRunner に渡されること。"""
        mock_runner.traces_list.return_value = []
        fetcher.fetch_traces(period="48h", name="chat", limit=50)

        mock_runner.traces_list.assert_called_once_with(
            limit=50, from_period="48h", name="chat"
        )

    def test_empty_list(
        self,
        fetcher: LangfuseFetcher,
        mock_runner: MagicMock,
    ) -> None:
        """空リストの場合に空リストを返すこと。"""
        mock_runner.traces_list.return_value = []
        result = fetcher.fetch_traces()
        assert result == []

    def test_missing_optional_fields(
        self,
        fetcher: LangfuseFetcher,
        mock_runner: MagicMock,
    ) -> None:
        """オプショナルフィールドが欠損してもエラーにならないこと。"""
        mock_runner.traces_list.return_value = [
            {
                "id": "trace-minimal",
                "name": "test",
                "status": "OK",
            }
        ]
        result = fetcher.fetch_traces()

        assert len(result) == 1
        assert result[0].id == "trace-minimal"
        assert result[0].latency is None
        assert result[0].total_cost is None
        assert result[0].input is None
        assert result[0].output is None


class TestFetchTraceDetail:
    """fetch_trace_detail のテスト。"""

    def test_returns_trace_with_observations(
        self,
        fetcher: LangfuseFetcher,
        mock_runner: MagicMock,
        trace_detail_data: dict,
    ) -> None:
        """observations を含む Trace モデルを返すこと。"""
        mock_runner.traces_get.return_value = trace_detail_data
        result = fetcher.fetch_trace_detail("trace-001")

        assert isinstance(result, Trace)
        assert result.id == "trace-001"
        assert len(result.observations) == 1
        assert isinstance(result.observations[0], Observation)

    def test_observations_fields_mapped(
        self,
        fetcher: LangfuseFetcher,
        mock_runner: MagicMock,
        trace_detail_data: dict,
    ) -> None:
        """Observation のフィールドが正しくマッピングされること。"""
        mock_runner.traces_get.return_value = trace_detail_data
        result = fetcher.fetch_trace_detail("trace-001")

        obs = result.observations[0]
        assert obs.id == "obs-001"
        assert obs.trace_id == "trace-001"
        assert obs.name == "llm-call"
        assert obs.type == "GENERATION"
        assert obs.model == "claude-sonnet-4-5-20250929"
        assert obs.usage_input_tokens == 15
        assert obs.usage_output_tokens == 20
        assert obs.usage_total_tokens == 35

    def test_scores_mapped(
        self,
        fetcher: LangfuseFetcher,
        mock_runner: MagicMock,
        trace_detail_data: dict,
    ) -> None:
        """scores が正しくマッピングされること。"""
        mock_runner.traces_get.return_value = trace_detail_data
        result = fetcher.fetch_trace_detail("trace-001")

        assert len(result.scores) == 1
        score = result.scores[0]
        assert isinstance(score, Score)
        assert score.id == "score-001"
        assert score.name == "quality"
        assert score.value == 4.5
        assert score.trace_id == "trace-001"

    def test_trace_without_observations(
        self,
        fetcher: LangfuseFetcher,
        mock_runner: MagicMock,
    ) -> None:
        """observations がないトレースでも変換できること。"""
        mock_runner.traces_get.return_value = {
            "id": "trace-no-obs",
            "name": "test",
            "status": "OK",
        }
        result = fetcher.fetch_trace_detail("trace-no-obs")

        assert result.id == "trace-no-obs"
        assert result.observations == []
        assert result.scores == []


class TestFetchScores:
    """fetch_scores のテスト。"""

    def test_returns_list_of_scores(
        self,
        fetcher: LangfuseFetcher,
        mock_runner: MagicMock,
        scores_list_data: list[dict],
    ) -> None:
        """Score モデルのリストを返すこと。"""
        mock_runner.scores_list.return_value = scores_list_data
        result = fetcher.fetch_scores()

        assert isinstance(result, list)
        assert len(result) == 3
        assert all(isinstance(s, Score) for s in result)

    def test_score_fields_mapped(
        self,
        fetcher: LangfuseFetcher,
        mock_runner: MagicMock,
        scores_list_data: list[dict],
    ) -> None:
        """Score のフィールドが正しくマッピングされること。"""
        mock_runner.scores_list.return_value = scores_list_data
        result = fetcher.fetch_scores()

        score = result[0]
        assert score.id == "score-001"
        assert score.name == "quality"
        assert score.value == 4.5
        assert score.trace_id == "trace-001"
        assert score.comment == "Accurate response"

    def test_score_with_null_comment(
        self,
        fetcher: LangfuseFetcher,
        mock_runner: MagicMock,
        scores_list_data: list[dict],
    ) -> None:
        """comment が null のスコアを処理できること。"""
        mock_runner.scores_list.return_value = scores_list_data
        result = fetcher.fetch_scores()

        score = result[2]  # score-003 has null comment
        assert score.comment is None

    def test_empty_scores(
        self,
        fetcher: LangfuseFetcher,
        mock_runner: MagicMock,
    ) -> None:
        """空リストの場合に空リストを返すこと。"""
        mock_runner.scores_list.return_value = []
        result = fetcher.fetch_scores()
        assert result == []
