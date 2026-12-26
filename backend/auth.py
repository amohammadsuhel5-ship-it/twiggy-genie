
import hashlib
import secrets
import uuid
import sqlite3
import json

from datetime import datetime, timedelta, timezone

try:
    from .database import get_connection
except ImportError:
    from database import get_connection


VALID_DIETS = {"veg", "jain", "eggetarian", "nonveg"}

VALID_ALLERGENS = {
    "dairy",
    "egg",
    "gluten",
    "peanut",
    "shellfish",
    "soy",
    "tree_nut",
}


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)

    password_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        310000
    ).hex()

    return f"{salt}${password_hash}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, original_hash = stored_hash.split("$")
    except ValueError:
        return False

    new_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        310000
    ).hex()

    return secrets.compare_digest(new_hash, original_hash)


def initialize_auth_table():
    connection = get_connection()

    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS auth_tokens (
                token_hash TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id)
                    ON DELETE CASCADE
            )
        """)

        connection.commit()

    finally:
        connection.close()


def register_user(
    name: str,
    email: str,
    password: str,
    address: str = "",
    diet: str = "veg",
    allergens: list | None = None,
    city: str = "",
    budget: float = 500,
    latitude: float | None = None,
    longitude: float | None = None
):
    name = name.strip()
    email = email.strip().lower()
    address = address.strip()
    city = city.strip()

    if not name or not email:
        raise ValueError("Name and email are required.")

    if len(password) < 8:
        raise ValueError("Password must contain at least 8 characters.")

    if diet not in VALID_DIETS:
        raise ValueError("Invalid diet preference.")

    if budget <= 0:
        raise ValueError("Budget must be greater than zero.")

    if (latitude is None) != (longitude is None):
        raise ValueError(
            "Latitude and longitude must be provided together."
        )

    normalized_allergens = [
        str(item).strip().lower()
        for item in (allergens or [])
    ]

    invalid_allergens = (
        set(normalized_allergens) - VALID_ALLERGENS
    )

    if invalid_allergens:
        raise ValueError(
            f"Invalid allergens: {sorted(invalid_allergens)}"
        )

    normalized_allergens = list(dict.fromkeys(normalized_allergens))

    connection = get_connection()

    try:
        user_id = str(uuid.uuid4())
        password_hash = hash_password(password)

        connection.execute("""
            INSERT INTO users (
                id,
                name,
                email,
                password_hash,
                address,
                diet,
                allergens,
                city,
                budget,
                latitude,
                longitude
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            user_id,
            name,
            email,
            password_hash,
            address,
            diet,
            json.dumps(normalized_allergens),
            city,
            budget,
            latitude,
            longitude
        ))

        connection.commit()

        return {
            "user_id": user_id,
            "name": name,
            "email": email,
            "address": address,
            "diet": diet,
            "allergens": normalized_allergens,
            "city": city,
            "budget": budget,
            "latitude": latitude,
            "longitude": longitude
        }

    except sqlite3.IntegrityError:
        raise ValueError("This email is already registered.")

    finally:
        connection.close()


def login_user(email: str, password: str):
    connection = get_connection()

    try:
        user = connection.execute("""
            SELECT * FROM users WHERE email = ?
        """, (email.strip().lower(),)).fetchone()

        if not user or not verify_password(
            password,
            user["password_hash"]
        ):
            raise ValueError("Invalid email or password.")

        token = secrets.token_urlsafe(32)

        token_hash = hashlib.sha256(
            token.encode("utf-8")
        ).hexdigest()

        expires_at = (
            datetime.now(timezone.utc) + timedelta(hours=24)
        ).isoformat()

        connection.execute("""
            INSERT INTO auth_tokens (
                token_hash,
                user_id,
                expires_at
            )
            VALUES (?, ?, ?)
        """, (
            token_hash,
            user["id"],
            expires_at
        ))

        connection.commit()

        return {
            "access_token": token,
            "token_type": "bearer",
            "expires_at": expires_at
        }

    finally:
        connection.close()


def get_user_from_token(token: str):
    token_hash = hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()

    connection = get_connection()

    try:
        result = connection.execute("""
            SELECT
                users.id,
                users.name,
                users.email,
                auth_tokens.expires_at
            FROM auth_tokens
            JOIN users ON users.id = auth_tokens.user_id
            WHERE auth_tokens.token_hash = ?
        """, (token_hash,)).fetchone()

        if not result:
            return None

        expiry = datetime.fromisoformat(result["expires_at"])

        if expiry <= datetime.now(timezone.utc):
            connection.execute("""
                DELETE FROM auth_tokens
                WHERE token_hash = ?
            """, (token_hash,))

            connection.commit()
            return None

        return dict(result)

    finally:
        connection.close()


if __name__ == "__main__":
    initialize_auth_table()
    print("Authentication table initialized successfully!")

