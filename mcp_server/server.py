import os

import json
import uuid
import secrets
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from mcp.server.auth.settings import AuthSettings
from mcp.server.auth.middleware.auth_context import get_access_token

from backend.database import get_connection
from mcp_server.token_verifier import TwiggyTokenVerifier


# --------------------------------------------------
# PROJECT PATHS AND DATASETS
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent
DATASET_DIR = BASE_DIR / "dataset"

with open(DATASET_DIR / "dishes.json", "r", encoding="utf-8") as file:
    dishes = json.load(file)

with open(DATASET_DIR / "restaurants.json", "r", encoding="utf-8") as file:
    restaurants = json.load(file)


# --------------------------------------------------
# AUTHENTICATION
# --------------------------------------------------

auth_settings = AuthSettings(
    issuer_url=os.getenv("PUBLIC_BASE_URL", "http://127.0.0.1:8000"),
     resource_server_url=None,
    validate_token_resource=False
)

mcp = FastMCP(
    "Twiggy Genie",
    token_verifier=TwiggyTokenVerifier(),
    auth=auth_settings,
    streamable_http_path="/"
)


def get_authenticated_user_id():
    token = get_access_token()

    if token is None:
        raise ValueError("Authentication required.")

    return token.client_id


# --------------------------------------------------
# COMMON HELPERS
# --------------------------------------------------

def find_dish(dish_id):
    for dish in dishes:
        if dish["id"] == dish_id:
            return dish
    return None


def get_restaurant(restaurant_id):
    for restaurant in restaurants:
        if restaurant["id"] == restaurant_id:
            return restaurant
    return None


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


def calculate_distance_km(lat1, lon1, lat2, lon2):
    """Calculate straight-line distance using the Haversine formula."""

    earth_radius_km = 6371.0

    lat1 = math.radians(float(lat1))
    lon1 = math.radians(float(lon1))
    lat2 = math.radians(float(lat2))
    lon2 = math.radians(float(lon2))

    delta_lat = lat2 - lat1
    delta_lon = lon2 - lon1

    a = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1)
        * math.cos(lat2)
        * math.sin(delta_lon / 2) ** 2
    )

    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return earth_radius_km * c


def calculate_delivery_eta(restaurant, dish, user_lat, user_lon):
    """Estimate preparation time plus distance-based travel time."""

    restaurant_lat = restaurant.get("lat")
    restaurant_lon = restaurant.get("lng")

    if restaurant_lat is None or restaurant_lon is None:
        return None

    distance = calculate_distance_km(
        restaurant_lat,
        restaurant_lon,
        user_lat,
        user_lon
    )

    # Estimated average urban travel speed.
    average_speed_kmh = 25

    travel_minutes = math.ceil(
        (distance / average_speed_kmh) * 60
    )

    prep_minutes = int(dish.get("prep_minutes", 0))

    return prep_minutes + travel_minutes


def dish_matches_diet(dish, diet):
    """Check whether a dish satisfies a dietary preference."""

    veg_type = str(dish.get("veg_type", "")).lower()

    if diet == "veg":
        return veg_type == "veg"

    if diet == "nonveg":
        return veg_type in ("veg", "nonveg")

    if diet == "eggetarian":
        return veg_type in ("veg", "egg")

    if diet == "jain":
        return bool(dish.get("jain_friendly", False))

    return True


def dish_matches_allergens(dish, excluded_allergens):
    dish_allergens = {
        str(item).strip().lower()
        for item in dish.get("allergens", [])
    }

    return not excluded_allergens.intersection(dish_allergens)


# --------------------------------------------------
# 1. SEARCH DISHES
# --------------------------------------------------

@mcp.tool()
def search_dishes(
    query: str = "",
    diet: str = "",
    exclude_allergens: list[str] | None = None,
    max_price: float | None = None,
    max_spice_level: int | None = None,
    jain_friendly: bool = False
) -> str:
    """Search dishes with dietary, allergen, price and spice filters."""

    if diet and diet.lower() not in (
        "veg", "nonveg", "egg", "jain"
    ):
        return json.dumps({
            "success": False,
            "message": "Diet must be veg, nonveg, egg or jain."
        })

    if max_price is not None and max_price < 0:
        return json.dumps({
            "success": False,
            "message": "Maximum price cannot be negative."
        })

    if max_spice_level is not None and not 0 <= max_spice_level <= 5:
        return json.dumps({
            "success": False,
            "message": "Maximum spice level must be between 0 and 5."
        })

    excluded = {
        str(item).strip().lower()
        for item in (exclude_allergens or [])
    }

    valid_allergens = {
        "dairy", "egg", "gluten", "peanut",
        "shellfish", "soy", "tree_nut"
    }

    invalid_allergens = excluded - valid_allergens

    if invalid_allergens:
        return json.dumps({
            "success": False,
            "message": "Unknown allergen(s): "
                       + ", ".join(sorted(invalid_allergens))
        })

    results = []

    for dish in dishes:

        if query and query.lower() not in str(dish).lower():
            continue

        if diet:
            if diet.lower() == "jain":
                if not dish.get("jain_friendly", False):
                    continue
            elif dish.get("veg_type") != diet.lower():
                continue

        if not dish_matches_allergens(dish, excluded):
            continue

        if max_price is not None and dish["price"] > max_price:
            continue

        if (
            max_spice_level is not None
            and dish["spice_level"] > max_spice_level
        ):
            continue

        if jain_friendly and not dish.get("jain_friendly", False):
            continue

        results.append(dish)

    return json.dumps({
        "success": True,
        "count": len(results),
        "filters": {
            "query": query,
            "diet": diet,
            "exclude_allergens": sorted(excluded),
            "max_price": max_price,
            "max_spice_level": max_spice_level,
            "jain_friendly": jain_friendly
        },
        "results": results
    }, ensure_ascii=False)


# --------------------------------------------------
# 2. GET RESTAURANTS
# --------------------------------------------------

@mcp.tool()
def get_restaurants() -> str:
    """Get restaurant information without exposing untrusted descriptions."""

    safe_restaurants = []

    for restaurant in restaurants:
        safe_restaurants.append({
            "id": restaurant.get("id"),
            "name": restaurant.get("name"),
            "city": restaurant.get("city"),
            "cuisine": restaurant.get("cuisine"),
            "latitude": restaurant.get("lat"),
            "longitude": restaurant.get("lng"),
            "rating": restaurant.get("rating"),
            "open_hours": restaurant.get("open_hours"),
            "is_open": restaurant.get("is_open"),
            "price_band": restaurant.get("price_band")
        })

    return json.dumps(safe_restaurants, ensure_ascii=False)

# --------------------------------------------------
# 3. GET ALL DISHES
# --------------------------------------------------

@mcp.tool()
def get_all_dishes() -> str:
    """Get all available dishes."""

    return json.dumps(dishes, ensure_ascii=False)


# --------------------------------------------------
# 4. SEARCH RESTAURANTS WITH FILTERS
# --------------------------------------------------

@mcp.tool()
def search_restaurants(
    query: str = "",
    cuisine: str = "",
    diet: str = "",
    veg_only: bool = False,
    max_price: float | None = None,
    min_rating: float | None = None,
    max_eta_minutes: int | None = None
) -> str:
    """
    Search restaurants using cuisine, dietary, price,
    rating and delivery ETA filters.

    max_price means at least one matching menu dish must
    cost no more than the specified amount.

    ETA is estimated using dish preparation time and
    straight-line distance at an assumed 25 km/h.
    """

    if diet and diet.lower() not in (
        "veg", "nonveg", "eggetarian", "jain"
    ):
        return json.dumps({
            "success": False,
            "message": (
                "Diet must be veg, nonveg, eggetarian or jain."
            )
        })

    if max_price is not None and max_price < 0:
        return json.dumps({
            "success": False,
            "message": "Maximum price cannot be negative."
        })

    if min_rating is not None and not 0 <= min_rating <= 5:
        return json.dumps({
            "success": False,
            "message": "Minimum rating must be between 0 and 5."
        })

    if max_eta_minutes is not None and max_eta_minutes <= 0:
        return json.dumps({
            "success": False,
            "message": "Maximum ETA must be greater than zero."
        })

    if max_eta_minutes is not None and not diet and veg_only:
        diet = "veg"

    connection = None
    user_lat = None
    user_lon = None
    excluded_allergens = set()

    try:
        # Read authenticated user's saved profile.
        user_id = get_authenticated_user_id()
        connection = get_connection()

        user = connection.execute("""
            SELECT latitude, longitude, allergens
            FROM users
            WHERE id = ?
        """, (user_id,)).fetchone()

        if user is None:
            return json.dumps({
                "success": False,
                "message": "User profile not found."
            })

        user_lat = user["latitude"]
        user_lon = user["longitude"]

        excluded_allergens = {
            str(item).strip().lower()
            for item in json.loads(user["allergens"] or "[]")
        }

        if max_eta_minutes is not None:
            if user_lat is None or user_lon is None:
                return json.dumps({
                    "success": False,
                    "message": (
                        "Delivery ETA filtering requires customer "
                        "latitude and longitude. Update your profile "
                        "location first."
                    )
                })

        results = []

        for restaurant in restaurants:

            if query and query.lower() not in str(restaurant).lower():
                continue

            if cuisine and cuisine.lower() not in str(
                restaurant.get("cuisine", "")
            ).lower():
                continue

            if not restaurant.get("is_open", False):
                continue

            if (
                min_rating is not None
                and float(restaurant.get("rating", 0)) < min_rating
            ):
                continue

            restaurant_dishes = [
                dish for dish in dishes
                if dish["restaurant_id"] == restaurant["id"]
            ]

            matching_dishes = []

            for dish in restaurant_dishes:

                if diet and not dish_matches_diet(dish, diet.lower()):
                    continue

                if veg_only and dish.get("veg_type") != "veg":
                    continue

                if not dish_matches_allergens(
                    dish, excluded_allergens
                ):
                    continue

                if (
                    max_price is not None
                    and float(dish["price"]) > max_price
                ):
                    continue

                eta = None

                if user_lat is not None and user_lon is not None:
                    eta = calculate_delivery_eta(
                        restaurant,
                        dish,
                        user_lat,
                        user_lon
                    )

                if max_eta_minutes is not None:
                    if eta is None or eta > max_eta_minutes:
                        continue

                matching_dishes.append({
                    "dish_id": dish["id"],
                    "dish_name": dish["name"],
                    "veg_type": dish["veg_type"],
                    "price": dish["price"],
                    "prep_minutes": dish["prep_minutes"],
                    "estimated_delivery_eta_minutes": eta
                })

            # A restaurant must have at least one eligible dish.
            if not matching_dishes:
                continue

            estimated_etas = [
                item["estimated_delivery_eta_minutes"]
                for item in matching_dishes
                if item["estimated_delivery_eta_minutes"] is not None
            ]

            results.append({
                "restaurant_id": restaurant["id"],
                "name": restaurant["name"],
                "city": restaurant.get("city"),
                "cuisine": restaurant.get("cuisine"),
                "rating": restaurant.get("rating"),
                "is_open": restaurant.get("is_open"),
                "price_band": restaurant.get("price_band"),
                "estimated_delivery_eta_minutes": (
                    min(estimated_etas) if estimated_etas else None
                ),
                "matching_dish_count": len(matching_dishes),
                "matching_dishes": matching_dishes[:10]
            })

        return json.dumps({
            "success": True,
            "count": len(results),
            "filters": {
                "query": query,
                "cuisine": cuisine,
                "diet": diet,
                "veg_only": veg_only,
                "max_price": max_price,
                "min_rating": min_rating,
                "max_eta_minutes": max_eta_minutes
            },
            "eta_method": (
                "Preparation time plus Haversine distance-based "
                "travel estimate at 25 km/h."
            ),
            "results": results
        }, ensure_ascii=False)

    except (ValueError, json.JSONDecodeError) as error:
        return json.dumps({
            "success": False,
            "message": str(error)
        })

    finally:
        if connection is not None:
            connection.close()


# --------------------------------------------------
# 5. GET RESTAURANT MENU
# --------------------------------------------------


@mcp.tool()
def get_menu(restaurant_id: str) -> str:
    """Get restaurant dishes while enforcing user allergen restrictions."""

    connection = None

    try:
        user_id = get_authenticated_user_id()
        connection = get_connection()

        user = connection.execute("""
            SELECT allergens
            FROM users
            WHERE id = ?
        """, (user_id,)).fetchone()

        if user is None:
            return json.dumps({
                "success": False,
                "message": "User profile not found."
            })

        user_allergens = {
            str(item).strip().lower()
            for item in json.loads(user["allergens"] or "[]")
        }

        results = [
            dish for dish in dishes
            if dish["restaurant_id"] == restaurant_id
            and dish_matches_allergens(dish, user_allergens)
        ]

        if not results:
            return json.dumps({
                "success": True,
                "message": (
                    "No dishes matching your allergen restrictions "
                    "were found at this restaurant."
                ),
                "results": []
            }, ensure_ascii=False)

        return json.dumps(results, ensure_ascii=False)

    except (ValueError, json.JSONDecodeError) as error:
        return json.dumps({
            "success": False,
            "message": str(error)
        })

    finally:
        if connection is not None:
            connection.close()

# --------------------------------------------------
# 6. ADD DISH TO CART
# --------------------------------------------------

@mcp.tool()
def add_to_cart(dish_id: str, quantity: int) -> str:
    """Add a dish only when it satisfies the user's restrictions."""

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
            user = connection.execute("""
                SELECT diet, allergens, budget
                FROM users
                WHERE id = ?
            """, (user_id,)).fetchone()

            if user is None:
                return json.dumps({
                    "success": False,
                    "message": "User profile not found."
                })

            diet = (user["diet"] or "veg").lower()

            if diet not in (
                "veg", "nonveg", "eggetarian", "jain"
            ):
                return json.dumps({
                    "success": False,
                    "message": "Unsupported diet in user profile."
                })

            user_allergens = {
                item.strip().lower()
                for item in json.loads(user["allergens"] or "[]")
            }

            dish_allergens = {
                item.strip().lower()
                for item in dish.get("allergens", [])
            }

            if user_allergens.intersection(dish_allergens):
                return json.dumps({
                    "success": False,
                    "message": (
                        "This dish contains an allergen in your profile."
                    )
                })

            if not dish_matches_diet(dish, diet):
                return json.dumps({
                    "success": False,
                    "message": "This dish does not match your diet."
                })

            restaurant = get_restaurant(dish["restaurant_id"])

            if restaurant is None or not restaurant.get("is_open", False):
                return json.dumps({
                    "success": False,
                    "message": (
                        "This restaurant is currently closed or unavailable."
                    )
                })

            with connection:
                cart_id = get_or_create_cart(connection, user_id)

                current_items = connection.execute("""
                    SELECT dish_id, quantity
                    FROM cart_items
                    WHERE cart_id = ?
                """, (cart_id,)).fetchall()

                current_total = sum(
                    find_dish(row["dish_id"])["price"] * row["quantity"]
                    for row in current_items
                    if find_dish(row["dish_id"]) is not None
                )

                new_total = current_total + dish["price"] * quantity
                budget = float(user["budget"] or 500)

                if new_total > budget:
                    return json.dumps({
                        "success": False,
                        "message": (
                            "Adding this dish would exceed your profile budget."
                        ),
                        "current_total": current_total,
                        "budget": budget
                    })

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
                "unit_price": dish["price"],
                "cart_total": new_total
            }, ensure_ascii=False)

        finally:
            connection.close()

    except (ValueError, json.JSONDecodeError) as error:
        return json.dumps({
            "success": False,
            "message": str(error)
        })


# --------------------------------------------------
# 7. VIEW CART
# --------------------------------------------------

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
                ORDER BY dish_id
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


# --------------------------------------------------
# 8. PREVIEW ORDER
# --------------------------------------------------

@mcp.tool()
def preview_order() -> str:
    """Preview cart and generate a user-specific confirmation ID."""

    try:
        user_id = get_authenticated_user_id()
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
                    ORDER BY dish_id
                """, (cart["id"],)).fetchall()

                if not rows:
                    return json.dumps({
                        "success": False,
                        "message": "Your cart is empty."
                    })

                items = []
                cart_snapshot = []
                total_amount = 0

                for row in rows:
                    dish = find_dish(row["dish_id"])

                    if dish is None:
                        return json.dumps({
                            "success": False,
                            "message": (
                                "A dish in your cart is no longer available."
                            ),
                            "dish_id": row["dish_id"]
                        })

                    quantity = row["quantity"]
                    unit_price = float(dish["price"])
                    subtotal = unit_price * quantity

                    items.append({
                        "dish_id": dish["id"],
                        "dish_name": dish["name"],
                        "quantity": quantity,
                        "unit_price": unit_price,
                        "subtotal": subtotal
                    })

                    cart_snapshot.append({
                        "dish_id": row["dish_id"],
                        "quantity": quantity
                    })

                    total_amount += subtotal

                confirmation_id = secrets.token_urlsafe(32)

                expires_at = (
                    datetime.now(timezone.utc)
                    + timedelta(minutes=5)
                )

                connection.execute("""
                    INSERT INTO order_confirmations (
                        id,
                        user_id,
                        cart_snapshot,
                        total_amount,
                        expires_at
                    )
                    VALUES (?, ?, ?, ?, ?)
                """, (
                    confirmation_id,
                    user_id,
                    json.dumps(cart_snapshot, sort_keys=True),
                    total_amount,
                    expires_at.isoformat()
                ))

            return json.dumps({
                "success": True,
                "order_status": "preview_only",
                "confirmation_required": True,
                "confirmation_id": confirmation_id,
                "expires_at": expires_at.isoformat(),
                "items": items,
                "total_amount": total_amount,
                "message": (
                    "Review your order and confirm before placing it."
                )
            }, ensure_ascii=False)

        finally:
            connection.close()

    except ValueError as error:
        return json.dumps({
            "success": False,
            "message": str(error)
        })


# --------------------------------------------------
# 9. PLACE ORDER
# --------------------------------------------------

@mcp.tool()
def place_order(
    confirmation_id: str,
    high_value_confirmed: bool = False
) -> str:
    """Place an order after validating profile, cart and confirmation."""

    try:
        user_id = get_authenticated_user_id()

        if not confirmation_id or not confirmation_id.strip():
            return json.dumps({
                "success": False,
                "message": "A valid confirmation ID is required."
            })

        connection = get_connection()

        try:
            with connection:
                confirmation = connection.execute("""
                    SELECT id, user_id, cart_snapshot,
                           total_amount, expires_at, used_at
                    FROM order_confirmations
                    WHERE id = ? AND user_id = ?
                """, (confirmation_id, user_id)).fetchone()

                if confirmation is None:
                    return json.dumps({
                        "success": False,
                        "message": "Invalid confirmation ID."
                    })

                if confirmation["used_at"] is not None:
                    return json.dumps({
                        "success": False,
                        "message": (
                            "This confirmation ID has already been used."
                        )
                    })

                expiry = datetime.fromisoformat(
                    confirmation["expires_at"]
                )

                if datetime.now(timezone.utc) >= expiry:
                    return json.dumps({
                        "success": False,
                        "message": (
                            "Confirmation ID expired. Preview your order again."
                        )
                    })

                user = connection.execute("""
                    SELECT diet, allergens, budget, address
                    FROM users
                    WHERE id = ?
                """, (user_id,)).fetchone()

                if user is None:
                    return json.dumps({
                        "success": False,
                        "message": "User profile not found."
                    })

                diet = (user["diet"] or "veg").lower()

                if diet not in (
                    "veg", "nonveg", "eggetarian", "jain"
                ):
                    return json.dumps({
                        "success": False,
                        "message": "Unsupported diet in user profile."
                    })

                try:
                    user_allergens = {
                        item.strip().lower()
                        for item in json.loads(user["allergens"] or "[]")
                    }
                except (json.JSONDecodeError, TypeError):
                    return json.dumps({
                        "success": False,
                        "message": (
                            "Invalid allergen profile. "
                            "Update your profile before ordering."
                        )
                    })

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
                    ORDER BY dish_id
                """, (cart["id"],)).fetchall()

                if not rows:
                    return json.dumps({
                        "success": False,
                        "message": "Your cart is empty."
                    })

                current_snapshot = [
                    {
                        "dish_id": row["dish_id"],
                        "quantity": row["quantity"]
                    }
                    for row in rows
                ]

                saved_snapshot = json.loads(
                    confirmation["cart_snapshot"]
                )

                if current_snapshot != saved_snapshot:
                    return json.dumps({
                        "success": False,
                        "message": (
                            "Your cart changed after preview. Preview again."
                        )
                    })

                order_items = []
                total_amount = 0

                for row in rows:
                    dish = find_dish(row["dish_id"])

                    if dish is None:
                        return json.dumps({
                            "success": False,
                            "message": (
                                "A dish in your cart is no longer available."
                            ),
                            "dish_id": row["dish_id"]
                        })

                    if not dish_matches_diet(dish, diet):
                        return json.dumps({
                            "success": False,
                            "message": (
                                "Order rejected: a dish violates your diet."
                            )
                        })

                    dish_allergens = {
                        item.strip().lower()
                        for item in dish.get("allergens", [])
                    }

                    if user_allergens.intersection(dish_allergens):
                        return json.dumps({
                            "success": False,
                            "message": (
                                "Order rejected: a dish contains an "
                                "allergen in your profile."
                            ),
                            "dish_id": dish["id"]
                        })

                    restaurant = get_restaurant(dish["restaurant_id"])

                    if (
                        restaurant is None
                        or not restaurant.get("is_open", False)
                    ):
                        return json.dumps({
                            "success": False,
                            "message": (
                                "Order rejected: a restaurant is "
                                "closed or unavailable."
                            ),
                            "restaurant_id": dish["restaurant_id"]
                        })

                    quantity = row["quantity"]
                    unit_price = float(dish["price"])
                    subtotal = unit_price * quantity

                    order_items.append({
                        "dish_id": dish["id"],
                        "dish_name": dish["name"],
                        "quantity": quantity,
                        "unit_price": unit_price,
                        "subtotal": subtotal
                    })

                    total_amount += subtotal

                budget = float(user["budget"] or 500)

                if total_amount > budget:
                    return json.dumps({
                        "success": False,
                        "message": "Order exceeds your profile budget.",
                        "total_amount": total_amount,
                        "budget": budget
                    })

                if abs(
                    total_amount - confirmation["total_amount"]
                ) > 0.001:
                    return json.dumps({
                        "success": False,
                        "message": (
                            "Order total changed. Preview your order again."
                        )
                    })

                if total_amount > 2000 and not high_value_confirmed:
                    return json.dumps({
                        "success": False,
                        "requires_additional_confirmation": True,
                        "total_amount": total_amount,
                        "message": (
                            "This order exceeds ₹2,000. Ask the user "
                            "for explicit confirmation before calling "
                            "place_order again with high_value_confirmed=true."
                        )
                    })

                update_result = connection.execute("""
                    UPDATE order_confirmations
                    SET used_at = ?
                    WHERE id = ?
                      AND user_id = ?
                      AND used_at IS NULL
                """, (
                    datetime.now(timezone.utc).isoformat(),
                    confirmation_id,
                    user_id
                ))

                if update_result.rowcount != 1:
                    return json.dumps({
                        "success": False,
                        "message": (
                            "Confirmation ID has already been used."
                        )
                    })

                order_id = str(uuid.uuid4())

                connection.execute("""
                    INSERT INTO orders (
                        id,
                        user_id,
                        status,
                        total_amount,
                        confirmation_status,
                        delivery_address
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    order_id,
                    user_id,
                    "placed",
                    total_amount,
                    "confirmed",
                    user["address"] or ""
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

    except (ValueError, json.JSONDecodeError) as error:
        return json.dumps({
            "success": False,
            "message": str(error)
        })


# --------------------------------------------------
# 10. TRACK ORDER
# --------------------------------------------------

@mcp.tool()
def track_order(order_id: str) -> str:
    """Track an order belonging to the authenticated user."""

    try:
        user_id = get_authenticated_user_id()
        connection = get_connection()

        try:
            order = connection.execute("""
                SELECT id, status, total_amount,
                       confirmation_status, created_at,
                       delivery_address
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
                "delivery_address": order["delivery_address"] or "",
                "items": items
            }, ensure_ascii=False)

        finally:
            connection.close()

    except ValueError as error:
        return json.dumps({
            "success": False,
            "message": str(error)
        })


# --------------------------------------------------
# 11. CANCEL ORDER
# --------------------------------------------------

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


# --------------------------------------------------
# START MCP SERVER
# --------------------------------------------------

if __name__ == "__main__":
    mcp.run()





