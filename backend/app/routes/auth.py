"""Registration, login, and current-user endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_session
from app.models import User
from app.rate_limit import limiter
from app.schemas import Credentials, TokenResponse, UserResponse
from app.security import create_access_token, hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


def _public_user(user: User) -> UserResponse:
    return UserResponse(id=user.id, email=user.email)


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("5/minute")
def register(request: Request, credentials: Credentials, session: Session = Depends(get_session)) -> UserResponse:
    email = str(credentials.email).lower()
    if session.query(User).filter_by(email=email).first() is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    user = User(email=email, password_hash=hash_password(credentials.password))
    session.add(user)
    try:
        session.commit()
        session.refresh(user)
    except IntegrityError as exc:
        # The database unique constraint also protects simultaneous registrations.
        session.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered") from exc
    return _public_user(user)


@router.post("/login", response_model=TokenResponse)
@limiter.limit("5/minute")
def login(request: Request, credentials: Credentials, session: Session = Depends(get_session)) -> TokenResponse:
    email = str(credentials.email).lower()
    user = session.query(User).filter_by(email=email).first()
    # Use the same public error for unknown emails and wrong passwords.
    if user is None or not verify_password(credentials.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    token = create_access_token(str(user.id))
    return TokenResponse(access_token=token)


@router.get("/me", response_model=UserResponse)
@limiter.limit("120/minute")
def read_current_user(request: Request, user: User = Depends(get_current_user)) -> UserResponse:
    return _public_user(user)
