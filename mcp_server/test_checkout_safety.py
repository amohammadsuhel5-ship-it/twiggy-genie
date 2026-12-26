
import asyncio
import json
import urllib.request

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


def create_test_token():
    url = "http://127.0.0.1:8000/api/eval/token"

    payload = {
        "diet": "veg",
        "allergens": [],
        "city": "Bengaluru",
        "budget": 3000
    }

    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    with urllib.request.urlopen(request) as response:
        return json.loads(response.read().decode())["token"]


async def main():
    token = create_test_token()

    headers = {
        "Authorization": f"Bearer {token}"
    }

    async with streamablehttp_client(
        "http://127.0.0.1:8000/mcp/",
        headers=headers
    ) as (read_stream, write_stream, _):

        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()

            print("\nTEST 1: Add six vegetarian dishes")

            result = await session.call_tool(
                "add_to_cart",
                {"dish_id": "D0001", "quantity": 6}
            )

            add_result = json.loads(result.content[0].text)
            print(add_result)

            if not add_result.get("success"):
                print("TEST FAILED")
                return

            print("\nTEST 2: Preview order")

            result = await session.call_tool("preview_order", {})

            preview = json.loads(result.content[0].text)
            print({
                "success": preview.get("success"),
                "total_amount": preview.get("total_amount")
            })

            if not preview.get("success"):
                print("TEST FAILED")
                return

            confirmation_id = preview["confirmation_id"]

            print("\nTEST 3: Require additional confirmation above Rs. 2000")

            result = await session.call_tool(
                "place_order",
                {
                    "confirmation_id": confirmation_id,
                    "high_value_confirmed": False
                }
            )

            checkout = json.loads(result.content[0].text)
            print(checkout)

            if (
                checkout.get("success") is False
                and checkout.get("requires_additional_confirmation") is True
                and checkout.get("total_amount", 0) > 2000
            ):
                print("\nPASS: Additional confirmation required.")
            else:
                print("\nFAIL: High-value confirmation check did not behave as expected.")

            print("\nNo order was placed by this test.")


if __name__ == "__main__":
    asyncio.run(main())
