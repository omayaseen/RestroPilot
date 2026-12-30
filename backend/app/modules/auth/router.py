from fastapi import APIRouter, status

from app.api.deps import CurrentUser, DbSession
from app.modules.auth.schemas import (
    AuthTokenResponse,
    LoginRequest,
    LogoutRequest,
    LogoutResponse,
    RefreshTokenRequest,
    RegisterRequest,
    UserProfileResponse,
)
from app.modules.auth.service import (
    authenticate_user,
    build_user_profile,
    logout_user,
    register_customer,
    rotate_refresh_token,
)

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, db: DbSession) -> AuthTokenResponse:
    """Register a new global customer account and issue JWT tokens."""
    return await register_customer(db, payload)


@router.post("/login", response_model=AuthTokenResponse)
async def login(payload: LoginRequest, db: DbSession) -> AuthTokenResponse:
    """Authenticate an existing user and issue JWT tokens."""
    return await authenticate_user(db, email=payload.email, password=payload.password)


@router.post("/refresh", response_model=AuthTokenResponse)
async def refresh(payload: RefreshTokenRequest, db: DbSession) -> AuthTokenResponse:
    """Rotate a valid refresh token and issue a fresh token pair."""
    return await rotate_refresh_token(db, payload.refresh_token)


@router.post("/logout", response_model=LogoutResponse)
async def logout(payload: LogoutRequest, db: DbSession) -> LogoutResponse:
    """Revoke a refresh token to end the session."""
    await logout_user(db, payload.refresh_token)
    return LogoutResponse(message="Logged out successfully")


@router.get("/me", response_model=UserProfileResponse)
async def me(current_user: CurrentUser, db: DbSession) -> UserProfileResponse:
    """Return the authenticated user's profile and active restaurant memberships."""
    return await build_user_profile(db, current_user)
