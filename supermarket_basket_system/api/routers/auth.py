"""Sign-in routes: email one-time code, Google, current user, sign-out."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from basket_system.auth import AuthError, AuthService, RateLimitedError
from basket_system.google_auth import verify_id_token
from basket_system.repository import RecordConflictError, RecordNotFoundError

from ..auth import bearer_token, current_user, get_auth
from ..schemas import AuthConfig, CodeIn, EmailIn, GoogleIn, MemberChoice, SessionOut, User
from ..settings import google_client_id

router = APIRouter(prefix="/auth", tags=["auth"])


def _session(session) -> SessionOut:
    return SessionOut(token=session.token, expires_at=session.expires_at, user=User(**session.user))


@router.get("/config", response_model=AuthConfig)
def config() -> AuthConfig:
    """Which sign-in methods the frontend should offer."""
    return AuthConfig(email_code=True, google_client_id=google_client_id())


@router.post("/otp/request", status_code=status.HTTP_202_ACCEPTED)
def request_code(body: EmailIn, auth: AuthService = Depends(get_auth)) -> dict:
    """Always 202 for a well-formed email, known or not (no account discovery)."""
    try:
        auth.request_code(body.email)
    except RateLimitedError as exc:
        raise HTTPException(429, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"message": "If that address can sign in, a code is on its way."}


@router.post("/otp/verify", response_model=SessionOut)
def verify_code(body: CodeIn, auth: AuthService = Depends(get_auth)) -> SessionOut:
    try:
        return _session(auth.verify_code(body.email, body.code))
    except AuthError as exc:
        raise HTTPException(401, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def get_google_verifier():
    """Replaced in tests so they never call Google."""
    return verify_id_token


@router.post("/google", response_model=SessionOut)
def google(body: GoogleIn, auth: AuthService = Depends(get_auth), verify=Depends(get_google_verifier)) -> SessionOut:
    client_id = google_client_id()
    if not client_id:
        raise HTTPException(404, "Google sign-in is not set up on this server")
    try:
        return _session(auth.sign_in_with_google(verify(body.id_token, client_id)))
    except AuthError as exc:
        raise HTTPException(401, str(exc)) from exc


@router.get("/me", response_model=User)
def me(user: dict = Depends(current_user)) -> dict:
    return user


@router.post("/member", response_model=User)
def choose_member(body: MemberChoice, user: dict = Depends(current_user),
                  auth: AuthService = Depends(get_auth)) -> dict:
    """A new shopper claims an existing member number, or gets a new one."""
    try:
        return auth.choose_member(user, body.member_id)
    except RecordNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except RecordConflictError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, auth: AuthService = Depends(get_auth)) -> Response:
    token = bearer_token(request)
    if token:
        auth.sign_out(token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
