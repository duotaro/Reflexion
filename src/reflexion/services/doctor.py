"""環境診断モジュール。

Reflexion の実行環境を診断する。
lf-cli、設定、LLM APIキー、Git の状態をチェックする。
"""

import os
import subprocess

from reflexion.models.doctor import CheckResult
from reflexion.services.config import ReflexConfig
from reflexion.services.lfcli import LfCliRunner


class EnvironmentDoctor:
    """Reflexion の実行環境を診断する。"""

    def __init__(self, config: ReflexConfig) -> None:
        """初期化。

        Args:
            config: Reflexion の設定。
        """
        self.config = config
        self.runner = LfCliRunner(
            command=config.lf_cli.command,
            profile=config.lf_cli.profile,
        )

    def check_all(self) -> list[CheckResult]:
        """全チェックを実行して結果リストを返す。"""
        return [
            self.check_lfcli_installed(),
            self.check_lfcli_configured(),
            self.check_llm_api_key(),
            self.check_git_available(),
        ]

    def check_lfcli_installed(self) -> CheckResult:
        """lf-cli がインストールされているか確認。"""
        version = self.runner.get_version()
        if version:
            return CheckResult(
                name="lf-cli installed",
                passed=True,
                message=f"OK ({version})",
            )
        return CheckResult(
            name="lf-cli installed",
            passed=False,
            message="lf-cli が見つかりません",
            detail="gem install lf-cli でインストールしてください",
        )

    def check_lfcli_configured(self) -> CheckResult:
        """lf-cli の設定が完了しているか確認。"""
        try:
            result = subprocess.run(
                [self.config.lf_cli.command, "config", "show"],
                capture_output=True,
                text=True,
            )
            if result.returncode == 0:
                return CheckResult(
                    name="lf-cli configured",
                    passed=True,
                    message=f"OK (profile: {self.config.lf_cli.profile})",
                )
            return CheckResult(
                name="lf-cli configured",
                passed=False,
                message="lf-cli の設定が未完了です",
                detail="lf config setup を実行してください",
            )
        except FileNotFoundError:
            return CheckResult(
                name="lf-cli configured",
                passed=False,
                message="lf-cli が見つかりません",
                detail="先に lf-cli をインストールしてください",
            )

    def check_llm_api_key(self) -> CheckResult:
        """LLM API キーが設定されているか確認。"""
        api_key = self.config.llm.api_key or os.environ.get("ANTHROPIC_API_KEY", "")
        if api_key:
            return CheckResult(
                name="LLM API key",
                passed=True,
                message="OK (ANTHROPIC_API_KEY set)",
            )
        return CheckResult(
            name="LLM API key",
            passed=False,
            message="ANTHROPIC_API_KEY が設定されていません",
            detail=(
                "環境変数 ANTHROPIC_API_KEY を設定するか、"
                "reflex.config.yaml の llm.api_key に設定してください"
            ),
        )

    def check_git_available(self) -> CheckResult:
        """Git が利用可能か確認。"""
        try:
            result = subprocess.run(
                ["git", "--version"],
                capture_output=True,
                text=True,
            )
            if result.returncode == 0:
                version = result.stdout.strip()
                return CheckResult(
                    name="Git available",
                    passed=True,
                    message=f"OK ({version})",
                )
            return CheckResult(
                name="Git available",
                passed=False,
                message="Git が見つかりません",
            )
        except FileNotFoundError:
            return CheckResult(
                name="Git available",
                passed=False,
                message="Git がインストールされていません",
                detail="Git をインストールしてください",
            )
