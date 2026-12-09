import os
from threading import Lock
from collections import OrderedDict


# Cache configuration
MAX_CACHE_SIZE = 3

CACHE_ENABLED = (
    os.getenv("CACHE_ENABLED", "true").lower() == "true"
)


# Ordered dictionary for LRU replacement
cache = OrderedDict()

# Books currently being updated
blocked_books = set()

# Track invalidation versions
versions = {}

# Protect shared cache data
CACHE_LOCK = Lock()


# Retrieve a book from the cache
def get_cached_book(item_number):

    with CACHE_LOCK:

        version = versions.setdefault(item_number, 0)

        # Reject lookups during database updates
        if item_number in blocked_books:
            return None, version, True

        # Bypass cache when disabled
        if not CACHE_ENABLED:
            return None, version, False

        # Cache hit
        if item_number in cache:

            # Mark book as most recently used
            cache.move_to_end(item_number)

            return cache[item_number], version, False

        # Cache miss
        return None, version, False


# Store a book in the cache
def cache_book(item_number, book, version):

    with CACHE_LOCK:

        # Reject responses during database updates
        if item_number in blocked_books:
            return False

        # Reject outdated responses
        if versions.get(item_number, 0) != version:
            return False

        # Response is valid, but do not cache it
        # when caching is disabled
        if not CACHE_ENABLED:
            return True

        # Insert or update the book
        cache[item_number] = book

        # Mark book as most recently used
        cache.move_to_end(item_number)

        # Remove the least recently used book
        # if the cache exceeds its capacity
        if len(cache) > MAX_CACHE_SIZE:

            removed_item, _ = cache.popitem(last=False)

            print(f"LRU EVICTION: Book {removed_item}")

        print(f"Current cache: {list(cache.keys())}")

        return True


# Invalidate a book before a database write
def invalidate_book(item_number):

    with CACHE_LOCK:

        # Block lookups
        blocked_books.add(item_number)

        # Remove outdated cached information
        cache.pop(item_number, None)

        # Increase invalidation version
        versions[item_number] = (
            versions.get(item_number, 0) + 1
        )


# Unblock a book after replica synchronization
def complete_invalidation(item_number):

    with CACHE_LOCK:

        blocked_books.discard(item_number)


# Clear all cached information
def clear_cache():

    with CACHE_LOCK:

        cache.clear()

        # Reject previously started lookup responses
        for item_number in versions:
            versions[item_number] += 1