"""Reflexion CLIエントリポイント。"""

import traceback
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from reflexion.exceptions import ReflexError
from reflexion.services.config import ReflexConfig, load_config

# グローバル verbose フラグ
_verbose = False

app = typer.Typer(
    name="reflex",
    help="lf-cli の出力を読み取り、LLMアプリを自動改善するCLIツール。",
    no_args_is_help=True,
)

config_app = typer.Typer(help="設定の管理。")
app.add_typer(config_app, name="config")

console = Console()

DEFAULT_CONFIG_PATH = Path("reflex.config.yaml")


@app.callback()
def main(
    verbose: bool = typer.Option(False, "--verbose", "-v", help="詳細出力を有効にする"),
) -> None:
    """lf-cli の出力を読み取り、LLMアプリを自動改善するCLIツール。"""
    global _verbose
    _verbose = verbose


def _handle_error(e: Exception, message: str) -> None:
    """エラーを統一的に処理する。

    Args:
        e: 発生した例外。
        message: ユーザー向けのメッセージ。
    """
    console.print(f"[red]{message}: {e}[/red]")
    if _verbose:
        console.print(f"\n[dim]{traceback.format_exc()}[/dim]")


def _load_config() -> ReflexConfig:
    """設定ファイルを読み込む。"""
    return load_config(DEFAULT_CONFIG_PATH)


@app.command()
def analyze(
    period: str = typer.Option("24h", help="分析期間"),
    name: str | None = typer.Option(None, help="トレース名フィルタ"),
    limit: int = typer.Option(100, help="取得件数"),
    format: str = typer.Option("rich", help="出力フォーマット (rich/markdown/json)"),
) -> None:
    """lf-cliでトレース取得 → 分析 → レポート出力。"""
    from reflexion.core.analyzer import TraceAnalyzer
    from reflexion.core.fetcher import LangfuseFetcher
    from reflexion.core.reporter import Reporter, ReportFormat
    from reflexion.services.lfcli import LfCliRunner

    config = _load_config()

    # Fetcher でトレース取得
    runner = LfCliRunner(
        command=config.lf_cli.command,
        profile=config.lf_cli.profile if config.lf_cli.profile != "default" else None,
    )
    fetcher = LangfuseFetcher(runner)

    try:
        traces = fetcher.fetch_traces(period=period, name=name, limit=limit)
    except ReflexError as e:
        _handle_error(e, "トレース取得エラー")
        console.print("  → [yellow]`reflex doctor` で環境を確認してください。[/yellow]")
        raise typer.Exit(code=1)
    except Exception as e:
        _handle_error(e, "予期しないエラー")
        raise typer.Exit(code=1)

    if len(traces) < config.analysis.min_traces:
        console.print(
            f"[yellow]警告: トレース数が少ないです "
            f"（{len(traces)} 件 / 最小 {config.analysis.min_traces} 件）。"
            f"結果の信頼性が低い可能性があります。[/yellow]"
        )

    # RegressionService 初期化
    from reflexion.services.regression import RegressionService

    regression_service = RegressionService(
        history_dir=str(Path(config.target.project_dir) / "reflex-history")
    )

    # Analyzer で分析（リグレッションチェック付き）
    analyzer = TraceAnalyzer(
        config=config.analysis, regression_service=regression_service
    )
    report = analyzer.analyze(traces)
    report.period = period

    # スナップショット比較
    previous = regression_service.load_latest_snapshot()
    if previous is not None:
        current = regression_service.save_snapshot(report, traces)
        warnings = regression_service.compare_with_snapshot(current, previous)
        for w in warnings:
            console.print(f"[yellow]警告: {w}[/yellow]")
    else:
        regression_service.save_snapshot(report, traces)

    # Reporter で出力
    try:
        report_format = ReportFormat(format)
    except ValueError:
        console.print(f"[red]無効なフォーマット: {format}（rich/markdown/json）[/red]")
        raise typer.Exit(code=1)

    reporter = Reporter()
    output = reporter.render(report, report_format)
    console.print(output)


@app.command()
def improve(
    period: str = typer.Option("24h", help="分析期間"),
    name: str | None = typer.Option(None, help="トレース名フィルタ"),
    limit: int = typer.Option(100, help="取得件数"),
    language: str | None = typer.Option(None, help="対象プロジェクトの言語/FW"),
) -> None:
    """分析 + 改善提案の生成。"""
    from reflexion.core.analyzer import TraceAnalyzer
    from reflexion.core.fetcher import LangfuseFetcher
    from reflexion.core.improver import Improver
    from reflexion.models.project import LanguagePatterns
    from reflexion.services.lfcli import LfCliRunner
    from reflexion.services.llm_client import LlmClient, LlmClientError
    from reflexion.services.project_scanner import ProjectScanner

    config = _load_config()

    # 言語設定: CLI オプション > config ファイル
    lang = language if language is not None else config.target.language

    # Fetcher でトレース取得
    runner = LfCliRunner(
        command=config.lf_cli.command,
        profile=config.lf_cli.profile if config.lf_cli.profile != "default" else None,
    )
    fetcher = LangfuseFetcher(runner)

    try:
        with console.status("[bold]トレースを取得中...[/bold]"):
            traces = fetcher.fetch_traces(period=period, name=name, limit=limit)
    except ReflexError as e:
        _handle_error(e, "トレース取得エラー")
        console.print("  → [yellow]`reflex doctor` で環境を確認してください。[/yellow]")
        raise typer.Exit(code=1)
    except Exception as e:
        _handle_error(e, "予期しないエラー")
        raise typer.Exit(code=1)

    if not traces:
        console.print("[yellow]トレースが見つかりませんでした。[/yellow]")
        raise typer.Exit(code=0)

    # Analyzer で分析
    with console.status("[bold]トレースを分析中...[/bold]"):
        analyzer = TraceAnalyzer(config=config.analysis)
        report = analyzer.analyze(traces)

    if not report.issues:
        console.print(
            "[green]問題は検出されませんでした。改善の必要はありません。[/green]"
        )
        raise typer.Exit(code=0)

    console.print(f"[bold]{len(report.issues)} 件の問題を検出しました。[/bold]")

    # ProjectScanner でプロジェクトスキャン
    custom_patterns = None
    has_custom = (
        config.target.prompt_patterns
        or config.target.config_patterns
        or config.target.llm_code_patterns
    )
    if has_custom:
        custom_patterns = LanguagePatterns(
            prompt_patterns=config.target.prompt_patterns,
            config_patterns=config.target.config_patterns,
            llm_code_patterns=config.target.llm_code_patterns,
        )

    scanner = ProjectScanner(language=lang, custom_patterns=custom_patterns)
    context = scanner.scan(config.target.project_dir)

    # RegressionService 初期化
    from reflexion.services.regression import RegressionService

    regression_service = RegressionService(
        history_dir=str(Path(config.target.project_dir) / "reflex-history")
    )

    # LlmClient + Improver で改善案生成
    try:
        llm_client = LlmClient(
            api_key=config.llm.api_key,
            model=config.llm.model,
        )
    except LlmClientError as e:
        _handle_error(e, "LLM クライアントエラー")
        raise typer.Exit(code=1)

    improver = Improver(
        llm_client=llm_client,
        scanner=scanner,
        regression_service=regression_service,
    )

    try:
        with console.status("[bold]改善案を生成中...[/bold]"):
            improvements = improver.generate_improvements(
                issues=report.issues, context=context
            )
    except LlmClientError as e:
        _handle_error(e, "改善案生成エラー")
        raise typer.Exit(code=1)

    if not improvements:
        console.print("[yellow]改善案を生成できませんでした。[/yellow]")
        raise typer.Exit(code=0)

    # 結果を Rich テーブルで表示
    table = Table(title=f"改善提案 ({len(improvements)} 件)")
    table.add_column("#", style="dim", width=3)
    table.add_column("カテゴリ", style="cyan")
    table.add_column("リスク", style="yellow")
    table.add_column("タイトル", style="bold")
    table.add_column("対象ファイル", style="green")

    risk_styles = {"low": "green", "medium": "yellow", "high": "red"}

    for i, imp in enumerate(improvements, 1):
        risk_style = risk_styles.get(imp.risk, "white")
        table.add_row(
            str(i),
            imp.category.value,
            f"[{risk_style}]{imp.risk.upper()}[/{risk_style}]",
            imp.title,
            imp.target_file or "-",
        )

    console.print(table)

    # 詳細表示
    for i, imp in enumerate(improvements, 1):
        console.print(f"\n[bold]#{i} {imp.title}[/bold]")
        console.print(f"  {imp.description}")
        if imp.diff:
            console.print(f"\n[dim]{imp.diff}[/dim]")


@app.command()
def apply(
    dry_run: bool = typer.Option(False, "--dry-run", help="変更を適用せずdiffのみ表示"),
    auto_approve: bool = typer.Option(
        False, "--auto-approve", help="確認をスキップして自動承認"
    ),
) -> None:
    """改善提案の適用（対話的に確認）。

    前回の improve コマンドで生成した改善案を reflex-history/ から読み込み適用する。
    """
    import json as _json
    from glob import glob as _glob

    from reflexion.core.applier import Applier
    from reflexion.core.verifier import Verifier
    from reflexion.models.improvement import Improvement
    from reflexion.services.git_manager import GitManager

    config = _load_config()

    # 安全設定をオーバーライド
    safety = config.safety.model_copy(
        update={"auto_approve": auto_approve or config.safety.auto_approve}
    )

    # 前回保存された改善案を読み込む
    history_files = sorted(_glob("reflex-history/pending-*.json"), reverse=True)
    if not history_files:
        console.print("[yellow]適用可能な改善案が見つかりません。[/yellow]")
        console.print("  → [dim]先に `reflex improve` を実行してください。[/dim]")
        raise typer.Exit(code=1)

    latest = Path(history_files[0])
    data = _json.loads(latest.read_text())
    improvements = [Improvement(**item) for item in data]

    console.print(f"[bold]{len(improvements)} 件の改善案を読み込みました。[/bold]")

    git = GitManager(working_dir=config.target.project_dir)
    test_cmd = config.target.test_command or None
    verifier = Verifier(test_command=test_cmd, language=config.target.language)
    applier = Applier(git=git, verifier=verifier, config=safety)
    result = applier.apply(improvements, dry_run=dry_run)

    # 結果表示
    if result.success:
        console.print(
            f"\n[green]適用完了: {result.applied_count} 件適用、"
            f"{result.skipped_count} 件スキップ[/green]"
        )
        if result.branch:
            console.print(f"  ブランチ: {result.branch}")
    else:
        console.print(
            f"\n[red]適用失敗: {result.applied_count} 件適用、"
            f"{result.skipped_count} 件スキップ[/red]"
        )
        if result.verification and not result.verification.passed:
            console.print(f"  テスト失敗: {result.verification.command}")
        raise typer.Exit(code=1)


@app.command()
def run(
    period: str = typer.Option("24h", help="分析期間"),
    name: str | None = typer.Option(None, help="トレース名フィルタ"),
    limit: int = typer.Option(100, help="取得件数"),
    language: str | None = typer.Option(None, help="対象プロジェクトの言語/FW"),
    dry_run: bool = typer.Option(False, "--dry-run", help="変更を適用せずdiffのみ表示"),
    auto_approve: bool = typer.Option(
        False, "--auto-approve", help="確認をスキップして自動承認"
    ),
) -> None:
    """analyze → improve → apply の一括実行パイプライン。"""
    from reflexion.core.analyzer import TraceAnalyzer
    from reflexion.core.applier import Applier
    from reflexion.core.fetcher import LangfuseFetcher
    from reflexion.core.improver import Improver
    from reflexion.core.verifier import Verifier
    from reflexion.models.project import LanguagePatterns
    from reflexion.services.git_manager import GitManager
    from reflexion.services.lfcli import LfCliRunner
    from reflexion.services.llm_client import LlmClient, LlmClientError
    from reflexion.services.project_scanner import ProjectScanner

    config = _load_config()
    lang = language if language is not None else config.target.language

    # RegressionService 初期化
    from reflexion.services.regression import RegressionService

    regression_service = RegressionService(
        history_dir=str(Path(config.target.project_dir) / "reflex-history")
    )

    # 1. Analyze
    console.print("[bold]Step 1/3: トレース取得・分析[/bold]")
    runner = LfCliRunner(
        command=config.lf_cli.command,
        profile=config.lf_cli.profile if config.lf_cli.profile != "default" else None,
    )
    fetcher = LangfuseFetcher(runner)

    try:
        with console.status("  トレースを取得中..."):
            traces = fetcher.fetch_traces(period=period, name=name, limit=limit)
    except ReflexError as e:
        _handle_error(e, "トレース取得エラー")
        raise typer.Exit(code=1)
    except Exception as e:
        _handle_error(e, "予期しないエラー")
        raise typer.Exit(code=1)

    if not traces:
        console.print("[yellow]トレースが見つかりませんでした。[/yellow]")
        raise typer.Exit(code=0)

    with console.status("  分析中..."):
        analyzer = TraceAnalyzer(
            config=config.analysis, regression_service=regression_service
        )
        report = analyzer.analyze(traces)

    # スナップショット比較
    previous = regression_service.load_latest_snapshot()
    if previous is not None:
        current_snapshot = regression_service.save_snapshot(report, traces)
        warnings = regression_service.compare_with_snapshot(current_snapshot, previous)
        for w in warnings:
            console.print(f"  [yellow]警告: {w}[/yellow]")

    if not report.issues:
        console.print("[green]問題は検出されませんでした。[/green]")
        raise typer.Exit(code=0)

    # リグレッション Issue の表示
    regression_issues = [i for i in report.issues if i.is_regression]
    if regression_issues:
        console.print(f"  [red]{len(regression_issues)} 件のリグレッションを検出[/red]")

    console.print(f"  {len(report.issues)} 件の問題を検出")

    # 2. Improve
    console.print("\n[bold]Step 2/3: 改善案生成[/bold]")
    custom_patterns = None
    has_custom = (
        config.target.prompt_patterns
        or config.target.config_patterns
        or config.target.llm_code_patterns
    )
    if has_custom:
        custom_patterns = LanguagePatterns(
            prompt_patterns=config.target.prompt_patterns,
            config_patterns=config.target.config_patterns,
            llm_code_patterns=config.target.llm_code_patterns,
        )

    scanner = ProjectScanner(language=lang, custom_patterns=custom_patterns)
    context = scanner.scan(config.target.project_dir)

    try:
        llm_client = LlmClient(
            api_key=config.llm.api_key,
            model=config.llm.model,
        )
    except LlmClientError as e:
        _handle_error(e, "LLM クライアントエラー")
        raise typer.Exit(code=1)

    improver = Improver(
        llm_client=llm_client,
        scanner=scanner,
        regression_service=regression_service,
    )

    try:
        with console.status("  LLM で改善案を生成中..."):
            improvements = improver.generate_improvements(
                issues=report.issues, context=context
            )
    except LlmClientError as e:
        _handle_error(e, "改善案生成エラー")
        raise typer.Exit(code=1)

    if not improvements:
        console.print("[yellow]改善案を生成できませんでした。[/yellow]")
        raise typer.Exit(code=0)

    console.print(f"  {len(improvements)} 件の改善案を生成")

    # 3. Apply
    console.print("\n[bold]Step 3/3: 改善案適用[/bold]")
    safety = config.safety.model_copy(
        update={"auto_approve": auto_approve or config.safety.auto_approve}
    )
    git = GitManager(working_dir=config.target.project_dir)
    test_cmd = config.target.test_command or None
    verifier = Verifier(test_command=test_cmd, language=lang)
    applier = Applier(
        git=git,
        verifier=verifier,
        config=safety,
        regression_service=regression_service,
    )
    result = applier.apply(improvements, dry_run=dry_run, issues=report.issues)

    # スナップショット保存（初回の場合）
    if previous is None:
        regression_service.save_snapshot(report, traces)

    # 結果表示
    if result.success:
        console.print(
            f"\n[green]完了: {result.applied_count} 件適用、"
            f"{result.skipped_count} 件スキップ[/green]"
        )
        if result.branch:
            console.print(f"  ブランチ: {result.branch}")
    else:
        console.print(
            f"\n[red]適用失敗: {result.applied_count} 件適用、"
            f"{result.skipped_count} 件スキップ[/red]"
        )
        raise typer.Exit(code=1)


@app.command()
def history(
    limit: int = typer.Option(10, help="表示件数"),
    format: str = typer.Option("rich", help="出力フォーマット (rich/json)"),
) -> None:
    """過去の改善履歴の表示。"""
    import json as _json
    from glob import glob as _glob

    history_files = sorted(_glob("reflex-history/apply-*.json"), reverse=True)

    if not history_files:
        console.print("[yellow]履歴がありません。[/yellow]")
        raise typer.Exit(code=0)

    # limit 件に絞る
    history_files = history_files[:limit]

    if format == "json":
        records = []
        for f in history_files:
            records.append(_json.loads(Path(f).read_text()))
        console.print(_json.dumps(records, ensure_ascii=False, indent=2))
        return

    # Rich テーブル表示
    table = Table(title=f"改善履歴（最新 {len(history_files)} 件）")
    table.add_column("日時", style="dim")
    table.add_column("結果", style="bold")
    table.add_column("適用数")
    table.add_column("スキップ数")
    table.add_column("ブランチ", style="green")
    table.add_column("テスト", style="cyan")

    for f in history_files:
        data = _json.loads(Path(f).read_text())
        # ファイル名から日時を抽出: apply-YYYYMMDD-HHMMSS.json
        fname = Path(f).stem  # apply-YYYYMMDD-HHMMSS
        timestamp = fname.replace("apply-", "")

        success = data.get("success", False)
        result_str = "[green]成功[/green]" if success else "[red]失敗[/red]"
        branch = data.get("branch") or "-"

        verification = data.get("verification")
        if verification:
            test_str = (
                "[green]通過[/green]"
                if verification.get("passed")
                else "[red]失敗[/red]"
            )
        else:
            test_str = "-"

        table.add_row(
            timestamp,
            result_str,
            str(data.get("applied_count", 0)),
            str(data.get("skipped_count", 0)),
            branch,
            test_str,
        )

    console.print(table)


@config_app.command("show")
def config_show() -> None:
    """設定を表示。"""
    config = _load_config()

    table = Table(title="Reflexion 設定")
    table.add_column("セクション", style="cyan")
    table.add_column("キー", style="green")
    table.add_column("値")

    table.add_row("lf_cli", "profile", config.lf_cli.profile)
    table.add_row("lf_cli", "command", config.lf_cli.command)
    table.add_row("analysis", "default_period", config.analysis.default_period)
    table.add_row(
        "analysis",
        "error_rate_threshold",
        str(config.analysis.error_rate_threshold),
    )
    table.add_row("analysis", "latency_sigma", str(config.analysis.latency_sigma))
    table.add_row("analysis", "score_threshold", str(config.analysis.score_threshold))
    table.add_row("analysis", "min_traces", str(config.analysis.min_traces))
    table.add_row("target", "project_dir", config.target.project_dir)
    table.add_row("target", "language", config.target.language or "(未設定)")
    table.add_row("target", "test_command", config.target.test_command or "(未設定)")
    table.add_row("llm", "provider", config.llm.provider)
    table.add_row("llm", "model", config.llm.model)
    table.add_row("llm", "api_key", "***" if config.llm.api_key else "(未設定)")
    table.add_row("safety", "auto_approve", str(config.safety.auto_approve))
    table.add_row(
        "safety",
        "max_changes_per_run",
        str(config.safety.max_changes_per_run),
    )
    table.add_row("safety", "require_tests", str(config.safety.require_tests))
    table.add_row("safety", "create_branch", str(config.safety.create_branch))

    console.print(table)


@config_app.command("init")
def config_init() -> None:
    """対話的に設定ファイルを生成。"""
    if DEFAULT_CONFIG_PATH.exists():
        overwrite = typer.confirm(
            f"{DEFAULT_CONFIG_PATH} は既に存在します。上書きしますか？"
        )
        if not overwrite:
            typer.echo("キャンセルしました。")
            raise typer.Exit()

    profile = typer.prompt("lf-cli プロファイル名", default="default")
    language = typer.prompt(
        "対象プロジェクトの言語/FW (python/nextjs/typescript/ruby/go)",
        default="",
    )
    project_dir = typer.prompt("対象プロジェクトのディレクトリ", default=".")

    content = f"""\
# Reflexion 設定ファイル
lf_cli:
  profile: "{profile}"
  command: "lf"

analysis:
  default_period: "24h"
  error_rate_threshold: 0.10
  latency_sigma: 2.0
  score_threshold: 3.0
  min_traces: 10

target:
  project_dir: "{project_dir}"
  language: "{language}"

llm:
  provider: "anthropic"
  model: "claude-sonnet-4-5-20250929"
  # api_key: ""  # 環境変数 ANTHROPIC_API_KEY を推奨

safety:
  auto_approve: false
  max_changes_per_run: 5
  require_tests: false
  create_branch: true
"""
    DEFAULT_CONFIG_PATH.write_text(content)
    console.print(f"[green]{DEFAULT_CONFIG_PATH} を作成しました。[/green]")


@app.command()
def doctor() -> None:
    """lf-cliのインストール・設定状態を確認。"""
    from reflexion.services.doctor import EnvironmentDoctor

    config = _load_config()
    doc = EnvironmentDoctor(config)
    results = doc.check_all()

    console.print("\n[bold]Checking Reflexion environment...[/bold]\n")

    all_passed = True
    for result in results:
        if result.passed:
            console.print(f"  {result.name}: [green]{result.message}[/green]")
        else:
            all_passed = False
            console.print(f"  {result.name}: [red]{result.message}[/red]")
            if result.detail:
                console.print(f"    → {result.detail}")

    console.print()
    if all_passed:
        console.print("[bold green]All checks passed![/bold green]")
    else:
        console.print(
            "[bold red]Some checks failed. Please fix the issues above.[/bold red]"
        )
