"""ForkCommons Agent-Ready Standard v1.0 wiring for Townlight Permitting."""

from __future__ import annotations

import os
import tempfile
import threading
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.routing import APIRoute, request_response
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse, PlainTextResponse, Response
from townlight_core.agent_ready import (
    AgentAccessStore,
    HumanOnlyAccessError,
    SlidingWindowRateLimiter,
    assert_human_only_route,
    load_policy_from_env,
    mount_agent_ready,
)
from townlight_core.agent_ready.openapi import (
    DEFAULT_OPENAPI_EXACT,
    DEFAULT_PRIVATE_PREFIXES,
    DEFAULT_PUBLIC_PREFIXES,
    matches_public_path,
    strip_root_prefix,
)

ENV_PREFIX = "TOWNLIGHT_PERMITTING"
AGENT_ROUTES_PREFIX = "/api/v1/agent"
PUBLIC_ROUTES = (
    "/health",
    "/",
    "/townlight_permitting",
    "/api/v1/townlight_permitting/pathway/explain",
    "/api/v1/townlight_permitting/pathway/explain-assisted",
    "/api/v1/townlight_permitting/integrations/mock/development-review",
    "/api/v1/townlight_permitting/submittal/outline",
    "/api/v1/townlight_permitting/export",
)
_PUBLIC_POST_ROUTES = (
    "/api/v1/townlight_permitting/pathway/explain",
    "/api/v1/townlight_permitting/pathway/explain-assisted",
    "/api/v1/townlight_permitting/integrations/mock/development-review",
    "/api/v1/townlight_permitting/submittal/outline",
    "/api/v1/townlight_permitting/export",
)
_DISCOVERY_EXACT_PATHS = frozenset(
    {
        "/",
        "/health",
        "/robots.txt",
        "/llms.txt",
        "/api/v1/public/openapi.json",
    }
)
_SELF_HANDLED_PATHS = frozenset({"/robots.txt", "/health", "/healthz"})
_RATE_LIMITED_DISCOVERY_PATHS = frozenset({"/llms.txt", "/api/v1/public/openapi.json"})
_ALLOWED_EXACT = tuple(dict.fromkeys([*DEFAULT_OPENAPI_EXACT, *PUBLIC_ROUTES]))
_ALLOWED_PREFIXES = tuple(dict.fromkeys(DEFAULT_PUBLIC_PREFIXES))
_DENIED_PREFIXES = tuple(
    dict.fromkeys(
        [
            *DEFAULT_PRIVATE_PREFIXES,
            "/api/v1/townlight_permitting/intake",
            "/api/v1/townlight_permitting/staff",
            "/api/v1/townlight_permitting/requirements/lookup",
            "/api/v1/townlight_permitting/context/development-review",
        ]
    )
)
_LLMS_STATUS_SECTION = (
    "\n## Operator Control Surface Status\n"
    "- Agent Access policy, token, and audit controls are API-only on unreleased `main`; "
    "a dedicated Agent Access UI panel or CLI is pending. They require the "
    "`X-Townlight-Permitting-Staff-Key` staff key (`TOWNLIGHT_PERMITTING_STAFF_API_KEY`) with "
    "`X-Townlight-Permitting-Role: staff`.\n"
    "- Turning public agent access off also returns 403 `public_agents_disabled` on the shared "
    "public routes (`/`, `/townlight_permitting`, and the public permitting compute POST routes "
    "`/api/v1/townlight_permitting/pathway/explain`, "
    "`/api/v1/townlight_permitting/pathway/explain-assisted`, "
    "`/api/v1/townlight_permitting/integrations/mock/development-review`, "
    "`/api/v1/townlight_permitting/submittal/outline`, and `/api/v1/townlight_permitting/export`) "
    "for human visitors until it is turned back on; `/health` and `/robots.txt` remain available, "
    "and the persisted intake routes, staff review queue routes, and configuration-backed "
    "requirement lookup routes keep working (all require the staff key).\n"
    "- Public rate limiting uses one shared per-client bucket across discovery (`/llms.txt`, "
    "`/api/v1/public/openapi.json`) and the public routes (`/`, `/townlight_permitting`, and the "
    "public permitting compute POST routes).\n"
)


def resolve_agent_access_path() -> Path:
    """Resolve the persistent AgentAccessStore sidecar path for Townlight Permitting."""
    override = os.environ.get("TOWNLIGHT_PERMITTING_AGENT_ACCESS_PATH", "").strip()
    if override:
        return Path(override).expanduser()
    profile_root = os.environ.get("TOWNLIGHT_PROFILE_ROOT", "").strip()
    if profile_root:
        return Path(profile_root).expanduser() / "agent-access" / "townlight-permitting.json"
    if os.environ.get("TOWNLIGHT_PERMITTING_TESTING", "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }:
        return Path(tempfile.gettempdir()) / "townlight-agent-access" / (
            f"townlight-permitting-{os.getpid()}-{uuid.uuid4().hex[:8]}.json"
        )
    if os.name == "nt":
        local_app_data = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return (
            Path(local_app_data)
            / "CivicSuite"
            / "agent-access"
            / "townlight-permitting.json"
        )
    return (
        Path.home()
        / ".local"
        / "state"
        / "townlight"
        / "agent-access"
        / "townlight-permitting.json"
    )


def is_public_agent_read_path(path: str) -> bool:
    """Return True for discovery, public read-only, public compute, and core agent routes."""
    if path in _DISCOVERY_EXACT_PATHS:
        return True
    if path == AGENT_ROUTES_PREFIX or path.startswith(AGENT_ROUTES_PREFIX + "/"):
        return True
    return path in PUBLIC_ROUTES


def require_agent_operator(request: Request) -> str:
    """Operator dependency: authenticated human staff-key session."""
    from townlight_permitting.main import _require_staff_key

    principal = _require_staff_key(
        role=request.headers.get("X-Townlight-Permitting-Role"),
        staff_key=request.headers.get("X-Townlight-Permitting-Staff-Key"),
    )
    return principal.token_fingerprint or "townlight-permitting-staff"


def _permitting_health() -> dict[str, Any]:
    from townlight_core import __version__ as core_version

    from townlight_permitting import __version__

    return {
        "status": "ok",
        "service": "townlight_permitting",
        "version": __version__,
        "townlight_core_version": core_version,
    }


class _PublicRateLimiter:
    """Shared public sliding-window limiter with a test-only reset hook."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._limiter = SlidingWindowRateLimiter()

    def check(self, key: str, *, limit_per_minute: int) -> tuple[bool, int]:
        with self._lock:
            return self._limiter.check(key, limit_per_minute=limit_per_minute)

    def reset(self) -> None:
        with self._lock:
            self._limiter = SlidingWindowRateLimiter()


def _make_llms_wrapper(original: Any) -> Any:
    def _llms_with_status(request: Request) -> Response:
        response = original(request)
        if not isinstance(response, PlainTextResponse) or response.status_code != 200:
            return response
        text = response.body.decode("utf-8")
        text = text.replace(
            "host module supplies operator UI controls",
            "operator controls are API-only on unreleased `main`, dedicated UI/CLI pending",
        )
        text = text.replace(
            "- Operator controls (human operator session only): ",
            "- Operator controls (human operator session only; API-only on unreleased `main`, "
            "dedicated UI/CLI pending; requires the `X-Townlight-Permitting-Staff-Key` staff key "
            "(`TOWNLIGHT_PERMITTING_STAFF_API_KEY`) with `X-Townlight-Permitting-Role: staff`): ",
        )
        text = text.replace(
            "Municipal publication windows, policy changes, and token administration",
            "Policy changes and token administration",
        )
        text = text.replace(
            "- Policy changes and token administration require an authenticated human operator session and are blocked for agent Bearer tokens.",
            "- Policy changes and token administration require an authenticated human operator session and are blocked for agent Bearer tokens.\n"
            "- Persisted permit intake routes (`POST /api/v1/townlight_permitting/intake/review`, `GET /api/v1/townlight_permitting/intake/{intake_id}`): agent tokens are blocked on both. Both routes always require the `X-Townlight-Permitting-Staff-Key` staff key (`TOWNLIGHT_PERMITTING_STAFF_API_KEY`) with `X-Townlight-Permitting-Role: staff`; when `TOWNLIGHT_PERMITTING_INTAKE_DB_URL` is configured they read or write the configured database, and without persistence the POST route is stateless (`intake_id: null`, `staff_review_id: null`) and the GET route returns `503`.\n"
            "- Staff review queue routes (`POST /api/v1/townlight_permitting/staff/reviews`, `GET /api/v1/townlight_permitting/staff/reviews`, `PATCH /api/v1/townlight_permitting/staff/reviews/{review_id}`, `GET /api/v1/townlight_permitting/staff/reviews/summary`): agent tokens are blocked on all four. All four require persistence configuration and the staff key.\n"
            "- Configuration-backed requirement lookup routes (`POST /api/v1/townlight_permitting/requirements/lookup`, `POST /api/v1/townlight_permitting/context/development-review`): agent tokens are blocked on both. Both routes always require the `X-Townlight-Permitting-Staff-Key` staff key (`TOWNLIGHT_PERMITTING_STAFF_API_KEY`) with `X-Townlight-Permitting-Role: staff`; when `TOWNLIGHT_PERMITTING_INTAKE_DB_URL` is configured they open the configured requirement database, and otherwise they use deterministic sample data.\n"
            "- API docs (`/openapi.json`, `/docs`, `/redoc`, `/docs/oauth2-redirect`) are blocked for agent Bearer tokens.",
        )
        for route in _PUBLIC_POST_ROUTES:
            text = text.replace(f"- `{route}`\n", f"- POST `{route}`\n")
        if "## Operator Control Surface Status" not in text:
            status_block = _LLMS_STATUS_SECTION.lstrip("\n")
            if "## References" in text:
                text = text.replace("## References", status_block + "\n## References", 1)
            else:
                text = text.rstrip("\n") + "\n" + _LLMS_STATUS_SECTION
        if "- Agent API guide:" not in text:
            text = text.rstrip("\n") + (
                "\n- Agent API guide: https://github.com/townlight/permit/blob/main/docs/AGENT-API.md\n"
            )
        return PlainTextResponse(
            text,
            status_code=response.status_code,
            media_type=response.media_type,
        )

    _llms_with_status._townlight_permitting_llms_wrapped = True  # type: ignore[attr-defined]
    return _llms_with_status


def _wrap_llms_route(app: FastAPI) -> None:
    """Adjust core /llms.txt wording for Townlight Permitting's API-only operator surface."""
    for route in app.router.routes:
        if not isinstance(route, APIRoute) or route.path != "/llms.txt":
            continue
        if "GET" not in route.methods:
            continue
        if getattr(route.endpoint, "_townlight_permitting_llms_wrapped", False):
            return
        wrapper = _make_llms_wrapper(route.endpoint)
        route.endpoint = wrapper
        route.dependant.call = wrapper
        route.app = request_response(route.get_route_handler())
        return


def mount_permitting_agent_ready(app: FastAPI) -> AgentAccessStore:
    """Mount Level 0-3 Agent-Ready discovery, policy, MCP, and audit routes."""
    from townlight_permitting import __version__

    store = AgentAccessStore(
        resolve_agent_access_path(),
        valid_scopes=("read",),
        default_policy=load_policy_from_env(ENV_PREFIX),
    )
    app.state.agent_access_store = store
    public_limiter = _PublicRateLimiter()
    app.state.public_rate_limiter = public_limiter

    @app.middleware("http")
    async def _human_only_gate(request: Request, call_next: Any) -> Any:
        raw_path = (request.scope.get("path") or request.url.path).removesuffix("\n")
        root_path = request.scope.get("root_path") or ""
        app_path = "/" + strip_root_prefix(raw_path, root_path).lstrip("/")
        if not is_public_agent_read_path(app_path):
            try:
                assert_human_only_route(request)
            except HumanOnlyAccessError as exc:
                return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
        return await call_next(request)

    @app.middleware("http")
    async def _public_policy_and_rate_limit(request: Request, call_next: Any) -> Any:
        raw_path = (request.scope.get("path") or request.url.path).removesuffix("\n")
        root_path = request.scope.get("root_path") or ""
        app_path = "/" + strip_root_prefix(raw_path, root_path).lstrip("/")
        if not is_public_agent_read_path(app_path) or app_path in _SELF_HANDLED_PATHS:
            return await call_next(request)
        enforce_policy = app_path in _RATE_LIMITED_DISCOVERY_PATHS or matches_public_path(
            raw_path,
            allowed_exact=_ALLOWED_EXACT,
            allowed_prefixes=_ALLOWED_PREFIXES,
            denied_prefixes=_DENIED_PREFIXES,
            root_path=root_path,
        )
        if not enforce_policy:
            return await call_next(request)
        policy = await run_in_threadpool(store.policy)
        if not policy.public_agents_enabled:
            return JSONResponse(
                status_code=403,
                content={
                    "error": {
                        "code": "public_agents_disabled",
                        "message": "Public agent access is disabled by the operator.",
                    }
                },
            )
        client_key = request.client.host if request.client and request.client.host else "unknown"
        allowed, retry_after = public_limiter.check(
            client_key,
            limit_per_minute=policy.rate_limit_per_minute,
        )
        if not allowed:
            return JSONResponse(
                status_code=429,
                content={
                    "error": {
                        "code": "public_rate_limited",
                        "message": "Too many public agent requests. Please slow down.",
                    }
                },
                headers={"Retry-After": str(retry_after)},
            )
        return await call_next(request)

    mount_agent_ready(
        app,
        product_name="Townlight Permitting",
        version=__version__,
        summary=(
            "Permit pre-application and development-review intake support for Townlight."
        ),
        store=store,
        require_operator=require_agent_operator,
        public_routes=PUBLIC_ROUTES,
        allow_robot_paths=(
            "/api/v1/public/",
            "/health",
            "/llms.txt",
            "/townlight_permitting",
            "/api/v1/townlight_permitting/pathway/explain",
            "/api/v1/townlight_permitting/pathway/explain-assisted",
            "/api/v1/townlight_permitting/integrations/mock/development-review",
            "/api/v1/townlight_permitting/submittal/outline",
            "/api/v1/townlight_permitting/export",
        ),
        disallow_robot_paths=(
            "/api/v1/agent/",
            "/api/v1/townlight_permitting/intake",
            "/api/v1/townlight_permitting/staff",
            "/api/v1/townlight_permitting/requirements/lookup",
            "/api/v1/townlight_permitting/context/development-review",
            "/openapi.json",
            "/docs",
            "/redoc",
        ),
        mcp_tools={
            "permitting_health": (
                "read",
                "Return Townlight Permitting health status and version.",
                _permitting_health,
            ),
        },
        enforce_public_policy=False,
        public_rate_limit=False,
        openapi_denied_prefixes=(
            "/api/v1/townlight_permitting/intake",
            "/api/v1/townlight_permitting/staff",
            "/api/v1/townlight_permitting/requirements/lookup",
            "/api/v1/townlight_permitting/context/development-review",
        ),
        docs_url="https://townlight.github.io/manuals/permitting.html",
        repository_url="https://github.com/townlight/permit",
    )
    _wrap_llms_route(app)
    return store
