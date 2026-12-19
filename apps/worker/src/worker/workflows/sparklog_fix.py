"""SparkLog Fix: PySpark log diagnosis, patch proposal and reporting."""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Literal

import mistralai.workflows as workflows
from mistralai.workflows.plugins.mistralai import (
    CanvasPayload,
    CanvasResource,
    ChatAssistantWorkflowOutput,
    ChatCompletionRequest,
    ResourceOutput,
    TextOutput,
    UserMessage,
    chat_parse_to_model,
)
from pydantic import BaseModel, Field, model_validator

Severity = Literal["critical", "high", "medium", "low"]
Confidence = Literal["low", "medium", "high"]

_MAX_SOURCE_CHARS = 100_000
_MAX_RECORDS = 500
_MAX_REPO_FILES = 5
_MAX_REPO_FILE_CHARS = 20_000
_MAX_PROMPT_CHARS = 60_000


class SparkLogFixInput(BaseModel):
    """Input accepted by the SparkLog Fix workflow."""

    run_id: str = Field(min_length=1, max_length=128)
    log_paths: list[str] = Field(default_factory=list)
    inline_logs: dict[str, str] = Field(default_factory=dict)
    repository_path: str | None = None
    report_path: str | None = None
    use_llm: bool = True
    model: str | None = None
    notify: bool = False

    @model_validator(mode="after")
    def _has_log_source(self) -> SparkLogFixInput:
        if not self.log_paths and not self.inline_logs:
            raise ValueError("Provide at least one log path or inline log")
        return self


class Evidence(BaseModel):
    source: str
    line: int
    timestamp: str | None = None
    message: str


class PatchProposal(BaseModel):
    diff: str
    impacted_files: list[str] = Field(default_factory=list)
    rationale: str
    tests: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    rollback: str | None = None


class LlmDiagnosis(BaseModel):
    """Structured response requested from the LLM."""

    summary: str
    cause: str
    severity: Severity = "high"
    confidence: Confidence = "low"
    patch: PatchProposal | None = None


class Diagnosis(BaseModel):
    summary: str
    cause: str
    severity: Severity = "high"
    confidence: Confidence = "low"
    evidence: list[Evidence] = Field(default_factory=list)
    patch: PatchProposal | None = None
    status: str = "diagnosis_only"
    analysis_source: str = "rules"
    errors: list[str] = Field(default_factory=list)


class ReportArtifact(BaseModel):
    markdown_path: str
    json_path: str
    markdown: str


class NotificationResult(BaseModel):
    channel: str
    status: str
    detail: str


class SparkLogFixOutput(BaseModel):
    run_id: str
    diagnosis: Diagnosis
    report: ReportArtifact
    notifications: list[NotificationResult] = Field(default_factory=list)


_TIMESTAMP_RE = re.compile(
    r"(?P<timestamp>"
    r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?(?:Z|[+-]\d{2}:?\d{2})?"
    r"|\d{2}/\d{2}/\d{2}\s+\d{2}:\d{2}:\d{2}"
    r")"
)
_LEVEL_RE = re.compile(r"\b(INFO|WARN|WARNING|ERROR|CRITICAL|DEBUG|TRACE)\b", re.IGNORECASE)
_ID_RE = re.compile(
    r"\b(appId|jobId|stageId|taskId|executorId)\s*[:=]\s*([A-Za-z0-9_.-]+)",
    re.IGNORECASE,
)
_BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")
_SECRET_RE = re.compile(
    r"(?i)\b(api[_-]?key|access[_-]?token|auth[_-]?token|password|passwd|secret|authorization|credential)"
    r"(\s*[:=]\s*)(\"[^\"]*\"|'[^']*'|[^\s,;]+)"
)
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PY_FILE_RE = re.compile(r"[A-Za-z0-9_./-]+\.py")

_RULES: list[tuple[str, str, Severity, Confidence]] = [
    (
        r"OutOfMemoryError|Java heap space|GC overhead limit|Executor.*OOM",
        "Mémoire insuffisante sur un executor Spark (OOM).",
        "critical",
        "high",
    ),
    (
        r"FileNotFoundException|No such file or directory|Path .* does not exist",
        "Fichier ou chemin d'entrée manquant ou inaccessible.",
        "high",
        "high",
    ),
    (
        r"ModuleNotFoundError|ImportError|No module named",
        "Dépendance Python manquante ou incompatibilité d'environnement.",
        "high",
        "high",
    ),
    (
        r"AnalysisException|Schema|schema|Column .* not found|Unresolved attribute",
        "Erreur de schéma ou de colonne dans le traitement PySpark.",
        "high",
        "medium",
    ),
    (
        r"PythonWorker|Python worker|Broken pipe|EOFError",
        "Erreur du worker Python PySpark.",
        "high",
        "medium",
    ),
    (
        r"ConnectException|Connection timed out|SocketTimeoutException|Network is unreachable",
        "Problème de connectivité réseau entre les nœuds Spark.",
        "high",
        "medium",
    ),
    (
        r"skew|straggler|Task .* (took|running).*(minutes|hours)",
        "Déséquilibre probable des tasks ou task lente.",
        "medium",
        "low",
    ),
    (
        r"TaskSetManager.*failed|Task .* failed|Job .* failed",
        "Échec d'une task ou d'un job Spark ; cause à préciser.",
        "high",
        "low",
    ),
]


def mask_text(text: str) -> str:
    """Redact credentials, bearer tokens and email addresses from log or source text."""

    text = _BEARER_RE.sub("Bearer <redacted>", text)
    text = _SECRET_RE.sub(lambda match: f"{match.group(1)}{match.group(2)}<redacted>", text)
    return _EMAIL_RE.sub("<email>", text)


def _parse_record(source: str, line_number: int, line: str) -> dict:
    timestamp = _TIMESTAMP_RE.search(line)
    level = _LEVEL_RE.search(line)
    record = {
        "source": source,
        "line": line_number,
        "timestamp": timestamp.group("timestamp") if timestamp else None,
        "level": level.group(1).upper() if level else "INFO",
        "message": mask_text(line),
    }
    for identifier in _ID_RE.finditer(line):
        record[identifier.group(1)] = identifier.group(2)
    return record


def _is_error(record: dict) -> bool:
    if record["level"] in {"ERROR", "CRITICAL"}:
        return True
    message = record["message"].lower()
    return any(
        marker in message
        for marker in (
            "exception",
            "error",
            "failed",
            "failure",
            "outofmemory",
            "filenotfoundexception",
        )
    )


def _evidence(record: dict) -> dict:
    return {
        "source": record["source"],
        "line": record["line"],
        "timestamp": record.get("timestamp"),
        "message": record["message"],
    }


@workflows.activity()
async def collect_logs(log_paths: list[str], inline_logs: dict[str, str]) -> dict:
    """Read local log files and inline logs, returning bounded normalized records."""

    records: list[dict] = []
    errors: list[str] = []
    sources: list[str] = []
    sources_to_read = [(path, None) for path in log_paths]
    sources_to_read.extend(inline_logs.items())

    for source, inline_text in sources_to_read:
        try:
            text = (
                inline_text
                if inline_text is not None
                else Path(source).read_text(encoding="utf-8", errors="replace")
            )
        except (OSError, UnicodeError) as exc:
            errors.append(f"{source}: {type(exc).__name__}")
            continue

        if len(text) > _MAX_SOURCE_CHARS:
            errors.append(f"{source}: content truncated to {_MAX_SOURCE_CHARS} characters")
            text = text[:_MAX_SOURCE_CHARS]
        sources.append(source)
        for line_number, line in enumerate(text.splitlines(), start=1):
            if not line.strip():
                continue
            if len(records) >= _MAX_RECORDS:
                errors.append("Log records truncated")
                break
            records.append(_parse_record(source, line_number, line))

    return {"records": records, "errors": errors, "sources": sources}


@workflows.activity()
async def diagnose_with_rules(collection: dict) -> dict:
    """Create an explainable first-pass diagnosis from normalized log records."""

    records = collection.get("records", [])
    errors = list(collection.get("errors", []))
    error_records = [record for record in records if _is_error(record)]
    if not error_records:
        return {
            "summary": "Aucune erreur critique détectée dans les logs fournis.",
            "cause": "Aucun pattern d'erreur critique n'a été identifié.",
            "severity": "low",
            "confidence": "low",
            "evidence": [],
            "status": "no_error_detected",
            "analysis_source": "rules",
            "errors": errors,
        }

    for pattern, cause, severity, confidence in _RULES:
        matches = [
            record
            for record in error_records
            if re.search(pattern, record["message"], re.IGNORECASE)
        ]
        if matches:
            evidence = [_evidence(record) for record in error_records[:5]]
            return {
                "summary": f"{cause} Première erreur : {matches[0]['message'][:200]}",
                "cause": cause,
                "severity": severity,
                "confidence": confidence,
                "evidence": evidence,
                "status": "diagnosis_only",
                "analysis_source": "rules",
                "errors": errors,
            }

    first = error_records[0]
    return {
        "summary": f"Erreur PySpark détectée : {first['message'][:200]}",
        "cause": "Erreur PySpark détectée, mais aucun pattern connu ne correspond.",
        "severity": "high",
        "confidence": "low",
        "evidence": [_evidence(record) for record in error_records[:5]],
        "status": "diagnosis_only",
        "analysis_source": "rules",
        "errors": errors,
    }


@workflows.activity()
async def read_repository_context(repository_path: str, collection: dict) -> dict:
    """Read a bounded set of Python files that may explain the incident."""

    root = Path(repository_path).resolve()
    if not root.is_dir():
        return {"files": [], "errors": [f"Repository not found: {repository_path}"]}

    candidates: list[str] = []
    for record in collection.get("records", []):
        candidates.extend(_PY_FILE_RE.findall(record["message"]))

    files: list[dict] = []
    errors: list[str] = []
    seen: set[Path] = set()

    def read_file(path: Path) -> None:
        if len(files) >= _MAX_REPO_FILES or path in seen:
            return
        try:
            resolved = path.resolve()
            relative = resolved.relative_to(root)
        except (OSError, ValueError):
            return
        if resolved.suffix != ".py" or not resolved.is_file() or any(
            part.startswith(".") for part in relative.parts
        ):
            return
        seen.add(resolved)
        try:
            content = resolved.read_text(encoding="utf-8", errors="replace")
        except (OSError, UnicodeError) as exc:
            errors.append(f"{relative}: {type(exc).__name__}")
            return
        if len(content) > _MAX_REPO_FILE_CHARS:
            content = content[:_MAX_REPO_FILE_CHARS]
            errors.append(f"{relative}: content truncated")
        files.append({"path": relative.as_posix(), "content": mask_text(content)})

    for candidate in candidates:
        candidate_path = Path(candidate)
        if not candidate_path.is_absolute():
            read_file(root / candidate_path)
        if len(files) >= _MAX_REPO_FILES:
            break

    if not files:
        for path in sorted(root.rglob("*.py")):
            read_file(path)
            if len(files) >= _MAX_REPO_FILES:
                break

    return {"files": files, "errors": errors}


def _build_llm_prompt(collection: dict, repository: dict) -> str:
    log_lines = [
        f"{record['source']}:{record['line']} {record['message']}"
        for record in collection.get("records", [])[:100]
    ]
    repository_lines = [
        f"FILE {item['path']}\n{item['content']}" for item in repository.get("files", [])
    ]
    return (
        "You are a PySpark incident analyst. Analyze the logs and optional source context. "
        "Return a structured diagnosis with summary, cause, severity (critical, high, medium, low), "
        "confidence (low, medium, high), and optionally a patch with diff, impacted_files, rationale, "
        "tests, risks and rollback. Do not apply changes. If evidence is insufficient, set patch to null "
        "and explain why in cause.\n\nLOGS:\n"
        + "\n".join(log_lines)
        + "\n\nREPOSITORY CONTEXT:\n"
        + "\n\n".join(repository_lines)
    )[:_MAX_PROMPT_CHARS]


@workflows.activity()
async def analyze_with_llm(collection: dict, repository: dict, model: str | None) -> dict:
    """Request a structured diagnosis and optional patch from the configured model."""

    if not collection.get("records"):
        return {"error": "No log records available"}

    from env.sparklog_fix import env

    request = ChatCompletionRequest(
        model=model or env.sparklog_fix_model,
        messages=[UserMessage(content=_build_llm_prompt(collection, repository))],
    )
    try:
        result = await chat_parse_to_model(LlmDiagnosis, request)
        return {"analysis": result.model_dump()}
    except Exception as exc:  # The workflow must still produce a rule-based report.
        return {"error": f"{type(exc).__name__}: {exc}"}


@workflows.activity()
async def merge_diagnosis(rule: dict, llm_result: dict, collection: dict) -> dict:
    """Merge rule evidence with the LLM result and derive the workflow status."""

    errors = list(collection.get("errors", []))
    if llm_result.get("error"):
        errors.append(f"LLM: {llm_result['error']}")

    analysis = llm_result.get("analysis")
    if analysis:
        diagnosis = {
            "summary": analysis.get("summary") or rule["summary"],
            "cause": analysis.get("cause") or rule["cause"],
            "severity": analysis.get("severity", rule["severity"]),
            "confidence": analysis.get("confidence", rule["confidence"]),
            "evidence": rule.get("evidence", []),
            "patch": analysis.get("patch"),
            "analysis_source": "llm",
        }
    else:
        diagnosis = {
            key: rule[key]
            for key in (
                "summary",
                "cause",
                "severity",
                "confidence",
                "evidence",
                "analysis_source",
            )
        }
        diagnosis["patch"] = None

    if collection.get("errors"):
        diagnosis["status"] = "incomplete_analysis"
    elif rule.get("status") == "no_error_detected" and not analysis:
        diagnosis["status"] = "no_error_detected"
    elif diagnosis.get("patch"):
        diagnosis["status"] = "awaiting_human_validation"
    else:
        diagnosis["status"] = "diagnosis_only"
    diagnosis["errors"] = errors
    return diagnosis


def _safe_filename(run_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", run_id).strip("._") or "run"


def _render_markdown(run_id: str, diagnosis: dict) -> str:
    lines = [
        f"# SparkLog Fix — {run_id}",
        "",
        f"- **Statut :** {diagnosis['status']}",
        f"- **Sévérité :** {diagnosis['severity']}",
        f"- **Confiance :** {diagnosis['confidence']}",
        f"- **Source :** {diagnosis['analysis_source']}",
        "",
        "## Résumé",
        "",
        diagnosis["summary"],
        "",
        "## Cause probable",
        "",
        diagnosis["cause"],
        "",
        "## Preuves",
        "",
    ]
    evidence = diagnosis.get("evidence", [])
    if evidence:
        for item in evidence:
            timestamp = f" — {item['timestamp']}" if item.get("timestamp") else ""
            lines.append(f"- `{item['source']}:{item['line']}`{timestamp} — {item['message']}")
    else:
        lines.append("Aucune preuve exploitable.")

    lines.extend(["", "## Patch proposé", ""])
    patch = diagnosis.get("patch")
    if patch:
        lines.extend(["```diff", patch["diff"], "```", ""])
        lines.append(f"**Fichiers impactés :** {', '.join(patch.get('impacted_files', [])) or 'non précisés'}")
        lines.extend(["", f"**Justification :** {patch.get('rationale', '')}", ""])
        if patch.get("tests"):
            lines.append("**Tests recommandés :**")
            lines.extend(f"- {test}" for test in patch["tests"])
        if patch.get("risks"):
            lines.append("")
            lines.append("**Risques :**")
            lines.extend(f"- {risk}" for risk in patch["risks"])
        if patch.get("rollback"):
            lines.extend(["", f"**Retour arrière :** {patch['rollback']}"])
    else:
        lines.append("Aucun patch proposé.")

    lines.extend(["", "## Erreurs d'analyse", ""])
    errors = diagnosis.get("errors", [])
    if errors:
        lines.extend(f"- {error}" for error in errors)
    else:
        lines.append("Aucune erreur d'analyse.")
    lines.extend(
        [
            "",
            "## Validation",
            "",
            "Aucun patch n'a été appliqué. Validation humaine requise avant toute application.",
            "",
        ]
    )
    return "\n".join(lines)


@workflows.activity()
async def generate_report(
    run_id: str, diagnosis: dict, collection: dict, report_path: str | None
) -> dict:
    """Write Markdown and JSON reports and return their paths and Markdown content."""

    from env.sparklog_fix import env

    if report_path:
        markdown_path = Path(report_path)
    else:
        markdown_path = Path(env.sparklog_fix_report_dir) / f"{_safe_filename(run_id)}.md"
    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    json_path = markdown_path.with_suffix(".json")

    markdown = _render_markdown(run_id, diagnosis)
    markdown_path.write_text(markdown, encoding="utf-8")
    payload = {
        "run_id": run_id,
        "diagnosis": diagnosis,
        "collection": {
            "sources": collection.get("sources", []),
            "errors": collection.get("errors", []),
            "record_count": len(collection.get("records", [])),
        },
    }
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "markdown_path": str(markdown_path),
        "json_path": str(json_path),
        "markdown": markdown,
    }


def _split_recipients(value: str) -> list[str]:
    return [item.strip() for item in re.split(r"[,;]", value) if item.strip()]


def _post_webhook(url: str, payload: dict) -> int:
    from urllib import request

    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with request.urlopen(req, timeout=15) as response:
        return response.status


@workflows.activity(retry_policy_max_attempts=1)
async def send_notifications(run_id: str, diagnosis: dict, report: dict, notify: bool) -> list[dict]:
    """Send optional email/SMS webhooks without putting recipients in workflow input."""

    if not notify:
        return []

    from env.sparklog_fix import env

    results: list[dict] = []
    if env.sparklog_fix_email_webhook_url:
        recipients = _split_recipients(env.sparklog_fix_email_to)
        if not recipients:
            results.append({"channel": "email", "status": "error", "detail": "No recipients configured"})
        else:
            payload = {
                "channel": "email",
                "run_id": run_id,
                "from": env.sparklog_fix_email_from,
                "to": recipients,
                "subject": f"SparkLog Fix — {run_id}",
                "report_markdown": report["markdown"],
                "report_path": report["markdown_path"],
            }
            try:
                status = await asyncio.to_thread(
                    _post_webhook, env.sparklog_fix_email_webhook_url, payload
                )
                results.append({"channel": "email", "status": "sent", "detail": f"HTTP {status}"})
            except Exception as exc:
                results.append({"channel": "email", "status": "error", "detail": type(exc).__name__})
    else:
        results.append({"channel": "email", "status": "skipped", "detail": "Webhook not configured"})

    if env.sparklog_fix_sms_webhook_url:
        recipients = _split_recipients(env.sparklog_fix_sms_to)
        if not recipients:
            results.append({"channel": "sms", "status": "error", "detail": "No recipients configured"})
        else:
            message = (
                f"SparkLog Fix {run_id}: {diagnosis['severity']} — "
                f"{diagnosis['cause'][:120]} Rapport: {report['markdown_path']}"
            )
            payload = {"channel": "sms", "run_id": run_id, "to": recipients, "message": message}
            try:
                status = await asyncio.to_thread(
                    _post_webhook, env.sparklog_fix_sms_webhook_url, payload
                )
                results.append({"channel": "sms", "status": "sent", "detail": f"HTTP {status}"})
            except Exception as exc:
                results.append({"channel": "sms", "status": "error", "detail": type(exc).__name__})
    else:
        results.append({"channel": "sms", "status": "skipped", "detail": "Webhook not configured"})

    return results


@workflows.activity()
async def build_output(
    run_id: str, diagnosis: dict, report: dict, notifications: list[dict]
) -> ChatAssistantWorkflowOutput:
    """Build the Vibe-compatible chat output outside the deterministic workflow body."""

    result = SparkLogFixOutput(
        run_id=run_id,
        diagnosis=Diagnosis.model_validate(diagnosis),
        report=ReportArtifact.model_validate(report),
        notifications=[NotificationResult.model_validate(item) for item in notifications],
    )
    canvas = CanvasResource(
        uri=f"file://sparklog-fix/{_safe_filename(result.run_id)}",
        canvas=CanvasPayload(
            type="text/markdown",
            title=f"SparkLog Fix — {result.run_id}",
            content=result.report.markdown,
        ),
        readonly=True,
    )
    return ChatAssistantWorkflowOutput(
        content=[
            TextOutput(text=result.report.markdown),
            ResourceOutput(resource=canvas),
        ],
        structuredContent={
            "run_id": result.run_id,
            "diagnosis": result.diagnosis.model_dump(mode="json"),
            "report": {
                "markdown_path": result.report.markdown_path,
                "json_path": result.report.json_path,
            },
            "notifications": [
                notification.model_dump(mode="json") for notification in result.notifications
            ],
        },
    )


@workflows.workflow.define(name="sparklog_fix")
class SparkLogFixWorkflow:
    @workflows.workflow.entrypoint
    async def run(self, data: SparkLogFixInput) -> ChatAssistantWorkflowOutput:
        collection = await collect_logs(data.log_paths, data.inline_logs)
        rule = await diagnose_with_rules(collection)
        repository = {"files": [], "errors": []}
        if data.repository_path:
            repository = await read_repository_context(data.repository_path, collection)

        llm_result = {"analysis": None, "error": None}
        if data.use_llm:
            llm_result = await analyze_with_llm(collection, repository, data.model)

        diagnosis = await merge_diagnosis(rule, llm_result, collection)
        report = await generate_report(data.run_id, diagnosis, collection, data.report_path)
        notifications = await send_notifications(data.run_id, diagnosis, report, data.notify)
        return await build_output(data.run_id, diagnosis, report, notifications)
