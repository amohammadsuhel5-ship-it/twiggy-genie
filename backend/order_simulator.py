
import asyncio
import logging

from backend.database import get_connection

logger = logging.getLogger(__name__)

POLL_INTERVAL_SECONDS = 5

def advance_order_statuses():
    """
    Advance order statuses according to elapsed time
    since the order was created.
    """

    connection = get_connection()

    try:
        with connection:
            cursor = connection.execute("""
                UPDATE orders
                SET status = CASE
                    WHEN (julianday('now') - julianday(created_at)) * 86400 >= 120
                        THEN 'delivered'
                    WHEN (julianday('now') - julianday(created_at)) * 86400 >= 90
                        THEN 'out_for_delivery'
                    WHEN (julianday('now') - julianday(created_at)) * 86400 >= 60
                        THEN 'preparing'
                    WHEN (julianday('now') - julianday(created_at)) * 86400 >= 30
                        THEN 'accepted'
                    ELSE status
                END
                WHERE status IN (
                    'placed',
                    'accepted',
                    'preparing',
                    'out_for_delivery'
                )
            """)

            return cursor.rowcount

    finally:
        connection.close()


async def run_order_status_simulator():
    """
    Background task that periodically advances order statuses.
    """

    logger.info("Order status simulator started.")

    try:
        while True:
            try:
                updated = advance_order_statuses()

                if updated:
                    logger.info(
                        "Order simulator checked orders. Rows updated: %s",
                        updated
                    )

            except Exception:
                logger.exception("Order status simulator encountered an error.")

            await asyncio.sleep(POLL_INTERVAL_SECONDS)

    except asyncio.CancelledError:
        logger.info("Order status simulator stopped.")
        raise
