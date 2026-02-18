"""Reflexion の例外階層。

全例外は ReflexError を基底クラスとする。
各モジュール固有の例外はここで定義し、
CLI コマンドで統一的にキャッチする。
"""


class ReflexError(Exception):
    """Reflexion の基底例外。"""


class ReflexLfCliError(ReflexError):
    """lf-cli の実行エラー。"""


class ReflexLfCliNotFoundError(ReflexLfCliError):
    """lf-cli がインストールされていない。"""


class ReflexLfCliParseError(ReflexLfCliError):
    """lf-cli の出力を JSON パースできない。"""


class ReflexConfigError(ReflexError):
    """設定エラー。"""


class ReflexLlmError(ReflexError):
    """LLM 関連エラー。"""
