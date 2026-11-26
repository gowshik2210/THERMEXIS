

import csv
import json
from pathlib import Path

import gmsh


# --------------------------------------------------
# PROJECT CONFIGURATION
# --------------------------------------------------

ROOT = Path(__file__).resolve().parents[1]

GEOMETRY_FILE = ROOT / "geometry" / "l_shape_geometry.json"
THERMAL_FILE = ROOT / "geometry" / "thermal_problem.json"

OUTPUT_DIR = ROOT / "results" / "convergence"

REFINEMENT_LEVELS = {
    "coarse": 10.0,
    "medium": 7.0,
    "fine": 4.0,
    "very_fine": 2.5,
}

with open(GEOMETRY_FILE, encoding="utf-8") as file:
    geometry = json.load(file)

with open(THERMAL_FILE, encoding="utf-8") as file:
    thermal = json.load(file)


# --------------------------------------------------
# MESH GENERATION FUNCTION
# --------------------------------------------------

def generate_mesh(level_name, target_size):

    print("\n" + "=" * 55)
    print(f"GENERATING {level_name.upper()} MESH")
    print("=" * 55)

    gmsh.clear()

    gmsh.model.add(f"THERMEXIS_{level_name.upper()}")

    dimensions = geometry["dimensions"]

    thickness = (
        geometry["extrusion"]["end"]
        - geometry["extrusion"]["start"]
    )

    z_start = geometry["extrusion"]["start"]

    # --------------------------------------------------
    # CREATE L-SHAPED PROFILE
    # --------------------------------------------------

    points = geometry["polygon_xy"]
    point_tags = []

    for x, y in points:
        tag = gmsh.model.geo.addPoint(
            x, y, z_start, target_size
        )
        point_tags.append(tag)

    line_tags = []

    for index in range(len(point_tags)):
        start = point_tags[index]
        end = point_tags[(index + 1) % len(point_tags)]

        line_tags.append(
            gmsh.model.geo.addLine(start, end)
        )

    curve_loop = gmsh.model.geo.addCurveLoop(line_tags)

    surface = gmsh.model.geo.addPlaneSurface([curve_loop])

    # --------------------------------------------------
    # EXTRUDE INTO 3D
    # --------------------------------------------------

    extruded = gmsh.model.geo.extrude(
        [(2, surface)],
        0, 0, thickness
    )

    gmsh.model.geo.synchronize()

    volume_tags = [
        tag for dim, tag in extruded if dim == 3
    ]

    if len(volume_tags) != 1:
        raise RuntimeError("Expected exactly one solid volume.")

    volume_tag = volume_tags[0]

    # --------------------------------------------------
    # IDENTIFY BOUNDARY FACES
    # --------------------------------------------------

    boundaries = gmsh.model.getBoundary(
        [(3, volume_tag)],
        combined=False,
        oriented=False,
        recursive=False,
    )

    surface_tags = [
        tag for dim, tag in boundaries if dim == 2
    ]

    hot_faces = []
    cold_faces = []
    insulated_faces = []

    tolerance = 1e-5

    hot_coordinate = dimensions["overall_length"]
    cold_coordinate = dimensions["overall_width"]

    for tag in surface_tags:

        xmin, ymin, zmin, xmax, ymax, zmax = (
            gmsh.model.getBoundingBox(2, tag)
        )

        is_hot = (
            abs(xmin - hot_coordinate) < tolerance
            and abs(xmax - hot_coordinate) < tolerance
        )

        is_cold = (
            abs(ymin - cold_coordinate) < tolerance
            and abs(ymax - cold_coordinate) < tolerance
        )

        if is_hot:
            hot_faces.append(tag)

        elif is_cold:
            cold_faces.append(tag)

        else:
            insulated_faces.append(tag)

    if len(hot_faces) != 1:
        raise RuntimeError("Hot terminal identification failed.")

    if len(cold_faces) != 1:
        raise RuntimeError("Cold terminal identification failed.")

    if not insulated_faces:
        raise RuntimeError("Insulated surfaces not identified.")

    # --------------------------------------------------
    # PHYSICAL GROUPS
    # --------------------------------------------------

    gmsh.model.addPhysicalGroup(3, [volume_tag], 1)
    gmsh.model.setPhysicalName(3, 1, "SOLID_DOMAIN")

    gmsh.model.addPhysicalGroup(2, hot_faces, 101)
    gmsh.model.setPhysicalName(2, 101, "HOT_TERMINAL")

    gmsh.model.addPhysicalGroup(2, cold_faces, 102)
    gmsh.model.setPhysicalName(2, 102, "COLD_TERMINAL")

    gmsh.model.addPhysicalGroup(2, insulated_faces, 103)
    gmsh.model.setPhysicalName(2, 103, "INSULATED_SURFACES")

    # --------------------------------------------------
    # MESH SETTINGS
    # --------------------------------------------------

    gmsh.option.setNumber(
        "Mesh.MeshSizeMin",
        target_size * 0.7
    )

    gmsh.option.setNumber(
        "Mesh.MeshSizeMax",
        target_size
    )

    gmsh.option.setNumber("Mesh.ElementOrder", 1)
    gmsh.option.setNumber("Mesh.MshFileVersion", 4.1)

    gmsh.model.mesh.generate(3)

    # --------------------------------------------------
    # COLLECT MESH STATISTICS
    # --------------------------------------------------

    node_tags, node_coordinates, _ = (
        gmsh.model.mesh.getNodes()
    )

    element_types, element_tags, _ = (
        gmsh.model.mesh.getElements(3)
    )

    tetrahedron_count = sum(
        len(tags) for tags in element_tags
    )

    if len(node_tags) == 0 or tetrahedron_count == 0:
        raise RuntimeError("Generated mesh is empty.")

    # --------------------------------------------------
    # SAVE MESH
    # --------------------------------------------------

    level_directory = OUTPUT_DIR / level_name

    level_directory.mkdir(
        parents=True,
        exist_ok=True
    )

    mesh_path = level_directory / "l_shape_mesh.msh"

    gmsh.write(str(mesh_path))

    result = {
        "level": level_name,
        "target_size_mm": target_size,
        "nodes": len(node_tags),
        "tetrahedra": tetrahedron_count,
        "mesh_file": str(mesh_path.relative_to(ROOT)),
        "hot_faces": len(hot_faces),
        "cold_faces": len(cold_faces),
        "insulated_faces": len(insulated_faces),
    }

    print(f"Target size       : {target_size} mm")
    print(f"Nodes             : {len(node_tags)}")
    print(f"Tetrahedra        : {tetrahedron_count}")
    print(f"Mesh file         : {mesh_path}")
    print("STATUS            : SUCCESS")

    return result


# --------------------------------------------------
# MAIN
# --------------------------------------------------

def main():

    print("\nTHERMEXIS MESH CONVERGENCE GENERATOR")
    print("------------------------------------")

    print("Geometry:", geometry["geometry_name"])
    print("Material:", thermal["material"]["name"])
    print("Gmsh:", gmsh.__version__)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    results = []

    gmsh.initialize()

    try:

        for level_name, target_size in REFINEMENT_LEVELS.items():

            result = generate_mesh(
                level_name,
                target_size
            )

            results.append(result)

    finally:
        gmsh.finalize()

    # --------------------------------------------------
    # SAVE SUMMARY
    # --------------------------------------------------

    summary_file = OUTPUT_DIR / "mesh_summary.csv"

    with open(
        summary_file,
        "w",
        newline="",
        encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=results[0].keys()
        )

        writer.writeheader()
        writer.writerows(results)

    print("\n" + "=" * 55)
    print("MESH CONVERGENCE GENERATION COMPLETED")
    print("=" * 55)

    for result in results:
        print(
            f"{result['level']:12s} | "
            f"Nodes: {result['nodes']:7d} | "
            f"Tetrahedra: {result['tetrahedra']:7d}"
        )

    print("\nSummary:", summary_file)
    print("STATUS: SUCCESS")


if __name__ == "__main__":
    main()

