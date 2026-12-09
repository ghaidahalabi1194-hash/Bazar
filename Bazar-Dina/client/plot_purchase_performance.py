import csv
import os
import matplotlib.pyplot as plt

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSV_FILE = os.path.join(BASE_DIR, "docs", "purchase_performance_results.csv")
OUTPUT_FILE = os.path.join(BASE_DIR, "docs", "purchase_performance_comparison.png")

iterations = []
times = []

with open(CSV_FILE, newline="") as file:
    reader = csv.DictReader(file)
    for row in reader:
        if row["success"].lower() == "true":
            iterations.append(int(row["iteration"]))
            times.append(float(row["response_time_ms"]))

if not times:
    raise ValueError("No successful purchase measurements found.")

average = sum(times) / len(times)

plt.figure(figsize=(12, 6))
plt.bar(iterations, times, label="Purchase Response Time")
plt.axhline(
    average,
    linestyle="--",
    label=f"Average: {average:.2f} ms"
)

plt.title("Purchase Performance - 30 Iterations")
plt.xlabel("Purchase Iteration")
plt.ylabel("Response Time (ms)")
plt.xticks(iterations)
plt.legend()
plt.grid(axis="y", alpha=0.3)
plt.tight_layout()

plt.savefig(OUTPUT_FILE, dpi=300)
plt.close()

print(f"Chart saved to: {OUTPUT_FILE}")
