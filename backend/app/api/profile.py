

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.core.dependencies import get_db
from app.models.user import User
from app.schemas.auth import ProfileResponse, ProfileUpdateRequest
from app.services.geocoding_service import geocode_delivery_address


router = APIRouter(
    prefix="/profile",
    tags=["User Profile"],
)


def build_profile_response(user: User) -> ProfileResponse:
    return ProfileResponse(
        id=str(user.id),
        name=user.name,
        email=user.email,
        address=user.address,
        city=user.city,
        diet=user.diet,
        allergens=user.allergens or [],
        budget=user.budget,
        lat=user.lat,
        lng=user.lng,
    )


@router.get(
    "",
    response_model=ProfileResponse,
)
def get_profile(
    current_user: User = Depends(get_current_user),
):
    return build_profile_response(current_user)


@router.patch(
    "",
    response_model=ProfileResponse,
)
def update_profile(
    request: ProfileUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    updates = request.model_dump(exclude_unset=True)

    address_changed = (
        "address" in updates or "city" in updates
    )

    if address_changed:
        new_address = updates.get("address", current_user.address)
        new_city = updates.get("city", current_user.city)

        if not new_address or not new_city:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="A delivery address and city are required.",
            )

        latitude, longitude = geocode_delivery_address(
            new_address,
            new_city,
        )

        updates["lat"] = latitude
        updates["lng"] = longitude

    for field, value in updates.items():
        setattr(current_user, field, value)

    try:
        db.commit()
        db.refresh(current_user)
        return build_profile_response(current_user)

    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not update profile",
        ) from error
