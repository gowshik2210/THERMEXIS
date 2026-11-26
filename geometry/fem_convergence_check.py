
import csv
from pathlib import Path

import numpy as np
from scipy.interpolate import LinearNDInterpolator

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "results" / "convergence" / "solver_runs"
OUTPUT = ROOT / "results" / "convergence"

LEVELS = ["coarse", "medium", "fine", "very_fine"]


def load_fem(level):
    path = RUNS / level / "fem_temperature.csv"

    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    points = np.array([
        [float(r["X_mm"]), float(r["Y_mm"]), float(r["Z_mm"])]
        for r in rows
    ])

    temperatures = np.array([
        float(r["Temperature_C"]) for r in rows
    ])

    return points, temperatures


def create_fixed_points():
    points = []

    z_values = [5.0, 10.0, 15.0]

    for x in range(5, 100, 5):
        for y in range(5, 50, 5):
            for z in z_values:
                points.append([x, y, z])

    for x in range(5, 50, 5):
        for y in range(55, 100, 5):
            for z in z_values:
                points.append([x, y, z])

    return np.array(points, dtype=float)


fixed_points = create_fixed_points()

temperatures = {}

for level in LEVELS:
    points, values = load_fem(level)

    interpolator = LinearNDInterpolator(
        points, values, fill_value=np.nan
    )

    temperatures[level] = interpolator(fixed_points)

reference = temperatures["very_fine"]

rows = []

print("Fixed coordinates:", len(fixed_points))
print("\nREFERENCE: VERY-FINE FEM")

for level in ["coarse", "medium", "fine"]:
    candidate = temperatures[level]

    valid = np.isfinite(reference) & np.isfinite(candidate)
    count = int(valid.sum())

    if count == 0:
        raise RuntimeError(f"No common points for {level}")

    difference = candidate[valid] - reference[valid]

    mae = float(np.mean(np.abs(difference)))
    rmse = float(np.sqrt(np.mean(difference ** 2)))
    maximum = float(np.max(np.abs(difference)))

    rows.append({
        "solver": "FEM",
        "level": level,
        "reference": "very_fine_FEM",
        "common_points": count,
        "MAE_C": mae,
        "RMSE_C": rmse,
        "MAX_ABS_DIFF_C": maximum,
    })

    print(
        f"{level.upper()} | points={count} | "
        f"MAE={mae:.6f} C | "
        f"RMSE={rmse:.6f} C | "
        f"MAX={maximum:.6f} C"
    )

output = OUTPUT / "fem_mesh_convergence.csv"

with open(output, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)

print("\nFEM CONVERGENCE CHECK COMPLETED")
print("Saved:", output)
