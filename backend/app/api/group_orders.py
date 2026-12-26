
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.core.dependencies import get_db
from app.models.user import User
from app.schemas.group_orders import (
    AddGroupOrderItemRequest,
    ConfirmGroupOrderRequest,
)
from app.services.group_order_service import (
    create_group_order,
    join_group_order,
    add_group_order_item,
    get_group_order,
    preview_group_order,
    confirm_group_order,
)

router = APIRouter(
    prefix="/group-orders",
    tags=["Group Orders"],
)


@router.post("")
def create_group(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return create_group_order(db, user)


@router.post("/join/{invite_token}")
def join_group(
    invite_token: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return join_group_order(db, user, invite_token)


@router.post("/{group_order_id}/items")
def add_item(
    group_order_id: str,
    request: AddGroupOrderItemRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return add_group_order_item(
        db,
        group_order_id,
        user,
        request.dish_id,
        request.quantity,
    )


@router.get("/{group_order_id}")
def view_group(
    group_order_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return get_group_order(db, group_order_id, user)


@router.post("/{group_order_id}/preview")
def preview_group(
    group_order_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return preview_group_order(db, group_order_id, user)


@router.post("/{group_order_id}/confirm")
def confirm_group(
    group_order_id: str,
    request: ConfirmGroupOrderRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return confirm_group_order(
        db,
        group_order_id,
        user,
        request.checkout_token,
    )
