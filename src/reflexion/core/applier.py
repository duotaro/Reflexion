"""改善提案適用モジュール。

改善提案をファイルに適用し、テスト検証・Git 管理を行う。
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

import typer
from rich.console import Console

from reflexion.core.verifier import Verifier
from reflexion.models.improvement import ApplyResult, Improvement, VerificationResult
from reflexion.models.issue import Issue
from reflexion.services.config import SafetyConfig
from reflexion.services.git_manager import GitManager

if TYPE_CHECKING:
    from reflexion.services.regression import RegressionService

console = Console()


class Applier:
    """改善提案を適用する。"""

    def __init__(
        self,
        git: GitManager,
        verifier: Verifier,
        config: SafetyConfig,
        regression_service: RegressionService | None = None,
    ) -> None:
        """初期化。

        Args:
            git: Git 操作マネージャー。
            verifier: テスト検証器。
            config: 安全設定。
            regression_service: リグレッション防止サービス。None なら従来通り。
        """
        self.git = git
        self.verifier = verifier
        self.config = config
        self.regression_service = regression_service

    def apply(
        self,
        improvements: list[Improvement],
        dry_run: bool = False,
        issues: list[Issue] | None = None,
    ) -> ApplyResult:
        """改善提案を適用する。

        Args:
            improvements: 適用する改善提案リスト。
            dry_run: True の場合、変更を適用せず diff のみ表示。
            issues: 対応する問題リスト。ウォッチリスト登録に使用。

        Returns:
            適用結果。
        """
        if dry_run:
            self._show_dry_run(improvements)
            return ApplyResult(
                success=True,
                applied_count=0,
                skipped_count=0,
                applied_improvements=[],
            )

        # ブランチ作成
        branch: str | None = None
        if self.config.create_branch and self.git.is_available():
            branch = self.git.create_branch()
            console.print(f"[green]ブランチを作成しました: {branch}[/green]")

        # 改善提案の適用
        applied: list[Improvement] = []
        skipped = 0
        applied_files: list[str] = []

        for imp in improvements:
            # max_changes_per_run チェック
            if len(applied) >= self.config.max_changes_per_run:
                skipped += 1
                continue

            # diff 表示
            if imp.diff:
                console.print(f"\n[bold]--- {imp.title} ---[/bold]")
                console.print(f"  対象: {imp.target_file or '(なし)'}")
                console.print(f"[dim]{imp.diff}[/dim]")

            # 対話的確認
            if not self.config.auto_approve:
                if not typer.confirm("この変更を適用しますか？"):
                    skipped += 1
                    continue

            # ファイル書き込み
            if self._write_change(imp):
                applied.append(imp)
                if imp.target_file:
                    applied_files.append(imp.target_file)
            else:
                skipped += 1

        # テスト検証
        verification: VerificationResult | None = None
        if self.config.require_tests and applied:
            console.print("\n[bold]テストを実行中...[/bold]")
            verification = self.verifier.verify(project_dir=self.git.working_dir)
            if verification.passed:
                console.print(f"[green]テスト通過: {verification.command}[/green]")
            else:
                console.print(f"[red]テスト失敗: {verification.command}[/red]")
                console.print(f"[dim]{verification.output}[/dim]")

        # テスト失敗時はコミットしない
        test_passed = verification is None or verification.passed
        success = bool(applied) and test_passed

        # コミット
        if (
            success
            and applied_files
            and self.git.is_available()
            and self.config.create_branch
        ):
            titles = ", ".join(imp.title for imp in applied[:3])
            message = f"reflex: {titles}"
            self.git.commit(message=message, files=applied_files)

        result = ApplyResult(
            success=success,
            branch=branch,
            applied_count=len(applied),
            skipped_count=skipped,
            verification=verification,
            applied_improvements=applied,
        )

        self._save_history(result)

        # ウォッチリストに登録
        if self.regression_service is not None and result.success and issues:
            for issue in issues:
                self.regression_service.add_to_watchlist(
                    issue, trace_ids=issue.affected_trace_ids
                )

        return result

    def _write_change(self, improvement: Improvement) -> bool:
        """改善提案に基づきファイルに書き込む。

        Args:
            improvement: 適用する改善提案。

        Returns:
            書き込み成功なら True。
        """
        if not improvement.target_file or not improvement.diff:
            return False

        target = Path(self.git.working_dir) / improvement.target_file

        if not target.exists():
            console.print(
                f"[yellow]ファイルが見つかりません: {improvement.target_file}[/yellow]"
            )
            return False

        # diff から新しい内容を構築
        try:
            new_content = self._apply_diff(target.read_text(), improvement.diff)
            target.write_text(new_content)
            return True
        except Exception as e:
            console.print(f"[red]ファイル書き込みエラー: {e}[/red]")
            return False

    def _apply_diff(self, original: str, diff: str) -> str:
        """unified diff から新しいファイル内容を構築する。

        簡易的な diff 適用: + で始まる行を追加、- で始まる行を削除、
        それ以外はそのまま。ヘッダー行（---/+++/@@）はスキップ。

        Args:
            original: 元のファイル内容。
            diff: unified diff 形式の差分。

        Returns:
            新しいファイル内容。
        """
        lines = diff.split("\n")
        result: list[str] = []
        original_lines = original.split("\n")
        orig_idx = 0

        for line in lines:
            # ヘッダー行をスキップ
            if line.startswith("---") or line.startswith("+++"):
                continue
            if line.startswith("@@"):
                # @@ -start,count +start,count @@ の解析
                # 変更開始位置まで元の内容をコピー
                try:
                    parts = line.split(" ")
                    old_range = parts[1]  # -1 or -1,2
                    start = int(old_range.split(",")[0].lstrip("-")) - 1
                    while orig_idx < start:
                        result.append(original_lines[orig_idx])
                        orig_idx += 1
                except (IndexError, ValueError):
                    pass
                continue

            if line.startswith("-"):
                # 削除行: 元のファイルから対応行をスキップ
                orig_idx += 1
            elif line.startswith("+"):
                # 追加行
                result.append(line[1:])
            elif line.startswith(" "):
                # コンテキスト行
                result.append(line[1:])
                orig_idx += 1
            # 空行や他の行はスキップ

        # 残りの元の内容を追加
        while orig_idx < len(original_lines):
            result.append(original_lines[orig_idx])
            orig_idx += 1

        return "\n".join(result)

    def _save_history(self, result: ApplyResult) -> None:
        """適用履歴を reflex-history/ に保存する。

        Args:
            result: 適用結果。
        """
        history_dir = Path(self.git.working_dir) / "reflex-history"
        history_dir.mkdir(exist_ok=True)

        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        filename = f"apply-{timestamp}.json"

        data = result.model_dump(mode="json")
        (history_dir / filename).write_text(
            json.dumps(data, ensure_ascii=False, indent=2)
        )

    def _show_dry_run(self, improvements: list[Improvement]) -> None:
        """dry_run モードで diff を表示する。

        Args:
            improvements: 表示する改善提案リスト。
        """
        console.print("[bold]--- Dry Run モード（変更は適用されません）---[/bold]\n")
        for i, imp in enumerate(improvements, 1):
            console.print(f"[bold]#{i} {imp.title}[/bold]")
            console.print(f"  対象: {imp.target_file or '(なし)'}")
            console.print(f"  {imp.description}")
            if imp.diff:
                console.print(f"\n[dim]{imp.diff}[/dim]\n")
