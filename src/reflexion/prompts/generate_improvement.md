# 改善案生成プロンプト

あなたは LLM アプリケーションの改善アドバイザーです。
以下の問題分析結果とプロジェクトコンテキストに基づき、具体的な改善案を JSON 配列として生成してください。

## 検出された問題

{issues}

## プロジェクト情報

{language_hint}

## プロジェクトファイル

### プロンプトファイル
{prompt_files}

### 設定ファイル
{config_files}

### LLM コードファイル
{llm_code_files}

## 改善カテゴリ（優先度順）

| 優先度 | カテゴリ | 値 | リスク |
|--------|---------|-----|-------|
| 1 | プロンプト微調整 | prompt_tuning | low |
| 2 | Few-shot 追加 | few_shot | low |
| 3 | ガードレール強化 | guardrail | low |
| 4 | RAG 検索改善 | rag_improvement | medium |
| 5 | パラメータ調整 | parameter_tuning | medium |
| 6 | コード修正 | code_fix | high |

## 出力形式

以下の JSON 配列形式で出力してください。他のテキストは含めないでください。

```json
[
  {{
    "category": "<カテゴリ値>",
    "risk": "<low|medium|high>",
    "title": "<改善タイトル>",
    "description": "<改善の詳細説明>",
    "target_file": "<対象ファイルパス or null>",
    "diff": "<変更差分 or null>"
  }}
]
```

{watchlist_context}

## ルール

- 優先度の高いカテゴリ（prompt_tuning, few_shot）を優先して提案する
- リスクレベルはカテゴリのデフォルトに従うが、変更の影響範囲に応じて調整可能
- target_file はプロジェクト内のファイルパスを指定（存在するファイルのみ）
- diff がある場合は unified diff 形式で記述
- 1つの問題に対して複数の改善案を出してもよい
