"""プロンプトテンプレート管理。"""

from pathlib import Path


def load_template(name: str) -> str:
    """プロンプトテンプレートを読み込む。

    Args:
        name: テンプレートファイル名（拡張子なし）。

    Returns:
        テンプレート文字列。
    """
    template_path = Path(__file__).parent / f"{name}.md"
    return template_path.read_text(encoding="utf-8")
