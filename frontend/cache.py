
from threading import Lock


# Store cached book information
cache = {}

# Books currently being updated
blocked_books = set()

# Track invalidation versions for each book
versions = {}

# Protect shared cache data
CACHE_LOCK = Lock()


# Check the cache and capture the current version
def get_cached_book(item_number):
    with CACHE_LOCK:

        version = versions.get(item_number, 0)

        if item_number in blocked_books:
            return None, version, True

        return cache.get(item_number), version, False


# Accept a lookup result only if it is still valid
def cache_book(item_number, book, version):
    with CACHE_LOCK:

        if item_number in blocked_books:
            return False

        if versions.get(item_number, 0) != version:
            return False

        cache[item_number] = book

        return True


# Invalidate a book before a database write
def invalidate_book(item_number):
    with CACHE_LOCK:

        blocked_books.add(item_number)

        cache.pop(item_number, None)

        versions[item_number] = (
            versions.get(item_number, 0) + 1
        )


# Allow lookups after successful synchronization
def complete_invalidation(item_number):
    with CACHE_LOCK:

        blocked_books.discard(item_number)


# Remove all cached books
def clear_cache():
    with CACHE_LOCK:

        cache.clear()

        for item_number in versions:
            versions[item_number] += 1
