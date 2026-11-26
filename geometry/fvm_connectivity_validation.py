
from pathlib import Path
from itertools import combinations

import gmsh
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree


ROOT = Path(__file__).resolve().parents[1]

LEVELS = ["coarse", "medium", "fine"]
REFERENCE_LEVEL = "fine"

MESH_DIR = ROOT / "results" / "convergence"
SOLVER_DIR = ROOT / "results" / "convergence" / "solver_runs"
OUTPUT_FILE = ROOT / "results" / "convergence" / "fvm_connectivity_validation.csv"

# Same physical sample coordinates used in FEM validation.
SAMPLE_POINTS = []

for y in range(5, 50, 5):
    for x in range(5, 100, 5):
        SAMPLE_POINTS.append((x, y))

for y in range(55, 100, 5):
    for x in range(5, 50, 5):
        SAMPLE_POINTS.append((x, y))

SAMPLE_Z = [5.0, 10.0, 15.0]

SAMPLE_POINTS = np.array(
    [(x, y, z) for x, y in SAMPLE_POINTS for z in SAMPLE_Z],
    dtype=float
)


def load_fvm_csv(level):
    path = SOLVER_DIR / level / "fvm_temperature.csv"

    if not path.exists():
        raise FileNotFoundError(f"FVM result not found: {path}")

    df = pd.read_csv(path)

    required = {"CellID", "X_mm", "Y_mm", "Z_mm", "Temperature_C"}
    missing = required - set(df.columns)

    if missing:
        raise ValueError(
            f"{path.name} is missing columns: {sorted(missing)}"
        )

    if df[list(required)].isnull().any().any():
        raise ValueError(f"Missing values found in {path}")

    return df


def load_tetra_mesh(level):
    mesh_path = MESH_DIR / level / "l_shape_mesh.msh"

    if not mesh_path.exists():
        raise FileNotFoundError(f"Mesh not found: {mesh_path}")

    gmsh.open(str(mesh_path))

    node_tags, node_coords, _ = gmsh.model.mesh.getNodes()

    node_tags = np.asarray(node_tags, dtype=np.int64)
    coordinates = np.asarray(node_coords, dtype=float).reshape(-1, 3)

    node_lookup = {
        int(tag): index
        for index, tag in enumerate(node_tags)
    }

    element_types, element_tag_blocks, connectivity_blocks = (
        gmsh.model.mesh.getElements(3)
    )

    tetra_connectivity = []

    for element_type, connectivity in zip(
        element_types, connectivity_blocks
    ):
        if int(element_type) != 4:
            raise RuntimeError(
                f"Expected first-order tetrahedra (type 4), "
                f"received element type {element_type}"
            )

        tetra_connectivity.extend(
            np.asarray(connectivity, dtype=np.int64).reshape(-1, 4)
        )

    tetra_connectivity = np.asarray(
        tetra_connectivity, dtype=np.int64
    )

    tetra_indices = np.array(
        [
            [node_lookup[int(tag)] for tag in tetra]
            for tetra in tetra_connectivity
        ],
        dtype=np.int64
    )

    vertices = coordinates[tetra_indices]
    centroids = vertices.mean(axis=1)

    return coordinates, tetra_connectivity, vertices, centroids


def build_cell_adjacency(tetra_connectivity):
    """
    Two tetrahedra are neighbours when they share a triangular face.
    """

    face_owners = {}

    for cell_index, tetra in enumerate(tetra_connectivity):
        for face in combinations(tetra, 3):
            face_key = tuple(sorted(int(node) for node in face))

            face_owners.setdefault(face_key, []).append(cell_index)

    neighbours = [
        set() for _ in range(len(tetra_connectivity))
    ]

    for owners in face_owners.values():
        if len(owners) == 2:
            a, b = owners
            neighbours[a].add(b)
            neighbours[b].add(a)

        elif len(owners) > 2:
            raise RuntimeError(
                "Non-manifold mesh detected: a face belongs "
                "to more than two tetrahedra."
            )

    return neighbours


def match_csv_cells_to_mesh(csv_df, mesh_centroids):
    """
    Match cell-centred CSV temperatures to tetrahedra by centroid.
    This avoids assuming that CSV CellID equals a Gmsh element tag.
    """

    csv_centroids = csv_df[
        ["X_mm", "Y_mm", "Z_mm"]
    ].to_numpy(dtype=float)

    tree = cKDTree(mesh_centroids)

    distances, mesh_indices = tree.query(
        csv_centroids,
        k=1
    )

    tolerance = 1e-4  # mm, CSV coordinate rounding tolerance

    if np.any(distances > tolerance):
        worst = float(np.max(distances))

        raise ValueError(
            "FVM CSV cell centres do not match the mesh tetrahedron "
            f"centroids. Maximum mismatch: {worst:.8g} mm"
        )

    if len(np.unique(mesh_indices)) != len(mesh_indices):
        raise ValueError(
            "Multiple CSV rows matched the same tetrahedron."
        )

    if len(mesh_indices) != len(mesh_centroids):
        raise ValueError(
            f"CSV contains {len(mesh_indices)} cells but mesh has "
            f"{len(mesh_centroids)} tetrahedra."
        )

    temperatures = np.empty(len(mesh_centroids), dtype=float)

    temperatures[mesh_indices] = csv_df[
        "Temperature_C"
    ].to_numpy(dtype=float)

    if not np.all(np.isfinite(temperatures)):
        raise ValueError("Non-finite FVM temperatures detected.")

    return temperatures



def calculate_cell_gradients(centroids, temperatures, neighbours):
    """
    Least-squares gradient reconstruction using progressively
    wider face-connected cell-neighbour stencils.

    Expanding through face-sharing neighbours preserves mesh
    connectivity and avoids crossing disconnected geometry.
    """

    number_of_cells = len(centroids)
    gradients = np.zeros((number_of_cells, 3), dtype=float)

    max_rings = 6

    for cell_index in range(number_of_cells):
        visited = {cell_index}
        frontier = {cell_index}
        stencil = set()

        gradient_found = False

        for ring in range(1, max_rings + 1):
            next_frontier = set()

            for current in frontier:
                for adjacent in neighbours[current]:
                    if adjacent not in visited:
                        visited.add(adjacent)
                        next_frontier.add(adjacent)
                        stencil.add(adjacent)

            frontier = next_frontier

            if len(stencil) < 3:
                continue

            indices = np.asarray(sorted(stencil), dtype=int)

            displacement = (
                centroids[indices] - centroids[cell_index]
            )

            temperature_difference = (
                temperatures[indices] - temperatures[cell_index]
            )

            distances = np.linalg.norm(
                displacement,
                axis=1
            )

            valid = distances > 1e-12

            displacement = displacement[valid]
            temperature_difference = temperature_difference[valid]
            distances = distances[valid]

            if len(distances) < 3:
                continue

            # Distance-weighted least-squares reconstruction.
            weighted_matrix = displacement / distances[:, None]
            weighted_rhs = temperature_difference / distances

            gradient, _, rank, _ = np.linalg.lstsq(
                weighted_matrix,
                weighted_rhs,
                rcond=None
            )

            if rank == 3 and np.all(np.isfinite(gradient)):
                gradients[cell_index] = gradient
                gradient_found = True
                break

        if not gradient_found:
            raise RuntimeError(
                f"Unable to reconstruct a valid 3D gradient "
                f"for cell {cell_index} after {max_rings} "
                f"neighbour rings. "
                f"Available stencil cells: {len(stencil)}"
            )

    return gradients



def locate_sample_and_reconstruct(
    points,
    vertices,
    centroids,
    temperatures,
    gradients
):
    """
    Locate each sample in an actual tetrahedron using barycentric
    coordinates, then reconstruct its temperature from the
    cell-centred value and least-squares gradient.
    """

    lower_bounds = vertices.min(axis=1)
    upper_bounds = vertices.max(axis=1)

    reconstructed = []
    located_cells = []

    tolerance = 1e-9

    for point_number, point in enumerate(points):
        candidates = np.where(
            np.all(point >= lower_bounds - tolerance, axis=1)
            & np.all(point <= upper_bounds + tolerance, axis=1)
        )[0]

        found = False

        for cell_index in candidates:
            tetra = vertices[cell_index]

            matrix = (tetra[1:] - tetra[0]).T

            try:
                weights_123 = np.linalg.solve(
                    matrix,
                    point - tetra[0]
                )
            except np.linalg.LinAlgError:
                continue

            weights = np.array(
                [
                    1.0 - np.sum(weights_123),
                    weights_123[0],
                    weights_123[1],
                    weights_123[2]
                ]
            )

            if (
                np.all(weights >= -tolerance)
                and np.all(weights <= 1.0 + tolerance)
            ):
                value = (
                    temperatures[cell_index]
                    + np.dot(
                        gradients[cell_index],
                        point - centroids[cell_index]
                    )
                )

                reconstructed.append(float(value))
                located_cells.append(int(cell_index))
                found = True
                break

        if not found:
            raise RuntimeError(
                f"Sample point {point_number} at {point.tolist()} "
                "was not found inside any tetrahedron. "
                "No fallback interpolation was used."
            )

    return (
        np.asarray(reconstructed),
        np.asarray(located_cells)
    )


def evaluate_level(level):
    csv_df = load_fvm_csv(level)

    (
        coordinates,
        tetra_connectivity,
        vertices,
        centroids
    ) = load_tetra_mesh(level)

    if len(tetra_connectivity) != len(csv_df):
        raise ValueError(
            f"{level}: mesh has {len(tetra_connectivity)} tetrahedra "
            f"but CSV has {len(csv_df)} rows."
        )

    temperatures = match_csv_cells_to_mesh(
        csv_df,
        centroids
    )

    neighbours = build_cell_adjacency(
        tetra_connectivity
    )

    gradients = calculate_cell_gradients(
        centroids,
        temperatures,
        neighbours
    )

    values, located_cells = locate_sample_and_reconstruct(
        SAMPLE_POINTS,
        vertices,
        centroids,
        temperatures,
        gradients
    )

    print(
        f"{level.upper():10s} | "
        f"Cells={len(temperatures):6d} | "
        f"Valid={len(values)}/{len(SAMPLE_POINTS)} | "
        f"Mean neighbours="
        f"{np.mean([len(n) for n in neighbours]):.2f}"
    )

    return values


def main():
    print(f"Fixed sample coordinates: {len(SAMPLE_POINTS)}")
    print("\nCONNECTIVITY-AWARE FVM RECONSTRUCTION")
    print("-" * 75)

    gmsh.initialize()

    results = {}

    try:
        for level in LEVELS:
            gmsh.clear()
            results[level] = evaluate_level(level)

    finally:
        gmsh.clear()
        gmsh.finalize()

    reference = results[REFERENCE_LEVEL]

    rows = []

    print(f"\nREFERENCE: {REFERENCE_LEVEL.upper()} FVM")
    print("-" * 75)

    for level in LEVELS:
        difference = results[level] - reference

        mae = float(np.mean(np.abs(difference)))
        rmse = float(np.sqrt(np.mean(difference ** 2)))
        maximum = float(np.max(np.abs(difference)))

        rows.append({
            "solver": "FVM",
            "level": level,
            "reference_level": REFERENCE_LEVEL,
            "sample_points": len(SAMPLE_POINTS),
            "MAE_C": mae,
            "RMSE_C": rmse,
            "MAX_ERROR_C": maximum
        })

        label = " (REFERENCE)" if level == REFERENCE_LEVEL else ""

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

    print("\nCONNECTIVITY-AWARE FVM VALIDATION COMPLETED")
    print(f"Saved: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
