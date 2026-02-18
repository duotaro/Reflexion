"""Git 操作マネージャー。

Git ブランチ作成・コミットなどの操作を subprocess で実行する。
"""

import subprocess
from datetime import datetime


class GitManager:
    """Git 操作を管理する。"""

    def __init__(self, working_dir: str = ".") -> None:
        """初期化。

        Args:
            working_dir: Git リポジトリのディレクトリ。
        """
        self.working_dir = working_dir

    def is_available(self) -> bool:
        """Git がインストール済みかつリポジトリ内かを確認する。

        Returns:
            Git が利用可能なら True。
        """
        try:
            result = subprocess.run(
                ["git", "rev-parse", "--is-inside-work-tree"],
                capture_output=True,
                text=True,
                cwd=self.working_dir,
            )
            return result.returncode == 0
        except FileNotFoundError:
            return False

    def has_uncommitted_changes(self) -> bool:
        """未コミットの変更があるかを確認する。

        Returns:
            未コミット変更がある場合 True。
        """
        result = subprocess.run(
            ["git", "status", "--porcelain"],
            capture_output=True,
            text=True,
            cwd=self.working_dir,
        )
        return bool(result.stdout.strip())

    def create_branch(self, prefix: str = "reflex/improve") -> str:
        """タイムスタンプ付きの新しいブランチを作成する。

        Args:
            prefix: ブランチ名のプレフィックス。

        Returns:
            作成されたブランチ名。

        Raises:
            RuntimeError: ブランチ作成に失敗した場合。
        """
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        branch_name = f"{prefix}-{timestamp}"

        result = subprocess.run(
            ["git", "checkout", "-b", branch_name],
            capture_output=True,
            text=True,
            cwd=self.working_dir,
        )

        if result.returncode != 0:
            raise RuntimeError(f"ブランチ作成に失敗しました: {result.stderr.strip()}")

        return branch_name

    def commit(self, message: str, files: list[str]) -> str | None:
        """ファイルをステージングしてコミットする。

        Args:
            message: コミットメッセージ。
            files: ステージングするファイルのリスト。

        Returns:
            コミットハッシュ。失敗時は None。
        """
        # git add
        add_result = subprocess.run(
            ["git", "add", *files],
            capture_output=True,
            text=True,
            cwd=self.working_dir,
        )
        if add_result.returncode != 0:
            return None

        # git commit
        commit_result = subprocess.run(
            ["git", "commit", "-m", message],
            capture_output=True,
            text=True,
            cwd=self.working_dir,
        )
        if commit_result.returncode != 0:
            return None

        # git rev-parse HEAD でコミットハッシュを取得
        hash_result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            cwd=self.working_dir,
        )
        return hash_result.stdout.strip()

    def current_branch(self) -> str:
        """現在のブランチ名を返す。

        Returns:
            現在のブランチ名。
        """
        result = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            capture_output=True,
            text=True,
            cwd=self.working_dir,
        )
        return result.stdout.strip()
