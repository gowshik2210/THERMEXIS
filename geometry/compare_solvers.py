
import csv
from pathlib import Path

import numpy as np
from scipy.interpolate import LinearNDInterpolator

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "results" / "convergence" / "solver_runs"
OUTPUT = ROOT / "results" / "convergence"

LEVELS = ["coarse", "medium", "fine"]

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

    xyz = np.array([
        [float(r["X_mm"]), float(r["Y_mm"]), float(r["Z_mm"])]
        for r in rows
    ])
    temp = np.array([
        float(r["Temperature_C"]) for r in rows
    ])

    return xyz, temp


def inside_l_shape(points):
    x, y = points[:, 0], points[:, 1]

    # L-shaped polygon:
    # lower horizontal arm OR left vertical arm
    return (
        ((x >= 0) & (x <= 100) & (y >= 0) & (y <= 50))
        | ((x >= 0) & (x <= 50) & (y >= 50) & (y <= 100))
    ) & (points[:, 2] >= 0) & (points[:, 2] <= 20)


def metrics(a, b):
    difference = a - b

    return {
        "MAE_C": float(np.mean(np.abs(difference))),
        "RMSE_C": float(np.sqrt(np.mean(difference ** 2))),
        "MAX_ABS_DIFF_C": float(np.max(np.abs(difference))),
    }


results = []

for level in LEVELS:
    print(f"\n========== {level.upper()} ==========")

    data = {}

    for solver, filename in FILES[level].items():
        path = RUNS / level / filename

        if not path.exists():
            raise FileNotFoundError(path)

        data[solver] = load_csv(path)

    # Use FVM cell centroids as common sampling locations.
    sample_points, fvm_temp = data["FVM"]

    valid_domain = inside_l_shape(sample_points)
    sample_points = sample_points[valid_domain]
    fvm_temp = fvm_temp[valid_domain]

    interpolated = {}

    for solver in ["FEM", "FDM"]:
        source_points, source_temp = data[solver]

        interpolator = LinearNDInterpolator(
            source_points,
            source_temp,
            fill_value=np.nan
        )

        interpolated[solver] = interpolator(sample_points)

    valid = (
        np.isfinite(fvm_temp)
        & np.isfinite(interpolated["FEM"])
        & np.isfinite(interpolated["FDM"])
    )

    if np.count_nonzero(valid) == 0:
        raise RuntimeError(f"No common interpolation points for {level}")

    fvm = fvm_temp[valid]
    fem = interpolated["FEM"][valid]
    fdm = interpolated["FDM"][valid]

    pairs = [
        ("FEM", "FVM", fem, fvm),
        ("FEM", "FDM", fem, fdm),
        ("FVM", "FDM", fvm, fdm),
    ]

    print("Common valid sample points:", len(fvm))

    for first, second, a, b in pairs:
        result = metrics(a, b)

        row = {
            "level": level,
            "solver_1": first,
            "solver_2": second,
            "common_points": len(a),
            **result,
        }

        results.append(row)

        print(
            f"{first} vs {second} | "
            f"MAE={result['MAE_C']:.6f} C | "
            f"RMSE={result['RMSE_C']:.6f} C | "
            f"Max={result['MAX_ABS_DIFF_C']:.6f} C"
        )

OUTPUT.mkdir(parents=True, exist_ok=True)
output_file = OUTPUT / "pairwise_temperature_comparison.csv"

with open(output_file, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=results[0].keys())
    writer.writeheader()
    writer.writerows(results)

print("\nCOMPARISON COMPLETED")
print("Output:", output_file)
