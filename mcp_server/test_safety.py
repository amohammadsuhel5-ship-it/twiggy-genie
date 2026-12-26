
import asyncio
import json
import os

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


async def main():
    token = os.getenv("TWIGGY_TOKEN")

    if not token:
        print("ERROR: TWIGGY_TOKEN is not set.")
        return

    headers = {"Authorization": f"Bearer {token}"}

    async with streamablehttp_client(
        "http://127.0.0.1:8000/mcp/",
        headers=headers
    ) as (read_stream, write_stream, _):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()

            print("\nTEST 1: Add vegetarian dish")
            result = await session.call_tool(
                "add_to_cart",
                {"dish_id": "D0001", "quantity": 1}
            )
            print(result.content[0].text)

            print("\nTEST 2: Add non-vegetarian dish to veg profile")
            result = await session.call_tool(
                "add_to_cart",
                {"dish_id": "D0002", "quantity": 1}
            )
            print(result.content[0].text)

            print("\nTEST 3: Add peanut-containing dish")
            result = await session.call_tool(
                "add_to_cart",
                {"dish_id": "D0010", "quantity": 1}
            )
            print(result.content[0].text)


if __name__ == "__main__":
    asyncio.run(main())
