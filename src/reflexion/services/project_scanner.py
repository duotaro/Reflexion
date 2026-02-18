"""プロジェクトスキャナー。

プロジェクトのファイル構造をスキャンし、言語に応じたパターンで
プロンプトファイル、設定ファイル、LLM コードファイルを分類する。
"""

from pathlib import Path

from reflexion.models.project import FileInfo, LanguagePatterns, ProjectContext

LANGUAGE_DEFAULTS: dict[str, LanguagePatterns] = {
    "python": LanguagePatterns(
        prompt_patterns=[
            "prompts/**/*",
            "**/system_prompt*",
            "**/*.prompt",
            "**/*prompt*.py",
            "**/*prompt*.txt",
            "**/*prompt*.md",
        ],
        config_patterns=[
            "config.*",
            ".env",
            "**/settings.*",
            "pyproject.toml",
        ],
        llm_code_patterns=[
            "**/*agent*.py",
            "**/*llm*.py",
            "**/*chain*.py",
            "**/*openai*.py",
            "**/*anthropic*.py",
        ],
        test_detection_order=["pytest", "make test"],
    ),
    "nextjs": LanguagePatterns(
        prompt_patterns=[
            "src/**/prompt*",
            "src/**/*prompt*",
            "src/**/system*.ts",
            "src/**/system*.tsx",
            "**/*.prompt",
            "**/*.prompt.ts",
            "prompts/**/*",
            "src/lib/ai/**/*",
            "src/app/api/**/route.ts",
        ],
        config_patterns=[
            "next.config.*",
            ".env",
            ".env.local",
            "src/lib/config.*",
            "src/config/**/*",
        ],
        llm_code_patterns=[
            "src/app/api/**/route.ts",
            "src/pages/api/**/*.ts",
            "src/lib/ai/**/*",
            "src/lib/llm/**/*",
            "**/*agent*.ts",
            "**/*chain*.ts",
            "**/*openai*.ts",
            "**/*anthropic*.ts",
        ],
        test_detection_order=["pnpm test", "npm test", "yarn test", "vitest run"],
    ),
    "typescript": LanguagePatterns(
        prompt_patterns=[
            "src/**/prompt*",
            "src/**/*prompt*",
            "src/**/system*.ts",
            "src/**/system*.tsx",
            "**/*.prompt",
            "**/*.prompt.ts",
            "prompts/**/*",
            "src/lib/ai/**/*",
            "src/app/api/**/route.ts",
        ],
        config_patterns=[
            "next.config.*",
            ".env",
            ".env.local",
            "src/lib/config.*",
            "src/config/**/*",
        ],
        llm_code_patterns=[
            "src/app/api/**/route.ts",
            "src/pages/api/**/*.ts",
            "src/lib/ai/**/*",
            "src/lib/llm/**/*",
            "**/*agent*.ts",
            "**/*chain*.ts",
            "**/*openai*.ts",
            "**/*anthropic*.ts",
        ],
        test_detection_order=["pnpm test", "npm test", "yarn test", "vitest run"],
    ),
    "ruby": LanguagePatterns(
        prompt_patterns=[
            "prompts/**/*",
            "app/prompts/**/*",
            "lib/**/prompt*",
            "**/*.prompt",
        ],
        config_patterns=[
            "config/**/*.yml",
            "config/**/*.yaml",
            ".env",
            "config/settings.*",
        ],
        llm_code_patterns=[
            "app/services/**/*llm*",
            "app/services/**/*agent*",
            "lib/**/*llm*",
            "lib/**/*agent*",
        ],
        test_detection_order=["bundle exec rspec", "rake test"],
    ),
    "go": LanguagePatterns(
        prompt_patterns=[
            "prompts/**/*",
            "**/*prompt*.go",
            "**/*.prompt",
            "**/*.prompt.txt",
        ],
        config_patterns=[
            "config.*",
            ".env",
            "**/*config*.go",
            "**/*config*.yaml",
        ],
        llm_code_patterns=[
            "**/*agent*.go",
            "**/*llm*.go",
            "**/*openai*.go",
            "**/*anthropic*.go",
        ],
        test_detection_order=["go test ./..."],
    ),
    "": LanguagePatterns(
        prompt_patterns=[
            "prompts/**/*",
            "**/system_prompt*",
            "**/*.prompt",
        ],
        config_patterns=[
            "config.*",
            ".env",
            "**/settings.*",
        ],
        llm_code_patterns=[
            "**/*agent*",
            "**/*llm*",
            "**/*chain*",
        ],
        test_detection_order=[
            "pytest",
            "npm test",
            "pnpm test",
            "make test",
            "go test ./...",
        ],
    ),
}

_LANGUAGE_HINTS: dict[str, str] = {
    "python": (
        "対象プロジェクトは Python で構築されています。\n"
        "- プロンプトは prompts/ ディレクトリや"
        " *_prompt*.py ファイルに定義されている可能性があります\n"
        "- 設定は pyproject.toml, config.*, .env を確認してください\n"
        "- LLM 呼び出しは *agent*.py, *llm*.py, *chain*.py"
        " 等のファイルにあります"
    ),
    "nextjs": (
        "対象プロジェクトは Next.js（TypeScript）で構築されています。\n"
        "- API Route は src/app/api/ 配下の route.ts ファイルです\n"
        "- プロンプトは TypeScript ファイル内の文字列として"
        "定義されている可能性があります\n"
        "- 設定変更は next.config.js や .env.local を対象にしてください"
    ),
    "typescript": (
        "対象プロジェクトは TypeScript で構築されています。\n"
        "- プロンプトは src/ 配下の TypeScript ファイルに"
        "定義されている可能性があります\n"
        "- 設定は .env, src/lib/config.* を確認してください"
    ),
    "ruby": (
        "対象プロジェクトは Ruby で構築されています。\n"
        "- プロンプトは prompts/, app/prompts/, lib/ 配下にあります\n"
        "- 設定は config/ ディレクトリの YAML ファイルを"
        "確認してください"
    ),
    "go": (
        "対象プロジェクトは Go で構築されています。\n"
        "- プロンプトは prompts/ や *prompt*.go ファイルに"
        "定義されています\n"
        "- 設定は config.*, *config*.go, *config*.yaml を"
        "確認してください"
    ),
    "": (
        "対象プロジェクトの言語/フレームワークは未指定です。\n"
        "- 汎用パターンでファイルを検出しています\n"
        "- より精度の高い検出には reflex.config.yaml の"
        " target.language を設定してください"
    ),
}


class ProjectScanner:
    """プロジェクトのファイル構造をスキャンする。"""

    def __init__(
        self,
        language: str = "",
        custom_patterns: LanguagePatterns | None = None,
    ) -> None:
        """初期化。

        Args:
            language: 対象プロジェクトの言語/フレームワーク。
            custom_patterns: カスタムパターン。指定時はデフォルトを完全に上書きする。
        """
        self.language = language

        if custom_patterns is not None:
            self.patterns = custom_patterns
        elif language in LANGUAGE_DEFAULTS:
            self.patterns = LANGUAGE_DEFAULTS[language]
        else:
            self.patterns = LANGUAGE_DEFAULTS[""]

    def scan(self, project_dir: Path | str) -> ProjectContext:
        """プロジェクトディレクトリをスキャンし、ProjectContext を返す。

        Args:
            project_dir: プロジェクトのルートディレクトリ。

        Returns:
            スキャン結果の ProjectContext。
        """
        project_dir = Path(project_dir)

        prompt_files = self._find_files(project_dir, self.patterns.prompt_patterns)
        config_files = self._find_files(project_dir, self.patterns.config_patterns)
        llm_code_files = self._find_files(project_dir, self.patterns.llm_code_patterns)

        return ProjectContext(
            project_dir=str(project_dir),
            language=self.language,
            prompt_files=prompt_files,
            config_files=config_files,
            llm_code_files=llm_code_files,
        )

    def get_language_hint(self) -> str:
        """Improver 向けの言語ヒント文字列を返す。

        Returns:
            言語/フレームワークに応じたヒント文字列。
        """
        if self.language in _LANGUAGE_HINTS:
            return _LANGUAGE_HINTS[self.language]
        return _LANGUAGE_HINTS[""]

    def _find_files(self, project_dir: Path, patterns: list[str]) -> list[FileInfo]:
        """指定パターンにマッチするファイルを検出する。

        Args:
            project_dir: プロジェクトのルートディレクトリ。
            patterns: glob パターンのリスト。

        Returns:
            マッチしたファイルの FileInfo リスト（重複排除済み）。
        """
        seen: set[str] = set()
        files: list[FileInfo] = []

        for pattern in patterns:
            for path in sorted(project_dir.glob(pattern)):
                if path.is_file():
                    relative = str(path.relative_to(project_dir))
                    if relative not in seen:
                        seen.add(relative)
                        files.append(FileInfo(path=relative))

        return files
