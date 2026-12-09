import csv
import os
import time
import statistics
import requests

CATALOG_URL = "http://localhost:5001"
FRONTEND_URL = "http://localhost:5000"
CATALOG2_URL = "http://localhost:5003"

ITEM_ID = 1
ITERATIONS = 30
ORIGINAL_PRICE = 40.0
ORIGINAL_QUANTITY = 3

OUTPUT_FILE = os.path.join(
    os.path.dirname(__file__),
    "..",
    "docs",
    "cache_consistency_results.csv"
)

results = []

def save_results():
    os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)

    with open(OUTPUT_FILE, "w", newline="", encoding="utf-8") as file:
        fields = [
            "iteration",
            "update_time_ms",
            "cache_miss_time_ms",
            "update_status",
            "frontend_status",
            "expected_price",
            "frontend_price",
            "catalog2_price",
            "quantity",
            "success"
        ]

        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(results)


print("Starting Cache Consistency test...")
print(f"Book ID: {ITEM_ID}")
print(f"Iterations: {ITERATIONS}")
print("-" * 55)

try:
    # Prime the Frontend cache before starting.
    initial = requests.get(
        f"{FRONTEND_URL}/info/{ITEM_ID}",
        timeout=10
    )
    initial.raise_for_status()

    initial_data = initial.json()
    print("Initial Frontend data:", initial_data)

    if float(initial_data["price"]) != ORIGINAL_PRICE:
        raise ValueError("Unexpected initial price.")

    if int(initial_data["quantity"]) != ORIGINAL_QUANTITY:
        raise ValueError("Unexpected initial quantity.")

    for i in range(1, ITERATIONS + 1):
        # Alternate prices to ensure each iteration performs a real update.
        expected_price = 41.0 if i % 2 == 1 else 40.0

        update_start = time.perf_counter()

        update_response = requests.put(
            f"{CATALOG_URL}/update/{ITEM_ID}",
            json={"price": expected_price},
            timeout=30
        )

        update_time_ms = (
            time.perf_counter() - update_start
        ) * 1000

        frontend_start = time.perf_counter()

        frontend_response = requests.get(
            f"{FRONTEND_URL}/info/{ITEM_ID}",
            timeout=15
        )

        cache_miss_time_ms = (
            time.perf_counter() - frontend_start
        ) * 1000

        frontend_response.raise_for_status()
        frontend_data = frontend_response.json()

        catalog2_response = requests.get(
            f"{CATALOG2_URL}/info/{ITEM_ID}",
            timeout=10
        )
        catalog2_response.raise_for_status()
        catalog2_data = catalog2_response.json()

        frontend_price = float(frontend_data["price"])
        catalog2_price = float(catalog2_data["price"])
        quantity = int(frontend_data["quantity"])

        success = (
            update_response.status_code == 200
            and frontend_price == expected_price
            and catalog2_price == expected_price
            and quantity == ORIGINAL_QUANTITY
        )

        results.append({
            "iteration": i,
            "update_time_ms": round(update_time_ms, 3),
            "cache_miss_time_ms": round(cache_miss_time_ms, 3),
            "update_status": update_response.status_code,
            "frontend_status": frontend_response.status_code,
            "expected_price": expected_price,
            "frontend_price": frontend_price,
            "catalog2_price": catalog2_price,
            "quantity": quantity,
            "success": success
        })

        save_results()

        print(
            f"Test {i:02d}: "
            f"Update = {update_time_ms:.2f} ms | "
            f"First GET = {cache_miss_time_ms:.2f} ms | "
            f"Success = {success}"
        )

        if not success:
            print("Mismatch detected. Stopping the test.")
            print("Update response:", update_response.text)
            break

except Exception as error:
    print("Test stopped due to error:", error)

finally:
    # Restore the original price.
    print("\nRestoring original price...")

    try:
        restore_response = requests.put(
            f"{CATALOG_URL}/update/{ITEM_ID}",
            json={"price": ORIGINAL_PRICE},
            timeout=30
        )

        print("Restore status:", restore_response.status_code)

        final_frontend = requests.get(
            f"{FRONTEND_URL}/info/{ITEM_ID}",
            timeout=15
        )
        final_catalog2 = requests.get(
            f"{CATALOG2_URL}/info/{ITEM_ID}",
            timeout=10
        )

        print("Final Frontend:", final_frontend.json())
        print("Final Catalog 2:", final_catalog2.json())

    except Exception as error:
        print("Warning: Could not verify restoration:", error)

    save_results()

successful = [r for r in results if r["success"]]

print("\n" + "=" * 55)
print(f"Successful iterations: {len(successful)} / {ITERATIONS}")

if successful:
    update_times = [r["update_time_ms"] for r in successful]
    miss_times = [r["cache_miss_time_ms"] for r in successful]

    print("\nFull update time:")
    print(f"Average: {statistics.mean(update_times):.2f} ms")
    print(f"Median:  {statistics.median(update_times):.2f} ms")

    print("\nFirst read after update (Cache Miss):")
    print(f"Average: {statistics.mean(miss_times):.2f} ms")
    print(f"Median:  {statistics.median(miss_times):.2f} ms")

print(f"\nResults saved to: {OUTPUT_FILE}")
