
from sqlalchemy.orm import Session

from app.core.security import (
    generate_access_token,
    hash_access_token,
)
from app.models.auth_token import AuthToken
from app.models.user import User
from app.schemas.eval import EvalTokenRequest, EvalTokenResponse
from app.services.location_service import get_city_centroid


def create_eval_token(
    db: Session,
    request: EvalTokenRequest,
) -> EvalTokenResponse:

    if request.lat is not None and request.lng is not None:
        latitude = request.lat
        longitude = request.lng
    else:
        coordinates = get_city_centroid(db, request.city)

        if coordinates is None:
            latitude = None
            longitude = None
        else:
            latitude, longitude = coordinates

    user = User(
        city=request.city,
        diet=request.diet,
        allergens=request.allergens,
        budget=request.budget,
        lat=latitude,
        lng=longitude,
        is_eval_user=True,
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

        return EvalTokenResponse(token=token)

    except Exception:
        db.rollback()
        raise
