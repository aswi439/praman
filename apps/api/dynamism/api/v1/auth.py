"""Phase 12 authentication routes: login, logout, and current session introspection."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ...api.deps import db_session, extract_session_token
from ...services.auth import service as auth_service

router = APIRouter(tags=["auth"])


class LoginRequest(BaseModel):
    user_id: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=200)
    expected_role: str | None = Field(default=None, max_length=20)


@router.get("/auth/me")
def current_user(request: Request, session: Session = Depends(db_session)) -> dict[str, object]:
    auth_service.ensure_default_accounts(session)
    token = extract_session_token(request)
    if not token:
        return {"authenticated": False, "user": None}
    account = auth_service.resolve_session_token(session, token)
    if account is None:
        return {"authenticated": False, "user": None}
    return {"authenticated": True, "user": auth_service.account_to_dict(account)}


@router.post("/auth/login")
def login(
    body: LoginRequest,
    response: Response,
    session: Session = Depends(db_session),
) -> dict[str, object]:
    account, token = auth_service.login_account(
        session,
        user_id=body.user_id,
        password=body.password,
        expected_role=body.expected_role,
    )
    response.set_cookie(
        key=auth_service.SESSION_COOKIE_NAME,
        value=token,
        max_age=auth_service.SESSION_TTL_DAYS * 24 * 60 * 60,
        httponly=True,
        samesite="lax",
        path="/",
    )
    return {
        "authenticated": True,
        "token": token,
        "user": auth_service.account_to_dict(account),
    }


@router.post("/auth/logout")
def logout(
    request: Request,
    response: Response,
    session: Session = Depends(db_session),
) -> dict[str, object]:
    token = extract_session_token(request)
    auth_service.logout_session(session, token)
    response.delete_cookie(key=auth_service.SESSION_COOKIE_NAME, path="/")
    return {"authenticated": False, "user": None}
