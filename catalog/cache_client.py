
import os
import requests


# Frontend server address
FRONTEND_URL = os.getenv(
    "FRONTEND_URL",
    "http://127.0.0.1:5000"
)

REQUEST_TIMEOUT = 5


# Invalidate the cache before modifying the database
def invalidate_cache(item_number):
    try:
        response = requests.post(
            f"{FRONTEND_URL}/invalidate/{item_number}",
            timeout=REQUEST_TIMEOUT
        )

        return response.status_code == 200

    except requests.RequestException:
        return False


# Notify Frontend after successful synchronization
def complete_cache_invalidation(item_number):
    try:
        response = requests.post(
            f"{FRONTEND_URL}/invalidate/{item_number}/complete",
            timeout=REQUEST_TIMEOUT
        )

        return response.status_code == 200

    except requests.RequestException:
        return False
