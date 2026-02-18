"""プロジェクト関連のデータモデル。"""

from pydantic import BaseModel


class FileInfo(BaseModel):
    """プロジェクト内のファイル情報。"""

    path: str
    content: str | None = None


class LanguagePatterns(BaseModel):
    """言語/フレームワーク別のファイル検出パターン。"""

    prompt_patterns: list[str] = []
    config_patterns: list[str] = []
    llm_code_patterns: list[str] = []
    test_detection_order: list[str] = []


class ProjectContext(BaseModel):
    """プロジェクトのコンテキスト情報。"""

    project_dir: str
    language: str
    prompt_files: list[FileInfo] = []
    config_files: list[FileInfo] = []
    llm_code_files: list[FileInfo] = []
