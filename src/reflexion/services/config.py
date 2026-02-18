"""設定管理モジュール。

Pydantic BaseModel + YAML + 環境変数フォールバックで設定を管理する。
設定ファイルは reflex.config.yaml。
"""

import os
from pathlib import Path

import yaml
from pydantic import BaseModel


class LfCliConfig(BaseModel):
    """lf-cli 設定セクション。"""

    profile: str = "default"
    command: str = "lf"


class AnalysisConfig(BaseModel):
    """分析設定セクション。"""

    default_period: str = "24h"
    error_rate_threshold: float = 0.10
    latency_sigma: float = 2.0
    score_threshold: float = 3.0
    min_traces: int = 10


class TargetConfig(BaseModel):
    """改善対象プロジェクト設定セクション。"""

    project_dir: str = "."
    language: str = ""
    prompt_patterns: list[str] = []
    config_patterns: list[str] = []
    llm_code_patterns: list[str] = []
    test_command: str = ""


class LlmConfig(BaseModel):
    """LLM 設定セクション。"""

    provider: str = "anthropic"
    model: str = "claude-sonnet-4-5-20250929"
    api_key: str = ""


class SafetyConfig(BaseModel):
    """安全設定セクション。"""

    auto_approve: bool = False
    max_changes_per_run: int = 5
    require_tests: bool = False
    create_branch: bool = True


class ReflexConfig(BaseModel):
    """Reflexion のトップレベル設定。"""

    lf_cli: LfCliConfig = LfCliConfig()
    analysis: AnalysisConfig = AnalysisConfig()
    target: TargetConfig = TargetConfig()
    llm: LlmConfig = LlmConfig()
    safety: SafetyConfig = SafetyConfig()


def load_config(config_path: Path) -> ReflexConfig:
    """設定ファイルを読み込み、環境変数でフォールバックする。

    Args:
        config_path: 設定ファイルのパス。

    Returns:
        ReflexConfig: 読み込まれた設定。
        ファイルが存在しない場合はデフォルト設定を返す。
    """
    data: dict = {}

    if config_path.exists():
        raw = config_path.read_text()
        if raw.strip():
            parsed = yaml.safe_load(raw)
            if isinstance(parsed, dict):
                data = parsed

    config = ReflexConfig(**data)

    # 環境変数フォールバック: YAML で api_key が未設定の場合のみ環境変数を使用
    if not config.llm.api_key:
        env_key = os.environ.get("ANTHROPIC_API_KEY", "")
        if env_key:
            config.llm.api_key = env_key

    return config
