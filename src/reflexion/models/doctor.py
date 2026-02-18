"""ヘルスチェック関連のデータモデル。"""

from pydantic import BaseModel


class CheckResult(BaseModel):
    """doctorコマンドのチェック結果。"""

    name: str
    passed: bool
    message: str
    detail: str | None = None
