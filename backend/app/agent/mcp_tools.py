import json
import os
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Callable

from pydantic import Field, create_model
from langchain_core.tools import StructuredTool
from mcp import ClientSession
from mcp.client.streamable_http import (
    httpx2,
    streamable_http_client,
)


MCP_URL = os.getenv(
    "MCP_URL",
    "http://127.0.0.1:8000/mcp"
).rstrip("/")


def build_args_schema(tool: Any) -> type:
    """Convert an MCP JSON input schema into a Pydantic model."""

    schema = tool.input_schema
    properties = schema.get("properties", {})
    required = schema.get("required", [])

    type_mapping = {
        "string": str,
        "integer": int,
        "number": float,
        "boolean": bool,
        "array": list,
        "object": dict,
    }

    fields = {}

    for field_name, field_schema in properties.items():
        field_type = field_schema.get("type")

        if "anyOf" in field_schema:
            variants = field_schema["anyOf"]
            field_type = next(
                (
                    variant["type"]
                    for variant in variants
                    if variant.get("type") != "null"
                ),
                "string",
            )
            nullable = any(
                variant.get("type") == "null"
                for variant in variants
            )
        else:
            nullable = False

        python_type = type_mapping.get(field_type, Any)

        if nullable:
            python_type = python_type | None

        default = field_schema.get("default", ...)

        if field_name not in required and default is ...:
            default = None
            python_type = python_type | None

        fields[field_name] = (
            python_type,
            Field(default=default),
        )

    model_name = "".join(
        part.capitalize() for part in tool.name.split("_")
    ) + "Args"

    return create_model(model_name, **fields)


def extract_text(result: Any) -> str:
    """Extract text from an MCP tool result."""

    return "\n".join(
        item.text
        for item in result.content
        if hasattr(item, "text")
    )


@asynccontextmanager
async def authenticated_mcp_tools(
    token: str,
    on_preview: Callable[[str], None] | None = None,
) -> AsyncIterator[list[StructuredTool]]:
    """Open an authenticated MCP session and expose its tools."""

    headers = {
        "Authorization": f"Bearer {token}",
    }

    async with httpx2.AsyncClient(
         headers=headers,
         timeout=httpx2.Timeout(20.0, connect=8.0),
    ) as http_client:
        async with streamable_http_client(
            MCP_URL,
            http_client=http_client,
        ) as (read_stream, write_stream):

            async with ClientSession(
                read_stream,
                write_stream,
            ) as session:

                await session.initialize()
                result = await session.list_tools()

                langchain_tools = []

                for mcp_tool in result.tools:
                    args_schema = build_args_schema(mcp_tool)

                    def make_tool_coroutine(tool_name: str):
                        async def invoke(**kwargs):
                            result = await session.call_tool(
                                tool_name,
                                arguments=kwargs or None,
                            )

                            if result.is_error:
                                raise RuntimeError(
                                    extract_text(result)
                                    or f"MCP tool failed: {tool_name}"
                                )

                            response_text = extract_text(result)

                            if (
                                tool_name == "preview_order"
                                and on_preview is not None
                            ):
                                try:
                                    preview_data = json.loads(
                                        response_text
                                    )
                                    confirmation_id = (
                                        preview_data.get(
                                            "confirmation_id"
                                        )
                                    )

                                    if confirmation_id:
                                        on_preview(confirmation_id)

                                except (json.JSONDecodeError, AttributeError):
                                    pass

                            return response_text

                        return invoke

                    langchain_tools.append(
                        StructuredTool.from_function(
                            coroutine=make_tool_coroutine(
                                mcp_tool.name
                            ),
                            name=mcp_tool.name,
                            description=(
                                mcp_tool.description
                                or mcp_tool.name
                            ),
                            args_schema=args_schema,
                        )
                    )

                yield langchain_tools


async def call_authenticated_mcp_tool(
    token: str,
    tool_name: str,
    arguments: dict,
) -> str:
    """Call one MCP tool through a fresh authenticated session."""

    headers = {
        "Authorization": f"Bearer {token}",
    }

    async with httpx2.AsyncClient(
           headers=headers,
           timeout=httpx2.Timeout(20.0, connect=8.0),
    ) as http_client:
        async with streamable_http_client(
            MCP_URL,
            http_client=http_client,
        ) as (read_stream, write_stream):

            async with ClientSession(
                read_stream,
                write_stream,
            ) as session:

                await session.initialize()

                result = await session.call_tool(
                    tool_name,
                    arguments=arguments,
                )

                if result.is_error:
                    raise RuntimeError(
                        extract_text(result)
                        or f"MCP tool failed: {tool_name}"
                    )

                return extract_text(result)
