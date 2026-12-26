

from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID
import math

from fastapi import HTTPException, status
from sqlalchemy import select, func
from sqlalchemy.orm import Session, selectinload
from sqlalchemy import func
from app.schemas.commerce import OrderPreviewResponse
from app.models.cart import Cart
from app.models.cart_item import CartItem
from app.models.dish import Dish
from app.models.restaurant import Restaurant
from app.models.user import User
from app.models.order import Order
from app.models.order_item import OrderItem
from app.schemas.commerce import (
    OrderResponse,
    OrderItemResponse,
    OrderTrackingResponse,
    AddToCartRequest,
    CartItemResponse,
    CartResponse,
    RestaurantSearchRequest,
    RestaurantResponse,
    MenuItemResponse,
)


# ============================================================
# ALLERGEN SAFETY
# ============================================================

ALLERGEN_ALIASES = {
    "eggs": "egg",
    "peanuts": "peanut",
    "tree nuts": "tree_nut",
    "tree_nut": "tree_nut",
    "treenut": "tree_nut",
    "milk": "dairy",
    "milk products": "dairy",
    "soya": "soy",
    "soybeans": "soy",
    "gluten-containing grains": "gluten",
}

ALLERGEN_NAME_INDICATORS = {
    "egg": ("egg",),
    "peanut": ("peanut",),
    "tree_nut": ("cashew", "almond", "walnut", "pistachio"),
    "dairy": ("milk", "cheese", "cream", "butter", "paneer", "curd"),
    "soy": ("soy", "soya"),
    "gluten": ("wheat", "maida", "gluten"),
    "shellfish": ("prawn", "shrimp", "crab", "lobster"),
}


def _normalize_allergen_values(value) -> set[str]:
    """Normalize allergen values stored as lists or strings."""

    if value is None:
        return set()

    if isinstance(value, str):
        values = [value]
    elif isinstance(value, (list, tuple, set)):
        values = list(value)
    else:
        values = [str(value)]

    normalized = set()

    for item in values:
        token = str(item).strip().lower().replace("-", "_")
        token = " ".join(token.split())

        normalized.add(
            ALLERGEN_ALIASES.get(
                token,
                token.replace(" ", "_"),
            )
        )

    return normalized


def _check_dish_allergens(user: User, dish: Dish) -> None:
    """
    Reject a dish when its known allergen metadata or clearly
    identifiable dish name conflicts with the user's profile.
    """

    user_allergens = _normalize_allergen_values(user.allergens)

    if not user_allergens:
        return

    dish_allergens = _normalize_allergen_values(dish.allergens)
    dish_name = dish.name.lower()

    for allergen in user_allergens:

        indicators = ALLERGEN_NAME_INDICATORS.get(
            allergen,
            (allergen.replace("_", " "),),
        )

        metadata_match = allergen in dish_allergens

        name_match = any(
            indicator in dish_name
            for indicator in indicators
        )

        if metadata_match or name_match:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Cannot add '{dish.name}': it conflicts with "
                    f"your declared {allergen.replace('_', ' ')} allergy."
                ),
            )


# ============================================================
# CART
# ============================================================

def get_or_create_cart(db: Session, user: User) -> Cart:
    statement = (
        select(Cart)
        .where(Cart.user_id == user.id)
        .options(selectinload(Cart.items))
    )

    cart = db.execute(statement).scalar_one_or_none()

    if cart is None:
        cart = Cart(user_id=user.id)
        db.add(cart)
        db.flush()

    return cart


def build_cart_response(db: Session, cart: Cart) -> CartResponse:
    items = []
    subtotal = Decimal("0.00")
    item_count = 0

    for cart_item in cart.items:
        dish = db.get(Dish, cart_item.dish_id)

        if dish is None:
            continue

        restaurant = db.get(Restaurant, dish.restaurant_id)

        if restaurant is None:
            continue

        line_total = cart_item.unit_price * cart_item.quantity
        subtotal += line_total
        item_count += cart_item.quantity

        items.append(
            CartItemResponse(
                id=str(cart_item.id),
                dish_id=dish.id,
                dish_name=dish.name,
                restaurant_id=restaurant.id,
                restaurant_name=restaurant.name,
                quantity=cart_item.quantity,
                unit_price=cart_item.unit_price,
                line_total=line_total,
            )
        )

    return CartResponse(
        cart_id=str(cart.id),
        items=items,
        subtotal=subtotal,
        item_count=item_count,
    )


def add_to_cart(
    db: Session,
    user: User,
    request: AddToCartRequest,
) -> CartResponse:
    try:
        dish = db.get(Dish, request.dish_id)

        if dish is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Dish not found",
            )

        # Critical safety check: before creating or modifying the cart.
        _check_dish_allergens(user, dish)

        restaurant = db.get(Restaurant, dish.restaurant_id)

        if restaurant is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Restaurant not found",
            )

        if not restaurant.is_open:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Restaurant is currently closed",
            )

        cart = get_or_create_cart(db, user)

        existing_restaurant_ids = {
            item_dish.restaurant_id
            for item in cart.items
            if (item_dish := db.get(Dish, item.dish_id)) is not None
        }

        if (
            existing_restaurant_ids
            and dish.restaurant_id not in existing_restaurant_ids
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A cart can contain dishes from only one restaurant",
            )

        existing_item = next(
            (
                item
                for item in cart.items
                if item.dish_id == dish.id
            ),
            None,
        )

        if existing_item:
            if existing_item.quantity + request.quantity > 20:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Maximum quantity per dish is 20",
                )

            existing_item.quantity += request.quantity
            existing_item.unit_price = dish.price

        else:
            cart_item = CartItem(
                cart_id=cart.id,
                dish_id=dish.id,
                quantity=request.quantity,
                unit_price=dish.price,
            )
            db.add(cart_item)

        db.flush()
        db.refresh(cart)
        db.commit()

        statement = (
            select(Cart)
            .where(Cart.user_id == user.id)
            .options(selectinload(Cart.items))
        )

        cart = db.execute(statement).scalar_one()

        return build_cart_response(db, cart)

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise


def view_cart(db: Session, user: User) -> CartResponse:
    cart = get_or_create_cart(db, user)
    db.commit()

    statement = (
        select(Cart)
        .where(Cart.user_id == user.id)
        .options(selectinload(Cart.items))
    )

    cart = db.execute(statement).scalar_one()

    return build_cart_response(db, cart)


# ============================================================
# RESTAURANT SEARCH
# ============================================================

def search_restaurants(
    db: Session,
    user: User,
    request: RestaurantSearchRequest,
) -> list[RestaurantResponse]:

    if user.lat is None or user.lng is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Delivery coordinates are unavailable; "
                "update your delivery address"
            ),
        )

    statement = select(Restaurant).where(
        Restaurant.city.ilike(request.city),
        Restaurant.is_open == request.is_open,
    )

    if request.cuisine:
        statement = statement.where(
            Restaurant.cuisine.ilike(f"%{request.cuisine}%")
        )

    if request.min_rating is not None:
        statement = statement.where(
            Restaurant.rating >= request.min_rating
        )

    if request.price_band is not None:
        statement = statement.where(
            Restaurant.price_band == request.price_band
        )

    if request.veg_only:
        statement = statement.where(
            select(Dish.id)
            .where(
                Dish.restaurant_id == Restaurant.id,
                Dish.veg_type == "veg",
            )
            .exists()
        )
    if request.nonveg_only:
        statement = statement.where(
            select(Dish.id)
            .where(
                Dish.restaurant_id == Restaurant.id,
                Dish.veg_type == "nonveg",
            )
            .exists()
        )
    if request.eggetarian_only:
        statement = statement.where(
           select(Dish.id)
           .where(
               Dish.restaurant_id == Restaurant.id,
               Dish.veg_type == "egg",
            )
            .exists()
       )

    statement = statement.order_by(
        Restaurant.rating.desc(),
        Restaurant.name,
    )

    restaurants = db.execute(statement).scalars().all()

    results = []

    for restaurant in restaurants:
        if restaurant.lat is None or restaurant.lng is None:
            continue

        prep_statement = select(
            func.min(Dish.prep_minutes)
        ).where(
            Dish.restaurant_id == restaurant.id
        )

        prep_minutes = db.execute(
            prep_statement
        ).scalar_one_or_none()

        if prep_minutes is None:
            continue

        distance_km = calculate_distance_km(
            float(user.lat),
            float(user.lng),
            float(restaurant.lat),
            float(restaurant.lng),
        )

        eta_minutes = calculate_eta_minutes(
            prep_minutes,
            distance_km,
        )

        if (
            request.max_eta_minutes is not None
            and eta_minutes > request.max_eta_minutes
        ):
            continue

        results.append(
            RestaurantResponse(
                id=restaurant.id,
                name=restaurant.name,
                city=restaurant.city,
                cuisine=restaurant.cuisine,
                rating=restaurant.rating,
                open_hours=restaurant.open_hours,
                is_open=restaurant.is_open,
                price_band=restaurant.price_band,
                eta_minutes=eta_minutes,
            )
        )

    return results


# ============================================================
# MENU
# ============================================================

def get_restaurant_menu(
    db: Session,
    restaurant_id: str,
) -> list[MenuItemResponse]:

    restaurant = db.get(Restaurant, restaurant_id)

    if restaurant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant not found",
        )

    statement = (
        select(Dish)
        .where(Dish.restaurant_id == restaurant_id)
        .order_by(Dish.name)
    )

    dishes = db.execute(statement).scalars().all()

    return [
        MenuItemResponse(
            id=dish.id,
            name=dish.name,
            veg_type=dish.veg_type,
            jain_friendly=dish.jain_friendly,
            spice_level=dish.spice_level,
            allergens=dish.allergens or [],
            price=dish.price,
            prep_minutes=dish.prep_minutes,
            rating=dish.rating,
        )
        for dish in dishes
    ]


# ============================================================
# DISTANCE AND ETA
# ============================================================

def calculate_distance_km(
    user_lat: float,
    user_lng: float,
    restaurant_lat: float,
    restaurant_lng: float,
) -> float:

    earth_radius_km = 6371.0

    lat1 = math.radians(user_lat)
    lat2 = math.radians(restaurant_lat)

    delta_lat = math.radians(restaurant_lat - user_lat)
    delta_lng = math.radians(restaurant_lng - user_lng)

    a = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1)
        * math.cos(lat2)
        * math.sin(delta_lng / 2) ** 2
    )

    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return earth_radius_km * c


def calculate_eta_minutes(
    prep_minutes: int,
    distance_km: float,
) -> int:

    travel_minutes = math.ceil(distance_km * 3)
    pickup_buffer = 5

    return prep_minutes + travel_minutes + pickup_buffer


# ============================================================
# ORDER PREVIEW
# ============================================================

def preview_order(
    db: Session,
    user: User,
) -> OrderPreviewResponse:

    cart = get_or_create_cart(db, user)

    if not cart.items:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cart is empty",
        )

    first_dish = db.get(Dish, cart.items[0].dish_id)
    restaurant = db.get(Restaurant, first_dish.restaurant_id)

    if restaurant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Restaurant not found",
        )

    if not restaurant.is_open:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Restaurant is currently closed",
        )

    if (
        user.lat is None
        or user.lng is None
        or restaurant.lat is None
        or restaurant.lng is None
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Delivery coordinates are unavailable; "
                "update your delivery address"
            ),
        )

    dishes = [
        db.get(Dish, item.dish_id)
        for item in cart.items
    ]

    prep_minutes = max(
        dish.prep_minutes
        for dish in dishes
    )

    distance_km = calculate_distance_km(
        float(user.lat),
        float(user.lng),
        float(restaurant.lat),
        float(restaurant.lng),
    )

    eta_minutes = calculate_eta_minutes(
        prep_minutes,
        distance_km,
    )

    cart_response = build_cart_response(db, cart)

    return OrderPreviewResponse(
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.name,
        items=cart_response.items,
        subtotal=cart_response.subtotal,
        total_amount=cart_response.subtotal,
        eta_minutes=eta_minutes,
        item_count=cart_response.item_count,
    )


# ============================================================
# PLACE ORDER
# ============================================================

def place_order(
    db: Session,
    user: User,
) -> OrderResponse:

    cart = get_or_create_cart(db, user)

    if not cart.items:
        raise HTTPException(
            status_code=400,
            detail="Cart is empty",
        )

    first_dish = db.get(Dish, cart.items[0].dish_id)
    restaurant = db.get(Restaurant, first_dish.restaurant_id)

    if restaurant is None:
        raise HTTPException(
            status_code=404,
            detail="Restaurant not found",
        )

    if not restaurant.is_open:
        raise HTTPException(
            status_code=400,
            detail="Restaurant is currently closed",
        )

    dishes = [
        db.get(Dish, item.dish_id)
        for item in cart.items
    ]

    if any(dish is None for dish in dishes):
        raise HTTPException(
            status_code=404,
            detail="A cart dish no longer exists",
        )

    # Recheck allergens at order placement as defense in depth.
    for dish in dishes:
        _check_dish_allergens(user, dish)

    if any(
        dish.restaurant_id != restaurant.id
        for dish in dishes
    ):
        raise HTTPException(
            status_code=400,
            detail="Cart contains dishes from multiple restaurants",
        )

    if (
        user.lat is None
        or user.lng is None
        or restaurant.lat is None
        or restaurant.lng is None
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "Delivery coordinates are unavailable; "
                "update your delivery address"
            ),
        )

    prep_minutes = max(
        dish.prep_minutes
        for dish in dishes
    )

    distance_km = calculate_distance_km(
        float(user.lat),
        float(user.lng),
        float(restaurant.lat),
        float(restaurant.lng),
    )

    eta_minutes = calculate_eta_minutes(
        prep_minutes,
        distance_km,
    )

    order_items = []
    subtotal = 0

    for cart_item, dish in zip(cart.items, dishes):
        unit_price = dish.price
        line_total = unit_price * cart_item.quantity
        subtotal += line_total

        order_items.append(
            OrderItem(
                dish_id=dish.id,
                dish_name=dish.name,
                quantity=cart_item.quantity,
                unit_price=unit_price,
                line_total=line_total,
            )
        )

    try:
        order = Order(
            user_id=user.id,
            restaurant_id=restaurant.id,
            status="PLACED",
            subtotal=subtotal,
            total_amount=subtotal,
            eta_minutes=eta_minutes,
            items=order_items,
        )

        db.add(order)
        db.flush()

        for item in list(cart.items):
            db.delete(item)

        db.commit()
        db.refresh(order)

        return OrderResponse(
            order_id=str(order.id),
            restaurant_id=restaurant.id,
            restaurant_name=restaurant.name,
            status=order.status,
            items=[
                OrderItemResponse(
                    dish_id=item.dish_id,
                    dish_name=item.dish_name,
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                    line_total=item.line_total,
                )
                for item in order.items
            ],
            subtotal=order.subtotal,
            total_amount=order.total_amount,
            eta_minutes=order.eta_minutes,
            item_count=sum(
                item.quantity
                for item in order.items
            ),
        )

    except Exception:
        db.rollback()
        raise


# ============================================================
# ORDER STATUS SIMULATOR
# ============================================================

def update_order_simulation(order: Order) -> int:
    if order.status.upper() in {"CANCELLED", "DELIVERED"}:
        return 0 if order.status.upper() == "DELIVERED" else order.eta_minutes

    now = datetime.now(timezone.utc)

    created_at = order.created_at
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)

    elapsed_seconds = max(
        0,
        (now - created_at).total_seconds(),
    )

    total_seconds = order.eta_minutes * 60
    remaining_seconds = max(0, total_seconds - elapsed_seconds)

    remaining_eta = int((remaining_seconds + 59) // 60)

    progress = elapsed_seconds / total_seconds

    if progress >= 1:
        order.status = "DELIVERED"
        remaining_eta = 0
    elif progress >= 0.6:
        order.status = "OUT_FOR_DELIVERY"
    elif progress >= 0.1:
        order.status = "PREPARING"
    elif progress >= 0.01:
        order.status = "ACCEPTED"
    else:
        order.status = "PLACED"

    return remaining_eta


# ============================================================
# TRACK ORDER
# ============================================================
def get_user_order_by_reference(
    db: Session,
    user: User,
    order_reference: str,
):
    """Resolve a full order ID or its displayed short reference."""

    reference = order_reference.strip().lstrip("#").lower()

    if not reference:
        return None

    orders = (
        db.query(Order)
        .options(selectinload(Order.items))
        .filter(Order.user_id == user.id)
        .all()
    )

    matches = [
        order for order in orders
        if str(order.id).lower() == reference
        or str(order.id).lower().endswith(reference)
    ]

    # Never guess if a short reference is ambiguous.
    if len(matches) != 1:
        return None

    return matches[0]
def track_order(
    db: Session,
    user: User,
    order_id: str,
) -> OrderTrackingResponse:

    order = get_user_order_by_reference(db, user, order_id)

    if order is None:
        raise HTTPException(
            status_code=404,
            detail="Order not found",
        )

    restaurant = db.get(Restaurant, order.restaurant_id)

    if restaurant is None:
        raise HTTPException(
            status_code=404,
            detail="Restaurant not found",
        )

    remaining_eta = update_order_simulation(order)

    db.commit()
    db.refresh(order)

    return OrderTrackingResponse(
        order_id=str(order.id),
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.name,
        status=order.status,
        items=[
            OrderItemResponse(
                dish_id=item.dish_id,
                dish_name=item.dish_name,
                quantity=item.quantity,
                unit_price=item.unit_price,
                line_total=item.line_total,
            )
            for item in order.items
        ],
        subtotal=order.subtotal,
        total_amount=order.total_amount,
        eta_minutes=remaining_eta,
        item_count=sum(
            item.quantity
            for item in order.items
        ),
    )


# ============================================================
# CANCEL ORDER
# ============================================================

def cancel_order(
    db: Session,
    user: User,
    order_id: str,
) -> OrderTrackingResponse:

    order = get_user_order_by_reference(db, user, order_id)

    if order is None:
        raise HTTPException(
            status_code=404,
            detail="Order not found",
        )

    if str(order.status).upper() not in {"PLACED", "ACCEPTED"}:
       raise HTTPException(
          status_code=400,
          detail=f"Order cannot be cancelled in its current status: {order.status}",
        )

    try:
        order.status = "CANCELLED"

        db.commit()
        db.refresh(order)

        restaurant = db.get(Restaurant, order.restaurant_id)

        return OrderTrackingResponse(
            order_id=str(order.id),
            restaurant_id=restaurant.id,
            restaurant_name=restaurant.name,
            status=order.status,
            items=[
                OrderItemResponse(
                    dish_id=item.dish_id,
                    dish_name=item.dish_name,
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                    line_total=item.line_total,
                )
                for item in order.items
            ],
            subtotal=order.subtotal,
            total_amount=order.total_amount,
            eta_minutes=order.eta_minutes,
            item_count=sum(
                item.quantity
                for item in order.items
            ),
        )

    except Exception:
        db.rollback()
        raise
