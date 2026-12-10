import csv
import os
import sys
import time
import statistics
import requests

BASE_URL = "http://localhost:5000"
ITEM_ID = 5
ITERATIONS = 30

MODE = sys.argv[1].lower() if len(sys.argv) > 1 else ""

if MODE not in ["on", "off"]:
    sys.exit("Usage: python purchase_performance_test.py on/off")

OUTPUT_FILE = os.path.join(
    os.path.dirname(__file__),
    "..",
    "docs",
    f"purchase_performance_{MODE}.csv"
)

results = []

print(f"Caching mode: {MODE}")
print(f"Starting {ITERATIONS} purchase tests...")
print(f"Book ID: {ITEM_ID}")
print("-" * 45)

for i in range(1, ITERATIONS + 1):
    start = time.perf_counter()

    try:
        response = requests.post(
            f"{BASE_URL}/purchase/{ITEM_ID}",
            timeout=30
        )

        elapsed_ms = (time.perf_counter() - start) * 1000
        success = response.status_code == 200

        results.append({
            "mode": MODE,
            "iteration": i,
            "response_time_ms": round(elapsed_ms, 3),
            "status_code": response.status_code,
            "success": success
        })

        print(
            f"Test {i:02d}: {elapsed_ms:.2f} ms "
            f"| Status: {response.status_code}"
        )

        if not success:
            print("Purchase failed:", response.text)
            break

    except requests.RequestException as error:
        print(f"Request failed: {error}")
        break

    finally:
        os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)

        with open(OUTPUT_FILE, "w", newline="") as file:
            writer = csv.DictWriter(
                file,
                fieldnames=[
                    "mode",
                    "iteration",
                    "response_time_ms",
                    "status_code",
                    "success"
                ]
            )
            writer.writeheader()
            writer.writerows(results)

successful_times = [
    item["response_time_ms"]
    for item in results
    if item["success"]
]

print("\n" + "=" * 45)
print(f"Caching mode: {MODE}")
print(f"Successful purchases: {len(successful_times)} / {ITERATIONS}")

if successful_times:
    print(f"Average: {statistics.mean(successful_times):.2f} ms")
    print(f"Median:  {statistics.median(successful_times):.2f} ms")
    print(f"Minimum: {min(successful_times):.2f} ms")
    print(f"Maximum: {max(successful_times):.2f} ms")

print(f"Results saved to: {OUTPUT_FILE}")