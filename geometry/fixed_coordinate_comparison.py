
import csv
from pathlib import Path

import numpy as np
from scipy.interpolate import LinearNDInterpolator

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "results" / "convergence" / "solver_runs"
OUTPUT = ROOT / "results" / "convergence"

LEVELS = {
    "coarse": {
        "FEM": "fem_temperature.csv",
        "FVM": "fvm_temperature.csv",
        "FDM": "fdm_10mm.csv",
    },
    "medium": {
        "FEM": "fem_temperature.csv",
        "FVM": "fvm_temperature.csv",
        "FDM": "fdm_5mm.csv",
    },
    "fine": {
        "FEM": "fem_temperature.csv",
        "FVM": "fvm_temperature.csv",
        "FDM": "fdm_2_5mm.csv",
    },
}


def load_csv(path):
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

    # Horizontal arm
    for x in range(5, 100, 5):
        for y in range(5, 50, 5):
            for z in z_values:
                points.append([x, y, z])

    # Vertical arm
    for x in range(5, 50, 5):
        for y in range(55, 100, 5):
            for z in z_values:
                points.append([x, y, z])

    return np.array(points, dtype=float)


def calculate_metrics(a, b):
    difference = a - b

    return {
        "MAE_C": float(np.mean(np.abs(difference))),
        "RMSE_C": float(np.sqrt(np.mean(difference ** 2))),
        "MAX_ABS_DIFF_C": float(np.max(np.abs(difference))),
    }


fixed_points = create_fixed_points()

print("Total fixed coordinates:", len(fixed_points))

results = []

for level, solver_files in LEVELS.items():
    print(f"\n========== {level.upper()} ==========")

    interpolated = {}

    for solver, filename in solver_files.items():
        path = RUNS / level / filename

        if not path.exists():
            raise FileNotFoundError(path)

        source_points, source_temp = load_csv(path)

        interpolator = LinearNDInterpolator(
            source_points,
            source_temp,
            fill_value=np.nan
        )

        interpolated[solver] = interpolator(fixed_points)

    # Keep only coordinates valid for all three solvers.
    valid = np.ones(len(fixed_points), dtype=bool)

    for values in interpolated.values():
        valid &= np.isfinite(values)

    count = int(np.count_nonzero(valid))

    if count == 0:
        raise RuntimeError(
            f"No common fixed coordinates available for {level}"
        )

    print("Common fixed sample points:", count)

    pairs = [
        ("FEM", "FVM"),
        ("FEM", "FDM"),
        ("FVM", "FDM"),
    ]

    for first, second in pairs:
        metric = calculate_metrics(
            interpolated[first][valid],
            interpolated[second][valid]
        )

        row = {
            "level": level,
            "solver_1": first,
            "solver_2": second,
            "common_points": count,
            **metric,
        }

        results.append(row)

        print(
            f"{first} vs {second} | "
            f"MAE={metric['MAE_C']:.6f} C | "
            f"RMSE={metric['RMSE_C']:.6f} C | "
            f"Max={metric['MAX_ABS_DIFF_C']:.6f} C"
        )

output_file = OUTPUT / "fixed_coordinate_comparison.csv"

with open(output_file, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(
        f,
        fieldnames=results[0].keys()
    )
    writer.writeheader()
    writer.writerows(results)

print("\nFIXED COORDINATE COMPARISON COMPLETED")
print("Output:", output_file)
