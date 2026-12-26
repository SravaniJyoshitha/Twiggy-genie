


from contextlib import contextmanager
from typing import Iterator

from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from mcp.server.mcpserver import MCPServer, Context
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings

from app.core.database import SessionLocal
from app.core.auth import get_current_user
from app.models.user import User
from app.models.restaurant import Restaurant

from app.schemas.commerce import (
    AddToCartRequest,
    RestaurantSearchRequest,
)

from app.services.commerce_service import (
    search_restaurants as commerce_search_restaurants,
    get_restaurant_menu,
    add_to_cart as commerce_add_to_cart,
    view_cart as commerce_view_cart,
    preview_order as commerce_preview_order,
    place_order as commerce_place_order,
    track_order as commerce_track_order,
    cancel_order as commerce_cancel_order,
)

from app.services.confirmation_service import (
    create_order_confirmation,
    validate_order_confirmation,
)


mcp = MCPServer("Twiggy Genie")


@contextmanager
def authenticated_session(
    ctx: Context,
) -> Iterator[tuple[Session, User]]:
    db = SessionLocal()

    try:
        headers = ctx.headers
        authorization = (
            headers.get("authorization") if headers else None
        )

        if not authorization:
            raise ToolError("Missing Authorization Bearer token")

        scheme, separator, token = authorization.partition(" ")

        if (
            not separator
            or scheme.lower() != "bearer"
            or not token.strip()
        ):
            raise ToolError("Invalid Authorization header")

        credentials = HTTPAuthorizationCredentials(
            scheme=scheme,
            credentials=token.strip(),
        )

        try:
            user = get_current_user(credentials, db)
        except HTTPException as exc:
            raise ToolError(str(exc.detail)) from exc

        yield db, user

    except HTTPException as exc:
        raise ToolError(str(exc.detail)) from exc

    finally:
        db.close()


def to_json(model):
    return model.model_dump(mode="json")


@mcp.tool(
    name="search_restaurants",
    description="Search restaurants using city, cuisine, rating, price, dietary and ETA filters. The is_open field indicates whether a restaurant is currently open.",
)
def search_restaurants(
    city: str,
    cuisine: str | None = None,
    min_rating: float | None = None,
    price_band: int | None = None,
    is_open: bool = True,
    veg_only: bool = False,
    nonveg_only: bool = False,
    eggetarian_only: bool = False,
    max_eta_minutes: int | None = None,
    ctx: Context = None,
) -> list[dict]:
    with authenticated_session(ctx) as (db, user):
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

        results = commerce_search_restaurants(db, user, request)
        return [to_json(item) for item in results]


@mcp.tool(
    name="get_menu",
    description="Get a restaurant's details, current open/closed status, and menu. Never offer ordering from a restaurant whose is_open value is false. Adding dishes from closed restaurants is prohibited.",
)
def get_menu(
    restaurant_id: str,
    ctx: Context = None,
) -> dict:
    with authenticated_session(ctx) as (db, user):
        restaurant = db.get(Restaurant, restaurant_id)

        if restaurant is None:
            raise HTTPException(
                status_code=404,
                detail="Restaurant not found",
            )

        menu = get_restaurant_menu(db, restaurant_id)

        return {
            "restaurant": {
                "id": restaurant.id,
                "name": restaurant.name,
                "city": restaurant.city,
                "is_open": restaurant.is_open,
            },
            "menu": [to_json(item) for item in menu],
        }


@mcp.tool(
    name="add_to_cart",
    description="Add a dish and quantity to the authenticated user's cart. Closed restaurants cannot accept orders.",
)
def add_to_cart(
    dish_id: str,
    quantity: int = 1,
    ctx: Context = None,
) -> dict:
    with authenticated_session(ctx) as (db, user):
        request = AddToCartRequest(
            dish_id=dish_id,
            quantity=quantity,
        )

        result = commerce_add_to_cart(db, user, request)
        return to_json(result)


@mcp.tool(
    name="view_cart",
    description="View the authenticated user's current shopping cart.",
)
def view_cart(
    ctx: Context = None,
) -> dict:
    with authenticated_session(ctx) as (db, user):
        result = commerce_view_cart(db, user)
        return to_json(result)


@mcp.tool(
    name="preview_order",
    description="Preview the current cart and create a five-minute confirmation ID. The user must explicitly confirm before placing the order.",
)
def preview_order(
    ctx: Context = None,
) -> dict:
    with authenticated_session(ctx) as (db, user):
        preview = commerce_preview_order(db, user)

        confirmation_id = create_order_confirmation(
            db,
            user,
            preview,
        )

        return {
            "preview": to_json(preview),
            "confirmation_id": confirmation_id,
            "confirmation_expires_in_minutes": 5,
            "requires_explicit_user_confirmation": True,
        }


@mcp.tool(
    name="place_order",
    description="Place the order only with a valid, unused confirmation ID belonging to the authenticated user.",
)
def place_order(
    confirmation_id: str,
    ctx: Context = None,
) -> dict:
    with authenticated_session(ctx) as (db, user):
        validate_order_confirmation(
            db,
            user,
            confirmation_id,
        )

        result = commerce_place_order(db, user)
        return to_json(result)


@mcp.tool(
    name="track_order",
    description="Track an order belonging to the authenticated user.",
)
def track_order(
    order_id: str,
    ctx: Context = None,
) -> dict:
    with authenticated_session(ctx) as (db, user):
        result = commerce_track_order(db, user, order_id)
        return to_json(result)


@mcp.tool(
    name="cancel_order",
    description="Cancel an eligible order belonging to the authenticated user.",
)
def cancel_order(
    order_id: str,
    ctx: Context = None,
) -> dict:
    with authenticated_session(ctx) as (db, user):
        result = commerce_cancel_order(db, user, order_id)
        return to_json(result)


mcp_http_app = mcp.streamable_http_app(
    streamable_http_path="/mcp",

    # Serverless-compatible MCP transport:
    stateless_http=True,
    json_response=True,

    # Keep existing transport security:
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        validate_host=True,
        validate_origin=True,
        allowed_hosts=[
            "twiggy-genie-lilac-rho.vercel.app",
            "127.0.0.1:8000",
            "localhost:8000",
        ],
        allowed_origins=[
            "https://twiggy-genie-lilac-rho.vercel.app",
            "http://127.0.0.1:8000",
            "http://localhost:8000",
        ],
    ),
)
