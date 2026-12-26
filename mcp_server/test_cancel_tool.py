
import json
import os

from backend.auth import get_user_from_token
from backend.database import get_connection, initialize_database
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.middleware.bearer_auth import AuthenticatedUser
from mcp.server.auth.middleware.auth_context import auth_context_var
from mcp_server.server import cancel_order


initialize_database()

token = os.getenv("TWIGGY_TOKEN")

if not token:
    raise RuntimeError("TWIGGY_TOKEN is not set.")

user = get_user_from_token(token)

if user is None:
    raise RuntimeError("TWIGGY_TOKEN is invalid or expired.")

user_id = user["id"]

access_token = AccessToken(
    token=token,
    client_id=user_id,
    scopes=[],
    resource="http://127.0.0.1:8000/mcp"
)

authenticated_user = AuthenticatedUser(access_token)

test_order_ids = [
    "CANCEL_TOOL_PLACED",
    "CANCEL_TOOL_ACCEPTED",
    "CANCEL_TOOL_DELIVERED"
]

connection = get_connection()

try:
    with connection:
        connection.execute("""
            DELETE FROM orders
            WHERE id IN (?, ?, ?)
        """, test_order_ids)

        for order_id, status in [
            ("CANCEL_TOOL_PLACED", "placed"),
            ("CANCEL_TOOL_ACCEPTED", "accepted"),
            ("CANCEL_TOOL_DELIVERED", "delivered")
        ]:
            connection.execute("""
                INSERT INTO orders (
                    id, user_id, status,
                    total_amount, confirmation_status
                )
                VALUES (?, ?, ?, 100, 'confirmed')
            """, (order_id, user_id, status))

finally:
    connection.close()


def run_cancel_test(order_id, expected_success):
    result = json.loads(cancel_order(order_id))

    print(f"\nOrder: {order_id}")
    print("Result:", result)

    assert result["success"] == expected_success, (
        f"Unexpected cancellation result for {order_id}"
    )


context_token = auth_context_var.set(authenticated_user)

try:
    run_cancel_test("CANCEL_TOOL_PLACED", True)
    run_cancel_test("CANCEL_TOOL_ACCEPTED", False)
    run_cancel_test("CANCEL_TOOL_DELIVERED", False)

    print("\nPASS: Actual cancellation tool rules verified.")

finally:
    auth_context_var.reset(context_token)

    connection = get_connection()

    try:
        with connection:
            connection.execute("""
                DELETE FROM orders
                WHERE id IN (?, ?, ?)
            """, test_order_ids)

    finally:
        connection.close()
