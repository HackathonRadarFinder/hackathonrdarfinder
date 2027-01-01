"""RBAC contract tests for the seven supported account roles.

These tests verify the existing role dependency policy without changing the
application's authorization definitions. Endpoint-level checks are added once
the R001-R003 contact API dependency branches are integrated into develop.
"""
import pytest

from app.api.deps import (
    require_admin,
    require_coordinator,
    require_data_scientist,
    require_registered_user,
    require_reviewer,
    require_source_manager,
)
from app.schemas.user import UserRole


ROLE_MATRIX = {
    UserRole.VISITOR: {
        "registered": False, "admin": False, "reviewer": False,
        "source_manager": False, "data_scientist": False, "coordinator": False,
    },
    UserRole.USER: {
        "registered": True, "admin": False, "reviewer": False,
        "source_manager": False, "data_scientist": False, "coordinator": False,
    },
    UserRole.INSTITUTION_COORDINATOR: {
        "registered": True, "admin": False, "reviewer": False,
        "source_manager": False, "data_scientist": False, "coordinator": True,
    },
    UserRole.REVIEWER: {
        "registered": True, "admin": False, "reviewer": True,
        "source_manager": False, "data_scientist": False, "coordinator": False,
    },
    UserRole.SOURCE_MANAGER: {
        "registered": True, "admin": False, "reviewer": False,
        "source_manager": True, "data_scientist": False, "coordinator": False,
    },
    UserRole.DATA_SCIENTIST: {
        "registered": True, "admin": False, "reviewer": False,
        "source_manager": False, "data_scientist": True, "coordinator": False,
    },
    UserRole.ADMINISTRATOR: {
        "registered": True, "admin": True, "reviewer": True,
        "source_manager": True, "data_scientist": True, "coordinator": True,
    },
}

GUARDS = {
    "registered": require_registered_user,
    "admin": require_admin,
    "reviewer": require_reviewer,
    "source_manager": require_source_manager,
    "data_scientist": require_data_scientist,
    "coordinator": require_coordinator,
}


@pytest.mark.parametrize("role, expected", ROLE_MATRIX.items(), ids=lambda value: value.value if isinstance(value, UserRole) else None)
def test_seven_role_matrix_matches_existing_dependency_policy(role, expected):
    """Keep the role-to-capability matrix explicit and regression protected."""
    assert set(expected) == set(GUARDS)
    for capability, guard in GUARDS.items():
        assert (role.value in guard.allowed_roles) is expected[capability]


def test_all_seven_roles_are_covered_exactly_once():
    assert set(ROLE_MATRIX) == set(UserRole)
    assert len(ROLE_MATRIX) == 7


@pytest.mark.parametrize("role", list(UserRole))
def test_only_administrator_can_access_admin_user_management(role):
    assert (role.value in require_admin.allowed_roles) is (role is UserRole.ADMINISTRATOR)


@pytest.mark.parametrize("role", list(UserRole))
def test_contact_review_capability_is_reviewer_or_administrator(role):
    assert (role.value in require_reviewer.allowed_roles) is (
        role in {UserRole.REVIEWER, UserRole.ADMINISTRATOR}
    )


@pytest.mark.parametrize("role", list(UserRole))
def test_visitor_is_not_a_registered_user(role):
    assert (role.value in require_registered_user.allowed_roles) is (role is not UserRole.VISITOR)
