
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]

RESULT_DIR = ROOT / "results" / "convergence"
SOLVER_DIR = RESULT_DIR / "solver_runs"

OUTPUT_FILE = RESULT_DIR / "fdm_connectivity_validation.csv"

# FDM grid configurations
LEVELS = {
    "coarse": 10.0,
    "medium": 5.0,
    "fine": 2.5,
}

REFERENCE_LEVEL = "fine"

# Same physical sample coordinates used by FEM and FVM.
SAMPLE_XY = []

for y in range(5, 50, 5):
    for x in range(5, 100, 5):
        SAMPLE_XY.append((x, y))

for y in range(55, 100, 5):
    for x in range(5, 50, 5):
        SAMPLE_XY.append((x, y))

SAMPLE_Z = [5.0, 10.0, 15.0]

SAMPLE_POINTS = np.array(
    [
        (x, y, z)
        for x, y in SAMPLE_XY
        for z in SAMPLE_Z
    ],
    dtype=float
)



def load_fdm_csv(level):
    filename_map = {
        "coarse": "fdm_10mm.csv",
        "medium": "fdm_5mm.csv",
        "fine": "fdm_2_5mm.csv",
    }

    if level not in filename_map:
        raise ValueError(f"Unknown FDM mesh level: {level}")

    path = SOLVER_DIR / level / filename_map[level]

    if not path.exists():
        raise FileNotFoundError(f"FDM result not found: {path}")

    df = pd.read_csv(path)

    required = {
        "CellID",
        "X_mm",
        "Y_mm",
        "Z_mm",
        "Temperature_C",
    }

    missing = required - set(df.columns)

    if missing:
        raise ValueError(
            f"Missing required CSV columns: {sorted(missing)}"
        )

    if df[list(required)].isnull().any().any():
        raise ValueError(f"Missing values found in {path.name}")

    if not np.all(
        np.isfinite(
            df[["X_mm", "Y_mm", "Z_mm", "Temperature_C"]]
            .to_numpy(dtype=float)
        )
    ):
        raise ValueError(f"Non-finite values found in {path.name}")

    return df



def infer_grid_axes(df, spacing):
    """
    Recover structured grid cell-centre coordinates from CSV.

    The grid is inferred from actual CSV coordinates rather than
    assuming a particular CellID ordering.
    """

    x_values = np.sort(df["X_mm"].unique())
    y_values = np.sort(df["Y_mm"].unique())
    z_values = np.sort(df["Z_mm"].unique())

    expected_counts = {
        "x": round(100.0 / spacing),
        "y": round(100.0 / spacing),
        "z": round(20.0 / spacing),
    }

    actual_counts = {
        "x": len(x_values),
        "y": len(y_values),
        "z": len(z_values),
    }

    for axis in ("x", "y", "z"):
        if actual_counts[axis] != expected_counts[axis]:
            raise ValueError(
                f"{axis.upper()} grid count mismatch for "
                f"{spacing} mm spacing: expected "
                f"{expected_counts[axis]}, got "
                f"{actual_counts[axis]}"
            )

    for axis, values in (
        ("x", x_values),
        ("y", y_values),
        ("z", z_values),
    ):
        differences = np.diff(values)

        if not np.allclose(
            differences,
            spacing,
            rtol=0.0,
            atol=1e-6
        ):
            raise ValueError(
                f"{axis.upper()} grid is not uniformly spaced "
                f"at {spacing} mm."
            )

    return x_values, y_values, z_values


def build_temperature_grid(df, x_values, y_values, z_values):
    """
    Map CSV cell-centred values into a structured 3D array.

    NaN represents an inactive cell outside the L-shaped domain.
    """

    nx = len(x_values)
    ny = len(y_values)
    nz = len(z_values)

    temperature_grid = np.full(
        (nx, ny, nz),
        np.nan,
        dtype=float
    )

    x_lookup = {
        round(float(value), 8): index
        for index, value in enumerate(x_values)
    }

    y_lookup = {
        round(float(value), 8): index
        for index, value in enumerate(y_values)
    }

    z_lookup = {
        round(float(value), 8): index
        for index, value in enumerate(z_values)
    }

    for row in df.itertuples(index=False):
        i = x_lookup[round(float(row.X_mm), 8)]
        j = y_lookup[round(float(row.Y_mm), 8)]
        k = z_lookup[round(float(row.Z_mm), 8)]

        if np.isfinite(temperature_grid[i, j, k]):
            raise ValueError(
                "Duplicate FDM grid-cell coordinate detected."
            )

        temperature_grid[i, j, k] = float(row.Temperature_C)

    return temperature_grid


def validate_l_shape_mask(
    temperature_grid,
    x_values,
    y_values,
    spacing
):
    """
    Check the active-cell mask against the L-shaped domain.

    L geometry:
        x in [0,100], y in [0,50]
        OR
        x in [0,50], y in [0,100]

    Grid coordinates are cell centres.
    """

    nx, ny, nz = temperature_grid.shape

    expected_active = np.zeros(
        (nx, ny),
        dtype=bool
    )

    for i, x in enumerate(x_values):
        for j, y in enumerate(y_values):
            inside = (
                (y < 50.0)
                or (x < 50.0)
            )

            expected_active[i, j] = inside

    actual_active = np.any(
        np.isfinite(temperature_grid),
        axis=2
    )

    if not np.array_equal(
        actual_active,
        expected_active
    ):
        mismatches = int(
            np.count_nonzero(
                actual_active != expected_active
            )
        )

        raise ValueError(
            f"L-shaped domain mask mismatch: "
            f"{mismatches} XY positions differ."
        )

    expected_cells = int(
        np.count_nonzero(expected_active) * nz
    )

    actual_cells = int(
        np.count_nonzero(np.isfinite(temperature_grid))
    )

    if expected_cells != actual_cells:
        raise ValueError(
            f"Active cell count mismatch: "
            f"expected {expected_cells}, got {actual_cells}"
        )

    return actual_cells


def axis_bracket(axis_values, coordinate):
    """
    Return lower and upper indices and interpolation fraction.
    """

    if (
        coordinate < axis_values[0] - 1e-9
        or coordinate > axis_values[-1] + 1e-9
    ):
        raise ValueError(
            f"Sample coordinate {coordinate} lies outside "
            "the grid-centre range."
        )

    upper = int(
        np.searchsorted(
            axis_values,
            coordinate,
            side="left"
        )
    )

    if upper < len(axis_values) and np.isclose(
        axis_values[upper],
        coordinate,
        atol=1e-9
    ):
        return upper, upper, 0.0

    if upper == 0 or upper >= len(axis_values):
        raise ValueError(
            f"Cannot bracket coordinate {coordinate}"
        )

    lower = upper - 1

    fraction = (
        (coordinate - axis_values[lower])
        / (axis_values[upper] - axis_values[lower])
    )

    return lower, upper, float(fraction)


def interpolate_valid_cells(
    point,
    grid,
    x_values,
    y_values,
    z_values
):
    """
    Trilinear interpolation only when every required corner
    belongs to the active L-shaped domain.

    No interpolation is allowed through inactive notch cells.
    """

    x, y, z = point

    i0, i1, tx = axis_bracket(x_values, x)
    j0, j1, ty = axis_bracket(y_values, y)
    k0, k1, tz = axis_bracket(z_values, z)

    x_indices = (
        [(i0, 1.0)]
        if i0 == i1
        else [(i0, 1.0 - tx), (i1, tx)]
    )

    y_indices = (
        [(j0, 1.0)]
        if j0 == j1
        else [(j0, 1.0 - ty), (j1, ty)]
    )

    z_indices = (
        [(k0, 1.0)]
        if k0 == k1
        else [(k0, 1.0 - tz), (k1, tz)]
    )

    value = 0.0
    total_weight = 0.0

    for i, wx in x_indices:
        for j, wy in y_indices:
            for k, wz in z_indices:
                weight = wx * wy * wz

                cell_value = grid[i, j, k]

                if not np.isfinite(cell_value):
                    raise RuntimeError(
                        f"Interpolation would cross an inactive "
                        f"L-shaped cell at grid index "
                        f"({i}, {j}, {k}) for point {point.tolist()}."
                    )

                value += weight * cell_value
                total_weight += weight

    if not np.isclose(total_weight, 1.0, atol=1e-10):
        raise RuntimeError(
            f"Interpolation weights do not sum to one: "
            f"{total_weight}"
        )

    return float(value)


def evaluate_level(level, spacing):
    df = load_fdm_csv(level)

    x_values, y_values, z_values = infer_grid_axes(
        df,
        spacing
    )

    grid = build_temperature_grid(
        df,
        x_values,
        y_values,
        z_values
    )

    active_cells = validate_l_shape_mask(
        grid,
        x_values,
        y_values,
        spacing
    )

    values = np.array(
        [
            interpolate_valid_cells(
                point,
                grid,
                x_values,
                y_values,
                z_values
            )
            for point in SAMPLE_POINTS
        ],
        dtype=float
    )

    if not np.all(np.isfinite(values)):
        raise RuntimeError(
            f"Non-finite interpolated temperatures at {level} level."
        )

    print(
        f"{level.upper():10s} | "
        f"Spacing={spacing:4.1f} mm | "
        f"Active cells={active_cells:6d} | "
        f"Valid={len(values)}/{len(SAMPLE_POINTS)}"
    )

    return values


def main():
    print(
        f"Fixed sample coordinates: {len(SAMPLE_POINTS)}"
    )

    print("\nCONNECTIVITY-AWARE FDM INTERPOLATION")
    print("-" * 75)

    results = {}

    for level, spacing in LEVELS.items():
        results[level] = evaluate_level(
            level,
            spacing
        )

    reference = results[REFERENCE_LEVEL]

    rows = []

    print(
        f"\nREFERENCE: {REFERENCE_LEVEL.upper()} FDM"
    )

    print("-" * 75)

    for level in LEVELS:
        difference = results[level] - reference

        mae = float(
            np.mean(np.abs(difference))
        )

        rmse = float(
            np.sqrt(np.mean(difference ** 2))
        )

        maximum = float(
            np.max(np.abs(difference))
        )

        rows.append({
            "solver": "FDM",
            "level": level,
            "grid_spacing_mm": LEVELS[level],
            "reference_level": REFERENCE_LEVEL,
            "sample_points": len(SAMPLE_POINTS),
            "MAE_C": mae,
            "RMSE_C": rmse,
            "MAX_ERROR_C": maximum,
        })

        label = (
            " (REFERENCE)"
            if level == REFERENCE_LEVEL
            else ""
        )

        print(
            f"{level.upper():10s} | "
            f"MAE={mae:.6f} C | "
            f"RMSE={rmse:.6f} C | "
            f"MAX={maximum:.6f} C{label}"
        )

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    pd.DataFrame(rows).to_csv(
        OUTPUT_FILE,
        index=False
    )

    print(
        "\nCONNECTIVITY-AWARE FDM VALIDATION COMPLETED"
    )

    print(f"Saved: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
