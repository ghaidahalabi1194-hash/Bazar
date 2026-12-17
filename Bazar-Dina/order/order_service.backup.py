
import os
import uuid
import sqlite3
import requests

# Catalog Server address
CATALOG_URL = os.getenv(
    "CATALOG_URL",
    "http://127.0.0.1:5001"
)

# Backup Order Server address
REPLICA_ORDER_URL = os.getenv(
    "REPLICA_ORDER_URL",
    "http://127.0.0.1:5004"
)


def replicate_order(order):
    """
    Send the saved order to the Backup Order Server.
    The Backup uses order_id to avoid duplicate records.
    """

    try:
        response = requests.post(
            f"{REPLICA_ORDER_URL}/replicate/order",
            json={
                "order_id": order["order_id"],
                "book_id": order["book_id"],
                "book_title": order["book_title"],
                "price": order["price"],
                "order_date": order["order_date"]
            },
            timeout=10
        )

        return response.status_code == 200

    except requests.RequestException:
        return False


def purchase_book(item_number, order_id=None):
    """
    Purchase a book using Primary-Backup replication.

    1. Check whether this order already exists.
    2. If it exists, retry replication without reserving stock again.
    3. Otherwise, get book information.
    4. Reserve one copy from Catalog.
    5. Save the order in the Primary database.
    6. Replicate the order to Backup.
    """

    from database import DB_PATH

    # Use the same ID when retrying the same purchase.
    if not order_id:
        order_id = str(uuid.uuid4())

    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row

    try:
        # Step 1: Check whether this order was already saved.
        existing_order = conn.execute(
            """
            SELECT order_id, book_id, book_title, price, order_date
            FROM orders
            WHERE order_id = ?
            """,
            (order_id,)
        ).fetchone()

        if existing_order:
            order = dict(existing_order)

            # Retry replication only. Do not reserve stock again.
            if replicate_order(order):
                return True, (
                    f"Order {order_id} synchronized successfully"
                ), 200

            return False, (
                f"Order {order_id} is saved but replication is pending"
            ), 503

        # Step 2: Get book information from Catalog.
        try:
            response = requests.get(
                f"{CATALOG_URL}/info/{item_number}",
                timeout=5
            )
        except requests.RequestException:
            return False, "Catalog Server is unavailable", 503

        if response.status_code != 200:
            return False, "Book not found", 404

        book = response.json()

        if book["quantity"] <= 0:
            return False, "Book is out of stock", 409

        # Step 3: Reserve one copy from Catalog.
        try:
            response = requests.post(
                f"{CATALOG_URL}/reserve/{item_number}",
                timeout=5
            )
        except requests.RequestException:
            return False, "Could not contact Catalog Server", 503

        if response.status_code != 200:
            return False, "Book is no longer available", 409

        # Step 4: Save the order in the Primary database.
        try:
            conn.execute(
                """
                INSERT INTO orders
                (order_id, book_id, book_title, price)
                VALUES (?, ?, ?, ?)
                """,
                (
                    order_id,
                    item_number,
                    book["title"],
                    book["price"]
                )
            )

            conn.commit()

        except sqlite3.Error:
            conn.rollback()

            # Check whether the order was actually committed.
            saved_order = conn.execute(
                """
                SELECT order_id
                FROM orders
                WHERE order_id = ?
                """,
                (order_id,)
            ).fetchone()

            if not saved_order:
                # Release stock only if the order was not saved.
                try:
                    requests.post(
                        f"{CATALOG_URL}/release/{item_number}",
                        timeout=5
                    )
                except requests.RequestException:
                    pass

                return False, "Failed to save order", 500

        # Step 5: Read the saved order.
        saved_order = conn.execute(
            """
            SELECT order_id, book_id, book_title, price, order_date
            FROM orders
            WHERE order_id = ?
            """,
            (order_id,)
        ).fetchone()

        order = dict(saved_order)

        # Step 6: Replicate the order to Backup.
        if not replicate_order(order):
            return False, (
                f"Order saved but replication is pending. "
                f"Order ID: {order_id}"
            ), 503

        return True, (
            f"bought book {book['title']}. "
            f"Order ID: {order_id}"
        ), 200

    finally:
        conn.close()
