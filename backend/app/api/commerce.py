

from fastapi import APIRouter, Depends, status, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.core.dependencies import get_db
from app.models.user import User
from app.models.order import Order
from app.schemas.commerce import (
    AddToCartRequest,
    CartResponse,
    RestaurantSearchRequest,
    RestaurantResponse,
    OrderPreviewResponse,
    OrderResponse,
    OrderTrackingResponse,
)

from app.services.commerce_service import (
    add_to_cart,
    view_cart,
    search_restaurants,
    preview_order,
    place_order,
    track_order,
    cancel_order,
)


router = APIRouter(
    prefix="/cart",
    tags=["Commerce - Cart"],
)


@router.post(
    "/items",
    response_model=CartResponse,
    status_code=status.HTTP_200_OK,
)
def add_cart_item(
    request: AddToCartRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return add_to_cart(db, current_user, request)


@router.get(
    "",
    response_model=CartResponse,
)
def get_cart(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return view_cart(db, current_user)


@router.post(
    "/preview",
    response_model=OrderPreviewResponse,
)
def preview_cart_order(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return preview_order(db, current_user)


@router.post("/orders", response_model=OrderResponse)
def create_order(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return place_order(db, current_user)


@router.get(
    "/orders/latest",
    response_model=OrderTrackingResponse,
)
def get_latest_order(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    statement = (
        select(Order.id)
        .where(Order.user_id == current_user.id)
        .order_by(Order.created_at.desc())
        .limit(1)
    )

    order_id = db.execute(statement).scalar_one_or_none()

    if order_id is None:
        raise HTTPException(
            status_code=404,
            detail="No orders found.",
        )

    return track_order(db, current_user, str(order_id))


@router.get(
    "/orders/{order_id}",
    response_model=OrderTrackingResponse,
)
def get_order_status(
    order_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return track_order(db, current_user, order_id)


@router.post(
    "/orders/{order_id}/cancel",
    response_model=OrderTrackingResponse,
)
def cancel_customer_order(
    order_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return cancel_order(db, current_user, order_id)
