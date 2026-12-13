"""Authentication: who is making the request (Supabase Auth)."""
import logging

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import Field
from supabase import ClientOptions, create_client
from supabase_auth.errors import AuthApiError, AuthError

from .config import require
from .schemas import Request

router = APIRouter(prefix="/auth")
log = logging.getLogger("uvicorn.error")


def auth_client():
    # A fresh client every time: signing in changes a client's credentials, so it
    # must never be the shared database client or be reused between users.
    options = ClientOptions(auto_refresh_token=False, persist_session=False)
    return create_client(require("SUPABASE_URL"), require("SUPABASE_SECRET_KEY"), options=options).auth


class Credentials(Request):
    email: str = Field(min_length=5, max_length=200)
    # Passwords are used exactly as typed, including any spaces
    model_config = {"str_strip_whitespace": False}
    password: str = Field(min_length=8, max_length=72)


class RefreshIn(Request):
    refresh_token: str = Field(min_length=1)


def session_of(response) -> dict:
    return {
        "access_token": response.session.access_token,
        "refresh_token": response.session.refresh_token,
        "email": response.user.email,
    }


def current_user(authorization: str = Header("")) -> dict:
    """Dependency for protected endpoints. Returns {'id', 'email'} or 401."""
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "Please log in")
    try:
        response = auth_client().get_user(token)
    except AuthError as exc:
        raise HTTPException(401, "Session expired, please log in again") from exc
    if not response or not response.user:
        raise HTTPException(401, "Please log in")
    return {"id": response.user.id, "email": response.user.email}


@router.post("/signup", status_code=201)
def signup(body: Credentials):
    try:
        response = auth_client().sign_up({"email": body.email.strip(), "password": body.password})
    except AuthApiError as exc:
        raise HTTPException(400, exc.message) from exc
    if response.session is None:  # "Confirm email" is on in Supabase
        return {"confirm_email": True}
    return session_of(response)


@router.post("/login")
def login(body: Credentials):
    try:
        response = auth_client().sign_in_with_password(
            {"email": body.email.strip(), "password": body.password})
    except AuthApiError as exc:
        log.info("Login failed: %s", exc.message)
        raise HTTPException(400, exc.message) from exc
    return session_of(response)


@router.post("/refresh")
def refresh(body: RefreshIn):
    try:
        response = auth_client().refresh_session(body.refresh_token)
    except AuthError as exc:
        raise HTTPException(401, "Session expired, please log in again") from exc
    return session_of(response)


@router.get("/me")
def me(user: dict = Depends(current_user)):
    return user
