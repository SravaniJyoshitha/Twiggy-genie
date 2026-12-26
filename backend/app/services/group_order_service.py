
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
import hmac
import secrets
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.group_order import GroupOrder, GroupOrderItem, GroupOrderMember
from app.models.user import User
from app.models.restaurant import Restaurant
from app.models.dish import Dish
from app.models.order import Order
from app.models.order_item import OrderItem
from app.services.commerce_service import (
    calculate_distance_km,
    calculate_eta_minutes,
)
from app.schemas.group_orders import (
    CreateGroupOrderResponse,
    JoinGroupOrderResponse,
    GroupOrderResponse,
    GroupOrderPreviewResponse,
    GroupOrderMemberResponse,
    GroupOrderItemResponse,
)

GROUP_ORDER_TTL_HOURS = 2
CHECKOUT_TTL_MINUTES = 5


def _now():
    return datetime.now(timezone.utc)


def _hash_token(token: str) -> str:
    return sha256(token.encode("utf-8")).hexdigest()


def _get_group(db: Session, group_order_id: str, lock: bool = False):
    try:
        group_id = UUID(group_order_id)
    except ValueError:
        raise HTTPException(400, "Invalid group order ID")

    statement = select(GroupOrder).where(GroupOrder.id == group_id)

    if lock:
        statement = statement.with_for_update()

    group = db.execute(statement).scalar_one_or_none()

    if group is None:
        raise HTTPException(404, "Group order not found")

    now = _now()

    if group.status in ("OPEN", "CHECKOUT_PENDING") and group.expires_at <= now:
        group.status = "EXPIRED"
        db.commit()
        raise HTTPException(400, "This group order has expired")

    if (
        group.status == "CHECKOUT_PENDING"
        and group.checkout_expires_at
        and group.checkout_expires_at <= now
    ):
        group.status = "OPEN"
        group.checkout_token_hash = None
        group.checkout_snapshot = None
        group.checkout_expires_at = None
        db.commit()

    return group


def _require_member(db: Session, group: GroupOrder, user: User):
    membership = db.execute(
        select(GroupOrderMember).where(
            GroupOrderMember.group_order_id == group.id,
            GroupOrderMember.user_id == user.id,
        )
    ).scalar_one_or_none()

    if membership is None:
        raise HTTPException(403, "You are not a member of this group order")


def _require_creator(group: GroupOrder, user: User):
    if group.creator_user_id != user.id:
        raise HTTPException(403, "Only the group creator can perform checkout")


def _check_diet_and_allergens(user: User, dish: Dish):
    diet = user.diet.lower()
    veg_type = dish.veg_type.lower()

    if diet == "veg" and veg_type != "veg":
        raise HTTPException(400, f"{dish.name} does not match a vegetarian profile")

    if diet == "jain" and (veg_type != "veg" or not dish.jain_friendly):
        raise HTTPException(400, f"{dish.name} does not match a Jain profile")

    if diet == "eggetarian" and veg_type not in ("veg", "egg"):
        raise HTTPException(400, f"{dish.name} does not match an eggetarian profile")

    user_allergens = {
        value.strip().lower()
        for value in (user.allergens or [])
        if value and value.strip()
    }
    dish_allergens = {
        value.strip().lower()
        for value in (dish.allergens or [])
        if value and value.strip()
    }

    conflicts = user_allergens.intersection(dish_allergens)

    if conflicts:
        raise HTTPException(
            400,
            f"{dish.name} contains an allergen in the member's profile",
        )


def _check_member_budget(
    db: Session,
    group: GroupOrder,
    user: User,
    dish: Dish,
    quantity: int,
):
    if user.budget is None:
        return

    current_total = db.execute(
        select(func.coalesce(func.sum(GroupOrderItem.quantity * GroupOrderItem.unit_price), 0)).where(
            GroupOrderItem.group_order_id == group.id,
            GroupOrderItem.contributor_user_id == user.id,
        )
    ).scalar_one()

    new_total = Decimal(str(current_total)) + (
        Decimal(str(dish.price)) * quantity
    )

    if new_total > Decimal(str(user.budget)):
        raise HTTPException(
            400,
            "This item would exceed your personal food budget for the group order",
        )


def create_group_order(
    db: Session,
    user: User,
) -> CreateGroupOrderResponse:
    invite_token = secrets.token_urlsafe(32)

    group = GroupOrder(
        creator_user_id=user.id,
        invite_token_hash=_hash_token(invite_token),
        status="OPEN",
        expires_at=_now() + timedelta(hours=GROUP_ORDER_TTL_HOURS),
    )

    db.add(group)
    db.flush()

    db.add(
        GroupOrderMember(
            group_order_id=group.id,
            user_id=user.id,
        )
    )

    db.commit()
    db.refresh(group)

    return CreateGroupOrderResponse(
        group_order_id=str(group.id),
        invite_token=invite_token,
        invite_path=f"/group/{invite_token}",
        status=group.status,
        expires_at=group.expires_at,
    )


def join_group_order(
    db: Session,
    user: User,
    invite_token: str,
) -> JoinGroupOrderResponse:
    group = db.execute(
        select(GroupOrder).where(
            GroupOrder.invite_token_hash == _hash_token(invite_token)
        )
    ).scalar_one_or_none()

    if group is None:
        raise HTTPException(404, "Invalid group invitation")

    group = _get_group(db, str(group.id))

    if group.status != "OPEN":
        raise HTTPException(400, "This group order is not accepting members")

    existing = db.execute(
        select(GroupOrderMember).where(
            GroupOrderMember.group_order_id == group.id,
            GroupOrderMember.user_id == user.id,
        )
    ).scalar_one_or_none()

    if existing is None:
        db.add(
            GroupOrderMember(
                group_order_id=group.id,
                user_id=user.id,
            )
        )
        db.commit()

    member_count = db.execute(
        select(func.count()).select_from(GroupOrderMember).where(
            GroupOrderMember.group_order_id == group.id
        )
    ).scalar_one()

    return JoinGroupOrderResponse(
        group_order_id=str(group.id),
        status=group.status,
        member_count=member_count,
    )


def add_group_order_item(
    db: Session,
    group_order_id: str,
    user: User,
    dish_id: str,
    quantity: int,
):
    group = _get_group(db, group_order_id, lock=True)
    _require_member(db, group, user)

    if group.status != "OPEN":
        raise HTTPException(400, "This group order is not accepting items")

    dish = db.get(Dish, dish_id)

    if dish is None:
        raise HTTPException(404, "Dish not found")

    restaurant = db.get(Restaurant, dish.restaurant_id)

    if restaurant is None or not restaurant.is_open:
        raise HTTPException(400, "This restaurant is currently closed")

    if group.restaurant_id and group.restaurant_id != dish.restaurant_id:
        raise HTTPException(
            400,
            "All group order items must come from the same restaurant",
        )

    _check_diet_and_allergens(user, dish)

    existing_quantity = db.execute(
        select(func.coalesce(func.sum(GroupOrderItem.quantity), 0)).where(
            GroupOrderItem.group_order_id == group.id,
            GroupOrderItem.dish_id == dish.id,
        )
    ).scalar_one()

    if existing_quantity + quantity > 20:
        raise HTTPException(400, "Maximum group quantity for a dish is 20")

    _check_member_budget(db, group, user, dish, quantity)

    group.restaurant_id = dish.restaurant_id

    db.add(
        GroupOrderItem(
            group_order_id=group.id,
            contributor_user_id=user.id,
            dish_id=dish.id,
            quantity=quantity,
            unit_price=dish.price,
        )
    )

    db.commit()

    return get_group_order(db, group_order_id, user)


def get_group_order(
    db: Session,
    group_order_id: str,
    user: User,
) -> GroupOrderResponse:
    group = _get_group(db, group_order_id)
    _require_member(db, group, user)

    restaurant = (
        db.get(Restaurant, group.restaurant_id)
        if group.restaurant_id
        else None
    )

    members = db.execute(
        select(GroupOrderMember, User)
        .join(User, User.id == GroupOrderMember.user_id)
        .where(GroupOrderMember.group_order_id == group.id)
    ).all()

    items = db.execute(
        select(GroupOrderItem, User, Dish)
        .join(User, User.id == GroupOrderItem.contributor_user_id)
        .join(Dish, Dish.id == GroupOrderItem.dish_id)
        .where(GroupOrderItem.group_order_id == group.id)
        .order_by(GroupOrderItem.id)
    ).all()

    item_responses = [
        GroupOrderItemResponse(
            dish_id=item.dish_id,
            dish_name=dish.name,
            contributor_user_id=str(item.contributor_user_id),
            contributor_name=contributor.name,
            quantity=item.quantity,
            unit_price=item.unit_price,
            line_total=item.unit_price * item.quantity,
        )
        for item, contributor, dish in items
    ]

    member_responses = [
        GroupOrderMemberResponse(
            user_id=str(member.user_id),
            name=member_user.name,
            joined_at=member.joined_at,
        )
        for member, member_user in members
    ]

    subtotal = sum(
        (item.line_total for item in item_responses),
        Decimal("0.00"),
    )

    return GroupOrderResponse(
        group_order_id=str(group.id),
        restaurant_id=group.restaurant_id,
        restaurant_name=restaurant.name if restaurant else None,
        status=group.status,
        expires_at=group.expires_at,
        members=member_responses,
        items=item_responses,
        subtotal=subtotal,
        item_count=sum(item.quantity for item in item_responses),
    )


def _build_checkout_snapshot(items):
    return sorted(
        [
            {
                "item_id": str(item.id),
                "contributor_user_id": str(item.contributor_user_id),
                "dish_id": item.dish_id,
                "quantity": item.quantity,
                "unit_price": str(item.unit_price),
            }
            for item in items
        ],
        key=lambda entry: entry["item_id"],
    )


def preview_group_order(
    db: Session,
    group_order_id: str,
    user: User,
) -> GroupOrderPreviewResponse:
    group = _get_group(db, group_order_id, lock=True)
    _require_creator(group, user)

    if group.status != "OPEN":
        raise HTTPException(400, "This group order cannot be checked out")

    items = db.execute(
        select(GroupOrderItem).where(
            GroupOrderItem.group_order_id == group.id
        )
    ).scalars().all()

    if not items:
        raise HTTPException(400, "The group order is empty")

    restaurant = db.get(Restaurant, group.restaurant_id)

    if restaurant is None or not restaurant.is_open:
        raise HTTPException(400, "The restaurant is currently closed")

    if user.lat is None or user.lng is None:
        raise HTTPException(400, "Add your delivery location before checkout")

    subtotal = Decimal("0.00")
    max_prep_minutes = 0
    item_responses = []

    for item in items:
        dish = db.get(Dish, item.dish_id)
        contributor = db.get(User, item.contributor_user_id)

        if dish is None or contributor is None:
            raise HTTPException(400, "A group order item is no longer available")

        if dish.restaurant_id != group.restaurant_id:
            raise HTTPException(400, "Group order contains an invalid restaurant item")

        if Decimal(str(dish.price)) != Decimal(str(item.unit_price)):
            raise HTTPException(
                400,
                f"The price of {dish.name} has changed. Remove and add it again.",
            )

        _check_diet_and_allergens(contributor, dish)

        line_total = item.unit_price * item.quantity
        subtotal += line_total
        max_prep_minutes = max(max_prep_minutes, dish.prep_minutes)

        item_responses.append(
            GroupOrderItemResponse(
                dish_id=item.dish_id,
                dish_name=dish.name,
                contributor_user_id=str(item.contributor_user_id),
                contributor_name=contributor.name,
                quantity=item.quantity,
                unit_price=item.unit_price,
                line_total=line_total,
            )
        )

    for member_id in {
        item.contributor_user_id for item in items
    }:
        contributor = db.get(User, member_id)

        if contributor.budget is not None:
            contribution = sum(
                (
                    item.unit_price * item.quantity
                    for item in items
                    if item.contributor_user_id == member_id
                ),
                Decimal("0.00"),
            )

            if contribution > Decimal(str(contributor.budget)):
                raise HTTPException(
                    400,
                    "A member's contribution exceeds their personal budget",
                )

    distance = calculate_distance_km(
        user.lat,
        user.lng,
        restaurant.lat,
        restaurant.lng,
    )
    eta = calculate_eta_minutes(max_prep_minutes, distance)

    checkout_token = secrets.token_urlsafe(32)
    checkout_expiry = _now() + timedelta(minutes=CHECKOUT_TTL_MINUTES)

    group.checkout_token_hash = _hash_token(checkout_token)
    group.checkout_snapshot = _build_checkout_snapshot(items)
    group.checkout_expires_at = checkout_expiry
    group.status = "CHECKOUT_PENDING"

    db.commit()

    return GroupOrderPreviewResponse(
        group_order_id=str(group.id),
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.name,
        items=item_responses,
        subtotal=subtotal,
        total_amount=subtotal,
        eta_minutes=eta,
        item_count=sum(item.quantity for item in items),
        checkout_token=checkout_token,
        checkout_expires_at=checkout_expiry,
    )


def confirm_group_order(
    db: Session,
    group_order_id: str,
    user: User,
    checkout_token: str,
):
    group = _get_group(db, group_order_id, lock=True)
    _require_creator(group, user)

    if group.status != "CHECKOUT_PENDING":
        raise HTTPException(400, "No active group checkout confirmation")

    if (
        group.checkout_expires_at is None
        or group.checkout_expires_at <= _now()
    ):
        raise HTTPException(400, "Checkout confirmation has expired")

    expected_hash = group.checkout_token_hash or ""
    supplied_hash = _hash_token(checkout_token)

    if not hmac.compare_digest(expected_hash, supplied_hash):
        raise HTTPException(400, "Invalid checkout confirmation token")

    items = db.execute(
        select(GroupOrderItem).where(
            GroupOrderItem.group_order_id == group.id
        )
    ).scalars().all()

    if _build_checkout_snapshot(items) != group.checkout_snapshot:
        raise HTTPException(
            409,
            "The group order changed after preview. Please preview again.",
        )

    restaurant = db.get(Restaurant, group.restaurant_id)

    if restaurant is None or not restaurant.is_open:
        raise HTTPException(400, "The restaurant is currently closed")

    subtotal = Decimal("0.00")
    max_prep_minutes = 0
    aggregated = {}

    for item in items:
        dish = db.get(Dish, item.dish_id)
        contributor = db.get(User, item.contributor_user_id)

        if dish is None or contributor is None:
            raise HTTPException(400, "A group order item is no longer available")

        if dish.restaurant_id != group.restaurant_id:
            raise HTTPException(400, "Invalid restaurant in group order")

        if Decimal(str(dish.price)) != Decimal(str(item.unit_price)):
            raise HTTPException(400, f"The price of {dish.name} has changed")

        _check_diet_and_allergens(contributor, dish)

        line_total = item.unit_price * item.quantity
        subtotal += line_total
        max_prep_minutes = max(max_prep_minutes, dish.prep_minutes)

        if dish.id not in aggregated:
            aggregated[dish.id] = {
                "dish": dish,
                "quantity": 0,
                "unit_price": item.unit_price,
            }

        aggregated[dish.id]["quantity"] += item.quantity

    if user.lat is None or user.lng is None:
        raise HTTPException(400, "Add your delivery location before checkout")

    for member_id in {item.contributor_user_id for item in items}:
        contributor = db.get(User, member_id)

        if contributor.budget is not None:
            contribution = sum(
                (
                    item.unit_price * item.quantity
                    for item in items
                    if item.contributor_user_id == member_id
                ),
                Decimal("0.00"),
            )

            if contribution > Decimal(str(contributor.budget)):
                raise HTTPException(
                    400,
                    "A member's contribution exceeds their personal budget",
                )

    distance = calculate_distance_km(
        user.lat,
        user.lng,
        restaurant.lat,
        restaurant.lng,
    )
    eta = calculate_eta_minutes(max_prep_minutes, distance)

    order = Order(
        user_id=user.id,
        restaurant_id=restaurant.id,
        status="PLACED",
        subtotal=subtotal,
        total_amount=subtotal,
        eta_minutes=eta,
    )

    db.add(order)
    db.flush()

    for entry in aggregated.values():
        dish = entry["dish"]
        quantity = entry["quantity"]
        unit_price = entry["unit_price"]

        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=dish.id,
                dish_name=dish.name,
                quantity=quantity,
                unit_price=unit_price,
                line_total=unit_price * quantity,
            )
        )

    group.status = "PLACED"
    group.checkout_token_hash = None
    group.checkout_snapshot = None
    group.checkout_expires_at = None

    db.commit()
    db.refresh(order)

    return order
