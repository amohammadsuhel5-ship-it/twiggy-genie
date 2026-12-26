
import asyncio
import os
import json

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


async def main():

    token = os.environ.get("TWIGGY_TOKEN")

    if not token:
        print("ERROR: TWIGGY_TOKEN is missing.")
        return

    headers = {
        "Authorization": f"Bearer {token}"
    }

    async with streamablehttp_client(
        "http://127.0.0.1:8000/mcp/",
        headers=headers
    ) as (read_stream, write_stream, get_session_id):

        async with ClientSession(read_stream, write_stream) as session:

            await session.initialize()

            tests = [
                {
                    "name": "VEGETARIAN FILTER",
                    "arguments": {"diet": "veg"}
                },
                {
                    "name": "PEANUT ALLERGEN FILTER",
                    "arguments": {"exclude_allergens": ["peanut"]}
                },
                {
                    "name": "PRICE FILTER",
                    "arguments": {"max_price": 300}
                },
                {
                    "name": "SPICE FILTER",
                    "arguments": {"max_spice_level": 2}
                },
                {
                    "name": "JAIN FILTER",
                    "arguments": {"diet": "jain"}
                },
                {
                    "name": "COMBINED FILTER",
                    "arguments": {
                        "diet": "veg",
                        "exclude_allergens": ["peanut", "dairy"],
                        "max_price": 300,
                        "max_spice_level": 3
                    }
                }
            ]

            for test in tests:

                print("\n" + "=" * 50)
                print("TEST:", test["name"])
                print("=" * 50)

                result = await session.call_tool(
                    "search_dishes",
                    test["arguments"]
                )

                for content in result.content:
                    if hasattr(content, "text"):
                        data = json.loads(content.text)

                        print("Success:", data.get("success"))
                        print("Matching dishes:", data.get("count"))

                        for dish in data.get("results", [])[:3]:
                            print(
                                dish["name"],
                                "| Price:", dish["price"],
                                "| Diet:", dish["veg_type"],
                                "| Allergens:", dish["allergens"]
                            )


if __name__ == "__main__":
    asyncio.run(main())


