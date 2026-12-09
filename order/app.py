
import os
import sqlite3
import requests

from flask import Flask, jsonify, request
from database import init_db, DB_PATH
from order_service import purchase_book

app = Flask(__name__)

# Server configuration
IS_PRIMARY = os.getenv("IS_PRIMARY", "true").lower() == "true"

PRIMARY_ORDER_URL = os.getenv(
    "PRIMARY_ORDER_URL",
    "http://127.0.0.1:5002"
)

PORT = int(os.getenv("PORT", "5002"))

# Initialize this server's own Order database.
init_db()


@app.route("/", methods=["GET"])
def home():
    return jsonify({
        "message": "Order Server is running",
        "role": "Primary" if IS_PRIMARY else "Backup"
    }), 200


@app.route("/purchase/<int:item_number>", methods=["POST"])
def purchase(item_number):

    # Backup forwards purchase requests to Primary.
    if not IS_PRIMARY:
        try:
            response = requests.post(
                f"{PRIMARY_ORDER_URL}/purchase/{item_number}",
                headers={
                    "Idempotency-Key": request.headers.get(
                        "Idempotency-Key", ""
                    )
                },
                timeout=30
            )

            try:
                response_data = response.json()
            except ValueError:
                response_data = {
                    "error": "Invalid response from Primary"
                }

            return jsonify(response_data), response.status_code

        except requests.RequestException:
            return jsonify({
                "error": "Primary Order Server is unavailable"
            }), 503

    # Only Primary performs the actual purchase.
    order_id = request.headers.get("Idempotency-Key")

    success, message, status_code = purchase_book(
        item_number,
        order_id
    )

    if success:
        print(message, flush=True)
        return jsonify({"message": message}), status_code

    print(f"Purchase failed: {message}", flush=True)

    return jsonify({"error": message}), status_code


@app.route("/replicate/order", methods=["POST"])
def replicate_order():

    # Read the replicated order data.
    data = request.get_json(silent=True)

    if not data:
        return jsonify({
            "error": "Missing order data"
        }), 400

    order_id = data.get("order_id")
    book_id = data.get("book_id")
    book_title = data.get("book_title")
    price = data.get("price")
    order_date = data.get("order_date")

    if (
        not order_id
        or book_id is None
        or not book_title
        or price is None
    ):
        return jsonify({
            "error": "Missing required order fields"
        }), 400

    conn = sqlite3.connect(DB_PATH, timeout=10)

    try:
        cursor = conn.cursor()

        if order_date:
            cursor.execute("""
                INSERT OR IGNORE INTO orders
                (order_id, book_id, book_title, price, order_date)
                VALUES (?, ?, ?, ?, ?)
            """, (
                order_id,
                book_id,
                book_title,
                price,
                order_date
            ))
        else:
            cursor.execute("""
                INSERT OR IGNORE INTO orders
                (order_id, book_id, book_title, price)
                VALUES (?, ?, ?, ?)
            """, (
                order_id,
                book_id,
                book_title,
                price
            ))

        inserted = cursor.rowcount > 0
        conn.commit()

        print(
            f"Order {order_id}: "
            f"{'replicated successfully' if inserted else 'already exists'}",
            flush=True
        )

        return jsonify({
            "message": (
                "Order replicated successfully"
                if inserted
                else "Order already exists"
            ),
            "order_id": order_id
        }), 200

    except sqlite3.Error as error:
        conn.rollback()

        print(f"Replication failed: {error}", flush=True)

        return jsonify({
            "error": "Failed to replicate order"
        }), 500

    finally:
        conn.close()


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=PORT,
        debug=False
    )
