"""テスト検証モジュール。

改善適用後のテスト実行・検証を行う。
"""

import shutil
import subprocess

from reflexion.models.improvement import VerificationResult
from reflexion.services.project_scanner import LANGUAGE_DEFAULTS


class Verifier:
    """テスト検証を実行する。"""

    def __init__(self, test_command: str | None = None, language: str = "") -> None:
        """初期化。

        Args:
            test_command: テスト実行コマンド。None の場合は自動検出。
            language: 対象プロジェクトの言語/フレームワーク。
        """
        self.test_command = test_command
        self.language = language

    def verify(self, project_dir: str = ".") -> VerificationResult:
        """テストを実行して検証結果を返す。

        Args:
            project_dir: プロジェクトディレクトリ。

        Returns:
            テスト検証結果。
        """
        command = self.test_command or self.detect_test_command()

        if command is None:
            return VerificationResult(
                passed=True,
                command="(skipped)",
                output="テストコマンドが見つかりません。検証をスキップしました。",
            )

        result = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            cwd=project_dir,
        )

        output = result.stdout
        if result.stderr:
            output += "\n" + result.stderr

        return VerificationResult(
            passed=result.returncode == 0,
            command=command,
            output=output.strip(),
        )

    def detect_test_command(self) -> str | None:
        """言語設定に基づいてテストコマンドを自動検出する。

        Returns:
            検出されたテストコマンド。見つからない場合は None。
        """
        patterns = LANGUAGE_DEFAULTS.get(self.language, LANGUAGE_DEFAULTS[""])

        for cmd in patterns.test_detection_order:
            # マルチワードコマンドの場合、先頭のコマンドのみ which で確認
            executable = cmd.split()[0]
            if shutil.which(executable):
                return cmd

        return None
