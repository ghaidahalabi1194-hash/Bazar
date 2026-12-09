import csv
import os
import statistics
import matplotlib.pyplot as plt

BASE_DIR = os.path.dirname(__file__)
CSV_FILE = os.path.join(
    BASE_DIR, "..", "docs", "cache_consistency_results.csv"
)
OUTPUT_FILE = os.path.join(
    BASE_DIR, "..", "docs", "cache_consistency_comparison.png"
)

update_times = []
miss_times = []

with open(CSV_FILE, newline="", encoding="utf-8") as file:
    reader = csv.DictReader(file)

    for row in reader:
        if row["success"].lower() == "true":
            update_times.append(float(row["update_time_ms"]))
            miss_times.append(float(row["cache_miss_time_ms"]))

if not update_times:
    raise ValueError("No successful measurements found.")

labels = [
    "Full Catalog Update",
    "First Read (Cache Miss)"
]
averages = [
    statistics.mean(update_times),
    statistics.mean(miss_times)
]

plt.figure(figsize=(9, 5))
bars = plt.bar(labels, averages)

plt.title("Cache Consistency Performance")
plt.ylabel("Average Response Time (ms)")
plt.xlabel("Operation")

for bar, value in zip(bars, averages):
    plt.text(
        bar.get_x() + bar.get_width() / 2,
        bar.get_height(),
        f"{value:.2f} ms",
        ha="center",
        va="bottom"
    )

plt.tight_layout()
plt.savefig(OUTPUT_FILE, dpi=300)
plt.close()

print("Chart saved to:", OUTPUT_FILE)
