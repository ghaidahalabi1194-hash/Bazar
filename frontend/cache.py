from threading import Lock


# Store book information in memory
cache = {}

# Protect the cache from concurrent requests
CACHE_LOCK = Lock()


# Retrieve a book from the cache
def get_cached_book(item_number):
    with CACHE_LOCK:
        return cache.get(item_number)


# Store a book in the cache
def cache_book(item_number, book):
    with CACHE_LOCK:
        cache[item_number] = book


# Remove a book from the cache
def invalidate_book(item_number):
    with CACHE_LOCK:
        cache.pop(item_number, None)


# Remove all cached books
def clear_cache():
    with CACHE_LOCK:
        cache.clear()