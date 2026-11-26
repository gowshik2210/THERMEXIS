
import csv
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "results/performance_benchmark/benchmark_runs.csv"
OUTPUT = ROOT / "results/performance_benchmark"

with open(SOURCE, newline="", encoding="utf-8") as f:
    runs = list(csv.DictReader(f))

groups = {}

for row in runs:
    key = (row["solver"], row["level"])
    groups.setdefault(key, []).append(row)

summary = []

for (solver, level), data in groups.items():
    def values(field):
        return [
            float(r[field])
            for r in data
            if r.get(field, "") not in ("", None)
        ]

    solver_times = values("solver_time_ms")
    wall_times = values("wall_time_ms")
    memory = values("peak_sampled_rss_mb")
    heat_errors = values("heat_balance_error_percent")

    summary.append({
        "solver": solver,
        "level": level,
        "successful_runs": sum(
            r["status"] == "SUCCESS" for r in data
        ),
        "median_solver_time_ms": round(
            statistics.median(solver_times), 4
        ),
        "median_wall_time_ms": round(
            statistics.median(wall_times), 4
        ),
        "median_sampled_peak_rss_mb": round(
            statistics.median(memory), 3
        ),
        "maximum_sampled_peak_rss_mb": round(
            max(memory), 3
        ),
        "maximum_heat_balance_error_percent": (
            round(max(heat_errors), 8)
            if heat_errors else ""
        ),
    })

summary.sort(
    key=lambda r: (
        ["coarse", "medium"].index(r["level"]),
        r["solver"]
    )
)

output_file = OUTPUT / "performance_summary.csv"

with open(output_file, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(
        f, fieldnames=summary[0].keys()
    )
    writer.writeheader()
    writer.writerows(summary)

print("PERFORMANCE SUMMARY GENERATED")
print("Total groups:", len(summary))

for row in summary:
    print(
        f'{row["solver"]:4} | {row["level"]:6} | '
        f'{row["median_solver_time_ms"]:10.3f} ms | '
        f'{row["median_sampled_peak_rss_mb"]:7.2f} MB'
    )

print("Saved:", output_file)
