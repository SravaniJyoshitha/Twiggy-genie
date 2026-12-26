

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import (
    generate_access_token,
    hash_access_token,
    hash_password,
    verify_password,
)
from app.models.auth_token import AuthToken
from app.models.user import User
from app.schemas.auth import SignupRequest, LoginRequest, AuthResponse
from app.services.geocoding_service import geocode_delivery_address


def signup(db: Session, request: SignupRequest) -> AuthResponse:
    existing_user = db.execute(
        select(User).where(User.email == request.email)
    ).scalar_one_or_none()

    if existing_user is not None:
        raise ValueError("An account with this email already exists")

    # Resolve the actual delivery address, rather than trusting
    # client-supplied coordinates or using the city centroid.
    latitude, longitude = geocode_delivery_address(
        request.address,
        request.city,
    )

    user = User(
        name=request.name,
        email=request.email,
        password_hash=hash_password(request.password),
        address=request.address,
        city=request.city,
        diet=request.diet,
        allergens=request.allergens,
        budget=request.budget,
        lat=latitude,
        lng=longitude,
        is_eval_user=False,
    )

    try:
        db.add(user)
        db.flush()

        token, expires_at = generate_access_token(user.id)

        auth_token = AuthToken(
            user_id=user.id,
            token_hash=hash_access_token(token),
            expires_at=expires_at,
        )

        db.add(auth_token)
        db.commit()

        return AuthResponse(token=token)

    except Exception:
        db.rollback()
        raise


def login(db: Session, request: LoginRequest) -> AuthResponse:
    user = db.execute(
        select(User).where(User.email == request.email)
    ).scalar_one_or_none()

    if (
        user is None
        or user.password_hash is None
        or not verify_password(request.password, user.password_hash)
    ):
        raise ValueError("Invalid email or password")

    try:
        token, expires_at = generate_access_token(user.id)

        auth_token = AuthToken(
            user_id=user.id,
            token_hash=hash_access_token(token),
            expires_at=expires_at,
        )

        db.add(auth_token)
        db.commit()

        return AuthResponse(token=token)

    except Exception:
        db.rollback()
        raise
