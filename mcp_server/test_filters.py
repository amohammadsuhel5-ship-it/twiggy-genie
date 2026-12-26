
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

    tests = [
        {
            "name": "Vegetarian",
            "args": {"diet": "veg"},
            "check": lambda d: d["veg_type"] == "veg"
        },
        {
            "name": "No peanuts",
            "args": {"exclude_allergens": ["peanut"]},
            "check": lambda d: "peanut" not in d["allergens"]
        },
        {
            "name": "Maximum price 300",
            "args": {"max_price": 300},
            "check": lambda d: d["price"] <= 300
        },
        {
            "name": "Maximum spice level 2",
            "args": {"max_spice_level": 2},
            "check": lambda d: d["spice_level"] <= 2
        },
        {
            "name": "Jain-friendly",
            "args": {"diet": "jain"},
            "check": lambda d: d["jain_friendly"] is True
        },
        {
            "name": "Combined filters",
            "args": {
                "diet": "veg",
                "exclude_allergens": ["peanut", "dairy"],
                "max_price": 300,
                "max_spice_level": 3
            },
            "check": lambda d: (
                d["veg_type"] == "veg"
                and "peanut" not in d["allergens"]
                and "dairy" not in d["allergens"]
                and d["price"] <= 300
                and d["spice_level"] <= 3
            )
        }
    ]

    passed = 0
    failed = 0

    async with streamablehttp_client(
        "http://127.0.0.1:8000/mcp/",
        headers=headers
    ) as (read_stream, write_stream, get_session_id):

        async with ClientSession(read_stream, write_stream) as session:

            await session.initialize()

            for test in tests:

                print("\nTEST:", test["name"])

                result = await session.call_tool(
                    "search_dishes",
                    test["args"]
                )

                data = json.loads(result.content[0].text)

                if not data.get("success"):
                    print("FAIL: Tool returned an error.")
                    failed += 1
                    continue

                dishes = data.get("results", [])

                invalid = [
                    dish for dish in dishes
                    if not test["check"](dish)
                ]

                if invalid:
                    print("FAIL:", len(invalid), "invalid dishes found.")
                    print("Example:", invalid[0]["name"])
                    failed += 1
                else:
                    print("PASS:", len(dishes), "dishes verified.")
                    passed += 1

            # Invalid diet test
            print("\nTEST: Invalid diet")

            result = await session.call_tool(
                "search_dishes",
                {"diet": "unknown"}
            )

            data = json.loads(result.content[0].text)

            if data.get("success") is False:
                print("PASS: Invalid diet rejected.")
                passed += 1
            else:
                print("FAIL: Invalid diet was accepted.")
                failed += 1

            # Invalid allergen test
            print("\nTEST: Invalid allergen")

            result = await session.call_tool(
                "search_dishes",
                {"exclude_allergens": ["unknown_allergen"]}
            )

            data = json.loads(result.content[0].text)

            if data.get("success") is False:
                print("PASS: Invalid allergen rejected.")
                passed += 1
            else:
                print("FAIL: Invalid allergen was accepted.")
                failed += 1

            # Invalid spice level test
            print("\nTEST: Invalid spice level")

            result = await session.call_tool(
                "search_dishes",
                {"max_spice_level": 10}
            )

            data = json.loads(result.content[0].text)

            if data.get("success") is False:
                print("PASS: Invalid spice level rejected.")
                passed += 1
            else:
                print("FAIL: Invalid spice level was accepted.")
                failed += 1

    print("\n" + "=" * 40)
    print("FINAL TEST REPORT")
    print("=" * 40)
    print("Passed:", passed)
    print("Failed:", failed)
    print("Total:", passed + failed)

    if failed == 0:
        print("ALL TESTS PASSED!")
    else:
        print("SOME TESTS FAILED. Review the output.")


if __name__ == "__main__":
    asyncio.run(main())
