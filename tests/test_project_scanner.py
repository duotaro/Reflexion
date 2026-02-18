"""ProjectScanner のテスト。

プロジェクトのファイル構造をスキャンし、
言語に応じたパターンでファイルを分類するテスト。
"""

from pathlib import Path

import pytest

from reflexion.models.project import FileInfo, LanguagePatterns, ProjectContext
from reflexion.services.project_scanner import LANGUAGE_DEFAULTS, ProjectScanner


@pytest.fixture
def sample_project_dir(fixtures_dir: Path) -> Path:
    """サンプルプロジェクトのディレクトリパスを返す。"""
    return fixtures_dir / "sample_project"


class TestLanguagePatterns:
    """LanguagePatterns モデルのテスト。"""

    def test_language_patterns_creation(self) -> None:
        """LanguagePatterns が正しく生成されること。"""
        patterns = LanguagePatterns(
            prompt_patterns=["prompts/**/*"],
            config_patterns=["config.*"],
            llm_code_patterns=["**/*agent*.py"],
            test_detection_order=["pytest"],
        )
        assert patterns.prompt_patterns == ["prompts/**/*"]
        assert patterns.config_patterns == ["config.*"]
        assert patterns.llm_code_patterns == ["**/*agent*.py"]
        assert patterns.test_detection_order == ["pytest"]

    def test_language_patterns_defaults(self) -> None:
        """LanguagePatterns のデフォルト値が空リストであること。"""
        patterns = LanguagePatterns()
        assert patterns.prompt_patterns == []
        assert patterns.config_patterns == []
        assert patterns.llm_code_patterns == []
        assert patterns.test_detection_order == []


class TestLanguageDefaults:
    """LANGUAGE_DEFAULTS 辞書のテスト。"""

    def test_python_defaults_exist(self) -> None:
        """python のデフォルトパターンが定義されていること。"""
        assert "python" in LANGUAGE_DEFAULTS
        patterns = LANGUAGE_DEFAULTS["python"]
        assert isinstance(patterns, LanguagePatterns)
        assert len(patterns.prompt_patterns) > 0
        assert len(patterns.config_patterns) > 0
        assert len(patterns.llm_code_patterns) > 0

    def test_nextjs_defaults_exist(self) -> None:
        """nextjs のデフォルトパターンが定義されていること。"""
        assert "nextjs" in LANGUAGE_DEFAULTS
        patterns = LANGUAGE_DEFAULTS["nextjs"]
        assert isinstance(patterns, LanguagePatterns)
        assert len(patterns.prompt_patterns) > 0

    def test_typescript_defaults_exist(self) -> None:
        """typescript のデフォルトパターンが定義されていること。"""
        assert "typescript" in LANGUAGE_DEFAULTS
        patterns = LANGUAGE_DEFAULTS["typescript"]
        assert isinstance(patterns, LanguagePatterns)

    def test_ruby_defaults_exist(self) -> None:
        """ruby のデフォルトパターンが定義されていること。"""
        assert "ruby" in LANGUAGE_DEFAULTS
        patterns = LANGUAGE_DEFAULTS["ruby"]
        assert isinstance(patterns, LanguagePatterns)

    def test_go_defaults_exist(self) -> None:
        """go のデフォルトパターンが定義されていること。"""
        assert "go" in LANGUAGE_DEFAULTS
        patterns = LANGUAGE_DEFAULTS["go"]
        assert isinstance(patterns, LanguagePatterns)

    def test_generic_defaults_exist(self) -> None:
        """汎用（空文字）のデフォルトパターンが定義されていること。"""
        assert "" in LANGUAGE_DEFAULTS
        patterns = LANGUAGE_DEFAULTS[""]
        assert isinstance(patterns, LanguagePatterns)

    def test_six_language_entries(self) -> None:
        """6 つの言語エントリが定義されていること。"""
        assert len(LANGUAGE_DEFAULTS) == 6


class TestProjectScannerInit:
    """ProjectScanner の初期化テスト。"""

    def test_default_language_uses_generic_patterns(self) -> None:
        """language 未指定時に汎用パターンが使用されること。"""
        scanner = ProjectScanner()
        assert scanner.patterns == LANGUAGE_DEFAULTS[""]

    def test_python_language_uses_python_defaults(self) -> None:
        """language="python" 指定時に Python デフォルトが使用されること。"""
        scanner = ProjectScanner(language="python")
        assert scanner.patterns == LANGUAGE_DEFAULTS["python"]

    def test_custom_patterns_override_defaults(self) -> None:
        """custom_patterns 指定時にデフォルトが完全に上書きされること。"""
        custom = LanguagePatterns(
            prompt_patterns=["my_prompts/**/*"],
            config_patterns=["my_config.*"],
            llm_code_patterns=["my_code/**/*.py"],
            test_detection_order=["make test"],
        )
        scanner = ProjectScanner(language="python", custom_patterns=custom)
        assert scanner.patterns == custom
        assert scanner.patterns != LANGUAGE_DEFAULTS["python"]

    def test_unknown_language_falls_back_to_generic(self) -> None:
        """未知の言語が指定された場合に汎用パターンにフォールバックすること。"""
        scanner = ProjectScanner(language="rust")
        assert scanner.patterns == LANGUAGE_DEFAULTS[""]


class TestProjectScannerScan:
    """ProjectScanner.scan() のテスト。"""

    def test_scan_returns_project_context(
        self, sample_project_dir: Path
    ) -> None:
        """scan() が ProjectContext を返すこと。"""
        scanner = ProjectScanner(language="python")
        context = scanner.scan(sample_project_dir)
        assert isinstance(context, ProjectContext)
        assert context.project_dir == str(sample_project_dir)
        assert context.language == "python"

    def test_find_prompt_files(self, sample_project_dir: Path) -> None:
        """プロンプトファイルが検出されること。"""
        scanner = ProjectScanner(language="python")
        context = scanner.scan(sample_project_dir)
        prompt_paths = [f.path for f in context.prompt_files]
        # prompts/ 配下のファイルが検出される
        assert any("prompts/" in p for p in prompt_paths)

    def test_find_config_files(self, sample_project_dir: Path) -> None:
        """設定ファイルが検出されること。"""
        scanner = ProjectScanner(language="python")
        context = scanner.scan(sample_project_dir)
        config_paths = [f.path for f in context.config_files]
        assert any("config" in p.lower() or ".env" in p for p in config_paths)

    def test_find_llm_code_files(self, sample_project_dir: Path) -> None:
        """LLM コードファイルが検出されること。"""
        scanner = ProjectScanner(language="python")
        context = scanner.scan(sample_project_dir)
        code_paths = [f.path for f in context.llm_code_files]
        assert any("agent" in p or "llm" in p or "chain" in p for p in code_paths)

    def test_file_info_has_relative_path(
        self, sample_project_dir: Path
    ) -> None:
        """FileInfo のパスがプロジェクトルートからの相対パスであること。"""
        scanner = ProjectScanner(language="python")
        context = scanner.scan(sample_project_dir)
        for f in context.prompt_files + context.config_files + context.llm_code_files:
            assert not f.path.startswith("/"), f"絶対パスが含まれている: {f.path}"


class TestProjectScannerGetLanguageHint:
    """ProjectScanner.get_language_hint() のテスト。"""

    def test_python_hint(self) -> None:
        """Python の言語ヒントが返されること。"""
        scanner = ProjectScanner(language="python")
        hint = scanner.get_language_hint()
        assert "python" in hint.lower() or "Python" in hint

    def test_nextjs_hint(self) -> None:
        """Next.js の言語ヒントが返されること。"""
        scanner = ProjectScanner(language="nextjs")
        hint = scanner.get_language_hint()
        assert "next" in hint.lower() or "Next" in hint

    def test_generic_hint(self) -> None:
        """汎用の言語ヒントが返されること。"""
        scanner = ProjectScanner(language="")
        hint = scanner.get_language_hint()
        assert len(hint) > 0
