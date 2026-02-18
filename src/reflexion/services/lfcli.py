"""lf-cli subprocess ラッパー。

lf-cli コマンドを subprocess で実行し、JSON 出力を返す。
Reflexion のデータ取得レイヤ。Langfuse API を直接叩かず、
lf-cli にデータ取得を委譲する。
"""

import json
import subprocess

from reflexion.exceptions import (
    ReflexLfCliError,
    ReflexLfCliParseError,
)

# 後方互換性のためエイリアスを維持
LfCliError = ReflexLfCliError
LfCliParseError = ReflexLfCliParseError


class LfCliRunner:
    """lf-cli コマンドの subprocess 実行を管理する。"""

    def __init__(self, command: str = "lf", profile: str | None = None) -> None:
        """初期化。

        Args:
            command: lf-cli の実行パス（デフォルト: "lf"）。
            profile: lf-cli のプロファイル名。
        """
        self.command = command
        self.profile = profile

    def run(self, args: list[str]) -> dict | list:
        """lf-cli コマンドを実行し、JSON パース結果を返す。

        内部で --format json を付与する。
        失敗時は LfCliError を raise する。

        Args:
            args: lf-cli に渡すサブコマンドと引数。

        Returns:
            パースされた JSON データ。

        Raises:
            LfCliError: 非ゼロ終了コードの場合。
            LfCliParseError: JSON パースに失敗した場合。
        """
        cmd = [self.command, *args, "--format", "json"]

        if self.profile is not None:
            cmd.extend(["--profile", self.profile])

        result = subprocess.run(cmd, capture_output=True, text=True)

        if result.returncode != 0:
            msg = result.stderr.strip() or (
                f"lf-cli exited with code {result.returncode}"
            )
            raise LfCliError(msg)

        try:
            return json.loads(result.stdout)
        except json.JSONDecodeError as e:
            raise LfCliParseError(f"lf-cli の出力を JSON パースできません: {e}") from e

    def traces_list(
        self,
        limit: int = 100,
        from_period: str | None = None,
        name: str | None = None,
    ) -> list[dict]:
        """lf traces list を実行。

        Args:
            limit: 取得件数。
            from_period: 期間指定（例: "24h ago"）。
            name: トレース名フィルタ。

        Returns:
            トレース一覧の dict リスト。
        """
        args = ["traces", "list", "--limit", str(limit)]

        if from_period is not None:
            args.extend(["--from", from_period])
        if name is not None:
            args.extend(["--name", name])

        result = self.run(args)
        assert isinstance(result, list)
        return result

    def traces_get(self, trace_id: str) -> dict:
        """lf traces get TRACE_ID を実行。

        Args:
            trace_id: トレース ID。

        Returns:
            トレース詳細の dict。
        """
        result = self.run(["traces", "get", trace_id])
        assert isinstance(result, dict)
        return result

    def observations_list(
        self,
        trace_id: str | None = None,
    ) -> list[dict]:
        """lf observations list を実行。

        Args:
            trace_id: トレース ID でフィルタ。

        Returns:
            オブザベーション一覧の dict リスト。
        """
        args = ["observations", "list"]

        if trace_id is not None:
            args.extend(["--trace-id", trace_id])

        result = self.run(args)
        assert isinstance(result, list)
        return result

    def scores_list(self) -> list[dict]:
        """lf scores list を実行。

        Returns:
            スコア一覧の dict リスト。
        """
        result = self.run(["scores", "list"])
        assert isinstance(result, list)
        return result

    def check_installation(self) -> bool:
        """lf-cli がインストールされているか確認。

        Returns:
            インストール済みなら True。
        """
        try:
            result = subprocess.run(
                [self.command, "--version"],
                capture_output=True,
                text=True,
            )
            return result.returncode == 0
        except FileNotFoundError:
            return False

    def get_version(self) -> str | None:
        """lf-cli のバージョンを取得。

        Returns:
            バージョン文字列。取得できない場合は None。
        """
        try:
            result = subprocess.run(
                [self.command, "--version"],
                capture_output=True,
                text=True,
            )
            if result.returncode == 0:
                return result.stdout.strip()
            return None
        except FileNotFoundError:
            return None
