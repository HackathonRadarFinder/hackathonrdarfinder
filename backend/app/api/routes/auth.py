
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import create_access_token
from app.schemas.user import (
    UserCreate,
    UserResponse,
    UserLogin,
    Token,
    TokenPayload,
<<<<<<< HEAD
)
from app.services.auth_service import AuthService
=======
    PasswordResetRequest,
    PasswordResetConfirm,
)
from app.services.auth_service import AuthService
from app.services.password_reset_service import request_otp, confirm_otp
>>>>>>> origin/develop
from app.models.revoked_token import RevokedToken
from app.api.deps import (
    get_current_user,
    get_current_user_token,
    require_admin,
    require_reviewer,
    require_source_manager,
    require_data_scientist,
)


<<<<<<< HEAD
=======
v1_router = APIRouter()
>>>>>>> origin/develop
router = APIRouter(
    prefix="/auth",
    tags=["Authentication & RBAC"],
)


<<<<<<< HEAD
@router.get("/status")
=======
@v1_router.get("/status")
>>>>>>> origin/develop
async def auth_status():
    return {
        "message": "Authentication API is ready"
    }


<<<<<<< HEAD
@router.post(
=======
@v1_router.post(
>>>>>>> origin/develop
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    user_in: UserCreate,
    db: Session = Depends(get_db),
):
    """Register a regular user in the database."""
    return AuthService.register_user(user_in, db)


<<<<<<< HEAD
@router.post("/login", response_model=Token)
=======
@v1_router.post("/login", response_model=Token)
>>>>>>> origin/develop
def login(
    credentials: UserLogin,
    db: Session = Depends(get_db),
):
    """Authenticate a user against the database."""
    user = AuthService.authenticate_user(credentials, db)

    role = AuthService.get_primary_role(user)

    access_token = create_access_token(
        subject=str(user.id),
        role=role,
<<<<<<< HEAD
=======
        token_version=user.token_version,
>>>>>>> origin/develop
    )

    return Token(
        access_token=access_token,
        token_type="bearer",
        role=role,
    )


<<<<<<< HEAD
@router.get("/me", response_model=UserResponse)
=======
@v1_router.post('/password-reset/request')
def request_password_reset(body: PasswordResetRequest, db: Session = Depends(get_db)):
    """Send a non-enumerating email OTP only when separately configured."""
    return request_otp(str(body.email), db)


@v1_router.post('/password-reset/confirm')
def confirm_password_reset(body: PasswordResetConfirm, db: Session = Depends(get_db)):
    """Consume OTP, replace bcrypt password and revoke all earlier JWTs."""
    return confirm_otp(str(body.email), body.code, body.new_password, db)


@v1_router.get("/me", response_model=UserResponse)
>>>>>>> origin/develop
def get_me(
    current_user=Depends(get_current_user),
):
    """Return the current authenticated user."""
    return current_user


<<<<<<< HEAD
@router.post("/logout", status_code=status.HTTP_200_OK)
=======
@v1_router.post("/logout", status_code=status.HTTP_200_OK)
>>>>>>> origin/develop
def logout(
    token_data: TokenPayload = Depends(get_current_user_token),
    db: Session = Depends(get_db),
):
    """Persist revocation across restarts and workers sharing the database."""
    db.add(RevokedToken(
        jti=token_data.jti,
        expires_at=datetime.fromtimestamp(token_data.exp, timezone.utc),
    ))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        # Concurrent logout may have already persisted the same JTI.
        if db.get(RevokedToken, token_data.jti) is None:
            raise

    return {
        "message": "Successfully logged out. Session revoked."
    }


<<<<<<< HEAD
@router.get("/admin-only")
=======
@v1_router.get("/admin-only")
>>>>>>> origin/develop
def admin_area(
    token_data: TokenPayload = Depends(require_admin),
):
    return {
        "message": "Admin access granted",
        "role": token_data.role,
    }


<<<<<<< HEAD
@router.get("/reviewer-only")
=======
@v1_router.get("/reviewer-only")
>>>>>>> origin/develop
def reviewer_area(
    token_data: TokenPayload = Depends(require_reviewer),
):
    return {
        "message": "Reviewer access granted",
        "role": token_data.role,
    }


<<<<<<< HEAD
@router.get("/source-manager-only")
=======
@v1_router.get("/source-manager-only")
>>>>>>> origin/develop
def source_manager_area(
    token_data: TokenPayload = Depends(require_source_manager),
):
    return {
        "message": "Source manager access granted",
        "role": token_data.role,
    }


<<<<<<< HEAD
@router.get("/data-scientist-only")
=======
@v1_router.get("/data-scientist-only")
>>>>>>> origin/develop
def data_scientist_area(
    token_data: TokenPayload = Depends(require_data_scientist),
):
    return {
        "message": "Data scientist access granted",
        "role": token_data.role,
    }
<<<<<<< HEAD
=======


router.include_router(v1_router)
>>>>>>> origin/develop
