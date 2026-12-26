
from backend.database import get_connection, initialize_database
from backend.order_simulator import advance_order_statuses

initialize_database()

TEST_ORDER_ID = "SIMULATOR_FULL_TEST"

connection = get_connection()

try:
    with connection:
        connection.execute("""
            DELETE FROM orders WHERE id = ?
        """, (TEST_ORDER_ID,))

        connection.execute("""
            INSERT INTO orders (
                id, user_id, status, total_amount,
                confirmation_status, created_at
            )
            SELECT ?, id, 'placed', 100, 'confirmed', datetime('now')
            FROM users
            LIMIT 1
        """, (TEST_ORDER_ID,))

        user = connection.execute(
            "SELECT user_id FROM orders WHERE id = ?",
            (TEST_ORDER_ID,)
        ).fetchone()

        assert user is not None, "No user available for test order."

    stages = [
        (0, "placed"),
        (35, "accepted"),
        (65, "preparing"),
        (95, "out_for_delivery"),
        (125, "delivered")
    ]

    for seconds, expected in stages:
        connection.execute("""
            UPDATE orders
            SET created_at = datetime('now', ?)
            WHERE id = ?
        """, (f"-{seconds} seconds", TEST_ORDER_ID))
        connection.commit()

        advance_order_statuses()

        result = connection.execute("""
            SELECT status FROM orders WHERE id = ?
        """, (TEST_ORDER_ID,)).fetchone()

        actual = result["status"]

        print(
            f"Age: {seconds:>3} seconds | "
            f"Expected: {expected:<18} | Actual: {actual}"
        )

        assert actual == expected, (
            f"Expected {expected}, got {actual}"
        )

    print("\nPASS: All five lifecycle stages work.")

finally:
    connection.execute(
        "DELETE FROM orders WHERE id = ?",
        (TEST_ORDER_ID,)
    )
    connection.commit()
    connection.close()
