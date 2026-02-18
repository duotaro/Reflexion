"""LLM クライアント。

Anthropic SDK のラッパー。改善案生成のための LLM 呼び出しを管理する。
"""

import json

from anthropic import Anthropic
from pydantic import BaseModel

from reflexion.exceptions import ReflexLlmError

# 後方互換性のためエイリアスを維持
LlmClientError = ReflexLlmError


class LlmClient:
    """Anthropic SDK ラッパー。"""

    def __init__(
        self,
        api_key: str,
        model: str = "claude-sonnet-4-5-20250929",
    ) -> None:
        """初期化。

        Args:
            api_key: Anthropic API キー。
            model: 使用するモデル名。

        Raises:
            LlmClientError: API キーが未設定の場合。
        """
        if not api_key:
            raise LlmClientError(
                "Anthropic API キーが設定されていません。"
                "環境変数 ANTHROPIC_API_KEY を設定するか、"
                "reflex.config.yaml の llm.api_key を指定してください。"
            )
        self.model = model
        self._client = Anthropic(api_key=api_key)

    def generate(
        self,
        prompt: str,
        system: str | None = None,
        max_tokens: int = 4096,
    ) -> str:
        """テキストを生成する。

        API エラー時は 1 回リトライする。

        Args:
            prompt: ユーザープロンプト。
            system: システムプロンプト。
            max_tokens: 最大トークン数。

        Returns:
            生成されたテキスト。

        Raises:
            LlmClientError: リトライ後も失敗した場合。
        """
        last_error: Exception | None = None

        for attempt in range(2):
            try:
                kwargs: dict = {
                    "model": self.model,
                    "max_tokens": max_tokens,
                    "messages": [{"role": "user", "content": prompt}],
                }
                if system is not None:
                    kwargs["system"] = system

                response = self._client.messages.create(**kwargs)
                return response.content[0].text
            except Exception as e:
                last_error = e
                if attempt == 0:
                    continue
                break

        raise LlmClientError(
            f"Anthropic API 呼び出しに失敗しました: {last_error}"
        ) from last_error

    def generate_structured(
        self,
        prompt: str,
        response_model: type[BaseModel],
        system: str | None = None,
        max_tokens: int = 4096,
    ) -> list[BaseModel]:
        """構造化データを生成する。

        LLM レスポンスを JSON としてパースし、Pydantic モデルのリストとして返す。

        Args:
            prompt: ユーザープロンプト。
            response_model: レスポンスの Pydantic モデル型。
            system: システムプロンプト。
            max_tokens: 最大トークン数。

        Returns:
            パースされた Pydantic モデルのリスト。

        Raises:
            LlmClientError: パースに失敗した場合。
        """
        text = self.generate(prompt, system=system, max_tokens=max_tokens)

        # JSON ブロックの抽出（```json ... ``` で囲まれている場合も対応）
        json_text = text.strip()
        if json_text.startswith("```"):
            lines = json_text.split("\n")
            # 最初の ``` 行と最後の ``` 行を除去
            start = 1
            end = len(lines) - 1
            if lines[end].strip() == "```":
                json_text = "\n".join(lines[start:end])

        try:
            data = json.loads(json_text)
        except json.JSONDecodeError as e:
            raise LlmClientError(
                f"LLM レスポンスの JSON パースに失敗しました: {e}"
            ) from e

        if not isinstance(data, list):
            data = [data]

        try:
            return [response_model.model_validate(item) for item in data]
        except Exception as e:
            raise LlmClientError(
                f"LLM レスポンスの Pydantic パースに失敗しました: {e}"
            ) from e
