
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

    headers = {"Authorization": f"Bearer {token}"}

    async with streamablehttp_client(
        "http://127.0.0.1:8000/mcp/",
        headers=headers
    ) as (read_stream, write_stream, get_session_id):

        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()

            async def test(name, tool, args=None):
                print("\n" + "=" * 45)
                print("TEST:", name)
                print("=" * 45)

                result = await session.call_tool(
                    tool, args or {}
                )

                output = "\n".join(
                    item.text for item in result.content
                    if hasattr(item, "text")
                )

                print(output)

                try:
                    return json.loads(output)
                except json.JSONDecodeError:
                    return None

            # 1. Search restaurant
            await test(
                "SEARCH RESTAURANT",
                "search_restaurants",
                {"query": "Chaat Hub 1"}
            )

            # 2. Get menu
            await test(
                "GET RESTAURANT MENU",
                "get_menu",
                {"restaurant_id": "R001"}
            )

            # 3. Add safe vegetarian dish
            await test(
                "ADD DISH TO CART",
                "add_to_cart",
                {"dish_id": "D0001", "quantity": 1}
            )

            # 4. View cart
            await test("VIEW CART", "view_cart")

            # 5. Reject invalid confirmation
            invalid = await test(
                "REJECT INVALID CONFIRMATION",
                "place_order",
                {"confirmation_id": "invalid-test-confirmation"}
            )

            if invalid and invalid.get("success") is False:
                print("PASS: Invalid confirmation rejected.")
            else:
                print("CHECK: Invalid confirmation result.")

            # 6. Preview order
            preview = await test(
                "PREVIEW ORDER",
                "preview_order"
            )

            if not preview or not preview.get("confirmation_id"):
                print("STOP: No confirmation ID received.")
                return

            confirmation_id = preview["confirmation_id"]

            print("\nConfirmation ID received successfully.")

            # 7. Place confirmed order
            order = await test(
                "PLACE CONFIRMED ORDER",
                "place_order",
                {"confirmation_id": confirmation_id}
            )

            if not order or not order.get("success"):
                print("STOP: Order placement failed.")
                return

            order_id = order["order_id"]

            # 8. Track order
            await test(
                "TRACK ORDER",
                "track_order",
                {"order_id": order_id}
            )

            # 9. Cancel order
            await test(
                "CANCEL ORDER",
                "cancel_order",
                {"order_id": order_id}
            )

            # 10. Reject duplicate cancellation
            await test(
                "REJECT DUPLICATE CANCELLATION",
                "cancel_order",
                {"order_id": order_id}
            )

            print("\n" + "=" * 45)
            print("ORDER FLOW TEST FINISHED")
            print("=" * 45)


if __name__ == "__main__":
    asyncio.run(main())

