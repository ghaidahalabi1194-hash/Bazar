import os
import requests
from threading import Lock
from flask import Flask, jsonify, request, render_template
from cache import (
    get_cached_book,
    cache_book,
    invalidate_book,
    complete_invalidation,
    CACHE_ENABLED,
    MAX_CACHE_SIZE
)

app = Flask(__name__)

@app.route('/', methods=['GET'])
def home():
    return render_template('index.html')

@app.route('/status', methods=['GET'])
def status():
    return jsonify({'cache_enabled': CACHE_ENABLED, 'max_cache_size': MAX_CACHE_SIZE})

@app.route('/system-status', methods=['GET'])
def system_status():

    servers = {
        "frontend": True,
        "catalog1": False,
        "catalog2": False,
        "order1": False,
        "order2": False
    }

    server_urls = {
        "catalog1": CATALOG_URLS[0],
        "catalog2": CATALOG_URLS[1],
        "order1": ORDER_URLS[0],
        "order2": ORDER_URLS[1]
    }

    for server, url in server_urls.items():
        try:
            response = requests.get(url, timeout=2)
            servers[server] = response.status_code < 500
        except requests.RequestException:
            servers[server] = False

    return jsonify(servers)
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
        catalog_index = (catalog_index + 1) % len(CATALOG_URLS)
        return url


# Select the next Order replica
def get_next_order():
    global order_index

    with ORDER_LOCK:
        url = ORDER_URLS[order_index]
        order_index = (order_index + 1) % len(ORDER_URLS)
        return url


# Forward search requests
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


# Lookup with LRU and cache consistency protection
@app.route("/info/<int:item_number>", methods=["GET"])
def info(item_number):

    cached_book, version, blocked = get_cached_book(item_number)

    # Reject lookups during database updates
    if blocked:
        return jsonify({
            "error": "Book is being updated. Please try again."
        }), 503

    # Cache hit
    if cached_book is not None:
        print(f"CACHE HIT: Book {item_number}")
        return jsonify(cached_book), 200

    # Display cache status
    if CACHE_ENABLED:
        print(f"CACHE MISS: Book {item_number}")
    else:
        print(f"CACHE DISABLED: Book {item_number}")

    catalog_url = get_next_catalog()

    print(f"Info request forwarded to {catalog_url}")

    try:
        response = requests.get(
            f"{catalog_url}/info/{item_number}",
            timeout=5
        )

        book = response.json()

        if response.status_code == 200:

            # Validate response and cache it if enabled
            accepted = cache_book(
                item_number, book, version
            )

            if not accepted:
                print(f"Outdated response rejected: Book {item_number}")

                return jsonify({
                    "error": "Book information changed. Please try again."
                }), 503

            if CACHE_ENABLED:
                print(f"Book {item_number} stored in cache")

        return jsonify(book), response.status_code

    except requests.RequestException:
        return jsonify({
            "error": "Catalog Server is unavailable"
        }), 503



# Forward purchase requests
@app.route("/purchase/<int:item_number>", methods=["POST"])
def purchase(item_number):

    order_url = get_next_order()

    # Get the idempotency key from the Client
    idempotency_key = request.headers.get("Idempotency-Key")

    print(f"Purchase request forwarded to {order_url}")

    try:
        response = requests.post(
            f"{order_url}/purchase/{item_number}",
            headers={"Idempotency-Key": idempotency_key} if idempotency_key else {},
            timeout=30
        )

        return jsonify(response.json()), response.status_code

    except requests.RequestException:
        return jsonify({
            "error": "Order response unavailable; purchase outcome may be unknown"
        }), 503


# Invalidate cache before a database write
@app.route("/invalidate/<int:item_number>", methods=["POST"])
def invalidate(item_number):

    invalidate_book(item_number)

    print(f"CACHE INVALIDATED: Book {item_number}")
    print(f"LOOKUPS BLOCKED: Book {item_number}")

    return jsonify({
        "message": "Cache invalidated successfully"
    }), 200


# Unblock lookups after replica synchronization
@app.route("/invalidate/<int:item_number>/complete", methods=["POST"])
def invalidate_complete(item_number):

    complete_invalidation(item_number)

    print(f"LOOKUPS UNBLOCKED: Book {item_number}")

    return jsonify({
        "message": "Invalidation completed successfully"
    }), 200


if __name__ == "__main__":

    print(f"Cache enabled: {CACHE_ENABLED}")
    print(f"Maximum cache capacity: {MAX_CACHE_SIZE}")

    app.run(host="0.0.0.0", port=5000, debug=False)


