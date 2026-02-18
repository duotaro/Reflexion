# CLAUDE.md - Reflexion プロジェクト AI指示書

## プロジェクト概要
- **名前**: Reflexion
- **コンセプト**: lf-cli（Langfuse CLI）の出力を読み取り、LLMアプリを自動改善するCLIツール
- **言語**: Python 3.11+
- **パッケージ管理**: uv
- **CLIフレームワーク**: Typer
- **テスト**: pytest

## 最重要: 設計思想

**このプロジェクトの核心思想を絶対に見失わないこと。**

> 「API を叩くのを CLI に任せるのは正しい」
> 「ダッシュボードは仕事のための仕事を作るだけ」

具体的には:
- **Langfuse API を直接叩かない**。データ取得は必ず lf-cli（`lf` コマンド）を subprocess で実行する
- Reflexion は lf-cli の JSON 出力をパースして分析・改善案生成に専念する
- Langfuse の認証情報は Reflexion が管理しない。lf-cli のプロファイルに任せる

迷ったときは `docs/vision.md` を読み直すこと。

## 必須参照ドキュメント

実装作業を行う前に、以下を必ず読んでください（優先順位順）:
1. `docs/implementation-status.md` — 現在の進捗状況（今どこにいるか）
2. `docs/plan.md` — アクションプラン（次に何をすべきか）
3. `docs/architecture.md` — アーキテクチャ設計書（仕様の詳細）
4. `docs/requirements.md` — 要件定義書
5. `docs/vision.md` — 思想とビジョン（迷ったときに立ち返る）
6. `docs/tech.md` — AI開発ベストプラクティス（TDD、プロンプト設計、ドキュメント戦略）

## 開発ルール

### TDD（テスト駆動開発）— 必須

`docs/tech.md` のセクション II に従う。

- **実装前にテストを書く**。テストファイルを先に作成し、「このテストが通るように実装してください」の順序で進める
- 各フェーズの Step X.1 は必ずテスト作成

### コマンド

```bash
# 依存関係インストール
uv sync

# テスト実行
uv run pytest tests/

# 特定テストファイル
uv run pytest tests/test_config.py

# リンター
uv run ruff check src/

# フォーマッター
uv run ruff format src/

# CLI実行
uv run reflex --help
```

### コーディング規約

- 型ヒント必須（Python 3.11+ のビルトイン型を使用: `list[str]`, `dict[str, Any]`, `str | None`）
- データモデルは Pydantic BaseModel
- 非同期は使わない（subprocess は同期呼び出し）
- ファイル先頭にモジュール docstring
- 関数には docstring を記述

### lf-cli 連携の実装ルール

- lf-cli の呼び出しは `subprocess.run()` を使い、`capture_output=True, text=True` で出力を取得
- 出力フォーマットは必ず `--format json` を指定
- lf-cli のバージョンや出力フォーマットが変わる可能性があるため、パース部分は専用の変換関数に分離する
- lf-cli が未インストールの場合のエラーメッセージは `reflex doctor` の実行を案内する

### コミットメッセージ

```
<type>: <subject>

<body>

Co-Authored-By: Claude <noreply@anthropic.com>
```
type: feat / fix / refactor / test / docs / chore

### 完了時の作業

各ステップ完了後:
1. `uv run pytest tests/` が全パスすることを確認
2. `uv run ruff check src/` がエラーなしを確認
3. `docs/implementation-status.md` を更新（ステップを完了マーク、エラーがあればエラーログに記録）

### 禁止事項

- テストなしの実装
- 要件定義書にない機能の追加
- 既存テストを壊す変更
- `.env` ファイルのコミット
- **Langfuse REST API の直接呼び出し（httpx での Langfuse アクセス）**
- lf-cli の出力を仮定したハードコーディング（必ず JSON パースで構造的に処理する）


## Langfuse CLI Guidelines

### CLI Usage
Always use `langfuse-cli` for interacting with Langfuse. 
#### Langfuse CLI Skill

Use the `langfuse` CLI to interact with the Langfuse API from the command line.

##### Install

```sh
#### Run directly
npx langfuse-cli api <resource> <action>
bunx langfuse-cli api <resource> <action>

#### Or install globally
npm i -g langfuse-cli
langfuse api <resource> <action>
```

##### Setup

Set environment variables:

```bash
export LANGFUSE_PUBLIC_KEY=pk-lf-...
export LANGFUSE_SECRET_KEY=sk-lf-...
export LANGFUSE_HOST=https://cloud.langfuse.com  #### optional, this is the default EU region
```

Or pass inline:

```bash
langfuse --public-key pk-lf-... --secret-key sk-lf-... --host https://cloud.langfuse.com api <resource> <action>
```

##### Discovery

```bash
#### List all resources and auth info
langfuse api __schema

#### List actions for a resource
langfuse api <resource> --help

#### Show args/options for a specific action
langfuse api <resource> <action> --help

#### Preview the curl command without executing
langfuse api <resource> <action> --curl
```

##### Common Workflows

###### Traces

```bash
langfuse api traces list --limit 10
langfuse api traces get <trace-id>
```

###### Prompts

```bash
langfuse api prompts list
langfuse api prompts get --name my-prompt
langfuse api prompts create --type text --name my-prompt --prompt "Hello {{name}}"
#### Update a prompt = create a new version with the same name
langfuse api prompts create --type text --name my-prompt --prompt "Hello {{name}}, welcome!"
```

###### Datasets

```bash
langfuse api datasets list
langfuse api dataset-items list --dataset-name my-dataset
```

###### Scores

```bash
langfuse api score-v2s get-scores --limit 20
langfuse api score-v2s get-get-by-id <score-id>
langfuse api score-configs get-public
```

###### Sessions

```bash
langfuse api sessions list --limit 10
langfuse api sessions get <session-id>
```

##### Tips

- Use `--json` for machine-readable JSON output
- Use `--curl` to preview the HTTP request without executing it
- Pagination: use `--limit` and `--page` on list endpoints
- All list commands support filtering — check `<resource> <action> --help` for available options
- Prefer `observations-v2s` over `observations` — the v2 endpoint returns richer data
- Prefer `metrics-v2s` over `metrics` — the v2 endpoint returns richer data
- Prefer `score-v2s` over `scores` — the v1 `scores` resource only supports create/delete; use `score-v2s` for list and get operations

##### Langfuse Documentation

To learn more about Langfuse concepts, search or fetch docs as markdown:

```bash
#### Index of all doc pages
curl -s https://langfuse.com/llms.txt

#### Search docs (only if llms.txt doesn't have what you need — responses are large)
curl -s "https://langfuse.com/api/search-docs?query=How+do+I+trace+LangGraph+agents"

#### Fetch a specific doc page as markdown (use full paths from llms.txt)
curl -s https://langfuse.com/docs/observability/overview.md        #### Tracing & observability
curl -s https://langfuse.com/docs/api-and-data-platform/overview.md  #### API overview
```

### Environment Setup
Ensure LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY are set in the environment.