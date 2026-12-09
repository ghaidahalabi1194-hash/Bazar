
import os
import requests

# Addresses of the Catalog replicas
PRIMARY_URL = os.getenv(
    "CATALOG_PRIMARY_URL",
    "http://127.0.0.1:5001"
)

BACKUP_URL = os.getenv(
    "CATALOG_BACKUP_URL",
    "http://127.0.0.1:5003"
)

# Maximum waiting time for HTTP requests (seconds)
REQUEST_TIMEOUT = 5
def replicate_book(item_number, price, quantity):
    try:
        response = requests.put(
            f"{BACKUP_URL}/replicate/{item_number}",
            json={
                "price": price,
                "quantity": quantity
            },
            timeout=REQUEST_TIMEOUT
        )

        return response.status_code == 200

    except requests.RequestException:
        return False


    # Forward a write request from the backup to the primary
def forward_to_primary(method, endpoint, data=None):
    try:
        response = requests.request(
            method=method,
            url=f"{PRIMARY_URL}{endpoint}",
            json=data,
            timeout=20
        )

        return response.json(), response.status_code

    except (requests.RequestException, ValueError):
        return {
            "error": "Primary response unavailable; operation outcome may be unknown"
        }, 503