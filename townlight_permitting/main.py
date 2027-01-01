"""FastAPI runtime foundation for Townlight Permitting."""

import os
from typing import Annotated

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from townlight_core import __version__ as TOWNLIGHT_CORE_VERSION
from townlight_core.auth import staff_key_gate

from townlight_permitting import __version__
from townlight_permitting.agent_ready import mount_permitting_agent_ready
from townlight_permitting.intake_review import review_intake_readiness
from townlight_permitting.integration_mocks import validate_development_review_mocks
from townlight_permitting.pathway import (
    BOUNDARY as PATHWAY_BOUNDARY,
)
from townlight_permitting.pathway import (
    explain_pathway,
    explain_pathway_with_assistant,
)
from townlight_permitting.persistence import (
    PermitIntakeRepository,
    StaffReviewQueueItem,
    StaffReviewSummary,
    StoredIntakeReview,
)
from townlight_permitting.public_ui import render_public_lookup_page
from townlight_permitting.records_export import build_policy_export
from townlight_permitting.requirement_lookup import lookup_permit_requirement
from townlight_permitting.sources import load_providers, load_requirement
from townlight_permitting.submittal_outline import draft_submittal_outline

app = FastAPI(
    title='Townlight Permitting',
    version=__version__,
    description='Permit pre-application and development-review intake support for Townlight.',
)

_intake_repository: PermitIntakeRepository | None = None
_intake_db_url: str | None = None
_require_staff_key = staff_key_gate("TOWNLIGHT_PERMITTING_STAFF_API_KEY", "X-Townlight-Permitting-Staff-Key")


class RequirementLookupRequest(BaseModel):
    project_type: str = Field(min_length=1, max_length=255)
    location_context: str = Field(default="", max_length=500)


class IntakeReviewRequest(BaseModel):
    proposal: str = Field(min_length=1, max_length=5000)
    project_type: str = Field(min_length=1, max_length=255)


class DevelopmentReviewContextRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_type: str = Field(min_length=1, max_length=255)
    proposal: str = Field(min_length=1, max_length=5000)
    location_context: str = Field(default="", max_length=500)
    zoning_context_id: str | None = Field(default=None, max_length=160)
    code_context_id: str | None = Field(default=None, max_length=160)


class SubmittalOutlineRequest(BaseModel):
    project_name: str = Field(min_length=1, max_length=500)
    proposal: str = Field(min_length=1, max_length=5000)
    project_type: str = Field(min_length=1, max_length=255)


class PermitExportRequest(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    project_type: str = Field(min_length=1, max_length=255)
    format: str = Field(default="markdown", min_length=1, max_length=40)


class StaffReviewCreateRequest(BaseModel):
    proposal: str = Field(min_length=1, max_length=5000)
    project_type: str = Field(min_length=1, max_length=255)
    reason: str = Field(min_length=1, max_length=1000)
    intake_id: str | None = Field(default=None, max_length=36)


class StaffReviewUpdateRequest(BaseModel):
    status: str = Field(min_length=1, max_length=80)
    assigned_to: str | None = Field(default=None, max_length=255)
    resolution: str | None = Field(default=None, max_length=2000)


class PathwayRequest(BaseModel):
    project_type: str = Field(min_length=1, max_length=255)
    proposal: str = Field(default="", max_length=5000)
    location_context: str = Field(default="", max_length=500)
    use_model_assistance: bool = Field(default=False)


class IntegrationMockRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    scenario: str = Field(default="development-review-context", max_length=160)


@app.get("/")
def root() -> dict[str, str]:
    """Return current product state without overstating unshipped behavior."""

    return {
        "name": "TownlightPermitting",
        "version": __version__,
        "status": "v1 permit pre-application and intake-readiness runtime",
        "message": (
            "Townlight Permitting package, API foundation, configurable permit requirement records, "
            "database-backed intake records, staff review queues, development-review context "
            "packets, intake-readiness review, submittal outline helper, records-ready export "
            "checklist, and public UI foundation are online; permit approvals, official "
            "completeness determinations, fee calculations, inspections, live GIS, live LLM "
            "calls, and permitting-system-of-record writeback are not implemented."
        ),
        "next_step": "Configure local permit requirement data and route official determinations to municipal staff.",
    }


@app.get("/health")
def health() -> dict[str, str]:
    """Return dependency/version health for deployment smoke checks."""

    return {
        "status": "ok",
        "service": "townlight_permitting",
        "version": __version__,
        "townlight_core_version": TOWNLIGHT_CORE_VERSION,
    }


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    fields = sorted(
        {
            ".".join(str(part) for part in error.get("loc", [])[1:])
            for error in exc.errors()
            if len(error.get("loc", [])) > 1
        }
    )
    field_list = ", ".join(fields) if fields else "request body"
    return JSONResponse(
        status_code=422,
        content={
            "detail": {
                "message": f"Townlight Permitting could not validate: {field_list}.",
                "fix": (
                    "Send a JSON body that includes the required field names listed in "
                    "the fields array, using strings for text inputs."
                ),
                "fields": fields,
            }
        },
    )


@app.get("/townlight_permitting", response_class=HTMLResponse)
def public_townlight_permitting_page() -> str:
    """Return the public sample permit pre-application UI."""

    return render_public_lookup_page()


@app.post("/api/v1/townlight_permitting/requirements/lookup")
def requirement_lookup(
    request: RequirementLookupRequest,
    x_townlight_permitting_role: Annotated[str | None, Header()] = None,
    x_townlight_permitting_staff_key: Annotated[str | None, Header()] = None,
) -> dict[str, object]:
    _require_staff_role(x_townlight_permitting_role, x_townlight_permitting_staff_key)
    result = _lookup_permit_requirement(
        project_type=request.project_type,
        location_context=request.location_context,
    )
    return result.__dict__


@app.post("/api/v1/townlight_permitting/intake/review")
def intake_review(
    request: IntakeReviewRequest,
    x_townlight_permitting_role: Annotated[str | None, Header()] = None,
    x_townlight_permitting_staff_key: Annotated[str | None, Header()] = None,
) -> dict[str, object]:
    _require_staff_role(x_townlight_permitting_role, x_townlight_permitting_staff_key)
    if _intake_database_url() is not None:
        stored = _get_intake_repository().create_intake_review(
            proposal=request.proposal,
            project_type=request.project_type,
        )
        staff_review = None
        if stored.missing_or_unclear:
            staff_review = _get_intake_repository().create_staff_review_queue_item(
                intake_id=stored.intake_id,
                proposal=stored.proposal,
                project_type=stored.project_type,
                reason=(
                    "Applicant follow-up required for: "
                    + ", ".join(stored.missing_or_unclear)
                    + ". Staff must review before formal intake."
                ),
                created_by="staff",
            )
        return _stored_intake_response(stored, staff_review=staff_review)

    result = review_intake_readiness(proposal=request.proposal, project_type=request.project_type)
    payload = result.__dict__
    payload["intake_id"] = None
    payload["staff_review_id"] = None
    return payload


def _pathway_provider():
    """Return the configured live provider, or None when none is available.

    Only a genuinely constructible provider is returned; a provider that cannot
    be built is reported to the caller rather than silently replaced by a stub.
    """
    name = os.environ.get("TOWNLIGHT_PERMITTING_LLM_PROVIDER", "").strip()
    if not name:
        return None, None
    from townlight_core.llm.factory import build_provider
    from townlight_core.llm.providers.config import AnthropicConfig, OllamaConfig, OpenAIConfig

    configs = {"ollama": OllamaConfig, "openai": OpenAIConfig,
               "anthropic": AnthropicConfig}
    schema = configs.get(name)
    if schema is None:
        raise HTTPException(
            status_code=503,
            detail={"message": f"Configured permit assistant provider '{name}' is not supported.",
                    "fix": "Set TOWNLIGHT_PERMITTING_LLM_PROVIDER to ollama, openai or anthropic."},
        )
    model = os.environ.get("TOWNLIGHT_PERMITTING_LLM_MODEL") or None
    # Deployment values for the provider that is already built below. Only the
    # ollama schema has these fields; other providers keep their own defaults.
    fields: dict[str, object] = {}
    if name == "ollama":
        for env_name, field_name, cast in (
            ("TOWNLIGHT_PERMITTING_LLM_BASE_URL", "base_url", str),
            ("TOWNLIGHT_PERMITTING_LLM_MODEL", "default_model", str),
            ("TOWNLIGHT_PERMITTING_LLM_THINK", "think", _think_value),
        ):
            raw = os.environ.get(env_name, "").strip()
            if raw:
                fields[field_name] = cast(raw)
    return build_provider(name, schema(**fields)), model


def _think_value(raw: str):
    """`think` accepts a bool or a level string; reject anything else loudly."""

    lowered = raw.lower()
    if lowered in {"true", "false"}:
        return lowered == "true"
    if lowered in {"off", "none", "0"}:
        return False
    if lowered in {"low", "medium", "high"}:
        return lowered
    raise HTTPException(
        status_code=503,
        detail={"message": f"TOWNLIGHT_PERMITTING_LLM_THINK value '{raw}' is not a valid think mode.",
                "fix": "Use one of: true, false, low, medium, high, off."},
    )


def _pathway_sources():
    try:
        return load_providers()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=503,
            detail={"message": "Configured public permit sources could not be read.",
                    "fix": f"Check TOWNLIGHT_PERMITTING_PUBLIC_SOURCES ({type(exc).__name__})."},
        ) from None


def _published_requirement(project_type):
    try:
        return load_requirement(project_type)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(503, detail={"message": "Published requirement configuration could not be read.",
            "fix": f"Check TOWNLIGHT_PERMITTING_PUBLIC_SOURCES ({type(exc).__name__})."}) from None


def _pathway_payload(result) -> dict[str, object]:
    return {
        "project_type": result.project_type,
        "title": result.title,
        "likely_permits": result.likely_permits,
        "attachments": result.attachments,
        "timeline": result.timeline,
        "unavailable": result.unavailable,
        "fee": result.fee,
        "resident_explanation": result.resident_explanation,
        "assistance": result.assistance,
        "citations": result.citations,
        "review_required": result.review_required,
        "determination_made": result.determination_made,
        "boundary": result.boundary,
        "disclaimer": result.disclaimer,
    }


@app.post("/api/v1/townlight_permitting/pathway/explain")
def pathway_explain(request: PathwayRequest) -> dict[str, object]:
    """Cited likely pathway/attachments/timeline/explainer, no model call."""

    result = explain_pathway(
        project_type=request.project_type,
        proposal=request.proposal,
        location_context=request.location_context,
        source_providers=_pathway_sources(),
        requirement=_published_requirement(request.project_type),
    )
    return _pathway_payload(result)


@app.post("/api/v1/townlight_permitting/pathway/explain-assisted")
async def pathway_explain_assisted(request: PathwayRequest) -> dict[str, object]:
    """Same, plus an actual configured-provider call; `assistance` says what ran."""

    sources = _pathway_sources()
    provider, model = _pathway_provider()
    result = await explain_pathway_with_assistant(
        project_type=request.project_type,
        proposal=request.proposal,
        location_context=request.location_context,
        source_providers=sources,
        requirement=_published_requirement(request.project_type),
        provider=provider if request.use_model_assistance else None,
        model=model,
    )
    payload = _pathway_payload(result)
    payload["boundary"] = PATHWAY_BOUNDARY
    return payload


@app.post("/api/v1/townlight_permitting/context/development-review")
def development_review_context(
    request: DevelopmentReviewContextRequest,
    x_townlight_permitting_role: Annotated[str | None, Header()] = None,
    x_townlight_permitting_staff_key: Annotated[str | None, Header()] = None,
) -> dict[str, object]:
    _require_staff_role(x_townlight_permitting_role, x_townlight_permitting_staff_key)
    requirement, source = _lookup_permit_requirement_with_source(
        project_type=request.project_type,
        location_context=request.location_context,
    )
    readiness = review_intake_readiness(
        proposal=request.proposal,
        project_type=request.project_type,
    )
    citations = [requirement.citation]
    if request.zoning_context_id:
        citations.append(f"Townlight Zoning context: {request.zoning_context_id}")
    if request.code_context_id:
        citations.append(f"Townlight Code context: {request.code_context_id}")
    return {
        "requirement_id": requirement.requirement_id,
        "project_type": requirement.project_type,
        "required_materials": list(requirement.required_materials),
        "zoning_context_id": request.zoning_context_id,
        "code_context_id": request.code_context_id,
        "citations": citations,
        "missing_or_unclear": list(readiness.missing_or_unclear),
        "review_required": True,
        "source": source,
        "boundary": (
            "Townlight Permitting provides pre-application intake context only; it is not a "
            "permit approval, official completeness determination, fee calculation, "
            "inspection result, or system-of-record action."
        ),
    }


@app.post("/api/v1/townlight_permitting/integrations/mock/development-review")
def integration_mock_development_review(request: IntegrationMockRequest) -> dict[str, object]:
    result = validate_development_review_mocks(request.model_dump())
    return {
        "scenario": result.scenario,
        "status": result.status,
        "review_required": result.review_required,
        "findings": list(result.findings),
        "boundary": result.boundary,
    }


@app.get("/api/v1/townlight_permitting/intake/{intake_id}")
def get_intake_review(
    intake_id: str,
    x_townlight_permitting_role: Annotated[str | None, Header()] = None,
    x_townlight_permitting_staff_key: Annotated[str | None, Header()] = None,
) -> dict[str, object]:
    _require_staff_role(x_townlight_permitting_role, x_townlight_permitting_staff_key)
    if _intake_database_url() is None:
        raise HTTPException(
            status_code=503,
            detail={
                "message": "Townlight Permitting intake persistence is not configured.",
                "fix": "Set TOWNLIGHT_PERMITTING_INTAKE_DB_URL to retrieve persisted intake review records.",
            },
        )
    stored = _get_intake_repository().get_intake_review(intake_id)
    if stored is None:
        raise HTTPException(
            status_code=404,
            detail={
                "message": "Permit intake record not found.",
                "fix": "Use an intake_id returned by POST /api/v1/townlight_permitting/intake/review.",
            },
        )
    return _stored_intake_response(stored)


@app.post("/api/v1/townlight_permitting/submittal/outline")
def submittal_outline(request: SubmittalOutlineRequest) -> dict[str, object]:
    result = draft_submittal_outline(
        project_name=request.project_name,
        proposal=request.proposal,
        project_type=request.project_type,
    )
    return result.__dict__


@app.post("/api/v1/townlight_permitting/export")
def permit_export(request: PermitExportRequest) -> dict[str, object]:
    result = build_policy_export(
        title=request.title,
        project_type=request.project_type,
        format=request.format,
    )
    return result.__dict__


@app.post("/api/v1/townlight_permitting/staff/reviews")
def create_staff_review(
    request: StaffReviewCreateRequest,
    x_townlight_permitting_role: Annotated[str | None, Header()] = None,
    x_townlight_permitting_staff_key: Annotated[str | None, Header()] = None,
) -> dict[str, object]:
    _require_persistence_configured()
    _require_staff_role(x_townlight_permitting_role, x_townlight_permitting_staff_key)
    item = _get_intake_repository().create_staff_review_queue_item(
        intake_id=request.intake_id,
        proposal=request.proposal,
        project_type=request.project_type,
        reason=request.reason,
        created_by="staff",
    )
    return _staff_review_payload(item)


@app.get("/api/v1/townlight_permitting/staff/reviews")
def list_staff_reviews(
    status: str | None = None,
    x_townlight_permitting_role: Annotated[str | None, Header()] = None,
    x_townlight_permitting_staff_key: Annotated[str | None, Header()] = None,
) -> dict[str, object]:
    _require_persistence_configured()
    _require_staff_role(x_townlight_permitting_role, x_townlight_permitting_staff_key)
    return {
        "visibility": "staff_only",
        "items": [
            _staff_review_payload(item)
            for item in _get_intake_repository().list_staff_review_queue_items(status=status)
        ],
    }


@app.patch("/api/v1/townlight_permitting/staff/reviews/{review_id}")
def update_staff_review(
    review_id: str,
    request: StaffReviewUpdateRequest,
    x_townlight_permitting_role: Annotated[str | None, Header()] = None,
    x_townlight_permitting_staff_key: Annotated[str | None, Header()] = None,
) -> dict[str, object]:
    _require_persistence_configured()
    _require_staff_role(x_townlight_permitting_role, x_townlight_permitting_staff_key)
    try:
        item = _get_intake_repository().update_staff_review_queue_item(
            review_id=review_id,
            status=request.status,
            assigned_to=request.assigned_to,
            resolution=request.resolution,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail={"message": "Staff review update is invalid.", "fix": str(exc)},
        ) from exc
    if item is None:
        raise HTTPException(
            status_code=404,
            detail={
                "message": "Townlight Permitting staff review item was not found.",
                "fix": "List staff reviews and retry with an existing review_id.",
            },
        )
    return _staff_review_payload(item)


@app.get("/api/v1/townlight_permitting/staff/reviews/summary")
def staff_review_summary(
    x_townlight_permitting_role: Annotated[str | None, Header()] = None,
    x_townlight_permitting_staff_key: Annotated[str | None, Header()] = None,
) -> dict[str, object]:
    _require_persistence_configured()
    _require_staff_role(x_townlight_permitting_role, x_townlight_permitting_staff_key)
    return _staff_review_summary_payload(_get_intake_repository().staff_review_summary())


def _intake_database_url() -> str | None:
    raw = os.environ.get("TOWNLIGHT_PERMITTING_INTAKE_DB_URL")
    return raw.strip() or None if raw is not None else None


def _get_intake_repository() -> PermitIntakeRepository:
    global _intake_db_url, _intake_repository
    db_url = _intake_database_url()
    if db_url is None:
        raise RuntimeError("TOWNLIGHT_PERMITTING_INTAKE_DB_URL is not configured.")
    if _intake_repository is None or db_url != _intake_db_url:
        _dispose_intake_repository()
        _intake_db_url = db_url
        _intake_repository = PermitIntakeRepository(db_url=db_url)
    return _intake_repository


def _dispose_intake_repository() -> None:
    global _intake_repository
    if _intake_repository is not None:
        _intake_repository.engine.dispose()
        _intake_repository = None


def _require_staff_role(role: str | None, staff_key_header: str | None) -> None:
    _require_staff_key(role=role, staff_key=staff_key_header)


def _require_persistence_configured() -> None:
    if _intake_database_url() is not None:
        return
    raise HTTPException(
        status_code=503,
        detail={
            "message": "Townlight Permitting staff review persistence is not configured.",
            "fix": "Set TOWNLIGHT_PERMITTING_INTAKE_DB_URL before using staff review queue routes.",
        },
    )


def _lookup_permit_requirement(*, project_type: str, location_context: str = ""):
    if _intake_database_url() is None:
        return lookup_permit_requirement(project_type=project_type, location_context=location_context)
    return _get_intake_repository().lookup_requirement(
        project_type=project_type,
        location_context=location_context,
    )


def _lookup_permit_requirement_with_source(*, project_type: str, location_context: str = ""):
    if _intake_database_url() is None:
        return (
            lookup_permit_requirement(project_type=project_type, location_context=location_context),
            "sample",
        )
    return _get_intake_repository().lookup_requirement_with_source(
        project_type=project_type,
        location_context=location_context,
    )


def _stored_intake_response(
    stored: StoredIntakeReview, *, staff_review: StaffReviewQueueItem | None = None
) -> dict[str, object]:
    return {
        "intake_id": stored.intake_id,
        "staff_review_id": None if staff_review is None else staff_review.review_id,
        "project_type": stored.project_type,
        "proposal": stored.proposal,
        "status": stored.status,
        "missing_or_unclear": list(stored.missing_or_unclear),
        "next_step": stored.next_step,
        "disclaimer": stored.disclaimer,
        "created_at": stored.created_at.isoformat(),
    }


def _staff_review_payload(item: StaffReviewQueueItem) -> dict[str, object]:
    return {
        "review_id": item.review_id,
        "intake_id": item.intake_id,
        "project_type": item.project_type,
        "proposal": item.proposal,
        "status": item.status,
        "reason": item.reason,
        "assigned_to": item.assigned_to,
        "resolution": item.resolution,
        "created_by": item.created_by,
        "created_at": item.created_at.isoformat(),
        "updated_at": item.updated_at.isoformat(),
        "visibility": item.visibility,
        "boundary": (
            "Staff review queues support intake triage only; they do not approve permits, "
            "determine official completeness, calculate fees, or write to a permitting system."
        ),
    }


def _staff_review_summary_payload(summary: StaffReviewSummary) -> dict[str, object]:
    return {
        "total_items": summary.total_items,
        "by_status": summary.by_status,
        "open_items": summary.open_items,
        "generated_at": summary.generated_at.isoformat(),
        "visibility": summary.visibility,
    }


mount_permitting_agent_ready(app)
