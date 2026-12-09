
import sqlite3
from pathlib import Path
import os
import uuid

DB_PATH = Path(
    os.getenv(
        "ORDER_DB_PATH",
        str(Path(__file__).resolve().parent / "orders.db")
    )
)


def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(DB_PATH)

    try:
        cursor = conn.cursor()

        # Create the orders table if it does not exist.
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id TEXT NOT NULL,
                book_id INTEGER NOT NULL,
                book_title TEXT NOT NULL,
                price REAL NOT NULL,
                order_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Check whether this database already has the new order_id column.
        cursor.execute("PRAGMA table_info(orders)")
        columns = [column[1] for column in cursor.fetchall()]

        # Migrate old databases without deleting existing orders.
        if "order_id" not in columns:
            cursor.execute("""
                ALTER TABLE orders
                ADD COLUMN order_id TEXT
            """)

        # Give every old order a unique ID.
        cursor.execute("""
            SELECT id
            FROM orders
            WHERE order_id IS NULL OR order_id = ''
        """)

        old_orders = cursor.fetchall()

        for (old_id,) in old_orders:
            unique_id = str(uuid.uuid4())

            cursor.execute("""
                UPDATE orders
                SET order_id = ?
                WHERE id = ?
            """, (unique_id, old_id))

        # Prevent duplicate orders during replication.
        cursor.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS
            idx_orders_order_id_unique
            ON orders(order_id)
        """)

        conn.commit()

    except sqlite3.Error:
        conn.rollback()
        raise

    finally:
        conn.close()


if __name__ == "__main__":
    init_db()
    print("Order database initialized successfully!")
