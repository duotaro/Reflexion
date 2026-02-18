# Reflexion - アクションプラン

> **参照ドキュメント**:
> - `docs/vision.md` — 思想（迷ったらここに戻る）
> - `docs/requirements.md` — 要件定義書
> - `docs/architecture.md` — アーキテクチャ設計書
> - `docs/tech.md` — AI開発ベストプラクティス（TDD、プロンプト設計）

---

## 全体構成

| フェーズ | 内容 | ステップ数 | 依存 |
|----------|------|-----------|------|
| Phase 0 | プロジェクト初期セットアップ | 4 | なし |
| Phase 1 | lf-cli ラッパー + データ取得 | 6 | Phase 0 |
| Phase 2 | トレース分析・問題検出 | 5 | Phase 1 |
| Phase 3 | プロジェクトスキャン + 改善提案生成 | 7 | Phase 2 |
| Phase 4 | 変更適用 + テスト検証 + Git管理 | 6 | Phase 3 |
| Phase 5 | 統合テスト + 仕上げ | 4 | Phase 4 |
| Phase 6 | リグレッション防止機構 | 5 | Phase 5 |

**合計**: 37ステップ

---

## Phase 0: プロジェクト初期セットアップ

### Step 0.1: pyproject.toml + ディレクトリ構成

- `pyproject.toml` 作成（uv, dependencies, CLI entrypoint）
- `docs/architecture.md` のディレクトリ構成に従い、空モジュール作成
- `.gitignore` 作成
- `tests/conftest.py` セットアップ
- **注意**: httpx は依存関係に含めない（Langfuse API 直接アクセスは禁止）

### Step 0.2: テスト環境 + モデルテスト作成（TDD）

- `tests/test_models.py` — モデルのインスタンス化テスト（**実装前に書く**）
  - Trace, Observation, Score の生成テスト
  - Issue, IssueType, Severity の生成テスト
  - Improvement, ImprovementCategory, Risk の生成テスト
  - FileInfo, ProjectContext の生成テスト
  - CheckResult の生成テスト
- この時点ではテストは**失敗する**（Red）

### Step 0.3: Pydantic データモデル定義

- `src/reflexion/models/trace.py` — Trace, Observation, Score
- `src/reflexion/models/issue.py` — Issue, IssueType, Severity
- `src/reflexion/models/improvement.py` — Improvement, ImprovementCategory, Risk
- `src/reflexion/models/project.py` — FileInfo, ProjectContext
- `src/reflexion/models/doctor.py` — CheckResult
- Enum 類の定義
- テスト: `uv run pytest tests/test_models.py` が通ること（Green）

### Step 0.4: CLI スケルトン

- `src/reflexion/cli.py` — Typer app + 全コマンドのスタブ（analyze, improve, apply, run, history, config, doctor）
- `reflex --help` で全コマンド一覧が表示される
- `uv run pytest && uv run ruff check src/` が通る

**完了条件**: `uv run reflex --help` 表示、`uv run pytest` 全パス

---

## Phase 1: lf-cli ラッパー + データ取得 ★ v2 の核心フェーズ

### Step 1.1: テスト作成（TDD）

- `tests/test_lfcli.py` — LfCliRunner のテスト
  - `lf` コマンドの subprocess 実行（subprocess.run をモック）
  - `--format json` が常に付与されること
  - `--profile` がオプションで付与されること
  - 非ゼロ終了コードで LfCliError が raise されること
  - JSON パースエラーで LfCliParseError が raise されること
  - `check_installation()` が True/False を返すこと
  - 各コマンドメソッド（traces_list, traces_get, observations_list, scores_list）
- `tests/test_fetcher.py` — Fetcher のテスト
  - lf-cli 出力 JSON → 内部モデル変換
  - 欠損フィールドのハンドリング
  - observations/scores の紐付け
- `tests/test_config.py` — 設定読み込みのテスト
  - YAML 読み込み、環境変数フォールバック、デフォルト値
  - lf_cli セクションの読み込み（profile, command）
- `tests/fixtures/lfcli_output/` — lf-cli の出力モックデータ作成
  - `traces_list.json`, `trace_detail.json`, `observations_list.json`, `scores_list.json`

### Step 1.2: 設定管理の実装

- `src/reflexion/services/config.py` — Pydantic BaseModel + YAML + 環境変数
- **v1 との違い**: `langfuse` セクションなし、代わりに `lf_cli` セクション（profile, command）
- テスト: `uv run pytest tests/test_config.py`

### Step 1.3: LfCliRunner の実装 ★

- `src/reflexion/services/lfcli.py` — subprocess 実行、JSON パース、エラーハンドリング
- **これが v2 の最重要コンポーネント**
- テスト: `uv run pytest tests/test_lfcli.py`

### Step 1.4: Fetcher の実装

- `src/reflexion/core/fetcher.py` — LfCliRunner の出力 → 内部モデル変換
- テスト: `uv run pytest tests/test_fetcher.py`

### Step 1.5: CLI コマンド（config, doctor）

- `reflex config show` — 設定表示
- `reflex config init` — 対話的設定ファイル生成
- `reflex doctor` — lf-cli インストール、設定、接続、LLM APIキー、Git のチェック

### Step 1.6: Phase 1 全テスト確認

- `uv run pytest tests/` 全パス
- `uv run ruff check src/` エラーなし
- `docs/implementation-status.md` 更新

**完了条件**: 全テストパス、`reflex doctor` / `reflex config show` 動作

---

## Phase 2: トレース分析・問題検出

Analyzer は `list[Trace]` を受け取るので、Fetcher の実装に依存しない。

### Step 2.1: テスト作成（TDD）

- `tests/test_analyzer.py` — TraceAnalyzer の 6 つの検出パターンのテスト（**実装前に書く**）
  - `detect_high_error_rate`: ERROR トレースが全体の 10% 以上で Issue を返す
  - `detect_high_latency`: レイテンシが平均 +2σ 超のトレースを検出
  - `detect_token_waste`: 出力トークンが平均 +2σ 超のトレースを検出
  - `detect_low_scores`: スコアが閾値（デフォルト 3.0）以下を検出
  - `detect_repeated_failures`: 同一入力パターンでの繰り返し失敗を検出
  - `detect_cost_anomaly`: コストが平均 +3σ 超のトレースを検出
  - `analyze`: 全検出パターンを統合し AnalysisReport を返す
  - エッジケース: トレースが空、全トレース正常、閾値ちょうど
- `tests/test_reporter.py` — レポート出力のテスト（**実装前に書く**）
  - Rich テーブル出力（ターミナル向け）
  - Markdown 出力（ファイル保存向け）
  - JSON 出力（パイプライン連携向け）
  - Issue なしの場合のメッセージ
- この時点ではテストは**失敗する**（Red）

### Step 2.2: Analyzer の実装

- **参照**: `docs/architecture.md` §3.3、`docs/requirements.md` §3.3
- **ファイル**: `src/reflexion/core/analyzer.py`
- **実装内容**:
  - `TraceAnalyzer` クラス — 閾値は config から受け取る
  - `analyze(traces: list[Trace]) -> AnalysisReport` — 全検出メソッドを実行して統合
  - 6 つの検出メソッド（`detect_high_error_rate`, `detect_high_latency`, `detect_token_waste`, `detect_low_scores`, `detect_repeated_failures`, `detect_cost_anomaly`）
  - 各メソッドは `list[Issue]` を返す（Issue モデルは Step 0.3 で定義済み）
  - AnalysisReport モデル（必要なら `src/reflexion/models/` に追加）
- **確認**: `uv run pytest tests/test_analyzer.py`（Green）

### Step 2.3: Reporter の実装

- **参照**: `docs/architecture.md` §3.5
- **ファイル**: `src/reflexion/core/reporter.py`
- **実装内容**:
  - `ReportFormat` enum: `RICH`, `MARKDOWN`, `JSON`
  - `Reporter` クラス
  - `report(analysis: AnalysisReport, format: ReportFormat)` — 出力先に応じたフォーマットでレポート生成
  - Rich テーブル: Issue の一覧（Severity、パターン名、対象トレース数、詳細）
  - Markdown: ファイル保存用のレポート
  - JSON: 他ツール連携用の構造化出力
- **確認**: `uv run pytest tests/test_reporter.py`（Green）

### Step 2.4: CLI コマンド（analyze）

- **ファイル**: `src/reflexion/cli.py` の `analyze` コマンドを実装
- **実装内容**:
  - `reflex analyze` — Fetcher でトレース取得 → Analyzer で分析 → Reporter で出力
  - オプション: `--period`（分析期間、デフォルト 24h）、`--name`（トレース名フィルタ）、`--limit`（取得件数）、`--format`（rich/markdown/json）
  - 正常系: Issue が見つかったらレポート出力
  - 異常系: lf-cli エラー時のメッセージ、トレース不足（min_traces 未満）時の警告
- **確認**: `reflex analyze --help` が表示される、モックテストで動作確認

### Step 2.5: Phase 2 全テスト確認

- `uv run pytest tests/` 全パス
- `uv run ruff check src/` エラーなし
- `docs/implementation-status.md` 更新

**完了条件**: 全テストパス、`reflex analyze --help` 動作

---

## Phase 3: プロジェクトスキャン + 改善提案生成

### Step 3.1: テスト作成（TDD）

- `tests/test_project_scanner.py` — ProjectScanner のテスト（**実装前に書く**）
  - `LANGUAGE_DEFAULTS` に python, nextjs, typescript, ruby, go, 汎用が定義されていること
  - `language="python"` 指定時にデフォルトの prompt_patterns / config_patterns / llm_code_patterns が使われること
  - `custom_patterns` 指定時にデフォルトが完全に上書きされること（マージしない）
  - `scan(project_dir)` が ProjectContext を返すこと
  - `find_prompt_files()`, `find_config_files()`, `find_llm_code_files()` が FileInfo のリストを返すこと
  - `get_language_hint()` が言語ヒント文字列を返すこと
  - language 未指定時に汎用パターンが使われること
  - `tests/fixtures/sample_project/` にテスト用のディレクトリ構造を作成
- `tests/test_llm_client.py` — LLM クライアントのテスト（**実装前に書く**）
  - Anthropic SDK の呼び出しをモック
  - API キー未設定時のエラーハンドリング
  - レスポンスのパース（テキスト → 構造化データ）
  - リトライ / レート制限の扱い
- `tests/test_improver.py` — Improver のテスト（**実装前に書く**）
  - Issue リストと ProjectContext から改善案（Improvement）を生成すること
  - 改善カテゴリ（プロンプト微調整、Few-shot 追加、ガードレール強化、RAG 検索改善、パラメータ調整、コード修正）の分類
  - language ヒントが LLM プロンプトに含まれること
  - 改善案の Risk レベルが適切に設定されること
- この時点ではテストは**失敗する**（Red）

### Step 3.2: Project Scanner の実装

- **参照**: `docs/architecture.md` §3.4、`docs/requirements.md` §3.4
- **ファイル**: `src/reflexion/services/project_scanner.py`
- **実装内容**:
  - `LanguagePatterns` モデル（`src/reflexion/models/project.py` に追加）
  - `ProjectScanner` クラス
  - `LANGUAGE_DEFAULTS: dict[str, LanguagePatterns]` — python, nextjs, typescript, ruby, go, 汎用の 6 パターン（`docs/requirements.md` §3.4.2 の定義をそのまま使用）
  - `__init__(language, custom_patterns)` — language のデフォルト取得、custom_patterns で上書き
  - `scan(project_dir) -> ProjectContext` — glob でファイル検出、ProjectContext 構築
  - `find_prompt_files()`, `find_config_files()`, `find_llm_code_files()` — パターンに基づくファイル検出
  - `get_language_hint() -> str` — Improver 向けの言語ヒント文字列生成
- **確認**: `uv run pytest tests/test_project_scanner.py`（Green）

### Step 3.3: LLM クライアントの実装

- **参照**: `docs/architecture.md` §3.5、`docs/requirements.md` §6
- **ファイル**: `src/reflexion/services/llm_client.py`
- **実装内容**:
  - `LlmClient` クラス — Anthropic SDK のラッパー
  - `__init__(model, api_key)` — config から設定を受け取る
  - `generate(prompt: str, system: str | None) -> str` — テキスト生成
  - `generate_structured(prompt: str, system: str | None, response_model: type) -> BaseModel` — 構造化レスポンス
  - API キー未設定時に明確なエラーメッセージ
  - API エラー時のリトライ（1 回）
- **確認**: `uv run pytest tests/test_llm_client.py`（Green）

### Step 3.4: プロンプトテンプレート作成

- **参照**: `docs/architecture.md` §2 ディレクトリ構成、`docs/requirements.md` §3.5
- **ファイル**:
  - `src/reflexion/prompts/analyze_issues.md` — Issue 分析プロンプト
  - `src/reflexion/prompts/generate_improvement.md` — 改善案生成プロンプト（language ヒント含む）
  - `src/reflexion/prompts/verify_change.md` — 変更検証プロンプト
- **実装内容**:
  - プロンプトテンプレートは Jinja2 等は使わず、Python の `str.format()` または f-string でプレースホルダを埋める
  - generate_improvement.md には language に応じた追加コンテキストのプレースホルダ（`docs/requirements.md` §3.5 の例を参照）
  - 改善カテゴリ 6 種（プロンプト微調整 / Few-shot 追加 / ガードレール強化 / RAG 検索改善 / パラメータ調整 / コード修正）と優先度・リスクの指示を含める

### Step 3.5: Improver の実装

- **参照**: `docs/architecture.md` §3.5、`docs/requirements.md` §3.5
- **ファイル**: `src/reflexion/core/improver.py`
- **実装内容**:
  - `Improver` クラス
  - `__init__(llm_client: LlmClient, scanner: ProjectScanner)` — LLM とプロジェクトスキャナを注入
  - `generate_improvements(issues: list[Issue], context: ProjectContext) -> list[Improvement]`
  - プロンプト組み立て: Issue + ProjectContext + language ヒント → LLM に送信 → Improvement リスト
  - 改善案は Improvement モデル（Step 0.3 で定義済み）で返す
  - カテゴリとリスクレベルの分類
- **確認**: `uv run pytest tests/test_improver.py`（Green）

### Step 3.6: CLI コマンド（improve）

- **ファイル**: `src/reflexion/cli.py` の `improve` コマンドを実装
- **実装内容**:
  - `reflex improve` — analyze パイプライン + ProjectScanner + Improver
  - オプション: `--period`, `--name`, `--limit`（analyze と共通）、`--language`（スタック指定、config の target.language をオーバーライド）
  - 出力: 改善案リスト（カテゴリ、リスク、対象ファイル、具体的な変更内容）
  - Issue がない場合のメッセージ
- **確認**: `reflex improve --help` が表示される

### Step 3.7: Phase 3 全テスト確認

- `uv run pytest tests/` 全パス
- `uv run ruff check src/` エラーなし
- `docs/implementation-status.md` 更新

**完了条件**: 全テストパス、`reflex improve --help` 動作

---

## Phase 4: 変更適用 + テスト検証 + Git管理

### Step 4.1: テスト作成（TDD）

- `tests/test_git_manager.py` — GitManager のテスト（**実装前に書く**）
  - ブランチ作成（`reflex/improve-YYYYMMDD-HHMMSS` 形式）
  - ファイル変更の Git add + commit
  - 既存ブランチがある場合のハンドリング
  - Git が利用不可の場合のエラー
  - subprocess.run をモック
- `tests/test_verifier.py` — Verifier のテスト（**実装前に書く**）
  - test_command が指定されている場合の実行と結果判定
  - test_command 未指定時の test_detection_order による自動検出
  - テスト成功 / 失敗時の VerificationResult
  - テストコマンドが見つからない場合のスキップ
- `tests/test_applier.py` — Applier のテスト（**実装前に書く**）
  - Improvement の diff 生成
  - ファイルへの変更適用
  - 複数ファイルへの変更の順序適用
  - dry-run モード（変更を適用せず diff だけ表示）
  - safety.max_changes_per_run の制限
- この時点ではテストは**失敗する**（Red）

### Step 4.2: Git Manager の実装

- **参照**: `docs/architecture.md` §3.5、`docs/requirements.md` §3.6
- **ファイル**: `src/reflexion/services/git_manager.py`
- **実装内容**:
  - `GitManager` クラス
  - `create_branch(prefix: str) -> str` — `reflex/improve-YYYYMMDD-HHMMSS` 形式でブランチ作成
  - `commit(message: str, files: list[str])` — 変更ファイルを add + commit
  - `is_available() -> bool` — Git がインストールされ、リポジトリ内にいるか確認
  - `has_uncommitted_changes() -> bool` — 未コミット変更の確認
  - すべて subprocess.run で Git コマンドを実行
- **確認**: `uv run pytest tests/test_git_manager.py`（Green）

### Step 4.3: Verifier の実装

- **参照**: `docs/architecture.md` §3.5、`docs/requirements.md` §3.6
- **ファイル**: `src/reflexion/core/verifier.py`
- **実装内容**:
  - `Verifier` クラス
  - `__init__(test_command: str | None, language: str)` — test_command 未指定時は language の test_detection_order から自動検出
  - `verify() -> VerificationResult` — テストコマンド実行、成功/失敗を判定
  - `detect_test_command(project_dir: str) -> str | None` — language の test_detection_order 順にコマンド存在を確認
  - VerificationResult モデル（passed: bool, output: str, command: str）
- **確認**: `uv run pytest tests/test_verifier.py`（Green）

### Step 4.4: Applier の実装

- **参照**: `docs/architecture.md` §3.5、`docs/requirements.md` §3.6
- **ファイル**: `src/reflexion/core/applier.py`
- **実装内容**:
  - `Applier` クラス
  - `__init__(git: GitManager, verifier: Verifier, config: SafetyConfig)`
  - `apply(improvements: list[Improvement], dry_run: bool) -> ApplyResult`
    1. safety.create_branch が True ならブランチ作成
    2. 各 Improvement について diff 表示 → ユーザー確認（auto_approve でなければ）
    3. 承認された変更をファイルに書き込み
    4. safety.require_tests が True ならテスト実行
    5. Git commit
    6. 改善ログに記録（`reflex-history/` に保存）
  - `max_changes_per_run` 超過時の打ち切り
  - dry-run モード: 変更を適用せず、diff のみ表示
- **確認**: `uv run pytest tests/test_applier.py`（Green）

### Step 4.5: CLI コマンド（apply, run, history）

- **ファイル**: `src/reflexion/cli.py` の `apply`, `run`, `history` コマンドを実装
- **実装内容**:
  - `reflex apply` — 保存済みの改善案を適用（対話的確認）
    - オプション: `--dry-run`（diff のみ表示）、`--auto-approve`（確認スキップ）
  - `reflex run` — analyze → improve → apply の一括実行パイプライン
    - オプション: `--period`, `--name`, `--limit`, `--language`, `--dry-run`, `--auto-approve`
    - dry-run モード: 全パイプラインを実行するが変更は適用しない
  - `reflex history` — `reflex-history/` の過去の改善ログを表示
    - オプション: `--limit`（表示件数）、`--format`（rich/json）
- **確認**: `reflex apply --help`, `reflex run --help`, `reflex history --help` が表示される

### Step 4.6: Phase 4 全テスト確認

- `uv run pytest tests/` 全パス
- `uv run ruff check src/` エラーなし
- `docs/implementation-status.md` 更新

**完了条件**: 全テストパス、`reflex run --dry-run` が e2e で動作

---

## Phase 5: 統合テスト + 仕上げ

### Step 5.1: 統合テスト

- **ファイル**: `tests/test_integration.py`
- **実装内容**:
  - e2e パイプラインテスト（lf-cli を subprocess モックで差し替え）
  - `reflex run --dry-run` の全パイプライン通しテスト（Fetcher → Analyzer → Improver → Applier）
  - エッジケーステスト:
    - lf-cli 未インストール → `reflex doctor` を案内するエラーメッセージ
    - トレースなし（空のレスポンス） → 「トレースが見つかりません」メッセージ
    - 問題なし（全トレース正常） → 「問題は検出されませんでした」メッセージ
    - 空プロジェクト（prompt_files なし） → 警告付きで続行
    - LLM API キー未設定 → 明確なエラーメッセージ
- **確認**: `uv run pytest tests/test_integration.py`

### Step 5.2: エラーハンドリング強化

- **参照**: `docs/architecture.md` §6
- **ファイル**: `src/reflexion/exceptions.py`（新規、またはモジュール内に定義済みなら統合）
- **実装内容**:
  - 例外階層の整理:
    - `ReflexError`（基底）
    - `ReflexLfCliError` → `ReflexLfCliNotFoundError`, `ReflexLfCliParseError`
    - `ReflexConfigError`
    - `ReflexLlmError`
  - 全 CLI コマンドで例外を catch し、ユーザーフレンドリーなメッセージを表示
  - `--verbose` 時のみスタックトレースを表示
- **確認**: `uv run pytest tests/` 全パス（既存テストが壊れないこと）

### Step 5.3: CLI の UX 改善

- **ファイル**: `src/reflexion/cli.py` + 各コマンドの出力部分
- **実装内容**:
  - `--verbose` グローバルオプション（全コマンド共通）
  - Rich Progress バー: Fetcher のデータ取得中、Analyzer の分析中、Improver の生成中に進捗表示
  - Rich Panel / Table: レポート出力の見た目改善
- **確認**: `reflex run --dry-run` でプログレス表示を目視確認

### Step 5.4: README.md + ドキュメント最終更新

- **実装内容**:
  - `README.md` 更新: インストール方法、前提条件（lf-cli）、クイックスタート、コマンド一覧、設定ファイル例
  - `docs/implementation-status.md` 最終更新: 全 Phase を完了マーク
- **確認**: README の手順に従って新規セットアップできること

**完了条件**: 全テストパス、README 完成

---

## Phase 6: リグレッション防止機構

> **詳細設計**: `docs/future-regression-prevention.md` を参照
> **背景**: 改善ループの繰り返しで、過去に修正した事象が再発するリグレッションを防止する

### Step 6.1: リグレッション防止の設計

- `docs/requirements.md` と `docs/architecture.md` にリグレッション防止の要件・設計を追記
- `reflex-history/` のデータモデル拡張設計（ウォッチリスト、スナップショット）
- 分析プロンプトへの過去修正コンテキスト注入方式の設計

### Step 6.2: 修正済み事象ウォッチリスト実装

- テスト作成（TDD）
- `reflex-history/watchlist.json` の読み書き
- `reflex analyze` 時にウォッチリストの事象を再チェック
- 再発検出時に Issue に "regression" フラグを付与

### Step 6.3: スコアスナップショット比較実装

- テスト作成（TDD）
- 改善適用前後のメトリクスをスナップショット保存
- 次回分析時に前回スナップショットと比較し劣化を検知

### Step 6.4: 分析プロンプトへの過去修正コンテキスト統合

- `analyze_issues.md` / `generate_improvement.md` にウォッチリスト情報を注入
- 「この事象は過去に修正済み。以前の修正との整合性を考慮せよ」等の指示を追加
- 改善案生成時にリグレッションリスクを明示

### Step 6.5: Phase 6 全テスト確認

- `uv run pytest tests/` 全パス
- `uv run ruff check src/` エラーなし
- `docs/implementation-status.md` 更新

**完了条件**: 全テストパス、リグレッション検知が動作
