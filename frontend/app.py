
import os
import requests
from threading import Lock
from flask import Flask, jsonify

# Lab 2: Import cache functions
from cache import get_cached_book, cache_book

app = Flask(__name__)


# Catalog replica addresses
CATALOG_URLS = [
    os.getenv("CATALOG_URL", "http://127.0.0.1:5001"),
    os.getenv("CATALOG_BACKUP_URL", "http://127.0.0.1:5003")
]

# Order replica addresses
ORDER_URLS = [
    os.getenv("ORDER_URL", "http://127.0.0.1:5002"),
    os.getenv("ORDER_REPLICA_URL", "http://127.0.0.1:5004")
]


# Round-robin counters
catalog_index = 0
order_index = 0

CATALOG_LOCK = Lock()
ORDER_LOCK = Lock()


# Select the next Catalog replica
def get_next_catalog():
    global catalog_index

    with CATALOG_LOCK:
        url = CATALOG_URLS[catalog_index]

        catalog_index = (
            catalog_index + 1
        ) % len(CATALOG_URLS)

        return url


# Select the next Order replica
def get_next_order():
    global order_index

    with ORDER_LOCK:
        url = ORDER_URLS[order_index]

        order_index = (
            order_index + 1
        ) % len(ORDER_URLS)

        return url


@app.route("/", methods=["GET"])
def home():
    return jsonify({
        "message": "Bazar Frontend Server is running!"
    })


# Forward search requests to a Catalog replica
@app.route("/search/<path:topic>", methods=["GET"])
def search(topic):

    catalog_url = get_next_catalog()

    print(f"Search request forwarded to {catalog_url}")

    try:
        response = requests.get(
            f"{catalog_url}/search/{topic}",
            timeout=5
        )

        return jsonify(response.json()), response.status_code

    except requests.RequestException:
        return jsonify({
            "error": "Catalog Server is unavailable"
        }), 503


# Get book information using the in-memory cache
@app.route("/info/<int:item_number>", methods=["GET"])
def info(item_number):

    # Step 1: Check the cache
    cached_book = get_cached_book(item_number)

    if cached_book is not None:

        print(f"CACHE HIT: Book {item_number}")

        return jsonify(cached_book), 200

    # Step 2: Cache miss
    print(f"CACHE MISS: Book {item_number}")

    # Step 3: Select a Catalog replica
    catalog_url = get_next_catalog()

    print(f"Info request forwarded to {catalog_url}")

    try:
        response = requests.get(
            f"{catalog_url}/info/{item_number}",
            timeout=5
        )

        book = response.json()

        # Step 4: Cache successful results only
        if response.status_code == 200:

            cache_book(item_number, book)

            print(f"Book {item_number} stored in cache")

        # Step 5: Return the result
        return jsonify(book), response.status_code

    except requests.RequestException:
        return jsonify({
            "error": "Catalog Server is unavailable"
        }), 503


# Forward purchase requests to an Order replica
@app.route("/purchase/<int:item_number>", methods=["POST"])
def purchase(item_number):

    order_url = get_next_order()

    print(f"Purchase request forwarded to {order_url}")

    try:
        response = requests.post(
            f"{order_url}/purchase/{item_number}",
            timeout=30
        )

        return jsonify(response.json()), response.status_code

    except requests.RequestException:
        return jsonify({
            "error": "Order response unavailable; purchase outcome may be unknown"
        }), 503


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
