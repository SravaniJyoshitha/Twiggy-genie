from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.cart import Cart
from app.models.cart_item import CartItem
from app.models.order_confirmation import OrderConfirmation
from app.models.user import User
from app.schemas.commerce import OrderPreviewResponse


CONFIRMATION_TTL_MINUTES = 5


def create_order_confirmation(
    db: Session,
    user: User,
    preview: OrderPreviewResponse,
) -> str:
    cart = db.execute(
        select(Cart)
        .where(Cart.user_id == user.id)
    ).scalar_one_or_none()

    if cart is None:
        raise HTTPException(status_code=400, detail="Cart not found")

    cart_items = db.execute(
        select(CartItem)
        .where(CartItem.cart_id == cart.id)
    ).scalars().all()

    if not cart_items:
        raise HTTPException(status_code=400, detail="Cart is empty")

    snapshot = sorted(
        [
            {
                "dish_id": item.dish_id,
                "quantity": item.quantity,
                "unit_price": str(item.unit_price),
            }
            for item in cart_items
        ],
        key=lambda item: item["dish_id"],
    )

    confirmation = OrderConfirmation(
        user_id=user.id,
        cart_snapshot=snapshot,
        total_amount=preview.total_amount,
        expires_at=datetime.now(timezone.utc)
        + timedelta(minutes=CONFIRMATION_TTL_MINUTES),
    )

    db.add(confirmation)
    db.commit()
    db.refresh(confirmation)

    return str(confirmation.id)


def validate_order_confirmation(
    db: Session,
    user: User,
    confirmation_id: str,
) -> None:
    try:
        confirmation_uuid = UUID(confirmation_id)
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=400,
            detail="Invalid confirmation ID",
        )

    confirmation = db.execute(
        select(OrderConfirmation)
        .where(
            OrderConfirmation.id == confirmation_uuid,
            OrderConfirmation.user_id == user.id,
        )
        .with_for_update()
    ).scalar_one_or_none()

    if confirmation is None:
        raise HTTPException(
            status_code=400,
            detail="Confirmation not found",
        )

    now = datetime.now(timezone.utc)

    if confirmation.used_at is not None:
        raise HTTPException(
            status_code=400,
            detail="Confirmation has already been used",
        )

    if confirmation.expires_at <= now:
        raise HTTPException(
            status_code=400,
            detail="Confirmation has expired; preview your order again",
        )

    cart = db.execute(
        select(Cart)
        .where(Cart.user_id == user.id)
    ).scalar_one_or_none()

    if cart is None:
        raise HTTPException(
            status_code=400,
            detail="Cart has changed; preview your order again",
        )

    cart_items = db.execute(
        select(CartItem)
        .where(CartItem.cart_id == cart.id)
    ).scalars().all()

    current_snapshot = sorted(
        [
            {
                "dish_id": item.dish_id,
                "quantity": item.quantity,
                "unit_price": str(item.unit_price),
            }
            for item in cart_items
        ],
        key=lambda item: item["dish_id"],
    )

    if current_snapshot != confirmation.cart_snapshot:
        raise HTTPException(
            status_code=400,
            detail="Cart has changed; preview your order again",
        )

    confirmation.used_at = now
    db.flush()
