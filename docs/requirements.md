# Reflexion - 要件定義書

> **前提**: このドキュメントを読む前に `docs/vision.md` を必ず読むこと。
> 設計判断はすべて vision.md の思想に基づいている。

---

## 1. プロダクト概要

### 1.1 プロダクト名

**Reflexion**

### 1.2 コンセプト

**lf-cli（Langfuse CLI）の出力を読み取り、LLMアプリのプロンプト・設定・コードを自動改善するCLIツール。**

v1 との違い:
- v1: Langfuse REST API を httpx で直接叩く
- **v2: lf-cli のコマンドを subprocess で実行し、その JSON 出力をパースする**

### 1.3 解決する課題

- LLMアプリの改善サイクルが「人間がダッシュボードを見る → 分析 → 手動修正」と遅い
- 改善知見が属人化し、体系的に蓄積されない
- lf-cli 単体では「データ取得」まで。分析・改善案生成・適用が手動

### 1.4 ターゲットユーザー

- LLMアプリケーションを運用しており、Langfuse でトレースを記録している開発者
- lf-cli をインストール済み、または導入可能な環境
- ターミナルベースの開発ワークフローを好む開発者

### 1.5 前提条件

- **lf-cli がインストール済み**であること（`gem install lf-cli`）
- lf-cli の設定が完了していること（`lf config setup` で Langfuse への接続設定済み）
- 対象プロジェクトが Git 管理されていること
- 改善案生成のための LLM API キー（Anthropic）が利用可能であること

---

## 2. アーキテクチャの核心: lf-cli を「目」として使う

```
┌──────────────────────────────────────────────┐
│              Reflexion CLI (reflex)              │
│                                                │
│  ┌─────────┐  ┌──────────┐  ┌─────────────┐  │
│  │ Fetcher  │→ │ Analyzer │→ │  Improver   │  │
│  │(lf-cli   │  │(統計分析) │  │(LLM改善案)  │  │
│  │ ラッパー) │  │          │  │             │  │
│  └─────────┘  └──────────┘  └─────────────┘  │
│       ↓                            ↓          │
│  lf-cli を    問題を検出     改善案を生成     │
│  subprocess                                    │
│  で実行                                        │
│                                                │
│  ┌─────────┐  ┌──────────┐  ┌─────────────┐  │
│  │ Applier  │→ │ Verifier │→ │  Reporter   │  │
│  │(変更適用) │  │(テスト)   │  │(レポート)   │  │
│  └─────────┘  └──────────┘  └─────────────┘  │
└──────────────────────────────────────────────┘
       │
       ▼
  ┌──────────┐          ┌──────────┐
  │ lf-cli   │ ------→  │ Langfuse │
  │(外部CLI) │          │  API     │
  └──────────┘          └──────────┘
```

**Fetcher は lf-cli を subprocess で呼び出す。Langfuse API を直接叩かない。**

---

## 3. 機能要件

### 3.1 コマンド体系

```
reflex analyze   - lf-cli でトレース取得 → 分析 → レポート出力
reflex improve   - 分析 + 改善提案の生成
reflex apply     - 改善提案の適用（対話的に確認）
reflex run       - analyze → improve → apply の一括実行
reflex history   - 過去の改善履歴の表示
reflex config    - 設定の管理
reflex doctor    - lf-cli のインストール・設定状態を確認
```

### 3.2 データ取得（Fetcher）— lf-cli ラッパー

#### 3.2.1 基本方針

lf-cli のコマンドを subprocess で実行し、JSON 出力をパースして内部モデルに変換する。

```python
# Reflexion がやること
result = subprocess.run(
    ["lf", "traces", "list", "--format", "json", "--limit", "100", "--from", "24h ago"],
    capture_output=True, text=True
)
traces = json.loads(result.stdout)
```

#### 3.2.2 使用する lf-cli コマンド

| Reflexion の目的 | lf-cli コマンド |
|-----------|----------------|
| トレース一覧取得 | `lf traces list --format json --limit N --from "期間"` |
| トレース詳細取得 | `lf traces get TRACE_ID --format json` |
| オブザーベーション取得 | `lf observations list --format json --trace-id TRACE_ID` |
| スコア取得 | `lf scores list --format json` |
| セッション一覧 | `lf sessions list --format json` |

#### 3.2.3 lf-cli プロファイル対応

lf-cli は `--profile` オプションで複数環境を切り替えられる。Reflexion でも透過的にサポートする。

```bash
# Reflexion が内部で実行するコマンド例
lf traces list --profile production --format json --limit 100
```

#### 3.2.4 エラーハンドリング

| 状況 | 対応 |
|------|------|
| lf-cli がインストールされていない | `reflex doctor` を案内するエラーメッセージ |
| lf-cli の設定が未完了 | `lf config setup` の実行を案内 |
| lf-cli コマンドが失敗（非ゼロ終了） | stderr のメッセージを表示、リトライ1回 |
| JSON パースエラー | lf-cli のバージョン不一致を疑い、バージョン確認を案内 |

### 3.3 分析機能（Analyzer）

v1 と同じ問題検出パターンを踏襲する:

| # | パターン | 検出ロジック |
|---|---------|-------------|
| 1 | 高エラー率 | ステータスが ERROR のトレースが全体の 10% 以上 |
| 2 | 高レイテンシ | レイテンシが平均 +2σ を超えるトレース |
| 3 | トークン浪費 | 出力トークンが平均 +2σ を超える |
| 4 | 低ユーザー評価 | スコアが閾値（デフォルト: 3.0）以下 |
| 5 | 反復的失敗 | 同一入力パターンで繰り返し失敗 |
| 6 | コスト異常 | コストが平均 +3σ を超えるトレース |

### 3.4 プロジェクトスキャン（ProjectScanner）— スタック対応

#### 3.4.1 language フィールド

対象プロジェクトの言語/フレームワークを `target.language` で指定する。
ProjectScanner と Improver がこの値を参照し、スタックに適した動作をする。

```yaml
target:
  language: "nextjs"  # python | nextjs | typescript | ruby | go | ...
```

**language の用途**:
1. **ProjectScanner**: language に応じたデフォルトの prompt_patterns / config_patterns を使用
2. **Improver**: LLM へのプロンプトに language を含め、言語/フレームワークに適した改善案を生成させる
3. **Verifier**: test_command 未指定時の自動検出ロジックの優先順位

#### 3.4.2 スタック別デフォルトパターン

`target.prompt_patterns` と `target.config_patterns` が未指定の場合、`target.language` に応じたデフォルトを使用する。明示的に指定された場合はデフォルトを上書きする。

##### Python アプリ（`language: "python"`）

```yaml
# デフォルト prompt_patterns
prompt_patterns:
  - "prompts/**/*"
  - "**/system_prompt*"
  - "**/*.prompt"
  - "**/*prompt*.py"
  - "**/*prompt*.txt"
  - "**/*prompt*.md"

# デフォルト config_patterns
config_patterns:
  - "config.*"
  - ".env"
  - "**/settings.*"
  - "pyproject.toml"

# デフォルト llm_code_patterns（LLM呼び出しコードの検出）
llm_code_patterns:
  - "**/*agent*.py"
  - "**/*llm*.py"
  - "**/*chain*.py"
  - "**/*openai*.py"
  - "**/*anthropic*.py"

# テスト自動検出の優先順位
test_detection_order: ["pytest", "make test"]
```

##### Next.js / TypeScript アプリ（`language: "nextjs"` or `language: "typescript"`）

```yaml
# デフォルト prompt_patterns
prompt_patterns:
  - "src/**/prompt*"
  - "src/**/*prompt*"
  - "src/**/system*.ts"
  - "src/**/system*.tsx"
  - "**/*.prompt"
  - "**/*.prompt.ts"
  - "prompts/**/*"
  - "src/lib/ai/**/*"              # AI関連ユーティリティ
  - "src/app/api/**/route.ts"      # API Route にプロンプトが埋まっているケース

# デフォルト config_patterns
config_patterns:
  - "next.config.*"
  - ".env"
  - ".env.local"
  - "src/lib/config.*"
  - "src/config/**/*"

# デフォルト llm_code_patterns
llm_code_patterns:
  - "src/app/api/**/route.ts"      # App Router API Routes
  - "src/pages/api/**/*.ts"        # Pages Router API Routes
  - "src/lib/ai/**/*"
  - "src/lib/llm/**/*"
  - "**/*agent*.ts"
  - "**/*chain*.ts"
  - "**/*openai*.ts"
  - "**/*anthropic*.ts"

# テスト自動検出の優先順位
test_detection_order: ["pnpm test", "npm test", "yarn test", "vitest run"]
```

##### Ruby アプリ（`language: "ruby"`）

```yaml
prompt_patterns:
  - "prompts/**/*"
  - "app/prompts/**/*"
  - "lib/**/prompt*"
  - "**/*.prompt"

config_patterns:
  - "config/**/*.yml"
  - "config/**/*.yaml"
  - ".env"
  - "config/settings.*"

llm_code_patterns:
  - "app/services/**/*llm*"
  - "app/services/**/*agent*"
  - "lib/**/*llm*"
  - "lib/**/*agent*"

test_detection_order: ["bundle exec rspec", "rake test"]
```

##### Go アプリ（`language: "go"`）

```yaml
prompt_patterns:
  - "prompts/**/*"
  - "**/*prompt*.go"
  - "**/*.prompt"
  - "**/*.prompt.txt"

config_patterns:
  - "config.*"
  - ".env"
  - "**/*config*.go"
  - "**/*config*.yaml"

llm_code_patterns:
  - "**/*agent*.go"
  - "**/*llm*.go"
  - "**/*openai*.go"
  - "**/*anthropic*.go"

test_detection_order: ["go test ./..."]
```

##### 汎用 / 未指定（`language: ""` or 未設定）

language が未指定の場合、全スタック共通のパターンを使用する。検出精度は下がるが、どの言語でも最低限動作する。

```yaml
prompt_patterns:
  - "prompts/**/*"
  - "**/system_prompt*"
  - "**/*.prompt"

config_patterns:
  - "config.*"
  - ".env"
  - "**/settings.*"

llm_code_patterns:
  - "**/*agent*"
  - "**/*llm*"
  - "**/*chain*"

test_detection_order: ["pytest", "npm test", "pnpm test", "make test", "go test ./..."]
```

#### 3.4.3 カスタムパターンの上書き

ユーザーが `prompt_patterns` 等を明示的に指定した場合、デフォルトは完全に置き換わる（マージしない）。これにより、特殊なプロジェクト構成にも対応できる。

```yaml
# 例: 独自の構成を持つプロジェクト
target:
  language: "nextjs"
  prompt_patterns:              # デフォルトを完全に上書き
    - "src/ai/templates/**/*"
    - "src/ai/system.ts"
  config_patterns:              # デフォルトを完全に上書き
    - "src/ai/config.ts"
```

#### 3.4.4 llm_code_patterns（新規追加）

v1 にはなかった設定。LLM 呼び出しコード（API Route、Agent クラス等）の検出パターン。
Improver が「コード修正」カテゴリの改善案を生成する際に、対象ファイルを絞り込むために使用する。

### 3.5 改善提案機能（Improver）

LLM（Claude）に問題とプロジェクトコンテキストを渡し、改善案を生成する。

**Reflexion での変更点**: Improver の LLM プロンプトに `target.language` を含める。これにより、LLM がスタックに適した改善案を生成できる。

例: language が `nextjs` の場合、Improver は以下のような追加コンテキストを LLM に渡す:
```
対象プロジェクトは Next.js（TypeScript）で構築されています。
- API Route は src/app/api/ 配下の route.ts ファイルです
- プロンプトは TypeScript ファイル内の文字列として定義されている可能性があります
- 設定変更は next.config.js や .env.local を対象にしてください
```

改善カテゴリと優先度:

| 優先度 | カテゴリ | リスク |
|--------|---------|-------|
| 1 | プロンプト微調整 | 低 |
| 2 | Few-shot 追加 | 低 |
| 3 | ガードレール強化 | 低 |
| 4 | RAG 検索改善 | 中 |
| 5 | パラメータ調整 | 中 |
| 6 | コード修正 | 高 |

### 3.6 適用機能（Applier）

v1 と同一:
1. Git ブランチを自動作成（`reflex/improve-YYYYMMDD-HHMMSS`）
2. 提案ごとに差分表示 → ユーザー確認
3. 承認された変更を適用
4. テストがあれば自動実行
5. Git commit
6. 改善ログに記録

### 3.6 ヘルスチェック（doctor）

**Reflexion の新コマンド**。lf-cli 依存のため、環境が正しく設定されているか確認する。

```bash
$ reflex doctor

Checking Reflexion environment...

  lf-cli installed:     OK (v0.5.0)
  lf-cli configured:    OK (profile: default)
  Langfuse connection:   OK (https://cloud.langfuse.com)
  LLM API key:          OK (ANTHROPIC_API_KEY set)
  Git available:        OK (v2.43.0)

All checks passed!
```

---

## 4. 設定ファイル（`reflex.config.yaml`）

### 4.1 全体構成

```yaml
# lf-cli 設定（Langfuse 接続は lf-cli に任せる）
lf_cli:
  profile: "default"          # lf-cli のプロファイル名
  command: "lf"               # lf-cli のコマンドパス（デフォルト: lf）

# 分析設定
analysis:
  default_period: "24h"       # デフォルト分析期間
  error_rate_threshold: 0.10  # エラー率の閾値
  latency_sigma: 2.0          # レイテンシ異常の標準偏差倍率
  score_threshold: 3.0        # 低評価の閾値
  min_traces: 10              # 分析に必要な最小トレース数

# 改善対象プロジェクト設定
target:
  project_dir: "."            # 対象プロジェクトのルート
  language: ""                # ★ 対象プロジェクトの言語/FW（後述のプリセット参照）
  prompt_patterns: []         # 未指定なら language のデフォルトを使用
  config_patterns: []         # 未指定なら language のデフォルトを使用
  llm_code_patterns: []       # ★ 新規追加。未指定なら language のデフォルトを使用
  test_command: ""            # テストコマンド（空なら language に基づき自動検出）

# LLM 設定（改善案生成に使用）
llm:
  provider: "anthropic"
  model: "claude-sonnet-4-5-20250929"
  api_key: ""                 # 環境変数 ANTHROPIC_API_KEY を推奨

# 安全設定
safety:
  auto_approve: false
  max_changes_per_run: 5
  require_tests: false
  create_branch: true
```

**注目**:
- `langfuse` セクションがない。Langfuse 接続は lf-cli が管理する
- `target.language` が追加された。スタック別のデフォルトパターンは §3.4.2 を参照

### 4.2 設定例: Python アプリ

```yaml
lf_cli:
  profile: "production"

target:
  project_dir: "/path/to/my-python-agent"
  language: "python"
  # prompt_patterns, config_patterns, llm_code_patterns は
  # language: "python" のデフォルトが自動適用される
  test_command: "pytest tests/"
```

### 4.3 設定例: Vercel + Next.js + Neon + Langfuse アプリ

```yaml
lf_cli:
  profile: "production"

target:
  project_dir: "/path/to/my-nextjs-app"
  language: "nextjs"
  # language: "nextjs" のデフォルトが自動適用されるが、
  # プロジェクト固有のパターンがあれば上書き可能:
  prompt_patterns:
    - "src/lib/ai/prompts/**/*"
    - "src/app/api/chat/route.ts"
  test_command: "pnpm test"

llm:
  provider: "anthropic"
  model: "claude-sonnet-4-5-20250929"
```

### 4.4 設定例: カスタムパターン（特殊構成）

```yaml
target:
  project_dir: "/path/to/my-custom-app"
  language: "typescript"              # ベースは TypeScript
  prompt_patterns:                    # 完全カスタム（デフォルト上書き）
    - "ai/templates/**/*.hbs"
    - "ai/system-prompt.md"
  llm_code_patterns:
    - "src/services/ai-gateway.ts"
  test_command: "vitest run"
```

---

## 5. v1 との差分まとめ

| 項目 | v1 | v2 |
|------|----|----|
| データ取得 | httpx で REST API 直接 | lf-cli を subprocess で実行 |
| Langfuse 認証 | AIA が管理（config に API キー） | lf-cli が管理（Reflexion は profile 名のみ） |
| 依存関係 | httpx | lf-cli（外部 CLI） |
| 新コマンド | なし | `reflex doctor`（環境チェック） |
| スタック対応 | Python 寄りの固定パターン | `target.language` でスタック別デフォルト |
| llm_code_patterns | なし | 新規追加（LLM呼び出しコードの検出） |
| Improver | 言語ヒントなし | language をプロンプトに含めてスタック適応 |
| Analyzer | 同一 | 同一 |
| Applier | 同一 | 同一 |

---

## 6. リグレッション防止機構

### 6.1 概要

改善ループを繰り返すと、過去に修正した問題が再発する「リグレッション」が起こり得る。Phase 6 ではウォッチリストとスコアスナップショットによるリグレッション自動検知を実装する。

### 6.2 ウォッチリスト

- 改善適用時、修正した Issue を `reflex-history/watchlist.json` に登録する
- `reflex analyze` / `reflex run` 実行時にウォッチリストの各項目を再チェックし、再発を検知する
- 再発した Issue には `is_regression=True` を付与し、タイトルに「[リグレッション]」を付加する
- 3回連続で再発なしの場合、エントリを `resolved=True` にする

### 6.3 スコアスナップショット

- 改善適用後、メトリクス（エラー率、平均レイテンシ、平均スコア、平均コスト）を `reflex-history/snapshots/` に保存する
- 次回分析時に前回スナップショットと比較し、劣化を検知する
  - エラー率上昇 → 警告
  - 平均スコア低下 → 警告
  - 平均レイテンシ 20%超上昇 → 警告

### 6.4 プロンプトへの統合

- Improver のプロンプトにウォッチリスト情報を注入し、過去修正との整合性を考慮させる
- リグレッション Issue がある場合はプロンプトに警告を含める

---

## 7. 技術スタック

- **言語**: Python 3.11+
- **パッケージ管理**: uv
- **CLI フレームワーク**: Typer
- **lf-cli 連携**: subprocess（JSON 出力パース）
- **LLM 連携**: Anthropic SDK
- **出力整形**: Rich
- **設定管理**: Pydantic + PyYAML
- **テスト**: pytest
