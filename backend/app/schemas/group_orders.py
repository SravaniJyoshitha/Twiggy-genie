
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class CreateGroupOrderResponse(BaseModel):
    group_order_id: str
    invite_token: str
    invite_path: str
    status: str
    expires_at: datetime


class JoinGroupOrderResponse(BaseModel):
    group_order_id: str
    status: str
    member_count: int


class AddGroupOrderItemRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dish_id: str = Field(min_length=1, max_length=10)
    quantity: int = Field(default=1, ge=1, le=20)


class GroupOrderMemberResponse(BaseModel):
    user_id: str
    name: str | None = None
    joined_at: datetime


class GroupOrderItemResponse(BaseModel):
    dish_id: str
    dish_name: str
    contributor_user_id: str
    contributor_name: str | None = None
    quantity: int
    unit_price: Decimal
    line_total: Decimal


class GroupOrderResponse(BaseModel):
    group_order_id: str
    restaurant_id: str | None
    restaurant_name: str | None
    status: str
    expires_at: datetime
    members: list[GroupOrderMemberResponse]
    items: list[GroupOrderItemResponse]
    subtotal: Decimal
    item_count: int


class GroupOrderPreviewResponse(BaseModel):
    group_order_id: str
    restaurant_id: str
    restaurant_name: str
    items: list[GroupOrderItemResponse]
    subtotal: Decimal
    total_amount: Decimal
    eta_minutes: int
    item_count: int
    checkout_token: str
    checkout_expires_at: datetime
class ConfirmGroupOrderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    checkout_token: str = Field(min_length=20, max_length=200)
