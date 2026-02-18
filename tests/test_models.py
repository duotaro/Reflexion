"""データモデルのインスタンス化テスト（TDD Red → Green）。"""

from datetime import datetime


class TestTraceModels:
    """Trace, Observation, Score モデルのテスト。"""

    def test_score_creation(self):
        """Scoreモデルが正しく生成されること。"""
        from reflexion.models.trace import Score

        score = Score(
            id="score-1",
            name="quality",
            value=4.5,
            trace_id="trace-1",
        )
        assert score.id == "score-1"
        assert score.name == "quality"
        assert score.value == 4.5
        assert score.trace_id == "trace-1"

    def test_score_optional_fields(self):
        """Scoreのオプションフィールドがデフォルト値を持つこと。"""
        from reflexion.models.trace import Score

        score = Score(
            id="score-1",
            name="quality",
            value=4.0,
            trace_id="trace-1",
        )
        assert score.comment is None

    def test_observation_creation(self):
        """Observationモデルが正しく生成されること。"""
        from reflexion.models.trace import Observation

        obs = Observation(
            id="obs-1",
            trace_id="trace-1",
            name="llm-call",
            type="GENERATION",
        )
        assert obs.id == "obs-1"
        assert obs.trace_id == "trace-1"
        assert obs.name == "llm-call"
        assert obs.type == "GENERATION"

    def test_observation_optional_fields(self):
        """Observationのオプションフィールドがデフォルト値を持つこと。"""
        from reflexion.models.trace import Observation

        obs = Observation(
            id="obs-1",
            trace_id="trace-1",
            name="llm-call",
            type="GENERATION",
        )
        assert obs.start_time is None
        assert obs.end_time is None
        assert obs.input is None
        assert obs.output is None
        assert obs.model is None
        assert obs.usage_input_tokens is None
        assert obs.usage_output_tokens is None
        assert obs.usage_total_tokens is None

    def test_trace_creation(self):
        """Traceモデルが正しく生成されること。"""
        from reflexion.models.trace import Trace

        trace = Trace(
            id="trace-1",
            name="chat-completion",
            status="OK",
        )
        assert trace.id == "trace-1"
        assert trace.name == "chat-completion"
        assert trace.status == "OK"

    def test_trace_optional_fields(self):
        """Traceのオプションフィールドがデフォルト値を持つこと。"""
        from reflexion.models.trace import Trace

        trace = Trace(
            id="trace-1",
            name="chat-completion",
            status="OK",
        )
        assert trace.input is None
        assert trace.output is None
        assert trace.start_time is None
        assert trace.end_time is None
        assert trace.latency is None
        assert trace.total_cost is None
        assert trace.observations == []
        assert trace.scores == []

    def test_trace_with_observations_and_scores(self):
        """Traceにobservationsとscoresを含められること。"""
        from reflexion.models.trace import Observation, Score, Trace

        obs = Observation(
            id="obs-1", trace_id="trace-1", name="llm-call", type="GENERATION"
        )
        score = Score(id="score-1", name="quality", value=4.0, trace_id="trace-1")
        trace = Trace(
            id="trace-1",
            name="chat",
            status="OK",
            observations=[obs],
            scores=[score],
        )
        assert len(trace.observations) == 1
        assert len(trace.scores) == 1
        assert trace.observations[0].id == "obs-1"
        assert trace.scores[0].id == "score-1"

    def test_trace_with_timestamps(self):
        """Traceにタイムスタンプを設定できること。"""
        from reflexion.models.trace import Trace

        now = datetime.now()
        trace = Trace(
            id="trace-1",
            name="chat",
            status="OK",
            start_time=now,
            end_time=now,
        )
        assert trace.start_time == now
        assert trace.end_time == now


class TestIssueModels:
    """Issue, IssueType, Severity モデルのテスト。"""

    def test_issue_type_values(self):
        """IssueTypeのEnum値が正しく定義されていること。"""
        from reflexion.models.issue import IssueType

        assert IssueType.HIGH_ERROR_RATE
        assert IssueType.HIGH_LATENCY
        assert IssueType.TOKEN_WASTE
        assert IssueType.LOW_SCORE
        assert IssueType.REPEATED_FAILURE
        assert IssueType.COST_ANOMALY

    def test_severity_values(self):
        """SeverityのEnum値が正しく定義されていること。"""
        from reflexion.models.issue import Severity

        assert Severity.LOW
        assert Severity.MEDIUM
        assert Severity.HIGH
        assert Severity.CRITICAL

    def test_issue_creation(self):
        """Issueモデルが正しく生成されること。"""
        from reflexion.models.issue import Issue, IssueType, Severity

        issue = Issue(
            type=IssueType.HIGH_ERROR_RATE,
            severity=Severity.HIGH,
            title="高エラー率検出",
            description="ERRORトレースが全体の15%を占めています",
            affected_trace_ids=["trace-1", "trace-2"],
        )
        assert issue.type == IssueType.HIGH_ERROR_RATE
        assert issue.severity == Severity.HIGH
        assert issue.title == "高エラー率検出"
        assert len(issue.affected_trace_ids) == 2

    def test_issue_optional_fields(self):
        """Issueのオプションフィールドがデフォルト値を持つこと。"""
        from reflexion.models.issue import Issue, IssueType, Severity

        issue = Issue(
            type=IssueType.HIGH_LATENCY,
            severity=Severity.MEDIUM,
            title="高レイテンシ",
            description="レイテンシが異常に高い",
        )
        assert issue.affected_trace_ids == []
        assert issue.details is None


class TestImprovementModels:
    """Improvement, ImprovementCategory, Risk モデルのテスト。"""

    def test_improvement_category_values(self):
        """ImprovementCategoryのEnum値が正しく定義されていること。"""
        from reflexion.models.improvement import ImprovementCategory

        assert ImprovementCategory.PROMPT_TUNING
        assert ImprovementCategory.FEW_SHOT
        assert ImprovementCategory.GUARDRAIL
        assert ImprovementCategory.RAG_IMPROVEMENT
        assert ImprovementCategory.PARAMETER_TUNING
        assert ImprovementCategory.CODE_FIX

    def test_risk_values(self):
        """RiskのEnum値が正しく定義されていること。"""
        from reflexion.models.improvement import Risk

        assert Risk.LOW
        assert Risk.MEDIUM
        assert Risk.HIGH

    def test_improvement_creation(self):
        """Improvementモデルが正しく生成されること。"""
        from reflexion.models.improvement import (
            Improvement,
            ImprovementCategory,
            Risk,
        )

        improvement = Improvement(
            category=ImprovementCategory.PROMPT_TUNING,
            risk=Risk.LOW,
            title="システムプロンプトの改善",
            description="出力フォーマットを明確に指定する",
            target_file="prompts/system.md",
            diff="- 旧プロンプト\n+ 新プロンプト",
        )
        assert improvement.category == ImprovementCategory.PROMPT_TUNING
        assert improvement.risk == Risk.LOW
        assert improvement.title == "システムプロンプトの改善"
        assert improvement.target_file == "prompts/system.md"

    def test_improvement_optional_fields(self):
        """Improvementのオプションフィールドがデフォルト値を持つこと。"""
        from reflexion.models.improvement import (
            Improvement,
            ImprovementCategory,
            Risk,
        )

        improvement = Improvement(
            category=ImprovementCategory.CODE_FIX,
            risk=Risk.HIGH,
            title="コード修正",
            description="エラーハンドリングの追加",
        )
        assert improvement.target_file is None
        assert improvement.diff is None


class TestProjectModels:
    """FileInfo, ProjectContext モデルのテスト。"""

    def test_file_info_creation(self):
        """FileInfoモデルが正しく生成されること。"""
        from reflexion.models.project import FileInfo

        file_info = FileInfo(
            path="src/prompts/system.md",
            content="You are a helpful assistant.",
        )
        assert file_info.path == "src/prompts/system.md"
        assert file_info.content == "You are a helpful assistant."

    def test_file_info_optional_content(self):
        """FileInfoのcontentがオプションであること。"""
        from reflexion.models.project import FileInfo

        file_info = FileInfo(path="src/config.yaml")
        assert file_info.content is None

    def test_project_context_creation(self):
        """ProjectContextモデルが正しく生成されること。"""
        from reflexion.models.project import FileInfo, ProjectContext

        prompt_file = FileInfo(path="prompts/system.md", content="prompt content")
        config_file = FileInfo(path="config.yaml")
        llm_code_file = FileInfo(path="src/agent.py")

        ctx = ProjectContext(
            project_dir="/path/to/project",
            language="python",
            prompt_files=[prompt_file],
            config_files=[config_file],
            llm_code_files=[llm_code_file],
        )
        assert ctx.project_dir == "/path/to/project"
        assert ctx.language == "python"
        assert len(ctx.prompt_files) == 1
        assert len(ctx.config_files) == 1
        assert len(ctx.llm_code_files) == 1

    def test_project_context_default_lists(self):
        """ProjectContextのリストフィールドがデフォルトで空リストであること。"""
        from reflexion.models.project import ProjectContext

        ctx = ProjectContext(
            project_dir=".",
            language="",
        )
        assert ctx.prompt_files == []
        assert ctx.config_files == []
        assert ctx.llm_code_files == []


class TestDoctorModels:
    """CheckResult モデルのテスト。"""

    def test_check_result_passed(self):
        """CheckResultが合格の場合のテスト。"""
        from reflexion.models.doctor import CheckResult

        result = CheckResult(
            name="lf-cli installed",
            passed=True,
            message="OK (v0.5.0)",
        )
        assert result.name == "lf-cli installed"
        assert result.passed is True
        assert result.message == "OK (v0.5.0)"
        assert result.detail is None

    def test_check_result_failed(self):
        """CheckResultが不合格の場合のテスト。"""
        from reflexion.models.doctor import CheckResult

        result = CheckResult(
            name="lf-cli installed",
            passed=False,
            message="Not found",
            detail="gem install lf-cli でインストールしてください",
        )
        assert result.passed is False
        assert result.detail is not None
