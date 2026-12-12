import csv
import os
import statistics
import matplotlib.pyplot as plt

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS_DIR = os.path.join(BASE_DIR, "docs")

averages = []

for mode in ["on", "off"]:
    csv_file = os.path.join(
        DOCS_DIR,
        f"purchase_performance_{mode}.csv"
    )

    times = []

    with open(csv_file, newline="") as file:
        reader = csv.DictReader(file)

        for row in reader:
            if row["success"].lower() == "true":
                times.append(float(row["response_time_ms"]))

    if len(times) != 30:
        raise ValueError(f"Expected 30 successful purchases for mode {mode}")

    average = statistics.mean(times)
    averages.append(average)

    print(f"Caching {mode}: {average:.2f} ms")

plt.figure(figsize=(8, 5))

bars = plt.bar(
    ["Caching Enabled", "Caching Disabled"],
    averages,
    color=["steelblue", "orange"]
)

plt.bar_label(bars, fmt="%.2f ms", padding=3)
plt.title("Average Purchase Response Time")
plt.ylabel("Response Time (ms)")
plt.ylim(0, max(averages) * 1.2)
plt.grid(axis="y", alpha=0.3)
plt.tight_layout()

output_file = os.path.join(
    DOCS_DIR,
    "purchase_cache_comparison.png"
)

plt.savefig(output_file, dpi=300)
plt.close()

print(f"Chart saved to: {output_file}")