from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.dependencies import get_db
from app.schemas.commerce import RestaurantSearchRequest, RestaurantResponse, MenuItemResponse
from app.services.commerce_service import search_restaurants
from app.services.commerce_service import get_restaurant_menu
from app.core.auth import get_current_user
from app.models.user import User


router = APIRouter(
    prefix="/restaurants",
    tags=["Restaurants"],
)


@router.get(
    "",
    response_model=list[RestaurantResponse],
)
def get_restaurants(
    city: str,
    cuisine: str | None = None,
    min_rating: float | None = None,
    price_band: int | None = None,
    is_open: bool = True,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    veg_only: bool = False,
    nonveg_only: bool = False,
    eggetarian_only: bool = False,
    max_eta_minutes: int | None = None,


):
    request = RestaurantSearchRequest(
        city=city,
        cuisine=cuisine,
        min_rating=min_rating,
        price_band=price_band,
        is_open=is_open,
        veg_only=veg_only,
        nonveg_only=nonveg_only,
        eggetarian_only=eggetarian_only,
        max_eta_minutes=max_eta_minutes,
    )
    return search_restaurants(db, current_user, request)

@router.get(
    "/{restaurant_id}/menu",
    response_model=list[MenuItemResponse],
)
def get_menu(
    restaurant_id: str,
    db: Session = Depends(get_db),
):
    return get_restaurant_menu(db, restaurant_id)
