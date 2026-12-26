
from backend.database import get_connection, initialize_database
from backend.order_simulator import advance_order_statuses

initialize_database()

TEST_IDS = [
    "CANCEL_TEST_PLACED",
    "CANCEL_TEST_ACCEPTED",
    "CANCEL_TEST_PREPARING",
    "CANCEL_TEST_DELIVERED",
    "CANCEL_TEST_CANCELLED"
]

connection = get_connection()

try:
    with connection:
        connection.execute(
            "DELETE FROM orders WHERE id IN (?, ?, ?, ?, ?)",
            TEST_IDS
        )

        user = connection.execute(
            "SELECT id FROM users LIMIT 1"
        ).fetchone()

        assert user is not None, "No user available for tests."

        stages = [
            ("placed", 0),
            ("accepted", 35),
            ("preparing", 65),
            ("delivered", 125),
            ("cancelled", 0)
        ]

        for order_id, (status, age) in zip(TEST_IDS, stages):
            connection.execute("""
                INSERT INTO orders (
                    id, user_id, status, total_amount,
                    confirmation_status, created_at
                )
                VALUES (?, ?, ?, 100, 'confirmed',
                        datetime('now', ?))
            """, (order_id, user["id"], status, f"-{age} seconds"))

    advance_order_statuses()

    results = connection.execute("""
        SELECT id, status FROM orders
        WHERE id IN (?, ?, ?, ?, ?)
    """, TEST_IDS).fetchall()

    actual = {row["id"]: row["status"] for row in results}

    expected = {
        "CANCEL_TEST_PLACED": "placed",
        "CANCEL_TEST_ACCEPTED": "accepted",
        "CANCEL_TEST_PREPARING": "preparing",
        "CANCEL_TEST_DELIVERED": "delivered",
        "CANCEL_TEST_CANCELLED": "cancelled"
    }

    for order_id, expected_status in expected.items():
        assert actual[order_id] == expected_status, (
            f"{order_id}: expected {expected_status}, "
            f"got {actual[order_id]}"
        )
        print(f"PASS: {order_id} remains {expected_status}")

    print("\nPASS: Simulator preserves all expected cancellation states.")

finally:
    connection.execute(
        "DELETE FROM orders WHERE id IN (?, ?, ?, ?, ?)",
        TEST_IDS
    )
    connection.commit()
    connection.close()
