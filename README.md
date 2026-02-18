# Reflexion

lf-cli（Langfuse CLI）の出力を読み取り、LLM アプリのプロンプト・設定・コードを自動改善する CLI ツール。

## 思想

> 「API を叩くのを CLI に任せるのは正しい」
> 「ダッシュボードは仕事のための仕事を作るだけ」

Langfuse のダッシュボードを人間が見て分析する代わりに、CLI 一発で **分析 → 改善案生成 → 適用** まで自動化します。

Reflexion は Langfuse API を直接叩きません。データ取得はすべて [lf-cli](https://github.com/langfuse/langfuse-cli) に任せ、その JSON 出力をパースして分析・改善に専念します。

## 前提条件

- Python 3.11+
- [uv](https://docs.astral.sh/uv/)
- [lf-cli](https://github.com/langfuse/langfuse-cli)（`gem install lf-cli`）— Langfuse への接続設定済み
- Anthropic API キー（改善案生成に使用）
- Git（改善適用時のブランチ管理に使用）

## インストール

```bash
git clone <this-repo>
cd reflexion
uv sync
```

### どこからでも `reflex` コマンドを使いたい場合

```bash
cd reflexion
uv tool install .
```

これで `reflex` が PATH に入り、どのディレクトリからでも実行できます。

## 使い方

### 想定するワークフロー

```
ローカルでプロンプトを編集
  ↓
データセット検証を回す（結果が Langfuse にトレースとして記録される）
  ↓
reflex analyze → トレースを分析して問題を検出
  ↓
reflex improve → ローカルのプロンプトファイルに改善案を生成
  ↓
再度データセット検証を回す
  ↓
結果が良ければ Langfuse にプロンプトを登録
```

Reflexion はローカルのプロンプトファイルを読み書きします。Langfuse 上のプロンプトを直接変更するのではなく、**ローカルで改善 → 検証 → 良ければ Langfuse に反映** という流れを想定しています。

### 1. セットアップ

対象の LLM アプリのプロジェクトルートで設定ファイルを作ります。

```bash
cd ~/projects/my-llm-app
reflex config init
```

対話的に聞かれるので答えると `reflex.config.yaml` が生成されます。

```yaml
lf_cli:
  profile: "default"       # lf-cli のプロファイル名
  command: "lf"

analysis:
  default_period: "24h"
  error_rate_threshold: 0.10
  score_threshold: 3.0

target:
  project_dir: "."
  language: "python"       # python / nextjs / typescript / ruby / go
  # プロンプトファイルの場所をカスタマイズしたい場合:
  # prompt_patterns:
  #   - "prompts/**/*.md"
  #   - "prompts/**/*.txt"

llm:
  provider: "anthropic"
  model: "claude-sonnet-4-5-20250929"
  # api_key は環境変数 ANTHROPIC_API_KEY を推奨

safety:
  auto_approve: false
  max_changes_per_run: 5
  require_tests: false
  create_branch: true
```

### 2. 環境チェック

```bash
reflex doctor
```

lf-cli のインストール、Langfuse 接続、API キーの設定状態を確認できます。

### 3. 分析する

```bash
# 直近 24 時間のトレースを分析
reflex analyze

# 期間やフィルタを指定
reflex analyze --period 7d --name "chat-agent" --limit 500

# 出力フォーマットを変更
reflex analyze --format json
reflex analyze --format markdown
```

6 つの問題パターンを検出します：

| パターン | 検出条件 |
|---------|---------|
| 高エラー率 | ERROR トレースが全体の 10% 以上 |
| 高レイテンシ | レイテンシが平均 +2σ 超 |
| トークン浪費 | 出力トークンが平均 +2σ 超 |
| 低スコア | ユーザー評価スコアが閾値以下 |
| 反復的失敗 | 同一入力パターンで繰り返しエラー |
| コスト異常 | コストが平均 +3σ 超 |

### 4. 改善案を生成する

```bash
reflex improve
```

分析結果をもとに、Claude がプロジェクトのプロンプトファイルや設定ファイル、LLM コードを読み、具体的な改善案（diff 付き）を提案します。この時点ではファイルは変更されません。

### 5. 改善を適用する

```bash
# 前回の improve で生成された改善案を対話的に適用
reflex apply

# diff だけ確認したい場合
reflex apply --dry-run
```

1 件ずつ diff を表示し、適用するか確認されます。承認した変更だけがファイルに書き込まれ、Git ブランチが作成されてコミットされます。

### 6. 一括実行（最もよく使うコマンド）

```bash
# dry-run: 分析 → 改善案生成まで行うが、ファイルは変更しない
reflex run --dry-run

# 通常実行: 分析 → 改善案生成 → 対話的に適用
reflex run

# 自動承認: 確認なしで適用（CI 向け）
reflex run --auto-approve
```

### 7. 履歴を確認する

```bash
reflex history
reflex history --limit 20 --format json
```

## リグレッション防止

2 回目以降の実行では、自動でリグレッション検知が働きます。

- **ウォッチリスト**: 過去に修正した問題を `reflex-history/watchlist.json` に記録し、再発を検知
- **スナップショット比較**: エラー率・レイテンシ・スコアの推移を `reflex-history/snapshots/` に記録し、劣化を警告
- **プロンプト注入**: 改善案生成時に過去の修正情報を Claude に渡し、整合性を考慮させる

## コマンド一覧

| コマンド | 説明 |
|---------|------|
| `reflex analyze` | トレース取得 → 分析 → レポート出力 |
| `reflex improve` | 分析 + 改善案の生成 |
| `reflex apply` | 改善案の適用（対話的に確認） |
| `reflex run` | analyze → improve → apply の一括実行 |
| `reflex history` | 過去の改善履歴を表示 |
| `reflex config show` | 現在の設定を表示 |
| `reflex config init` | 対話的に設定ファイルを生成 |
| `reflex doctor` | 環境チェック |

## 開発

```bash
uv sync                        # 依存関係インストール
uv run pytest tests/           # テスト実行
uv run ruff check src/         # リンター
uv run ruff format src/        # フォーマッター
```
