"""Models package."""

# Import all models so Base.metadata is populated for create_all().
from app.models import (  # noqa: F401
    api_spec,
    endpoint,
    finding,
    project,
    rbac_test_plan,
    run,
    run_result,
    suggestion,
    test_case,
    test_identity,
    user,
)
