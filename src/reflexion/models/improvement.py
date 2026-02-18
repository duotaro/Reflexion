"""改善提案関連のデータモデル。"""

from enum import StrEnum

from pydantic import BaseModel


class ImprovementCategory(StrEnum):
    """改善カテゴリ。"""

    PROMPT_TUNING = "prompt_tuning"
    FEW_SHOT = "few_shot"
    GUARDRAIL = "guardrail"
    RAG_IMPROVEMENT = "rag_improvement"
    PARAMETER_TUNING = "parameter_tuning"
    CODE_FIX = "code_fix"


class Risk(StrEnum):
    """改善のリスクレベル。"""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class Improvement(BaseModel):
    """改善提案。"""

    category: ImprovementCategory
    risk: Risk
    title: str
    description: str
    target_file: str | None = None
    diff: str | None = None


class VerificationResult(BaseModel):
    """テスト検証結果。"""

    passed: bool
    command: str
    output: str


class ApplyResult(BaseModel):
    """改善適用結果。"""

    success: bool
    branch: str | None = None
    applied_count: int
    skipped_count: int
    verification: VerificationResult | None = None
    applied_improvements: list[Improvement] = []
