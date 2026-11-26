
import csv
from pathlib import Path

import gmsh
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "results" / "convergence" / "solver_runs"
MESHES = ROOT / "results" / "convergence"
OUTPUT = ROOT / "results" / "convergence"

LEVELS = ["coarse", "medium", "fine", "very_fine"]

BARYCENTRIC_TOLERANCE = 1e-9
BOUNDING_BOX_TOLERANCE_MM = 1e-7


def fixed_coordinates():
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

    return np.asarray(points, dtype=float)


def load_fem_temperatures(level):
    path = RUNS / level / "fem_temperature.csv"

    temperatures = {}

    with open(path, newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            node_id = int(row["NodeID"])
            temperatures[node_id] = float(
                row["Temperature_C"]
            )

    return temperatures


def load_tetrahedral_mesh(level):
    mesh_path = (
        MESHES / level / "l_shape_mesh.msh"
    )

    if not mesh_path.exists():
        raise FileNotFoundError(mesh_path)

    gmsh.open(str(mesh_path))

    try:
        node_tags, coordinates, _ = (
            gmsh.model.mesh.getNodes()
        )

        coordinates = np.asarray(
            coordinates, dtype=float
        ).reshape(-1, 3)

        node_index = {
            int(tag): index
            for index, tag in enumerate(node_tags)
        }

        element_types, _, element_nodes = (
            gmsh.model.mesh.getElements(3)
        )

        tetra_connectivity = []

        for element_type, connectivity in zip(
            element_types, element_nodes
        ):
            # Gmsh element type 4 = 4-node linear tetrahedron.
            if element_type != 4:
                raise RuntimeError(
                    f"Unexpected volume element type "
                    f"{element_type}; expected linear tetrahedra."
                )

            connectivity = np.asarray(
                connectivity, dtype=np.int64
            ).reshape(-1, 4)

            tetra_connectivity.append(connectivity)

        if not tetra_connectivity:
            raise RuntimeError(
                f"No tetrahedra found in {mesh_path}"
            )

        tetra_tags = np.vstack(tetra_connectivity)

        tetra_indices = np.array([
            [
                node_index[int(node_id)]
                for node_id in tetra
            ]
            for tetra in tetra_tags
        ], dtype=np.int64)

        tetra_coordinates = coordinates[tetra_indices]

        return node_tags, tetra_coordinates, tetra_tags

    finally:
        gmsh.clear()


def build_tetra_temperature_values(
    tetra_tags, nodal_temperatures
):
    values = np.empty(tetra_tags.shape, dtype=float)

    missing = []

    for i, tetra in enumerate(tetra_tags):
        for j, node_id in enumerate(tetra):
            node_id = int(node_id)

            if node_id not in nodal_temperatures:
                missing.append(node_id)
            else:
                values[i, j] = nodal_temperatures[node_id]

    if missing:
        raise RuntimeError(
            f"FEM CSV is missing {len(set(missing))} mesh nodes. "
            f"First missing IDs: {sorted(set(missing))[:10]}"
        )

    return values


def interpolate_inside_tetrahedra(
    sample_points, tetra_coordinates, tetra_values
):
    # Bounding boxes accelerate the search and ensure that
    # only tetrahedra whose boxes contain the point are tested.
    lower = tetra_coordinates.min(axis=1)
    upper = tetra_coordinates.max(axis=1)

    results = np.full(len(sample_points), np.nan)
    containing_elements = np.full(
        len(sample_points), -1, dtype=int
    )

    for point_index, point in enumerate(sample_points):
        candidates = np.flatnonzero(
            np.all(
                point >= lower - BOUNDING_BOX_TOLERANCE_MM,
                axis=1
            )
            &
            np.all(
                point <= upper + BOUNDING_BOX_TOLERANCE_MM,
                axis=1
            )
        )

        for tetra_index in candidates:
            vertices = tetra_coordinates[tetra_index]
            temperatures = tetra_values[tetra_index]

            # p = v0 + b1*(v1-v0) + b2*(v2-v0)
            #       + b3*(v3-v0)
            matrix = (
                vertices[1:] - vertices[0]
            ).T

            try:
                weights_123 = np.linalg.solve(
                    matrix,
                    point - vertices[0]
                )
            except np.linalg.LinAlgError:
                continue

            weights = np.array([
                1.0 - np.sum(weights_123),
                weights_123[0],
                weights_123[1],
                weights_123[2],
            ])

            if (
                np.all(weights >= -BARYCENTRIC_TOLERANCE)
                and np.all(
                    weights <= 1.0 + BARYCENTRIC_TOLERANCE
                )
            ):
                results[point_index] = float(
                    np.dot(weights, temperatures)
                )

                containing_elements[point_index] = tetra_index
                break

    return results, containing_elements


def validate_level(level, sample_points):
    nodal_temperatures = load_fem_temperatures(level)

    node_tags, tetra_coordinates, tetra_tags = (
        load_tetrahedral_mesh(level)
    )

    tetra_values = build_tetra_temperature_values(
        tetra_tags, nodal_temperatures
    )

    interpolated, element_ids = (
        interpolate_inside_tetrahedra(
            sample_points,
            tetra_coordinates,
            tetra_values
        )
    )

    valid = np.isfinite(interpolated)
    count = int(np.count_nonzero(valid))

    print(
        f"{level.upper():10} | "
        f"Nodes={len(node_tags):6} | "
        f"Tetrahedra={len(tetra_tags):6} | "
        f"Valid={count}/{len(sample_points)}"
    )

    if count != len(sample_points):
        missing_indices = np.flatnonzero(~valid)

        print(
            "Unlocated sample indices:",
            missing_indices[:20].tolist()
        )

        raise RuntimeError(
            f"{level}: Some sample points were not found "
            "inside any tetrahedron. Do not silently interpolate "
            "outside the mesh."
        )

    return interpolated


def calculate_metrics(candidate, reference):
    difference = candidate - reference

    return {
        "MAE_C": float(
            np.mean(np.abs(difference))
        ),
        "RMSE_C": float(
            np.sqrt(np.mean(difference ** 2))
        ),
        "MAX_ABS_DIFF_C": float(
            np.max(np.abs(difference))
        ),
    }


def main():
    sample_points = fixed_coordinates()

    print("Fixed sample coordinates:", len(sample_points))
    print("\nCONNECTIVITY-AWARE FEM INTERPOLATION")
    print("-" * 75)

    gmsh.initialize()

    try:
        temperatures = {}

        for level in LEVELS:
            temperatures[level] = validate_level(
                level, sample_points
            )

    finally:
        gmsh.finalize()

    reference = temperatures["very_fine"]

    rows = []

    print("\nREFERENCE: VERY-FINE FEM")
    print("-" * 75)

    for level in ["coarse", "medium", "fine"]:
        candidate = temperatures[level]

        metrics = calculate_metrics(
            candidate, reference
        )

        row = {
            "solver": "FEM",
            "level": level,
            "reference": "very_fine_FEM",
            "interpolation": "tetrahedral_barycentric",
            "common_points": len(sample_points),
            **metrics,
        }

        rows.append(row)

        print(
            f"{level.upper():10} | "
            f"MAE={metrics['MAE_C']:.6f} C | "
            f"RMSE={metrics['RMSE_C']:.6f} C | "
            f"MAX={metrics['MAX_ABS_DIFF_C']:.6f} C"
        )

    output_file = (
        OUTPUT / "fem_connectivity_validation.csv"
    )

    with open(
        output_file, "w", newline="", encoding="utf-8"
    ) as file:
        writer = csv.DictWriter(
            file, fieldnames=rows[0].keys()
        )
        writer.writeheader()
        writer.writerows(rows)

    print("\nCONNECTIVITY-AWARE FEM VALIDATION COMPLETED")
    print("Saved:", output_file)


if __name__ == "__main__":
    main()
