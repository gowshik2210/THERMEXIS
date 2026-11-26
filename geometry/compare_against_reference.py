
import csv
from pathlib import Path

import numpy as np
from scipy.interpolate import LinearNDInterpolator

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "results" / "convergence" / "solver_runs"
OUTPUT = ROOT / "results" / "convergence"

FILES = {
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


def fixed_coordinates():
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

    return np.asarray(points, dtype=float)


def interpolate(points, values, query):
    interpolator = LinearNDInterpolator(
        points, values, fill_value=np.nan
    )
    return interpolator(query)


def calculate_metrics(actual, reference):
    difference = actual - reference

    return {
        "MAE_C": float(np.mean(np.abs(difference))),
        "RMSE_C": float(np.sqrt(np.mean(difference ** 2))),
        "MAX_ABS_DIFF_C": float(np.max(np.abs(difference))),
    }


sample_points = fixed_coordinates()

# Very-fine FEM is the provisional reference.
ref_points, ref_values = load_csv(
    RUNS / "very_fine" / "fem_temperature.csv"
)

reference = interpolate(ref_points, ref_values, sample_points)

if not np.all(np.isfinite(reference)):
    raise RuntimeError(
        "Reference FEM does not cover all fixed coordinates."
    )

rows = []

for level, solvers in FILES.items():
    print(f"\n========== {level.upper()} ==========")

    for solver, filename in solvers.items():
        path = RUNS / level / filename
        source_points, source_values = load_csv(path)

        candidate = interpolate(
            source_points, source_values, sample_points
        )

        valid = np.isfinite(candidate) & np.isfinite(reference)
        count = int(valid.sum())

        if count != len(sample_points):
            print(
                f"WARNING: {solver} covers {count}/"
                f"{len(sample_points)} points"
            )

        if count == 0:
            continue

        metric = calculate_metrics(
            candidate[valid], reference[valid]
        )

        row = {
            "solver": solver,
            "level": level,
            "reference": "very_fine_FEM",
            "common_points": count,
            **metric,
        }
        rows.append(row)

        print(
            f"{solver} | points={count} | "
            f"MAE={metric['MAE_C']:.6f} C | "
            f"RMSE={metric['RMSE_C']:.6f} C | "
            f"MAX={metric['MAX_ABS_DIFF_C']:.6f} C"
        )

output_file = OUTPUT / "reference_accuracy_comparison.csv"

with open(output_file, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)

print("\nREFERENCE COMPARISON COMPLETED")
print("Saved:", output_file)
