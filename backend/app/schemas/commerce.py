
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class AddToCartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dish_id: str = Field(min_length=1, max_length=10)
    quantity: int = Field(default=1, ge=1, le=20)


class CartItemResponse(BaseModel):
    id: str
    dish_id: str
    dish_name: str
    restaurant_id: str
    restaurant_name: str
    quantity: int
    unit_price: Decimal
    line_total: Decimal


class CartResponse(BaseModel):
    cart_id: str
    items: list[CartItemResponse]
    subtotal: Decimal
    item_count: int

class RestaurantSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    city: str = Field(min_length=1, max_length=100)
    cuisine: str | None = Field(default=None, max_length=100)
    min_rating: float | None = Field(default=None, ge=0, le=5)
    price_band: int | None = Field(default=None, ge=1, le=4)
    is_open: bool = True
    veg_only: bool = False
    nonveg_only: bool = False
    eggetarian_only: bool = False
    max_eta_minutes: int | None = Field(default=None, ge=1, le=300)


class RestaurantResponse(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    eta_minutes: int

class MenuItemResponse(BaseModel):
    id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: Decimal
    prep_minutes: int
    rating: Decimal

class OrderPreviewResponse(BaseModel):
    restaurant_id: str
    restaurant_name: str
    items: list[CartItemResponse]
    subtotal: Decimal
    total_amount: Decimal
    eta_minutes: int
    item_count: int

class OrderItemResponse(BaseModel):
    dish_id: str
    dish_name: str
    quantity: int
    unit_price: Decimal
    line_total: Decimal


class OrderResponse(BaseModel):
    order_id: str
    restaurant_id: str
    restaurant_name: str
    status: str
    items: list[OrderItemResponse]
    subtotal: Decimal
    total_amount: Decimal
    eta_minutes: int
    item_count: int

class OrderTrackingResponse(BaseModel):
    order_id: str
    restaurant_id: str
    restaurant_name: str
    status: str
    items: list[OrderItemResponse]
    subtotal: Decimal
    total_amount: Decimal
    eta_minutes: int
    item_count: int
