"""設定管理のテスト。

Pydantic BaseModel + YAML + 環境変数フォールバックのテスト。
"""

from pathlib import Path

import pytest

from reflexion.services.config import (
    AnalysisConfig,
    LfCliConfig,
    LlmConfig,
    ReflexConfig,
    SafetyConfig,
    TargetConfig,
    load_config,
)


class TestLfCliConfig:
    """lf_cli 設定セクションのテスト。"""

    def test_default_values(self) -> None:
        """デフォルト値が正しいこと。"""
        config = LfCliConfig()
        assert config.profile == "default"
        assert config.command == "lf"

    def test_custom_values(self) -> None:
        """カスタム値を設定できること。"""
        config = LfCliConfig(profile="production", command="/usr/local/bin/lf")
        assert config.profile == "production"
        assert config.command == "/usr/local/bin/lf"


class TestAnalysisConfig:
    """analysis 設定セクションのテスト。"""

    def test_default_values(self) -> None:
        """デフォルト値が正しいこと。"""
        config = AnalysisConfig()
        assert config.default_period == "24h"
        assert config.error_rate_threshold == 0.10
        assert config.latency_sigma == 2.0
        assert config.score_threshold == 3.0
        assert config.min_traces == 10

    def test_custom_values(self) -> None:
        """カスタム値を設定できること。"""
        config = AnalysisConfig(
            default_period="48h",
            error_rate_threshold=0.05,
            latency_sigma=3.0,
            score_threshold=4.0,
            min_traces=20,
        )
        assert config.default_period == "48h"
        assert config.error_rate_threshold == 0.05


class TestTargetConfig:
    """target 設定セクションのテスト。"""

    def test_default_values(self) -> None:
        """デフォルト値が正しいこと。"""
        config = TargetConfig()
        assert config.project_dir == "."
        assert config.language == ""
        assert config.prompt_patterns == []
        assert config.config_patterns == []
        assert config.llm_code_patterns == []
        assert config.test_command == ""

    def test_custom_values(self) -> None:
        """カスタム値を設定できること。"""
        config = TargetConfig(
            project_dir="/path/to/project",
            language="python",
            prompt_patterns=["prompts/**/*"],
        )
        assert config.project_dir == "/path/to/project"
        assert config.language == "python"


class TestLlmConfig:
    """llm 設定セクションのテスト。"""

    def test_default_values(self) -> None:
        """デフォルト値が正しいこと。"""
        config = LlmConfig()
        assert config.provider == "anthropic"
        assert config.model == "claude-sonnet-4-5-20250929"
        assert config.api_key == ""

    def test_custom_values(self) -> None:
        """カスタム値を設定できること。"""
        config = LlmConfig(model="claude-opus-4-6", api_key="sk-test")
        assert config.model == "claude-opus-4-6"
        assert config.api_key == "sk-test"


class TestSafetyConfig:
    """safety 設定セクションのテスト。"""

    def test_default_values(self) -> None:
        """デフォルト値が正しいこと。"""
        config = SafetyConfig()
        assert config.auto_approve is False
        assert config.max_changes_per_run == 5
        assert config.require_tests is False
        assert config.create_branch is True


class TestReflexConfig:
    """トップレベル設定のテスト。"""

    def test_default_values(self) -> None:
        """全セクションがデフォルトで初期化されること。"""
        config = ReflexConfig()
        assert isinstance(config.lf_cli, LfCliConfig)
        assert isinstance(config.analysis, AnalysisConfig)
        assert isinstance(config.target, TargetConfig)
        assert isinstance(config.llm, LlmConfig)
        assert isinstance(config.safety, SafetyConfig)

    def test_nested_values(self) -> None:
        """ネストされた値を設定できること。"""
        config = ReflexConfig(
            lf_cli=LfCliConfig(profile="staging"),
            target=TargetConfig(language="nextjs"),
        )
        assert config.lf_cli.profile == "staging"
        assert config.target.language == "nextjs"


class TestLoadConfig:
    """load_config 関数のテスト。"""

    def test_load_from_yaml(self, tmp_path: Path) -> None:
        """YAML ファイルから設定を読み込めること。"""
        config_file = tmp_path / "reflex.config.yaml"
        config_file.write_text(
            """\
lf_cli:
  profile: "production"
  command: "lf"

analysis:
  default_period: "48h"
  min_traces: 20

target:
  project_dir: "/my/project"
  language: "python"

llm:
  model: "claude-opus-4-6"

safety:
  auto_approve: true
  max_changes_per_run: 10
"""
        )
        config = load_config(config_file)

        assert config.lf_cli.profile == "production"
        assert config.analysis.default_period == "48h"
        assert config.analysis.min_traces == 20
        assert config.target.project_dir == "/my/project"
        assert config.target.language == "python"
        assert config.llm.model == "claude-opus-4-6"
        assert config.safety.auto_approve is True
        assert config.safety.max_changes_per_run == 10

    def test_load_returns_defaults_when_file_not_found(self) -> None:
        """ファイルが存在しない場合にデフォルト設定を返すこと。"""
        config = load_config(Path("/nonexistent/reflex.config.yaml"))
        assert config.lf_cli.profile == "default"
        assert config.analysis.default_period == "24h"

    def test_load_partial_yaml(self, tmp_path: Path) -> None:
        """部分的な YAML でも未指定フィールドはデフォルト値になること。"""
        config_file = tmp_path / "reflex.config.yaml"
        config_file.write_text(
            """\
lf_cli:
  profile: "staging"
"""
        )
        config = load_config(config_file)

        assert config.lf_cli.profile == "staging"
        assert config.lf_cli.command == "lf"
        assert config.analysis.default_period == "24h"

    def test_env_var_fallback_for_api_key(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """環境変数 ANTHROPIC_API_KEY でフォールバックすること。"""
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-from-env")
        config_file = tmp_path / "reflex.config.yaml"
        config_file.write_text("llm:\n  model: claude-opus-4-6\n")

        config = load_config(config_file)
        assert config.llm.api_key == "sk-from-env"

    def test_yaml_api_key_overrides_env(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """YAML の api_key は環境変数より優先すること。"""
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-from-env")
        config_file = tmp_path / "reflex.config.yaml"
        config_file.write_text('llm:\n  api_key: "sk-from-yaml"\n')

        config = load_config(config_file)
        assert config.llm.api_key == "sk-from-yaml"

    def test_empty_yaml_returns_defaults(self, tmp_path: Path) -> None:
        """空の YAML ファイルでデフォルト設定を返すこと。"""
        config_file = tmp_path / "reflex.config.yaml"
        config_file.write_text("")

        config = load_config(config_file)
        assert config.lf_cli.command == "lf"
