import inspect
import json
from pathlib import Path
from uuid import UUID

import pytest
from env.sparklog_fix import env

import mistralai.workflows as workflows
from mistralai.workflows.plugins.mistralai import (
    CanvasResource,
    ChatAssistantWorkflowOutput,
    ResourceOutput,
    TextOutput,
)
from worker.workflows import sparklog_fix
from worker.workflows.sparklog_fix import (
    LlmDiagnosis,
    SparkLogFixInput,
    SparkLogFixWorkflow,
    mask_text,
)


async def _run(data: SparkLogFixInput) -> ChatAssistantWorkflowOutput:
    return ChatAssistantWorkflowOutput.model_validate(
        await SparkLogFixWorkflow().run_with_input(data)
    )


@pytest.mark.asyncio
async def test_run_id_is_generated_when_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    generated_id = UUID("12345678-1234-5678-1234-567812345678")
    monkeypatch.setattr(sparklog_fix.workflows.workflow, "uuid4", lambda: generated_id)
    report_path = tmp_path / "auto-id.md"

    result = await _run(
        SparkLogFixInput(
            inline_logs={"driver.log": "2026-01-01T00:00:00Z INFO Executor: Job finished"},
            use_llm=False,
            report_path=str(report_path),
        )
    )

    expected_run_id = f"run-{generated_id}"
    assert result.structuredContent is not None
    assert result.structuredContent["run_id"] == expected_run_id
    payload = json.loads(report_path.with_suffix(".json").read_text(encoding="utf-8"))
    assert payload["run_id"] == expected_run_id


@pytest.mark.asyncio
async def test_rules_report_and_masking(tmp_path: Path) -> None:
    report_path = tmp_path / "report.md"
    result = await _run(
        SparkLogFixInput(
            run_id="run-1",
            inline_logs={
                "driver.log": (
                    "2026-01-01T00:00:00Z ERROR Executor: java.lang.OutOfMemoryError: Java heap space\n"
                    "2026-01-01T00:00:01Z ERROR Config: password=secret user@example.com"
                )
            },
            use_llm=False,
            report_path=str(report_path),
        )
    )

    assert result.structuredContent is not None
    structured = result.structuredContent
    assert structured["diagnosis"]["severity"] == "critical"
    assert "mémoire" in structured["diagnosis"]["cause"].lower()
    assert structured["diagnosis"]["status"] == "diagnosis_only"
    assert structured["notifications"] == []
    assert structured["report"]["markdown_path"] == str(report_path)
    assert structured["report"]["json_path"] == str(tmp_path / "report.json")
    assert report_path.exists()
    assert isinstance(result.content[0], TextOutput)
    assert "password=<redacted>" in result.content[0].text
    assert "user@example.com" not in result.content[0].text
    assert isinstance(result.content[1], ResourceOutput)
    assert isinstance(result.content[1].resource, CanvasResource)
    assert result.content[1].resource.canvas.content == result.content[0].text
    payload = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert payload["run_id"] == "run-1"


@pytest.mark.asyncio
async def test_logs_directory_generates_dated_status_table(tmp_path: Path) -> None:
    logs_dir = tmp_path / "logs"
    logs_dir.mkdir()
    (logs_dir / "driver.log").write_text(
        "2026-02-03T10:00:00Z ERROR Executor: java.lang.OutOfMemoryError: Java heap space\n",
        encoding="utf-8",
    )
    (logs_dir / "executor.log").write_text(
        "2026-02-03T10:01:00Z INFO Executor: Job finished\n", encoding="utf-8"
    )
    report_path = tmp_path / "directory-report.md"

    result = await _run(
        SparkLogFixInput(
            run_id="directory-run",
            logs_directory=str(logs_dir),
            use_llm=False,
            report_path=str(report_path),
        )
    )

    assert isinstance(result.content[0], TextOutput)
    markdown = result.content[0].text
    assert "| Date | Log | Statut | Cause | Solution |" in markdown
    assert "KO" in markdown
    assert "Okay" in markdown
    assert "2026-02-03T10:00:00Z" in markdown
    assert "2026-02-03T10:01:00Z" in markdown
    assert "spark.executor.memory" in markdown

    payload = json.loads(report_path.with_suffix(".json").read_text(encoding="utf-8"))
    summaries = payload["collection"]["log_summaries"]
    assert len(summaries) == 2
    by_source = {Path(item["source"]).name: item for item in summaries}
    assert by_source["driver.log"]["status"] == "KO"
    assert by_source["driver.log"]["date"] == "2026-02-03T10:00:00Z"
    assert "Mémoire insuffisante" in by_source["driver.log"]["cause"]
    assert "spark.executor.memory" in by_source["driver.log"]["solution"]
    assert by_source["executor.log"]["status"] == "Okay"
    assert by_source["executor.log"]["date"] == "2026-02-03T10:01:00Z"


@pytest.mark.asyncio
async def test_llm_patch_is_only_proposed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_parse(model_class: type[LlmDiagnosis], _request: object) -> LlmDiagnosis:
        return model_class(
            summary="Diagnostic LLM de test.",
            cause="Cause proposée par le modèle.",
            severity="critical",
            confidence="high",
            patch={
                "diff": "--- a/job.py\n+++ b/job.py\n@@ -1 +1 @@\n-old\n+new",
                "impacted_files": ["job.py"],
                "rationale": "Correction proposée.",
                "tests": ["pytest"],
                "risks": ["À valider."],
                "rollback": "git checkout -- job.py",
            },
        )

    monkeypatch.setattr(sparklog_fix, "chat_parse_to_model", fake_parse)
    result = await _run(
        SparkLogFixInput(
            run_id="run-llm",
            inline_logs={"driver.log": "2026-01-01T00:00:00Z ERROR Job failed"},
            use_llm=True,
            report_path=str(tmp_path / "llm.md"),
        )
    )

    assert result.structuredContent is not None
    diagnosis = result.structuredContent["diagnosis"]
    assert diagnosis["analysis_source"] == "llm"
    assert diagnosis["status"] == "awaiting_human_validation"
    assert diagnosis["patch"] is not None
    assert diagnosis["patch"]["impacted_files"] == ["job.py"]
    assert isinstance(result.content[0], TextOutput)
    assert "```diff" in result.content[0].text
    assert "Aucun patch n'a été appliqué" in result.content[0].text


@pytest.mark.asyncio
async def test_missing_log_produces_incomplete_report(tmp_path: Path) -> None:
    result = await _run(
        SparkLogFixInput(
            run_id="run-missing",
            log_paths=[str(tmp_path / "missing.log")],
            use_llm=False,
            report_path=str(tmp_path / "missing.md"),
        )
    )

    assert result.structuredContent is not None
    assert result.structuredContent["diagnosis"]["status"] == "incomplete_analysis"
    assert result.structuredContent["diagnosis"]["errors"]
    assert (tmp_path / "missing.md").exists()


@pytest.mark.asyncio
async def test_notifications_use_internal_webhooks(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, dict]] = []

    def fake_post(url: str, payload: dict) -> int:
        calls.append((url, payload))
        return 202

    monkeypatch.setattr(sparklog_fix, "_post_webhook", fake_post)
    monkeypatch.setattr(env, "sparklog_fix_email_webhook_url", "https://internal.example/email")
    monkeypatch.setattr(env, "sparklog_fix_email_to", "data@example.com")
    monkeypatch.setattr(env, "sparklog_fix_sms_webhook_url", "https://internal.example/sms")
    monkeypatch.setattr(env, "sparklog_fix_sms_to", "+33600000000")

    results = await sparklog_fix.send_notifications(
        "run-notify",
        {"severity": "high", "cause": "Cause de test"},
        {"markdown": "# Rapport", "markdown_path": "reports/run-notify.md"},
        True,
    )

    assert [item["status"] for item in results] == ["sent", "sent"]
    assert [call[0] for call in calls] == [
        "https://internal.example/email",
        "https://internal.example/sms",
    ]
    assert calls[0][1]["to"] == ["data@example.com"]
    assert calls[1][1]["message"].startswith("SparkLog Fix run-notify")


def test_mask_text_redacts_sensitive_values() -> None:
    masked = mask_text("password=secret Bearer abc123 user@example.com")
    assert "secret" not in masked
    assert "abc123" not in masked
    assert "user@example.com" not in masked
    assert "<redacted>" in masked
    assert "<email>" in masked


def test_workflow_entrypoint_needs_no_input() -> None:
    assert list(inspect.signature(SparkLogFixWorkflow.run).parameters) == ["self"]


def test_workflow_is_discovered() -> None:
    discovered = workflows.discover_all_workflows_in_package("worker.workflows")
    assert "SparkLogFixWorkflow" in {cls.__name__ for cls in discovered}
