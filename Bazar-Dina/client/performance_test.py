import csv
import sys
import time
import statistics
from pathlib import Path

import requests
import matplotlib.pyplot as plt

BASE_URL = "http://localhost:5000"
ITEM_ID = 1
ITERATIONS = 30

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
CSV_FILE = DOCS / "performance_results.csv"
CHART_FILE = DOCS / "performance_comparison.png"

mode = sys.argv[1].lower() if len(sys.argv) > 1 else "on"

if mode not in ("on", "off"):
    print("Usage: python client/performance_test.py on|off")
    sys.exit(1)

DOCS.mkdir(exist_ok=True)

results = []

def measure_request(method, url):
    start = time.perf_counter()
    response = requests.request(method, url, timeout=10)
    elapsed = (time.perf_counter() - start) * 1000

    if response.status_code != 200:
        raise RuntimeError(
            f"Request failed: {url} - "
            f"{response.status_code}: {response.text}"
        )

    return elapsed


print(f"\nPerformance test: Cache {mode.upper()}")
print(f"Iterations: {ITERATIONS}\n")

for i in range(1, ITERATIONS + 1):

    if mode == "on":
        start = time.perf_counter()

        measure_request(
            "POST", f"{BASE_URL}/invalidate/{ITEM_ID}"
        )
        measure_request(
            "POST", f"{BASE_URL}/invalidate/{ITEM_ID}/complete"
        )

        invalidation_time = (
            time.perf_counter() - start
        ) * 1000

        miss_time = measure_request(
            "GET", f"{BASE_URL}/info/{ITEM_ID}"
        )

        hit_time = measure_request(
            "GET", f"{BASE_URL}/info/{ITEM_ID}"
        )

        results.extend([
            ["cache_on", "invalidation_overhead", i, invalidation_time],
            ["cache_on", "cache_miss", i, miss_time],
            ["cache_on", "cache_hit", i, hit_time],
        ])

    else:
        elapsed = measure_request(
            "GET", f"{BASE_URL}/info/{ITEM_ID}"
        )

        results.append([
            "cache_off", "cache_disabled", i, elapsed
        ])

    print(f"Completed {i}/{ITERATIONS}")

file_exists = CSV_FILE.exists()

with open(
    CSV_FILE,
    "w" if mode == "on" else "a",
    newline="",
    encoding="utf-8"
) as file:

    writer = csv.writer(file)

    if mode == "on" or not file_exists:
        writer.writerow([
            "mode", "request_type", "iteration", "latency_ms"
        ])

    writer.writerows(results)

# Read all available measurements
groups = {}

with open(CSV_FILE, newline="", encoding="utf-8") as file:
    for row in csv.DictReader(file):
        key = row["mode"] + " - " + row["request_type"]
        groups.setdefault(key, []).append(
            float(row["latency_ms"])
        )

print("\n===== Results =====")

for name, values in groups.items():
    print(f"\n{name}")
    print(f"Average:  {statistics.mean(values):.3f} ms")
    print(f"Median:   {statistics.median(values):.3f} ms")
    print(f"Minimum:  {min(values):.3f} ms")
    print(f"Maximum:  {max(values):.3f} ms")

# Create comparison chart
plt.figure(figsize=(10, 5))

names = list(groups.keys())
averages = [
    statistics.mean(groups[name]) for name in names
]

plt.bar(names, averages)
plt.ylabel("Average Response Time (ms)")
plt.title("Bazar.com Performance Evaluation")
plt.xticks(rotation=20, ha="right")
plt.tight_layout()
plt.savefig(CHART_FILE, dpi=150)
plt.close()

print(f"\nCSV saved: {CSV_FILE}")
print(f"Chart saved: {CHART_FILE}")
