"""Response models of the HTTP API. Field names are stable (docs/contracts/api.md)."""

from __future__ import annotations

from pydantic import BaseModel

from insightex.asr.languages import Languages
from insightex.jobs import store
from insightex.jobs.workspace import Workspaces


class LanguageOut(BaseModel):
    """A lecture language as the UI shows it. `tier` comes from the current config (null if the id was removed)."""

    id: str
    label: str
    tier: str | None


class StageOut(BaseModel):
    name: str
    status: str
    progress: float
    message: str | None
    error: str | None


class JobOut(BaseModel):
    id: str
    kind: str
    status: str
    workspace_id: str
    workspace_deleted: bool
    created_at: str
    started_at: str | None
    finished_at: str | None
    error: str | None
    stages: list[StageOut]
    language: LanguageOut | None = None
    warnings: list[dict] = []


class LinkAccepted(BaseModel):
    job_id: str
    workspace_id: str
    deduplicated: bool


class UploadAccepted(BaseModel):
    lecture_id: str
    job_id: str | None
    deduplicated: bool


class ExtractionOut(BaseModel):
    state: str  # held | done | failed | outdated | none (ADR-0054 decision 8)
    windows: int | None = None  # windows of the published extraction; null without one
    failed: int | None = None  # windows whose concepts could not be found


class GraphOut(BaseModel):
    state: str  # done | skipped | outdated | none (graph_summary; ADR-0061 decision 2). No labels, ids or counts


class LectureItem(BaseModel):
    lecture_id: str
    title: str | None
    duration_s: float | None
    thumbnail_url: str | None
    created_at: str | None
    language: LanguageOut | None = None  # null: no transcript yet (for example a lecture added before M4)
    searchable: bool = False  # true: a question can be asked (the lecture has a usable search index, ADR-0047)
    extraction: ExtractionOut | None = None  # concept extraction state (ADR-0054)
    graph: GraphOut | None = None  # concept graph state (ADR-0061 decision 2)


class LectureOut(LectureItem):
    video_url: str
    max_question_chars: int  # the longest question the ask box accepts (ADR-0047)
    warnings: list[dict] = []
    external_timestamp_url_template: str | None


class LectureList(BaseModel):
    lectures: list[LectureItem]


def language_out(languages: Languages, language_id: object) -> LanguageOut | None:
    """The current label and tier of a stored language id; None when there is no id."""
    if not isinstance(language_id, str) or not language_id:
        return None
    entry = languages.get(language_id)
    return LanguageOut(**entry.public()) if entry else LanguageOut(id=language_id, label=language_id, tier=None)


def _stage_warnings(job: store.Job, workspaces: Workspaces, name: str) -> list[dict]:
    """Warnings of the output this job's stage `name` produced or reused (the manifest entry at the job's key)."""
    stage = next((s for s in job.stages if s.name == name), None)
    if stage is None or stage.status not in ("succeeded", "cached") or not stage.stage_key:
        return []
    try:
        entry = workspaces.read_manifest(job.workspace_id)["stages"].get(name) or {}
    except (OSError, ValueError, KeyError):
        return []
    warnings = entry.get("warnings") if entry.get("key") == stage.stage_key else None
    return warnings if isinstance(warnings, list) else []


def _asr_warnings(job: store.Job, workspaces: Workspaces) -> list[dict]:
    """Warnings of the transcript and of the extraction this job produced or reused (EXTRACT_WINDOWS_FAILED)."""
    return [*_stage_warnings(job, workspaces, "asr"), *_stage_warnings(job, workspaces, "extract")]


def job_out(job: store.Job, workspaces: Workspaces, languages: Languages | None = None) -> JobOut:
    """A finished job whose workspace directory is gone reports `workspace_deleted`; a waiting one never does."""
    try:
        gone = job.status in store.FINAL_STATUSES and not workspaces.path(job.workspace_id).exists()
    except ValueError:
        gone = True
    return JobOut(
        id=job.id, kind=job.kind, status=job.status, workspace_id=job.workspace_id, workspace_deleted=gone,
        created_at=job.created_at, started_at=job.started_at, finished_at=job.finished_at, error=job.error,
        stages=[StageOut(name=s.name, status=s.status, progress=s.progress, message=s.message, error=s.error)
                for s in job.stages],
        language=language_out(languages, job.payload.get("language")) if languages is not None else None,
        warnings=[] if gone else _asr_warnings(job, workspaces),
    )
