
import json
import uuid
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from mcp.server.auth.settings import AuthSettings
from mcp.server.auth.middleware.auth_context import get_access_token

from backend.database import get_connection
from mcp_server.token_verifier import TwiggyTokenVerifier


# Project paths
BASE_DIR = Path(__file__).resolve().parent.parent
DATASET_DIR = BASE_DIR / "dataset"


# Load datasets
with open(DATASET_DIR / "dishes.json", "r", encoding="utf-8") as file:
    dishes = json.load(file)

with open(DATASET_DIR / "restaurants.json", "r", encoding="utf-8") as file:
    restaurants = json.load(file)


# Authentication settings
auth_settings = AuthSettings(
    issuer_url="http://127.0.0.1:8000",
    resource_server_url="http://127.0.0.1:8000/mcp",
    validate_token_resource=False
)


# Initialize MCP server
mcp = FastMCP(
    "Twiggy Genie",
    token_verifier=TwiggyTokenVerifier(),
    auth=auth_settings,
    streamable_http_path="/"
)


# Get authenticated user's database ID
def get_authenticated_user_id():
    token = get_access_token()

    if token is None:
        raise ValueError("Authentication required.")

    return token.client_id


# Find dish using its ID
def find_dish(dish_id):
    for dish in dishes:
        if dish["id"] == dish_id:
            return dish

    return None


# Get or create user's cart
def get_or_create_cart(connection, user_id):
    cart = connection.execute(
        "SELECT id FROM carts WHERE user_id = ?",
        (user_id,)
    ).fetchone()

    if cart:
        return cart["id"]

    cursor = connection.execute(
        "INSERT INTO carts (user_id) VALUES (?)",
        (user_id,)
    )

    return cursor.lastrowid


# 1. Search dishes
@mcp.tool()
def search_dishes(query: str) -> str:
    """Search for dishes using their names or available information."""

    results = [
        dish for dish in dishes
        if query.lower() in str(dish).lower()
    ]

    return json.dumps(results, ensure_ascii=False)


# 2. Get restaurants
@mcp.tool()
def get_restaurants() -> str:
    """Get the list of available restaurants."""

    return json.dumps(restaurants, ensure_ascii=False)


# 3. Get all dishes
@mcp.tool()
def get_all_dishes() -> str:
    """Get all available dishes."""

    return json.dumps(dishes, ensure_ascii=False)


# 4. Search restaurants
@mcp.tool()
def search_restaurants(query: str) -> str:
    """Search restaurants by name or available information."""

    results = [
        restaurant for restaurant in restaurants
        if query.lower() in str(restaurant).lower()
    ]

    return json.dumps(results, ensure_ascii=False)


# 5. Get restaurant menu
@mcp.tool()
def get_menu(restaurant_id: str) -> str:
    """Get all dishes available at a specific restaurant."""

    results = [
        dish for dish in dishes
        if dish["restaurant_id"] == restaurant_id
    ]

    if not results:
        return json.dumps({
            "message": "No dishes found for this restaurant."
        })

    return json.dumps(results, ensure_ascii=False)


# 6. Add dish to cart
@mcp.tool()
def add_to_cart(dish_id: str, quantity: int) -> str:
    """Add a dish to the authenticated user's shopping cart."""

    try:
        user_id = get_authenticated_user_id()

        if quantity <= 0:
            return json.dumps({
                "success": False,
                "message": "Quantity must be greater than zero."
            })

        dish = find_dish(dish_id)

        if dish is None:
            return json.dumps({
                "success": False,
                "message": "Dish not found."
            })

        connection = get_connection()

        try:
            with connection:
                cart_id = get_or_create_cart(connection, user_id)

                connection.execute("""
                    INSERT INTO cart_items
                    (cart_id, dish_id, quantity)
                    VALUES (?, ?, ?)
                    ON CONFLICT(cart_id, dish_id)
                    DO UPDATE SET
                    quantity = quantity + excluded.quantity
                """, (cart_id, dish_id, quantity))

            return json.dumps({
                "success": True,
                "message": "Dish added to cart successfully.",
                "dish": dish["name"],
                "quantity_added": quantity,
                "unit_price": dish["price"]
            }, ensure_ascii=False)

        finally:
            connection.close()

    except ValueError as error:
        return json.dumps({
            "success": False,
            "message": str(error)
        })


# 7. View user's cart
@mcp.tool()
def view_cart() -> str:
    """View the authenticated user's shopping cart."""

    try:
        user_id = get_authenticated_user_id()
        connection = get_connection()

        try:
            cart = connection.execute("""
                SELECT id FROM carts
                WHERE user_id = ?
            """, (user_id,)).fetchone()

            if not cart:
                return json.dumps({
                    "success": True,
                    "items": [],
                    "total_amount": 0,
                    "message": "Your cart is empty."
                })

            rows = connection.execute("""
                SELECT dish_id, quantity
                FROM cart_items
                WHERE cart_id = ?
            """, (cart["id"],)).fetchall()

            cart_items = []
            total_amount = 0

            for row in rows:
                dish = find_dish(row["dish_id"])

                if dish is None:
                    continue

                quantity = row["quantity"]
                subtotal = dish["price"] * quantity

                cart_items.append({
                    "dish_id": dish["id"],
                    "dish_name": dish["name"],
                    "quantity": quantity,
                    "unit_price": dish["price"],
                    "subtotal": subtotal
                })

                total_amount += subtotal

            return json.dumps({
                "success": True,
                "items": cart_items,
                "total_amount": total_amount
            }, ensure_ascii=False)

        finally:
            connection.close()

    except ValueError as error:
        return json.dumps({
            "success": False,
            "message": str(error)
        })


# 8. Preview order
@mcp.tool()
def preview_order() -> str:
    """Preview cart items and total before placing an order."""

    try:
        user_id = get_authenticated_user_id()
        connection = get_connection()

        try:
            cart = connection.execute("""
                SELECT id FROM carts
                WHERE user_id = ?
            """, (user_id,)).fetchone()

            if not cart:
                return json.dumps({
                    "success": False,
                    "message": "Your cart is empty."
                })

            rows = connection.execute("""
                SELECT dish_id, quantity
                FROM cart_items
                WHERE cart_id = ?
            """, (cart["id"],)).fetchall()

            if not rows:
                return json.dumps({
                    "success": False,
                    "message": "Your cart is empty."
                })

            items = []
            total_amount = 0

            for row in rows:
                dish = find_dish(row["dish_id"])

                if dish is None:
                    return json.dumps({
                        "success": False,
                        "message": "A dish in your cart is no longer available.",
                        "dish_id": row["dish_id"]
                    })

                quantity = row["quantity"]
                subtotal = dish["price"] * quantity

                items.append({
                    "dish_id": dish["id"],
                    "dish_name": dish["name"],
                    "quantity": quantity,
                    "unit_price": dish["price"],
                    "subtotal": subtotal
                })

                total_amount += subtotal

            return json.dumps({
                "success": True,
                "order_status": "preview_only",
                "confirmation_required": True,
                "items": items,
                "total_amount": total_amount,
                "message": "Please confirm before placing your order."
            }, ensure_ascii=False)

        finally:
            connection.close()

    except ValueError as error:
        return json.dumps({
            "success": False,
            "message": str(error)
        })


# 9. Place order
@mcp.tool()
def place_order(confirmed: bool) -> str:
    """Place the authenticated user's order after explicit confirmation."""

    try:
        user_id = get_authenticated_user_id()

        if confirmed is not True:
            return json.dumps({
                "success": False,
                "message": "Order not placed. Explicit confirmation is required."
            })

        connection = get_connection()

        try:
            with connection:
                cart = connection.execute("""
                    SELECT id FROM carts
                    WHERE user_id = ?
                """, (user_id,)).fetchone()

                if not cart:
                    return json.dumps({
                        "success": False,
                        "message": "Your cart is empty."
                    })

                rows = connection.execute("""
                    SELECT dish_id, quantity
                    FROM cart_items
                    WHERE cart_id = ?
                """, (cart["id"],)).fetchall()

                if not rows:
                    return json.dumps({
                        "success": False,
                        "message": "Your cart is empty."
                    })

                order_items = []
                total_amount = 0

                for row in rows:
                    dish = find_dish(row["dish_id"])

                    if dish is None:
                        return json.dumps({
                            "success": False,
                            "message": "A dish in your cart is no longer available.",
                            "dish_id": row["dish_id"]
                        })

                    quantity = row["quantity"]
                    unit_price = dish["price"]
                    subtotal = unit_price * quantity

                    order_items.append({
                        "dish_id": dish["id"],
                        "dish_name": dish["name"],
                        "quantity": quantity,
                        "unit_price": unit_price,
                        "subtotal": subtotal
                    })

                    total_amount += subtotal

                order_id = str(uuid.uuid4())

                connection.execute("""
                    INSERT INTO orders (
                        id,
                        user_id,
                        status,
                        total_amount,
                        confirmation_status
                    )
                    VALUES (?, ?, ?, ?, ?)
                """, (
                    order_id,
                    user_id,
                    "placed",
                    total_amount,
                    "confirmed"
                ))

                for item in order_items:
                    connection.execute("""
                        INSERT INTO order_items (
                            order_id,
                            dish_id,
                            dish_name,
                            quantity,
                            unit_price
                        )
                        VALUES (?, ?, ?, ?, ?)
                    """, (
                        order_id,
                        item["dish_id"],
                        item["dish_name"],
                        item["quantity"],
                        item["unit_price"]
                    ))

                connection.execute("""
                    DELETE FROM cart_items
                    WHERE cart_id = ?
                """, (cart["id"],))

            return json.dumps({
                "success": True,
                "message": "Your order has been placed successfully.",
                "order_id": order_id,
                "status": "placed",
                "confirmation_status": "confirmed",
                "items": order_items,
                "total_amount": total_amount
            }, ensure_ascii=False)

        finally:
            connection.close()

    except ValueError as error:
        return json.dumps({
            "success": False,
            "message": str(error)
        })


# 10. Track order
@mcp.tool()
def track_order(order_id: str) -> str:
    """Track an order belonging to the authenticated user."""

    try:
        user_id = get_authenticated_user_id()
        connection = get_connection()

        try:
            order = connection.execute("""
                SELECT id, status, total_amount,
                       confirmation_status, created_at
                FROM orders
                WHERE id = ? AND user_id = ?
            """, (order_id, user_id)).fetchone()

            if order is None:
                return json.dumps({
                    "success": False,
                    "message": "Order not found."
                })

            rows = connection.execute("""
                SELECT dish_id, dish_name,
                       quantity, unit_price
                FROM order_items
                WHERE order_id = ?
            """, (order_id,)).fetchall()

            items = []

            for row in rows:
                items.append({
                    "dish_id": row["dish_id"],
                    "dish_name": row["dish_name"],
                    "quantity": row["quantity"],
                    "unit_price": row["unit_price"],
                    "subtotal": row["quantity"] * row["unit_price"]
                })

            return json.dumps({
                "success": True,
                "order_id": order["id"],
                "status": order["status"],
                "confirmation_status": order["confirmation_status"],
                "total_amount": order["total_amount"],
                "created_at": order["created_at"],
                "items": items
            }, ensure_ascii=False)

        finally:
            connection.close()

    except ValueError as error:
        return json.dumps({
            "success": False,
            "message": str(error)
        })


# 11. Cancel order
@mcp.tool()
def cancel_order(order_id: str) -> str:
    """Cancel an order belonging to the authenticated user."""

    try:
        user_id = get_authenticated_user_id()
        connection = get_connection()

        try:
            with connection:
                order = connection.execute("""
                    SELECT id, status
                    FROM orders
                    WHERE id = ? AND user_id = ?
                """, (order_id, user_id)).fetchone()

                if order is None:
                    return json.dumps({
                        "success": False,
                        "message": "Order not found."
                    })

                if order["status"] == "cancelled":
                    return json.dumps({
                        "success": False,
                        "message": "This order is already cancelled."
                    })

                if order["status"] != "placed":
                    return json.dumps({
                        "success": False,
                        "message": "This order cannot be cancelled."
                    })

                connection.execute("""
                    UPDATE orders
                    SET status = 'cancelled'
                    WHERE id = ? AND user_id = ?
                """, (order_id, user_id))

            return json.dumps({
                "success": True,
                "message": "Order cancelled successfully.",
                "order_id": order_id,
                "status": "cancelled"
            })

        finally:
            connection.close()

    except ValueError as error:
        return json.dumps({
            "success": False,
            "message": str(error)
        })


if __name__ == "__main__":
    mcp.run()


