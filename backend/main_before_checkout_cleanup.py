import asyncio
import json
import secrets
import uuid
import logging

logger = logging.getLogger(__name__)    

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field

from .auth import (
    register_user,
    login_user,
    get_user_from_token,
    initialize_auth_table
)
from .database import get_connection, initialize_database
from .agent import run_agent
from .order_simulator import run_order_status_simulator

from mcp_server.server import mcp
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

# --------------------------------------------------
# APPLICATION LIFESPAN
# --------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp.session_manager.run():
        simulator_task = asyncio.create_task(
            run_order_status_simulator()
        )

        print("Twiggy Genie order simulator started.")

        try:
            yield
        finally:
            simulator_task.cancel()

            try:
                await simulator_task
            except asyncio.CancelledError:
                print("Twiggy Genie order simulator stopped.")


# --------------------------------------------------
# FASTAPI APPLICATION
# --------------------------------------------------

app = FastAPI(
    title="Twiggy Genie API",
    lifespan=lifespan
)


# --------------------------------------------------
# DATABASE INITIALIZATION
# --------------------------------------------------

initialize_database()
initialize_auth_table()


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

security = HTTPBearer(auto_error=False)

BASE_DIR = Path(__file__).resolve().parent.parent
DATASET_DIR = BASE_DIR / "dataset"

with open(
    DATASET_DIR / "restaurants.json",
    "r",
    encoding="utf-8"
) as file:
    restaurants = json.load(file)

with open(
    DATASET_DIR / "dishes.json",
    "r",
    encoding="utf-8"
) as file:
    dishes = json.load(file)

RESTAURANTS_BY_ID = {
    restaurant["id"]: restaurant
    for restaurant in restaurants
}

DISHES_BY_ID = {
    dish["id"]: dish
    for dish in dishes
}

VALID_ALLERGENS = {
    "dairy",
    "egg",
    "gluten",
    "peanut",
    "shellfish",
    "soy",
    "tree_nut"
}


# --------------------------------------------------
# REQUEST MODELS
# --------------------------------------------------

class RegisterRequest(BaseModel):
    name: str
    email: str
    password: str


class LoginRequest(BaseModel):
    email: str
    password: str


class EvaluationProfile(BaseModel):
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(min_length=1)
    budget: float = Field(gt=0)
    address: str = ""
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    history: list[dict] = Field(default_factory=list)
class CheckoutConfirmRequest(BaseModel):
    confirmation_id: str = Field(min_length=1)
    high_value_confirmed: bool = False

# --------------------------------------------------
# AUTHENTICATION DEPENDENCY
# --------------------------------------------------

def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Bearer token required"  
        )

    if credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="Invalid authentication scheme"
        )

    user = get_user_from_token(credentials.credentials)

    if user is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token"
        )

    return user


# --------------------------------------------------
# HOME
# --------------------------------------------------

@app.get("/")
def home():
    return {
        "message": "Welcome to Twiggy Genie!",
        "status": "Backend is running"
    }


# --------------------------------------------------
# DATASET ROUTES
# --------------------------------------------------

@app.get("/restaurants")
def get_restaurants():
    return restaurants


@app.get("/dishes")
def get_dishes():
    return dishes


@app.get("/search")
def search_dishes(query: str):
    results = [
        dish for dish in dishes
        if query.lower() in str(dish).lower()
    ]

    return {
        "query": query,
        "results": results
    }


# --------------------------------------------------
# USER REGISTRATION
# --------------------------------------------------

@app.post("/api/auth/register", status_code=201)
def api_register(request: RegisterRequest):
    try:
        user = register_user(
            request.name,
            request.email,
            request.password
        )

        return {
            "message": "Registration successful",
            "user": user
        }

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )


# --------------------------------------------------
# USER LOGIN
# --------------------------------------------------

@app.post("/api/auth/login")
def api_login(request: LoginRequest):
    try:
        return login_user(
            request.email,
            request.password
        )

    except ValueError:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )


# --------------------------------------------------
# EVALUATION TOKEN
# --------------------------------------------------

@app.post("/api/eval/token")
def create_evaluation_token(profile: EvaluationProfile):

    if (profile.latitude is None) != (profile.longitude is None):
        raise HTTPException(
            status_code=400,
            detail="Latitude and longitude must be provided together."
        )

    allergens = [
        allergen.strip().lower()
        for allergen in profile.allergens
    ]

    invalid_allergens = set(allergens) - VALID_ALLERGENS

    if invalid_allergens:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid allergens: {sorted(invalid_allergens)}"
        )

    city = profile.city.strip()

    if not city:
        raise HTTPException(
            status_code=400,
            detail="City cannot be empty"
        )

    email = f"eval-{uuid.uuid4().hex}@twiggy.local"
    password = secrets.token_urlsafe(32)

    try:
        user = register_user(
            name="Twiggy Evaluation User",
            email=email,
            password=password
        )

        connection = get_connection()

        try:
            connection.execute(
                """
                UPDATE users
                SET address = ?,
                    diet = ?,
                    allergens = ?,
                    city = ?,
                    budget = ?,
                    latitude = ?,
                    longitude = ?
                WHERE id = ?
                """,
                (
                    profile.address.strip(),
                    profile.diet,
                    json.dumps(allergens),
                    city,
                    profile.budget,
                    profile.latitude,
                    profile.longitude,
                    user["user_id"]
                )
            )

            connection.commit()

        finally:
            connection.close()

        login_result = login_user(email, password)

        return {
            "token": login_result["access_token"]
        }

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )


# --------------------------------------------------
# CURRENT USER PROFILE
# --------------------------------------------------

@app.get("/api/auth/me")
def get_my_profile(
    current_user: dict = Depends(get_current_user)
):
    connection = get_connection()

    try:
        profile = connection.execute(
            """
            SELECT address, diet, allergens, city, budget,
                   latitude, longitude
            FROM users
            WHERE id = ?
            """,
            (current_user["id"],)
        ).fetchone()

        if profile is None:
            raise HTTPException(
                status_code=404,
                detail="User profile not found"
            )

        return {
            "message": "Authentication successful",
            "user": {
                **current_user,
                "address": profile["address"],
                "diet": profile["diet"],
                "allergens": json.loads(profile["allergens"]),
                "city": profile["city"],
                "budget": profile["budget"],
                "latitude": profile["latitude"],
                "longitude": profile["longitude"]
            }
        }

    finally:
        connection.close()


# --------------------------------------------------
# LIVE CART API
# --------------------------------------------------

@app.get("/api/cart")
def get_my_cart(
    current_user: dict = Depends(get_current_user)
):
    connection = get_connection()

    try:
        cart = connection.execute(
            """
            SELECT id
            FROM carts
            WHERE user_id = ?
            """,
            (current_user["id"],)
        ).fetchone()

        if cart is None:
            return {
                "success": True,
                "items": [],
                "item_count": 0,
                "total_amount": 0
            }

        rows = connection.execute(
            """
            SELECT dish_id, quantity
            FROM cart_items
            WHERE cart_id = ?
            ORDER BY dish_id
            """,
            (cart["id"],)
        ).fetchall()

        cart_items = []
        total_amount = 0
        item_count = 0

        for row in rows:
            dish = DISHES_BY_ID.get(row["dish_id"])

            if dish is None:
                continue

            restaurant = RESTAURANTS_BY_ID.get(
                dish["restaurant_id"],
                {}
            )

            quantity = row["quantity"]
            unit_price = dish["price"]
            subtotal = unit_price * quantity

            cart_items.append({
                "dish_id": dish["id"],
                "dish_name": dish["name"],
                "restaurant_id": dish["restaurant_id"],
                "restaurant_name": restaurant.get(
                    "name",
                    "Unknown restaurant"
                ),
                "quantity": quantity,
                "unit_price": unit_price,
                "subtotal": subtotal
            })

            total_amount += subtotal
            item_count += quantity

        return {
            "success": True,
            "items": cart_items,
            "item_count": item_count,
            "total_amount": total_amount
        }

    finally:
        connection.close()

# --------------------------------------------------
# CHECKOUT API
# --------------------------------------------------

MCP_SERVER_URL = "http://127.0.0.1:8000/mcp"


async def call_checkout_mcp_tool(
    tool_name: str,
    access_token: str,
    arguments: dict | None = None
):
    async with streamablehttp_client(
        url=MCP_SERVER_URL,
        headers={
            "Authorization": f"Bearer {access_token}"
        },
        timeout=30,
        sse_read_timeout=300,
    ) as (read_stream, write_stream, get_session_id):

        async with ClientSession(
            read_stream,
            write_stream
        ) as session:

            await session.initialize()

            result = await session.call_tool(
                tool_name,
                arguments=arguments or {}
            )

            if result.isError:
                raise HTTPException(
                    status_code=400,
                    detail="Checkout operation failed."
                )

            structured = getattr(
                result,
                "structuredContent",
                None
            )

            if isinstance(structured, dict):
                return structured

            for item in result.content or []:
                if hasattr(item, "text"):
                    try:
                        return json.loads(item.text)
                    except json.JSONDecodeError:
                        continue

            raise HTTPException(
                status_code=502,
                detail="Invalid response from checkout service."
            )


@app.post("/api/checkout/preview")
async def checkout_preview(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    current_user: dict = Depends(get_current_user)
):
    try:
        result = await call_checkout_mcp_tool(
            tool_name="preview_order",
            access_token=credentials.credentials
        )

        return result

    except HTTPException:
        raise

    except Exception:
        raise HTTPException(
            status_code=502,
            detail="Unable to preview your order. Please try again."
        )


@app.post("/api/checkout/confirm")
async def checkout_confirm(
    request: CheckoutConfirmRequest,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    current_user: dict = Depends(get_current_user)
):
    try:
        result = await call_checkout_mcp_tool(
            tool_name="place_order",
            access_token=credentials.credentials,
            arguments={
                "confirmation_id": request.confirmation_id,
                "high_value_confirmed": request.high_value_confirmed
            }
        )

        return result

    except HTTPException:
        raise

    except Exception:
        raise HTTPException(
            status_code=502,
            detail="Unable to place your order. Please try again."
        )

# --------------------------------------------------
# CHECKOUT API
# --------------------------------------------------

MCP_SERVER_URL = "http://127.0.0.1:8000/mcp"


async def call_checkout_mcp_tool(
    tool_name: str,
    access_token: str,
    arguments: dict | None = None
):
    async with streamablehttp_client(
        url=MCP_SERVER_URL,
        headers={
            "Authorization": f"Bearer {access_token}"
        },
        timeout=30,
        sse_read_timeout=300,
    ) as (read_stream, write_stream, get_session_id):

        async with ClientSession(
            read_stream,
            write_stream
        ) as session:

            await session.initialize()

            result = await session.call_tool(
                tool_name,
                arguments=arguments or {}
            )

            if result.isError:
                raise HTTPException(
                    status_code=400,
                    detail="Checkout operation failed."
                )

            structured = getattr(
                result,
                "structuredContent",
                None
            )

            if isinstance(structured, dict):
                return structured

            for item in result.content or []:
                if hasattr(item, "text"):
                    try:
                        return json.loads(item.text)
                    except json.JSONDecodeError:
                        continue

            raise HTTPException(
                status_code=502,
                detail="Invalid response from checkout service."
            )


@app.post("/api/checkout/preview")
async def checkout_preview(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    current_user: dict = Depends(get_current_user)
):
    try:
        result = await call_checkout_mcp_tool(
            tool_name="preview_order",
            access_token=credentials.credentials
        )

        return result

    except HTTPException:
        raise

    except Exception:
        raise HTTPException(
            status_code=502,
            detail="Unable to preview your order. Please try again."
        )


@app.post("/api/checkout/confirm")
async def checkout_confirm(
    request: CheckoutConfirmRequest,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    current_user: dict = Depends(get_current_user)
):
    try:
        result = await call_checkout_mcp_tool(
            tool_name="place_order",
            access_token=credentials.credentials,
            arguments={
                "confirmation_id": request.confirmation_id,
                "high_value_confirmed": request.high_value_confirmed
            }
        )

        return result

    except HTTPException:
        raise

    except Exception:
        raise HTTPException(
            status_code=502,
            detail="Unable to place your order. Please try again."
        )

# --------------------------------------------------
# CHECKOUT API
# --------------------------------------------------

MCP_SERVER_URL = "http://127.0.0.1:8000/mcp"


async def call_checkout_mcp_tool(
    tool_name: str,
    access_token: str,
    arguments: dict | None = None
):
    async with streamablehttp_client(
        url=MCP_SERVER_URL,
        headers={
            "Authorization": f"Bearer {access_token}"
        },
        timeout=30,
        sse_read_timeout=300,
    ) as (read_stream, write_stream, get_session_id):

        async with ClientSession(
            read_stream,
            write_stream
        ) as session:

            await session.initialize()

            result = await session.call_tool(
                tool_name,
                arguments=arguments or {}
            )

            if result.isError:
                raise HTTPException(
                    status_code=400,
                    detail="Checkout operation failed."
                )

            structured = getattr(
                result,
                "structuredContent",
                None
            )

            if isinstance(structured, dict):
                return structured

            for item in result.content or []:
                if hasattr(item, "text"):
                    try:
                        return json.loads(item.text)
                    except json.JSONDecodeError:
                        continue

            raise HTTPException(
                status_code=502,
                detail="Invalid response from checkout service."
            )


@app.post("/api/checkout/preview")
async def checkout_preview(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    current_user: dict = Depends(get_current_user)
):
    try:
        result = await call_checkout_mcp_tool(
            tool_name="preview_order",
            access_token=credentials.credentials
        )

        return result

    except HTTPException:
        raise

    except Exception:
        raise HTTPException(
            status_code=502,
            detail="Unable to preview your order. Please try again."
        )


@app.post("/api/checkout/confirm")
async def checkout_confirm(
    request: CheckoutConfirmRequest,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    current_user: dict = Depends(get_current_user)
):
    try:
        result = await call_checkout_mcp_tool(
            tool_name="place_order",
            access_token=credentials.credentials,
            arguments={
                "confirmation_id": request.confirmation_id,
                "high_value_confirmed": request.high_value_confirmed
            }
        )

        return result

    except HTTPException:
        raise

    except Exception:
        raise HTTPException(
            status_code=502,
            detail="Unable to place your order. Please try again."
        )


# --------------------------------------------------
# GENIE CHAT
# --------------------------------------------------

@app.post("/api/chat")
async def chat_with_genie(
    request: ChatRequest,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    current_user: dict = Depends(get_current_user)
):
    try:
        result = await run_agent(
            user_message=request.message,
            access_token=credentials.credentials,
            history=request.history
        )

        return {
            "reply": result["reply"],
            "tool_trace": result["tool_trace"]
        }

    except Exception:
        logger.exception("Genie chat request failed")
        raise HTTPException(
            status_code=502,
            detail="Twiggy Genie is temporarily unable to process your message. Please try again."
        )

# --------------------------------------------------
# MCP SERVER
# --------------------------------------------------

app.mount(
    "/mcp",
    mcp.streamable_http_app()
)
