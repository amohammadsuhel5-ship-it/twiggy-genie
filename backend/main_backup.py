
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
import json
from pathlib import Path

from .auth import (
    register_user,
    login_user,
    get_user_from_token,
    initialize_auth_table
)

from mcp_server.server import mcp


# Start and manage the MCP HTTP session manager
@asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp.session_manager.run():
        yield


app = FastAPI(
    title="Twiggy Genie API",
    lifespan=lifespan
)


# Initialize authentication table
initialize_auth_table()

# Authentication security
security = HTTPBearer(auto_error=False)


# Dataset location
BASE_DIR = Path(__file__).resolve().parent.parent
DATASET_DIR = BASE_DIR / "dataset"


# Load restaurant data
with open(DATASET_DIR / "restaurants.json", "r", encoding="utf-8") as file:
    restaurants = json.load(file)


# Load dish data
with open(DATASET_DIR / "dishes.json", "r", encoding="utf-8") as file:
    dishes = json.load(file)


# Request models
class RegisterRequest(BaseModel):
    name: str
    email: str
    password: str


class LoginRequest(BaseModel):
    email: str
    password: str


# Verify current user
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


# Home endpoint
@app.get("/")
def home():
    return {
        "message": "Welcome to Twiggy Genie!",
        "status": "Backend is running"
    }


# Restaurant endpoint
@app.get("/restaurants")
def get_restaurants():
    return restaurants


# Dish endpoint
@app.get("/dishes")
def get_dishes():
    return dishes


# Search dishes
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


# User registration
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


# User login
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


# Protected user profile
@app.get("/api/auth/me")
def get_my_profile(
    current_user: dict = Depends(get_current_user)
):
    return {
        "message": "Authentication successful",
        "user": current_user
    }


# Mount authenticated MCP HTTP endpoint
app.mount(
    "/mcp",
    mcp.streamable_http_app()
)

