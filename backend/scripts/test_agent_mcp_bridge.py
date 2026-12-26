import asyncio
import getpass

from app.agent.mcp_tools import authenticated_mcp_tools


async def main():
    token = getpass.getpass("Enter eval Bearer token: ").strip()

    if not token:
        raise ValueError("Token was empty. Please enter a valid eval token.")

    async with authenticated_mcp_tools(token) as tools:
        print("LangChain tools discovered:", len(tools))

        for tool in tools:
            print("-", tool.name)
            print("  Schema:", tool.args_schema.model_json_schema())


if __name__ == "__main__":
    asyncio.run(main())
