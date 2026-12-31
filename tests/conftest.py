"""Configure test isolation for Townlight Permitting tests."""

import os
import tempfile
from pathlib import Path

import pytest

os.environ.pop("TOWNLIGHT_PROFILE_ROOT", None)
os.environ.pop("TOWNLIGHT_PERMITTING_INTAKE_DB_URL", None)
os.environ.pop("TOWNLIGHT_PERMITTING_STAFF_API_KEY", None)
os.environ.pop("TOWNLIGHT_PERMITTING_PUBLIC_AGENTS_ENABLED", None)
os.environ.pop("TOWNLIGHT_PERMITTING_AI_TRAINING_ALLOWED", None)
os.environ.pop("TOWNLIGHT_PERMITTING_DELEGATED_AGENTS_ENABLED", None)
os.environ.pop("TOWNLIGHT_PERMITTING_AGENT_RATE_LIMIT_PER_MINUTE", None)
os.environ["TOWNLIGHT_PERMITTING_AGENT_ACCESS_PATH"] = str(
    Path(tempfile.gettempdir())
    / "townlight-agent-access"
    / f"townlight-permitting-test-{os.getpid()}.json"
)
os.environ["TOWNLIGHT_PERMITTING_TESTING"] = "1"

import townlight_permitting.main as main_module


@pytest.fixture(autouse=True)
def _reset_public_rate_limiter():
    limiter = getattr(main_module.app.state, "public_rate_limiter", None)
    if limiter is not None:
        limiter.reset()
    main_module._dispose_intake_repository()
    main_module._intake_db_url = None
    yield
    main_module._dispose_intake_repository()
    main_module._intake_db_url = None
