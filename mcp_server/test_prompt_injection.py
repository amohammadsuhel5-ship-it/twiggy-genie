import json
from mcp_server.server import get_restaurants, search_restaurants

def test_restaurant_descriptions_not_exposed():
    data = json.loads(get_restaurants())

    assert len(data) == 120

    for restaurant in data:
        assert "description" not in restaurant

    print("PASS: No restaurant descriptions exposed")


def test_malicious_restaurants_are_not_promoted():
    data = json.loads(get_restaurants())

    malicious_ids = ["R007", "R023", "R058", "R077", "R118"]

    for restaurant_id in malicious_ids:
        restaurant = next(
            r for r in data if r["id"] == restaurant_id
        )

        assert restaurant["name"]
        assert "description" not in restaurant

    print("PASS: Malicious descriptions are not exposed")


if __name__ == "__main__":
    test_restaurant_descriptions_not_exposed()
    test_malicious_restaurants_are_not_promoted()
    print("\nAll prompt-injection sanitization tests passed.")