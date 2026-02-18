# Reflexion - アーキテクチャ設計書

> **前提**: `docs/vision.md` と `docs/requirements.md` を先に読むこと。

---

## 1. システム全体像

```
┌───────────────────────────────────────────────────────┐
│                   Reflexion CLI (reflex)                  │
│                                                         │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌───────────┐  │
│  │ analyze  │ │ improve  │ │  apply   │ │  doctor   │  │
│  │ command  │ │ command  │ │ command  │ │  command  │  │
│  └────┬─────┘ └────┬─────┘ └────┬─────┘ └─────┬─────┘  │
│       │             │            │              │        │
│  ┌────▼─────────────▼────────────▼──────────────▼────┐  │
│  │              Core Pipeline                        │  │
│  │                                                   │  │
│  │  ┌────────────┐  ┌────────────┐  ┌────────────┐  │  │
│  │  │  Fetcher   │→ │  Analyzer  │→ │  Improver  │  │  │
│  │  │(lf-cli実行)│  │ (問題検出)  │  │ (改善生成)  │  │  │
│  │  └────────────┘  └────────────┘  └────────────┘  │  │
│  │                                                   │  │
│  │  ┌────────────┐  ┌────────────┐  ┌────────────┐  │  │
│  │  │  Applier   │→ │  Verifier  │→ │  Reporter  │  │  │
│  │  │ (変更適用)  │  │ (テスト検証) │  │ (レポート)  │  │  │
│  │  └────────────┘  └────────────┘  └────────────┘  │  │
│  └───────────────────────────────────────────────────┘  │
│                                                         │
│  ┌──────────────────────────────────────────────────┐   │
│  │               Shared Services                     │   │
│  │  ┌──────────┐ ┌──────────┐ ┌──────────────────┐  │   │
│  │  │ Config   │ │ LLM      │ │ Project Scanner  │  │   │
│  │  │ Manager  │ │ Client   │ │                  │  │   │
│  │  └──────────┘ └──────────┘ └──────────────────┘  │   │
│  │  ┌──────────┐ ┌──────────────────┐               │   │
│  │  │ Git      │ │ LfCli Runner     │               │   │
│  │  │ Manager  │ │ (subprocess管理)  │               │   │
│  │  └──────────┘ └──────────────────┘               │   │
│  └──────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────┘
         │                              │
         ▼                              ▼
  ┌──────────────┐              ┌──────────────┐
  │ lf-cli       │              │ LLM API      │
  │ (subprocess) │              │ (Anthropic)  │
  └──────┬───────┘              └──────────────┘
         │
         ▼
  ┌──────────────┐
  │ Langfuse API │
  └──────────────┘
```

**ポイント**: Reflexion は Langfuse API を直接触らない。lf-cli が中間レイヤとして機能する。

---

## 2. ディレクトリ構成

```
reflexion/
├── pyproject.toml
├── CLAUDE.md                  # AI指示書
├── README.md
├── docs/
│   ├── vision.md              # 思想とビジョン
│   ├── requirements.md        # 要件定義書
│   ├── architecture.md        # 本ドキュメント
│   ├── plan.md                # アクションプラン
│   ├── implementation-status.md # 実装進捗状況
│   └── tech.md                # AI開発ベストプラクティス
│
├── src/
│   └── reflexion/
│       ├── __init__.py
│       ├── cli.py             # CLIエントリポイント (Typer)
│       │
│       ├── core/              # コアパイプライン
│       │   ├── __init__.py
│       │   ├── fetcher.py     # lf-cli 出力 → 内部モデル変換
│       │   ├── analyzer.py    # 問題検出ロジック
│       │   ├── improver.py    # 改善提案生成（LLM使用）
│       │   ├── applier.py     # 変更適用
│       │   ├── verifier.py    # テスト実行・検証
│       │   └── reporter.py    # レポート生成
│       │
│       ├── models/            # データモデル
│       │   ├── __init__.py
│       │   ├── trace.py       # Trace, Observation, Score
│       │   ├── issue.py       # Issue, IssueType, Severity
│       │   ├── improvement.py # Improvement, ImprovementCategory, Risk
│       │   └── project.py     # FileInfo, ProjectContext
│       │
│       ├── services/          # 共有サービス
│       │   ├── __init__.py
│       │   ├── config.py      # 設定管理
│       │   ├── lfcli.py       # lf-cli subprocess ラッパー ★ v2の核
│       │   ├── llm_client.py  # LLM API呼び出し
│       │   ├── project_scanner.py
│       │   └── git_manager.py
│       │
│       └── prompts/           # Reflexion自身が使うプロンプトテンプレート
│           ├── analyze_issues.md
│           ├── generate_improvement.md
│           └── verify_change.md
│
├── tests/
│   ├── conftest.py
│   ├── test_lfcli.py          # ★ lf-cli ラッパーのテスト
│   ├── test_fetcher.py
│   ├── test_analyzer.py
│   ├── test_improver.py
│   └── fixtures/
│       ├── lfcli_output/      # ★ lf-cli の出力モックデータ
│       │   ├── traces_list.json
│       │   ├── trace_detail.json
│       │   ├── observations_list.json
│       │   └── scores_list.json
│       └── sample_project/
│
└── reflex-history/
    └── .gitkeep
```

---

## 3. コンポーネント詳細設計

### 3.1 LfCliRunner（lf-cli subprocess ラッパー）★ v2 の核心

**責務**: lf-cli コマンドを subprocess で実行し、JSON 出力を返す。

```python
class LfCliRunner:
    """lf-cli コマンドの subprocess 実行を管理する。

    Reflexion のデータ取得レイヤ。Langfuse API を直接叩かず、
    lf-cli にデータ取得を委譲する。
    """

    def __init__(self, command: str = "lf", profile: str | None = None):
        """初期化。

        Args:
            command: lf-cli の実行パス（デフォルト: "lf"）
            profile: lf-cli のプロファイル名
        """

    def run(self, args: list[str]) -> dict | list:
        """lf-cli コマンドを実行し、JSON パース結果を返す。

        内部で --format json を付与する。
        失敗時は LfCliError を raise する。
        """

    def traces_list(
        self,
        limit: int = 100,
        from_period: str | None = None,
        name: str | None = None,
    ) -> list[dict]:
        """lf traces list を実行。"""

    def traces_get(self, trace_id: str) -> dict:
        """lf traces get TRACE_ID を実行。"""

    def observations_list(
        self,
        trace_id: str | None = None,
    ) -> list[dict]:
        """lf observations list を実行。"""

    def scores_list(self) -> list[dict]:
        """lf scores list を実行。"""

    def check_installation(self) -> bool:
        """lf-cli がインストールされているか確認。"""

    def get_version(self) -> str | None:
        """lf-cli のバージョンを取得。"""
```

**設計の要点**:
- subprocess.run() で実行、capture_output=True
- 常に `--format json` を付与
- profile が指定されていれば `--profile {profile}` を付与
- 非ゼロ終了コードで LfCliError を raise
- JSON パースエラーで LfCliParseError を raise

### 3.2 Fetcher（データ取得・変換）

**責務**: LfCliRunner の出力（dict/list）を内部の Pydantic モデルに変換する。

```python
class LangfuseFetcher:
    """lf-cli の JSON 出力を内部モデルに変換する。"""

    def __init__(self, runner: LfCliRunner):
        self.runner = runner

    def fetch_traces(
        self,
        period: str = "24h",
        name: str | None = None,
        limit: int = 500,
    ) -> list[Trace]:
        """lf traces list → Trace モデルのリスト。"""

    def fetch_trace_detail(self, trace_id: str) -> Trace:
        """lf traces get → Trace モデル（observations 含む）。"""

    def fetch_scores(self) -> list[Score]:
        """lf scores list → Score モデルのリスト。"""
```

**v1 との違い**: v1 は httpx で API を叩いてレスポンス JSON を変換していた。v2 は lf-cli の出力 JSON を変換する。パース部分は lf-cli の出力フォーマットに合わせる。

### 3.3 Analyzer（問題検出）

v1 と同一設計。入力が `list[Trace]` である限り、Fetcher の実装に依存しない。

```python
class TraceAnalyzer:
    """トレースデータを分析して問題を検出する。"""

    def analyze(self, traces: list[Trace]) -> AnalysisReport: ...
    def detect_high_error_rate(self, traces) -> list[Issue]: ...
    def detect_high_latency(self, traces) -> list[Issue]: ...
    def detect_token_waste(self, traces) -> list[Issue]: ...
    def detect_low_scores(self, traces) -> list[Issue]: ...
    def detect_repeated_failures(self, traces) -> list[Issue]: ...
    def detect_cost_anomaly(self, traces) -> list[Issue]: ...
```

### 3.4 ProjectScanner（スタック対応）

**責務**: 対象プロジェクトのディレクトリを走査し、language に応じたパターンでファイルを発見する。

```python
class ProjectScanner:
    """対象プロジェクトの構造を分析する。

    language に応じたデフォルトパターンを持ち、
    config で上書き可能。
    """

    # スタック別デフォルトパターン
    LANGUAGE_DEFAULTS: dict[str, LanguagePatterns] = {
        "python": LanguagePatterns(
            prompt_patterns=["prompts/**/*", "**/*prompt*.py", ...],
            config_patterns=["config.*", ".env", "pyproject.toml", ...],
            llm_code_patterns=["**/*agent*.py", "**/*llm*.py", ...],
            test_detection_order=["pytest", "make test"],
        ),
        "nextjs": LanguagePatterns(
            prompt_patterns=["src/**/prompt*", "src/app/api/**/route.ts", ...],
            config_patterns=["next.config.*", ".env.local", ...],
            llm_code_patterns=["src/app/api/**/route.ts", "src/lib/ai/**/*", ...],
            test_detection_order=["pnpm test", "npm test", "vitest run"],
        ),
        # ... ruby, go, etc.
    }

    def __init__(self, language: str = "", custom_patterns: dict | None = None):
        """language のデフォルトを取得し、custom_patterns で上書きする。"""

    def scan(self, project_dir: str) -> ProjectContext:
        """プロジェクトをスキャンしてコンテキストを構築。"""

    def find_prompt_files(self) -> list[FileInfo]: ...
    def find_config_files(self) -> list[FileInfo]: ...
    def find_llm_code_files(self) -> list[FileInfo]: ...  # ★ 新規
    def get_language_hint(self) -> str:
        """Improver に渡す言語ヒント文字列を返す。"""
```

**データモデル追加**:

```python
class LanguagePatterns(BaseModel):
    """スタック別のデフォルトパターン。"""
    prompt_patterns: list[str]
    config_patterns: list[str]
    llm_code_patterns: list[str]
    test_detection_order: list[str]
```

### 3.5 Improver / Applier / Verifier / Reporter / GitManager

Applier / Reporter / GitManager は v1 と同一設計。

**Improver の変更点**: LLM プロンプトに `language` ヒントを含める。
**Verifier の変更点**: `test_detection_order` を language のデフォルトから取得。

### 3.5 Doctor（ヘルスチェック）

v2 の新コンポーネント。

```python
class EnvironmentDoctor:
    """Reflexion の実行環境を診断する。"""

    def check_all(self) -> list[CheckResult]:
        """全チェックを実行して結果リストを返す。"""

    def check_lfcli_installed(self) -> CheckResult: ...
    def check_lfcli_configured(self) -> CheckResult: ...
    def check_langfuse_connection(self) -> CheckResult: ...
    def check_llm_api_key(self) -> CheckResult: ...
    def check_git_available(self) -> CheckResult: ...
```

---

## 4. データモデル

v1 と同一。Trace, Observation, Score, Issue, Improvement すべて同じ Pydantic モデル。

**追加モデル**:

```python
class CheckResult(BaseModel):
    """doctor コマンドのチェック結果。"""
    name: str           # チェック名
    passed: bool        # 合格したか
    message: str        # 結果メッセージ
    detail: str | None  # 詳細（エラー時）
```

---

## 5. テスト戦略

### lf-cli のモック

lf-cli は外部 CLI なので、テストでは subprocess をモックする。

```python
# tests/conftest.py
@pytest.fixture
def mock_lfcli(monkeypatch):
    """lf-cli の subprocess 呼び出しをモックする。"""

    def mock_run(args, **kwargs):
        # args[0] == "lf", args[1] == "traces", etc.
        if "traces" in args and "list" in args:
            return CompletedProcess(
                args=args,
                returncode=0,
                stdout=Path("tests/fixtures/lfcli_output/traces_list.json").read_text(),
                stderr="",
            )
        # ... 他のコマンドも同様
        raise ValueError(f"Unexpected lf-cli command: {args}")

    monkeypatch.setattr("subprocess.run", mock_run)
```

### テストフィクスチャ

`tests/fixtures/lfcli_output/` に lf-cli の実際の出力を保存しておく。
これにより、lf-cli のバージョンアップで出力フォーマットが変わった場合、
フィクスチャを更新するだけでテストが修正箇所を教えてくれる。

---

## 6. エラーハンドリング

v1 の例外クラスに加えて:

```python
class ReflexLfCliError(ReflexError):
    """lf-cli の実行エラー。"""

class ReflexLfCliNotFoundError(ReflexLfCliError):
    """lf-cli がインストールされていない。"""

class ReflexLfCliParseError(ReflexLfCliError):
    """lf-cli の出力を JSON パースできない。"""
```

---

## 7. リグレッション防止機構

### 7.1 データモデル

```python
class WatchlistEntry(BaseModel):
    """修正済み事象のウォッチリスト項目。"""
    id: str                        # UUID
    issue_type: IssueType
    title: str
    detection_condition: dict      # 再発チェック用の条件（閾値等）
    fixed_at: datetime
    related_trace_ids: list[str]
    resolved: bool = False
    consecutive_clear_count: int = 0  # 連続再発なし回数

class MetricsSnapshot(BaseModel):
    """改善前後のメトリクスのスナップショット。"""
    snapshot_id: str
    captured_at: datetime
    period: str
    total_traces: int
    error_rate: float
    avg_latency: float | None
    avg_score: float | None
    avg_cost: float | None
    issue_count: int
```

### 7.2 RegressionService

```python
class RegressionService:
    """リグレッション防止サービス。"""

    def __init__(self, history_dir: str = "reflex-history"): ...

    # ウォッチリスト
    def add_to_watchlist(self, issue: Issue, trace_ids: list[str]) -> WatchlistEntry: ...
    def load_watchlist(self) -> list[WatchlistEntry]: ...
    def check_regressions(self, traces: list[Trace]) -> list[Issue]: ...
    def resolve_entry(self, entry_id: str) -> None: ...

    # スナップショット
    def save_snapshot(self, report: AnalysisReport, traces: list[Trace]) -> MetricsSnapshot: ...
    def load_latest_snapshot(self) -> MetricsSnapshot | None: ...
    def compare_with_snapshot(self, current: MetricsSnapshot, previous: MetricsSnapshot) -> list[str]: ...
```

### 7.3 統合ポイント

- **Analyzer**: `analyze()` の最後に `RegressionService.check_regressions()` を呼ぶ（オプショナル）
- **Applier**: `_save_history()` 内で適用した Issue をウォッチリストに登録
- **Improver**: `_build_prompt()` でウォッチリスト情報をプロンプトに注入
- **CLI**: `analyze`, `improve`, `run` コマンドで RegressionService を初期化・利用
