"""Authentication, supervisor account management, and supervisor review request services."""

from __future__ import annotations

from .service import (
    DEFAULT_ADMIN_EMP_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_USER_ID,
    account_to_dict,
    approve_review_request,
    create_review_request,
    create_supervisor,
    ensure_default_admin,
    get_review_request_detail,
    hash_password,
    is_admin_approved_for_artifact,
    list_review_requests,
    list_supervisors,
    login_account,
    logout_session,
    reject_review_request,
    resolve_session_token,
    supervisor_security_assessment,
    update_supervisor,
    verify_password,
)

__all__ = [
    "DEFAULT_ADMIN_EMP_ID",
    "DEFAULT_ADMIN_NAME",
    "DEFAULT_ADMIN_USER_ID",
    "account_to_dict",
    "approve_review_request",
    "create_review_request",
    "create_supervisor",
    "ensure_default_admin",
    "get_review_request_detail",
    "hash_password",
    "is_admin_approved_for_artifact",
    "list_review_requests",
    "list_supervisors",
    "login_account",
    "logout_session",
    "reject_review_request",
    "resolve_session_token",
    "supervisor_security_assessment",
    "update_supervisor",
    "verify_password",
]
