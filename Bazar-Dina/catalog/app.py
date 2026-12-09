
import os
from threading import Lock
from replication import forward_to_primary, replicate_book
from flask import Flask, jsonify, request
from catalog_service import (
    search_books,
    get_book_info,
    update_book,
    reserve_book,
    release_book
)
from database import init_db

# Lab 2: Cache invalidation functions
from cache_client import (
    invalidate_cache,
    complete_cache_invalidation
)

app = Flask(__name__)
init_db()


# Replica configuration
CATALOG_PORT = int(os.getenv("CATALOG_PORT", "5001"))
REPLICA_ID = os.getenv("REPLICA_ID", "catalog1")
REPLICA_ROLE = os.getenv("REPLICA_ROLE", "primary")


# Serialize concurrent write operations
WRITE_LOCK = Lock()

# Track books requiring recovery
UNSYNCED_BOOKS = set()


# Synchronize the updated book with the backup
def synchronize_book(item_number):
    book = get_book_info(item_number)

    if book is None:
        return False

    return replicate_book(
        item_number,
        book["price"],
        book["quantity"]
    )


# Lab 2: Invalidate the cache before writing
def begin_write(item_number):

    if not invalidate_cache(item_number):
        UNSYNCED_BOOKS.add(item_number)
        return False

    return True


# Lab 2: Synchronize replicas and unblock lookups
def finish_write(item_number):

    # Synchronize the backup database
    if not synchronize_book(item_number):
        UNSYNCED_BOOKS.add(item_number)

        return {
            "error": "Replication failed"
        }, 503

    # Notify Frontend that synchronization is complete
    if not complete_cache_invalidation(item_number):
        UNSYNCED_BOOKS.add(item_number)

        return {
            "error": "Cache completion failed"
        }, 503

    UNSYNCED_BOOKS.discard(item_number)

    return None


# Identify the running Catalog replica
@app.route("/", methods=["GET"])
def home():
    return jsonify({
        "message": "Bazar Catalog Server is running!",
        "replica_id": REPLICA_ID,
        "role": REPLICA_ROLE,
        "port": CATALOG_PORT
    })


# Search for books by topic
@app.route("/search/<path:topic>", methods=["GET"])
def search(topic):
    books = search_books(topic)
    return jsonify(books), 200


# Get information about a specific book
@app.route("/info/<int:item_number>", methods=["GET"])
def info(item_number):

    book = get_book_info(item_number)

    if book is None:
        return jsonify({"error": "Book not found"}), 404

    return jsonify(book), 200


# Update a book's price or stock quantity
@app.route("/update/<int:item_number>", methods=["PUT"])
def update(item_number):

    data = request.get_json(silent=True)

    # Forward write requests to the primary
    if REPLICA_ROLE == "backup":
        result, status = forward_to_primary(
            "PUT",
            f"/update/{item_number}",
            data
        )
        return jsonify(result), status

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON body"}), 400

    price = data.get("price")
    quantity = data.get("quantity")

    if price is None and quantity is None:
        return jsonify({"error": "Provide price or quantity"}), 400

    if price is not None and (
        isinstance(price, bool) or
        not isinstance(price, (int, float)) or price < 0
    ):
        return jsonify({"error": "Invalid price"}), 400

    if quantity is not None and (
        type(quantity) is not int or quantity < 0
    ):
        return jsonify({"error": "Invalid quantity"}), 400

    with WRITE_LOCK:

        if item_number in UNSYNCED_BOOKS:
            return jsonify({
                "error": "Book requires synchronization"
            }), 503

        # Check that the book exists
        if get_book_info(item_number) is None:
            return jsonify({"error": "Book not found"}), 404

        # Invalidate BEFORE modifying the database
        if not begin_write(item_number):
            return jsonify({
                "error": "Cache invalidation failed"
            }), 503

        success = update_book(item_number, price, quantity)

        if not success:
            UNSYNCED_BOOKS.add(item_number)
            return jsonify({"error": "Book update failed"}), 503

        # Synchronize and complete invalidation
        error = finish_write(item_number)

        if error is not None:
            result, status = error
            return jsonify(result), status

        return jsonify({
            "message": "Book updated successfully"
        }), 200


# Reserve one copy of a book for purchase
@app.route("/reserve/<int:item_number>", methods=["POST"])
def reserve(item_number):

    # Forward requests from backup to primary
    if REPLICA_ROLE == "backup":
        result, status = forward_to_primary(
            "POST",
            f"/reserve/{item_number}"
        )
        return jsonify(result), status

    with WRITE_LOCK:

        if item_number in UNSYNCED_BOOKS:
            return jsonify({
                "error": "Book requires synchronization"
            }), 503

        book = get_book_info(item_number)

        # Check stock before invalidation
        if book is None or book["quantity"] <= 0:
            return jsonify({
                "error": "Book not found or out of stock"
            }), 409

        # Invalidate BEFORE decreasing stock
        if not begin_write(item_number):
            return jsonify({
                "error": "Cache invalidation failed"
            }), 503

        success = reserve_book(item_number)

        if not success:
            UNSYNCED_BOOKS.add(item_number)
            return jsonify({"error": "Reservation failed"}), 503

        # Synchronize and complete invalidation
        error = finish_write(item_number)

        if error is not None:
            result, status = error
            return jsonify(result), status

        return jsonify({
            "message": "Book reserved successfully"
        }), 200


# Restore one copy after a failed order
@app.route("/release/<int:item_number>", methods=["POST"])
def release(item_number):

    # Forward requests from backup to primary
    if REPLICA_ROLE == "backup":
        result, status = forward_to_primary(
            "POST",
            f"/release/{item_number}"
        )
        return jsonify(result), status

    with WRITE_LOCK:

        if item_number in UNSYNCED_BOOKS:
            return jsonify({
                "error": "Book requires synchronization"
            }), 503

        if get_book_info(item_number) is None:
            return jsonify({"error": "Book not found"}), 404

        # Invalidate BEFORE restoring stock
        if not begin_write(item_number):
            return jsonify({
                "error": "Cache invalidation failed"
            }), 503

        success = release_book(item_number)

        if not success:
            UNSYNCED_BOOKS.add(item_number)
            return jsonify({"error": "Stock restoration failed"}), 503

        # Synchronize and complete invalidation
        error = finish_write(item_number)

        if error is not None:
            result, status = error
            return jsonify(result), status

        return jsonify({
            "message": "Book stock restored successfully"
        }), 200


# Internal endpoint for receiving replicated updates
@app.route("/replicate/<int:item_number>", methods=["PUT"])
def replicate(item_number):

    if REPLICA_ROLE != "backup":
        return jsonify({"error": "Not a backup replica"}), 403

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON body"}), 400

    price = data.get("price")
    quantity = data.get("quantity")

    # Validate replication data
    if (
        isinstance(price, bool)
        or not isinstance(price, (int, float))
        or price < 0
        or type(quantity) is not int
        or quantity < 0
    ):
        return jsonify({"error": "Invalid replication data"}), 400

    # Ensure cache invalidation before the backup writes
    if not invalidate_cache(item_number):
        return jsonify({
            "error": "Cache invalidation failed"
        }), 503

    # Apply the received values locally
    success = update_book(item_number, price, quantity)

    if not success:
        return jsonify({"error": "Book not found"}), 404

    # Only the primary completes invalidation
    return jsonify({
        "message": "Book replicated successfully"
    }), 200


# Recover a book after failed replication
@app.route("/recover/<int:item_number>", methods=["POST"])
def recover(item_number):

    if REPLICA_ROLE != "primary":
        return jsonify({
            "error": "Recovery must be performed by primary"
        }), 403

    with WRITE_LOCK:

        if get_book_info(item_number) is None:
            return jsonify({
                "error": "Book not found"
            }), 404

        # Invalidate before recovery
        if not begin_write(item_number):
            return jsonify({
                "error": "Cache invalidation failed"
            }), 503

        # Synchronize and complete invalidation
        error = finish_write(item_number)

        if error is not None:
            result, status = error
            return jsonify(result), status

        return jsonify({
            "message": "Book synchronized successfully"
        }), 200


# Run the configured Catalog replica
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=CATALOG_PORT, debug=False)
