"""LlmClient のテスト。

Anthropic SDK ラッパーのテスト。
SDK 呼び出しを unittest.mock.patch でモックする。
"""

from unittest.mock import MagicMock, patch

import pytest

from reflexion.models.improvement import Improvement, ImprovementCategory, Risk
from reflexion.services.llm_client import LlmClient, LlmClientError


class TestLlmClientInit:
    """LlmClient の初期化テスト。"""

    def test_default_model(self) -> None:
        """デフォルトモデルが設定されること。"""
        client = LlmClient(api_key="test-key")
        assert client.model == "claude-sonnet-4-5-20250929"

    def test_custom_model(self) -> None:
        """カスタムモデルを指定できること。"""
        client = LlmClient(api_key="test-key", model="claude-haiku-3")
        assert client.model == "claude-haiku-3"

    def test_missing_api_key_raises_error(self) -> None:
        """API キー未設定時にエラーが発生すること。"""
        with pytest.raises(LlmClientError, match="API"):
            LlmClient(api_key="")


class TestLlmClientGenerate:
    """LlmClient.generate() のテスト。"""

    @patch("reflexion.services.llm_client.Anthropic")
    def test_generate_returns_text(self, mock_anthropic_cls: MagicMock) -> None:
        """generate() がテキストを返すこと。"""
        # モックセットアップ
        mock_client = MagicMock()
        mock_anthropic_cls.return_value = mock_client
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text="改善提案のテキスト")]
        mock_client.messages.create.return_value = mock_response

        client = LlmClient(api_key="test-key")
        result = client.generate("問題を分析してください")

        assert result == "改善提案のテキスト"
        mock_client.messages.create.assert_called_once()

    @patch("reflexion.services.llm_client.Anthropic")
    def test_generate_with_system_prompt(
        self, mock_anthropic_cls: MagicMock
    ) -> None:
        """generate() に system プロンプトを渡せること。"""
        mock_client = MagicMock()
        mock_anthropic_cls.return_value = mock_client
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text="結果")]
        mock_client.messages.create.return_value = mock_response

        client = LlmClient(api_key="test-key")
        client.generate("質問", system="あなたは改善アドバイザーです")

        call_kwargs = mock_client.messages.create.call_args[1]
        assert call_kwargs["system"] == "あなたは改善アドバイザーです"

    @patch("reflexion.services.llm_client.Anthropic")
    def test_generate_retries_on_api_error(
        self, mock_anthropic_cls: MagicMock
    ) -> None:
        """API エラー時に 1 回リトライすること。"""
        mock_client = MagicMock()
        mock_anthropic_cls.return_value = mock_client

        # 1 回目は例外、2 回目は成功
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text="リトライ成功")]
        mock_client.messages.create.side_effect = [
            Exception("API Error"),
            mock_response,
        ]

        client = LlmClient(api_key="test-key")
        result = client.generate("テスト")

        assert result == "リトライ成功"
        assert mock_client.messages.create.call_count == 2

    @patch("reflexion.services.llm_client.Anthropic")
    def test_generate_raises_after_retry_exhausted(
        self, mock_anthropic_cls: MagicMock
    ) -> None:
        """リトライ後も失敗した場合にエラーが発生すること。"""
        mock_client = MagicMock()
        mock_anthropic_cls.return_value = mock_client
        mock_client.messages.create.side_effect = Exception("API Error")

        client = LlmClient(api_key="test-key")
        with pytest.raises(LlmClientError, match="API"):
            client.generate("テスト")


class TestLlmClientGenerateStructured:
    """LlmClient.generate_structured() のテスト。"""

    @patch("reflexion.services.llm_client.Anthropic")
    def test_generate_structured_returns_model(
        self, mock_anthropic_cls: MagicMock
    ) -> None:
        """generate_structured() が Pydantic モデルを返すこと。"""
        mock_client = MagicMock()
        mock_anthropic_cls.return_value = mock_client

        json_response = """[
            {
                "category": "prompt_tuning",
                "risk": "low",
                "title": "プロンプト改善",
                "description": "システムプロンプトを改善",
                "target_file": "prompts/system.md",
                "diff": null
            }
        ]"""

        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=json_response)]
        mock_client.messages.create.return_value = mock_response

        client = LlmClient(api_key="test-key")
        result = client.generate_structured("改善案を生成", response_model=Improvement)

        assert isinstance(result, list)
        assert len(result) == 1
        assert isinstance(result[0], Improvement)
        assert result[0].category == ImprovementCategory.PROMPT_TUNING
        assert result[0].risk == Risk.LOW

    @patch("reflexion.services.llm_client.Anthropic")
    def test_generate_structured_parse_error(
        self, mock_anthropic_cls: MagicMock
    ) -> None:
        """不正な JSON の場合にエラーが発生すること。"""
        mock_client = MagicMock()
        mock_anthropic_cls.return_value = mock_client

        mock_response = MagicMock()
        mock_response.content = [MagicMock(text="not valid json")]
        mock_client.messages.create.return_value = mock_response

        client = LlmClient(api_key="test-key")
        with pytest.raises(LlmClientError, match="パース"):
            client.generate_structured("テスト", response_model=Improvement)
