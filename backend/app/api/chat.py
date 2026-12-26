


import json
import re
import traceback

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from langchain_core.messages import HumanMessage
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.graph import build_agent
from app.agent.mcp_tools import (
    authenticated_mcp_tools,
    call_authenticated_mcp_tool,
)
from app.core.auth import bearer_scheme, get_current_user
from app.core.dependencies import get_db
from app.models.order import Order
from app.models.user import User
from app.schemas.chat import ChatRequest, ChatResponse
from datetime import datetime
from zoneinfo import ZoneInfo


router = APIRouter(prefix="/chat", tags=["Genie Chat"])

pending_confirmations: dict[tuple[str, str], str] = {}
placed_orders: dict[tuple[str, str], str | None] = {}

YES_REPLIES = {
    "yes", "yes please", "yes proceed", "yes go ahead",
    "yes place it", "yes place my order", "yes confirm",
    "confirm", "confirm order", "place order", "place my order",
    "go ahead", "proceed", "please place the order",
    "please place my order", "yes confirm and place the order",
    "confirm and place my order",
    "confirm and place the order",
    "confirm and place order",


}

NO_REPLIES = {
    "no", "no thanks", "no dont", "dont place it",
    "do not place it", "cancel", "cancel order", "not now",
}


def normalize_reply(message: str) -> str:
    return re.sub(r"[^a-z0-9\s]", "", message.lower()).strip()


def is_confirmation(message: str) -> bool:
    if message in YES_REPLIES:
        return True

    if not message.startswith("yes "):
        return False

    if any(x in message for x in (
        "dont", "do not", "not place", "never place", "cancel"
    )):
        return False

    return any(x in message for x in (
        "confirm", "place the order", "place my order",
        "place order", "go ahead", "proceed"
    ))


def is_rejection(message: str) -> bool:
    return (
        message in NO_REPLIES
        or message.startswith("no ")
        or message.startswith("dont place")
        or message.startswith("do not place")
    )


def is_tracking_request(message: str) -> bool:
    if any(phrase in message for phrase in (
        "track my order",
        "track the order",
        "track my previous order",
        "track previous order",
        "track latest order",
        "where is my order",
        "where is the order",
        "where is my previous order",
        "where is my latest order",
        "my previous order",
        "my latest order",
        "previous order",
        "latest order",
        "past order",
        "order history",
        "show my order",
        "show previous order",
        "show latest order",
        "order status",
        "status of my order",
        "status of the order",
        "delivery status",
    )):
        return True

    return (
        "order" in message
        and any(word in message for word in (
            "track", "tracking", "status", "where",
            "previous", "latest", "past", "history"
        ))
    )


def extract_order_id(result: str) -> str | None:
    try:
        data = json.loads(result)
    except (json.JSONDecodeError, TypeError):
        return None

    def search(value):
        if isinstance(value, dict):
            if value.get("order_id"):
                return str(value["order_id"])

            for child in value.values():
                found = search(child)
                if found:
                    return found

        elif isinstance(value, list):
            for child in value:
                found = search(child)
                if found:
                    return found

        return None

    return search(data)



def find_order_payload(value, depth=0):
    """Extract order JSON from direct or nested MCP responses."""

    if depth > 8:
        return None

    # MCP CallToolResult: inspect its content.
    content = getattr(value, "content", None)
    if content is not None:
        found = find_order_payload(content, depth + 1)
        if found:
            return found

    # MCP text content block.
    text_value = getattr(value, "text", None)
    if text_value is not None:
        return find_order_payload(text_value, depth + 1)

    # JSON encoded as text.
    if isinstance(value, str):
        try:
            decoded = json.loads(value)
        except (json.JSONDecodeError, TypeError):
            return None

        return find_order_payload(decoded, depth + 1)

    if isinstance(value, dict):
        if "order_id" in value and "status" in value:
            return value

        for child in value.values():
            found = find_order_payload(child, depth + 1)
            if found:
                return found

    elif isinstance(value, (list, tuple)):
        for child in value:
            found = find_order_payload(child, depth + 1)
            if found:
                return found

    return None



def format_order_tracking(result: str) -> str:
    """Format MCP order tracking data as readable customer text."""

    try:
        payload = find_order_payload(result)

        if not payload:
            return result

        status_value = str(payload.get("status", "UNKNOWN")).upper()

        status_messages = {
            "PLACED": "Your order has been placed.",
            "PREPARING": "The restaurant is preparing your order.",
            "READY": "Your order is ready for pickup.",
            "PICKED_UP": "Your order has been picked up by the delivery partner.",
            "OUT_FOR_DELIVERY": "Your order is on its way!",
            "DELIVERED": "Your order has been delivered.",
            "CANCELLED": "Your order has been cancelled.",
        }

        status_message = status_messages.get(
            status_value,
            f"Your order status is {status_value.replace('_', ' ').title()}.",
        )

        order_id = str(payload.get("order_id", "N/A"))
        restaurant = payload.get("restaurant_name", "Your restaurant")
        total = payload.get("total_amount", payload.get("subtotal", "0"))
        eta = payload.get("eta_minutes")
        items = payload.get("items", [])

        lines = [
            status_message,
            "",
            f"**Restaurant:** {restaurant}",
            f"**Order reference:** #{order_id[-8:]}",
            "",
            "**Your items:**",
        ]

        if isinstance(items, list) and items:
            for item in items:
                if not isinstance(item, dict):
                    continue

                quantity = item.get("quantity", 1)
                name = item.get("dish_name", "Item")
                line_total = item.get("line_total")

                item_line = f"- {quantity} × {name}"

                if line_total is not None:
                    item_line += f" — ₹{line_total}"

                lines.append(item_line)
        else:
            lines.append("- Item details unavailable")

        lines.extend([
            "",
            f"**Total:** ₹{total}",
        ])

        if eta is not None:
            lines.append(f"**Estimated delivery:** {eta} minutes")

        return "\n".join(lines)

    except Exception:
        return result


def get_latest_order_id(db: Session, current_user: User) -> str | None:
    statement = (
        select(Order.id)
        .where(Order.user_id == current_user.id)
        .order_by(Order.created_at.desc())
        .limit(1)
    )

    order_id = db.execute(statement).scalar_one_or_none()
    return str(order_id) if order_id else None


def get_user_context(current_user: User) -> str:
    now_ist = datetime.now(ZoneInfo("Asia/Kolkata"))
    hour = now_ist.hour

    if 6 <= hour < 11:
        meal_period = "Breakfast"
    elif 11 <= hour < 15:
        meal_period = "Lunch"
    elif 15 <= hour < 19:
        meal_period = "Evening snacks"
    elif 19 <= hour < 23:
        meal_period = "Dinner"
    else:
        meal_period = "Late night"

    return json.dumps({
        "name": current_user.name,
        "city": current_user.city,
        "address": current_user.address,
        "diet": current_user.diet,
        "allergens": current_user.allergens,
        "budget": (
            str(current_user.budget)
            if current_user.budget is not None
            else None
        ),
        "current_ist_time": now_ist.strftime("%Y-%m-%d %I:%M %p IST"),
        "current_meal_period": meal_period,
        "meal_suggestion_guidance": (
            "When the user asks for food recommendations or suggestions, "
            "consider the current meal period. Use existing restaurant and "
            "menu tools to retrieve real dishes and prices. Respect the "
            "user's diet, allergens and budget. Never invent menu items."
        ),
    }, ensure_ascii=False)

def extract_reply(content) -> str:
    if isinstance(content, str):
        return content

    if isinstance(content, list):
        parts = []

        for block in content:
            if isinstance(block, dict):
                part = block.get("text")
            else:
                part = getattr(block, "text", None)

            if part:
                parts.append(part)

        return "\n".join(parts)

    return str(content)


def sse_event(event_name: str, data: dict) -> str:
    return (
        f"event: {event_name}\n"
        f"data: {json.dumps(data, ensure_ascii=False)}\n\n"
    )


async def place_confirmed_order(token, conversation_key, confirmation_id):
    result = await call_authenticated_mcp_tool(
        token,
        "place_order",
        {"confirmation_id": confirmation_id},
    )

    order = find_order_payload(result)

    if order:
        order_id = order.get("order_id")
        placed_orders[conversation_key] = str(order_id) if order_id else None
        pending_confirmations.pop(conversation_key, None)

        lines = [
            "Your order has been placed successfully!",
            "",
            f"**Status:** {order.get('status', 'PLACED')}",
        ]

        if order.get("restaurant_name") or order.get("restaurant"):
            lines.append(
                f"**Restaurant:** {order.get('restaurant_name') or order.get('restaurant')}"
            )

        if order_id:
            lines.append(f"**Order reference:** #{str(order_id)[-6:]}")

        items = order.get("items", [])

        if items:
            lines.extend(["", "**Items:**"])
            for item in items:
                quantity = item.get("quantity", 1)
                name = (
                    item.get("dish_name")
                    or item.get("name")
                    or item.get("dish")
                    or "Item"
                )
                line_total = item.get("line_total")
                if line_total is not None:
                    lines.append(
                        f"- {quantity} × {name} — ₹{float(line_total):.2f}"
                    )
                else:
                    lines.append(f"- {quantity} × {name}")

        total = order.get("total", order.get("total_amount"))
        if total is not None:
            lines.extend(["", f"**Total:** ₹{float(total):.2f}"])

        eta = order.get("eta_minutes")
        if eta is not None:
            lines.append(f"**Estimated delivery:** {eta} minutes")

        return "\n".join(lines)

    # Never expose the raw MCP response if its structure is unexpected.
    pending_confirmations.pop(conversation_key, None)
    return "Your order request was processed, but I couldn't format the order details. Please check your order history."

async def track_latest_order(
    token: str,
    db: Session,
    current_user: User,
) -> str:
    order_id = get_latest_order_id(db, current_user)

    if not order_id:
        return (
            "I couldn't find any orders on your account yet. "
            "You can explore restaurants and place your first order."
        )

    result = await call_authenticated_mcp_tool(
        token,
        "track_order",
        {"order_id": order_id},
    )

    return format_order_tracking(result)


async def run_agent(
    token: str,
    current_user: User,
    request: ChatRequest,
    conversation_key: tuple[str, str],
):
    thread_id = f"{current_user.id}:{request.conversation_id}"

    def save_confirmation(confirmation_id: str):
        pending_confirmations[conversation_key] = confirmation_id

    async with authenticated_mcp_tools(
        token,
        on_preview=save_confirmation,
    ) as tools:
        agent = build_agent(tools, get_user_context(current_user))

        return await agent.ainvoke(
            {"messages": [HumanMessage(content=request.message)]},
            config={"configurable": {"thread_id": thread_id}},
        )


@router.post("", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer token",
        )

    conversation_key = (
        str(current_user.id),
        request.conversation_id,
    )

    message = normalize_reply(request.message)
    pending_id = pending_confirmations.get(conversation_key)

    try:
        if pending_id and is_confirmation(message):
            reply = await place_confirmed_order(
                credentials.credentials,
                conversation_key,
                pending_id,
            )
            return ChatResponse(
                conversation_id=request.conversation_id,
                reply=reply,
            )

        if pending_id and is_rejection(message):
            pending_confirmations.pop(conversation_key, None)
            return ChatResponse(
                conversation_id=request.conversation_id,
                reply="No problem. I won't place the order. Your cart is still available.",
            )

        if (
            not pending_id
            and conversation_key in placed_orders
            and is_confirmation(message)
        ):
            return ChatResponse(
                conversation_id=request.conversation_id,
                reply=(
                    "Your previous order has already been placed. "
                    "I won't place it again. You can ask me to track it."
                ),
            )

        if is_tracking_request(message):
            reply = await track_latest_order(
                credentials.credentials,
                db,
                current_user,
            )
            return ChatResponse(
                conversation_id=request.conversation_id,
                reply=reply,
            )

        result = await run_agent(
            credentials.credentials,
            current_user,
            request,
            conversation_key,
        )

        return ChatResponse(
            conversation_id=request.conversation_id,
            reply=extract_reply(result["messages"][-1].content),
        )

    except Exception as exc:
        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Genie chat processing failed: {type(exc).__name__}",
        ) from exc


@router.post("/stream")
async def chat_stream(
    request: ChatRequest,
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer token",
        )

    conversation_key = (
        str(current_user.id),
        request.conversation_id,
    )

    message = normalize_reply(request.message)

    async def event_stream():
        try:
            pending_id = pending_confirmations.get(conversation_key)

            if pending_id and is_confirmation(message):
                yield sse_event("tool_start", {"tool": "place_order"})

                reply = await place_confirmed_order(
                    credentials.credentials,
                    conversation_key,
                    pending_id,
                )

                yield sse_event("tool_end", {"tool": "place_order"})
                yield sse_event("token", {"text": reply})
                yield sse_event("done", {})
                return

            if pending_id and is_rejection(message):
                pending_confirmations.pop(conversation_key, None)

                yield sse_event(
                    "token",
                    {
                        "text": (
                            "No problem. I won't place the order. "
                            "Your cart is still available."
                        )
                    },
                )
                yield sse_event("done", {})
                return

            if (
                not pending_id
                and conversation_key in placed_orders
                and is_confirmation(message)
            ):
                yield sse_event(
                    "token",
                    {
                        "text": (
                            "Your previous order has already been placed. "
                            "I won't place it again. You can ask me to track it."
                        )
                    },
                )
                yield sse_event("done", {})
                return

            if is_tracking_request(message):
                yield sse_event("tool_start", {"tool": "track_order"})

                reply = await track_latest_order(
                    credentials.credentials,
                    db,
                    current_user,
                )

                yield sse_event("tool_end", {"tool": "track_order"})
                yield sse_event("token", {"text": reply})
                yield sse_event("done", {})
                return

            thread_id = f"{current_user.id}:{request.conversation_id}"

            def save_confirmation(confirmation_id: str):
                pending_confirmations[conversation_key] = confirmation_id

            async with authenticated_mcp_tools(
                credentials.credentials,
                on_preview=save_confirmation,
            ) as tools:
                agent = build_agent(tools, get_user_context(current_user))

                async for event in agent.astream_events(
                    {"messages": [HumanMessage(content=request.message)]},
                    config={"configurable": {"thread_id": thread_id}},
                    version="v2",
                ):
                    kind = event.get("event")
                    name = event.get("name", "")

                    if kind == "on_tool_start":
                        yield sse_event("tool_start", {"tool": name})

                    elif kind == "on_tool_end":
                        yield sse_event("tool_end", {"tool": name})

                    elif kind == "on_chat_model_stream":
                        chunk = event.get("data", {}).get("chunk")
                        content = getattr(chunk, "content", "")

                        if isinstance(content, str) and content:
                            yield sse_event("token", {"text": content})

                        elif isinstance(content, list):
                            for part in content:
                                if (
                                    isinstance(part, dict)
                                    and part.get("type") == "text"
                                    and part.get("text")
                                ):
                                    yield sse_event(
                                        "token",
                                        {"text": part["text"]},
                                    )

            yield sse_event("done", {})

        except Exception as exc:
            traceback.print_exc()
            yield sse_event(
                "error",
                {"message": f"Chat processing failed: {type(exc).__name__}"},
            )

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
