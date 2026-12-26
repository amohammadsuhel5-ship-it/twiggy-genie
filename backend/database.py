
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATABASE_PATH = BASE_DIR / "twiggy.db"


def get_connection():
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database():
    connection = get_connection()

    try:
        cursor = connection.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                address TEXT DEFAULT '',
                diet TEXT DEFAULT 'veg',
                allergens TEXT DEFAULT '[]',
                city TEXT DEFAULT '',
                budget REAL DEFAULT 500,
                latitude REAL DEFAULT NULL,
                longitude REAL DEFAULT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        existing_columns = {
            row["name"]
            for row in cursor.execute(
                "PRAGMA table_info(users)"
            ).fetchall()
        }

        required_columns = {
            "address": "TEXT DEFAULT ''",
            "diet": "TEXT DEFAULT 'veg'",
            "allergens": "TEXT DEFAULT '[]'",
            "city": "TEXT DEFAULT ''",
            "budget": "REAL DEFAULT 500",
            "latitude": "REAL DEFAULT NULL",
            "longitude": "REAL DEFAULT NULL"
        }

        for column, definition in required_columns.items():
            if column not in existing_columns:
                cursor.execute(
                    f"ALTER TABLE users ADD COLUMN {column} {definition}"
                )

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS carts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL UNIQUE,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS cart_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cart_id INTEGER NOT NULL,
                dish_id TEXT NOT NULL,
                quantity INTEGER NOT NULL CHECK(quantity > 0),
                FOREIGN KEY (cart_id) REFERENCES carts(id)
                    ON DELETE CASCADE,
                UNIQUE(cart_id, dish_id)
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                total_amount REAL NOT NULL,
                confirmation_status TEXT NOT NULL DEFAULT 'pending',
                delivery_address TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)

        order_columns = {
            row["name"]
            for row in cursor.execute(
                "PRAGMA table_info(orders)"
            ).fetchall()
        }

        if "delivery_address" not in order_columns:
            cursor.execute("""
                ALTER TABLE orders
                ADD COLUMN delivery_address TEXT DEFAULT ''
            """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id TEXT NOT NULL,
                dish_id TEXT NOT NULL,
                dish_name TEXT NOT NULL,
                quantity INTEGER NOT NULL,
                unit_price REAL NOT NULL,
                FOREIGN KEY (order_id) REFERENCES orders(id)
                    ON DELETE CASCADE
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS order_confirmations (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                cart_snapshot TEXT NOT NULL,
                total_amount REAL NOT NULL,
                expires_at TEXT NOT NULL,
                used_at TEXT DEFAULT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_order_confirmations_user
            ON order_confirmations(user_id)
        """)

        connection.commit()
        print("Twiggy Genie database initialized successfully!")

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


if __name__ == "__main__":
    initialize_database()


